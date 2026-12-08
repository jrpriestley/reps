"""A workout made to order: a focus, minutes and effort, inside the person's setup.

It chooses as the coach does, so equipment, what to avoid, experience, goals and the loads
are all the person's own.
"""

import datetime as dt
import zlib
from dataclasses import asdict, dataclass, replace

from reps.coach import pace, realism, routines, timeline
from reps.coach.custom import CARDIO, FORMATS, can_do, clamp_reps, timed_circuit
from reps.coach.intervals import ON_ONE_MACHINE, STYLES
from reps.coach.pace import SPM, strokes
from reps.coach.plan import (
    LEAST_FINISHER,
    STEP,
    History,
    Item,
    Profile,
    Session,
    available,
    cardio,
    finisher_item,
    in_fives,
    prescribe,
    working_sets,
)
from reps.library import EXERCISES, MACHINES, MORE, Exercise

FOCUSES = {
    "full": "Full body",
    "upper": "Upper body",
    "lower": "Lower body",
    "core": "Core",
    "cardio": "Cardio",
}
EFFORTS = {"easy": "Easy", "normal": "Normal", "hard": "Hard"}
LEAST_MINUTES, MOST_MINUTES = 15, 60
MOST_EXTRA = 8  # exercises added to one day's generated workout
MOST_SETS = 4
FILL_CLOSE = 90  # seconds: a generated workout is this close to its time, or as close as it can be
MOST_HIIT = 20  # minutes of intervals, rests included
MOST_ROUNDS = 6  # of a timed circuit
LEAST_HIIT = 20  # minutes that leave room for an easy start and end

# Most important first: short sessions keep the front.
PATTERNS = {
    "full": ("squat", "hpush", "pull", "hinge", "core", "vpush", "lunge", "arms"),
    "upper": ("hpush", "pull", "vpush", "arms", "pull", "hpush", "bar", "arms"),
    "lower": ("squat", "hinge", "lunge", "core", "hinge", "squat", "lunge"),
    "core": ("core", "core", "core", "core"),
}
TONES = {"cardio": "steady"}
CLASS = "class"  # a focus of its own: a class from routines.json
AREAS = {key: FOCUSES[key] for key in PATTERNS}  # what a class's chosen exercises work


@dataclass(frozen=True)
class Order:
    """What was asked for. ``turn`` goes up each time they ask for another."""

    focus: str = "full"
    minutes: int = 45
    effort: str = "normal"
    machine: str = ""  # '' for any
    style: str = "steady"
    turn: int = 0
    reps: int = 0  # a set, 0 for the person's usual
    format: str = "sets"  # or a timed circuit
    routine: str = ""  # a class
    area: str = "full"  # the body area its chosen exercises are for
    cardio: tuple[str, ...] = ()  # the machines its cardio takes in turn; none, as written
    extra: tuple[str, ...] = ()  # exercises added for today, after what was generated
    seed: int = 0  # each new one's own shuffle: the first of the day differs too

    def as_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def read(cls, given: dict) -> "Order":
        """Return an order from stored or posted fields, with sense made of odd ones."""
        usual = cls()
        minutes = _whole(given.get("minutes"), usual.minutes)
        machine = str(given.get("machine") or "")
        routine = str(given.get("routine") or "")
        is_class = given.get("focus") == CLASS and routine in routines.ROUTINES
        as_written = is_class and minutes == 0
        return cls(
            focus=CLASS if is_class else _one_of(given.get("focus"), FOCUSES, usual.focus),
            minutes=0 if as_written else max(
                LEAST_MINUTES, min(MOST_MINUTES, round(minutes / 5) * 5)
            ),
            effort=_one_of(given.get("effort"), EFFORTS, usual.effort),
            machine=machine if machine in MACHINES else "",
            style=_one_of(given.get("style"), STYLES, usual.style),
            turn=max(0, _whole(given.get("turn"), 0)),
            reps=clamp_reps(_whole(given.get("reps"), 0)),
            format=_one_of(given.get("format"), FORMATS, usual.format),
            routine=routine if is_class else "",
            area=_one_of(given.get("area"), AREAS, usual.area),
            cardio=_machines(given.get("cardio")),
            extra=_exercises(given.get("extra")),
            seed=max(0, _whole(given.get("seed"), 0)),
        )


def _machines(value: object) -> tuple[str, ...]:
    given = [value] if isinstance(value, str) else value if isinstance(value, list) else []
    return tuple(dict.fromkeys(each for each in given if each in MACHINES))


def _exercises(value: object) -> tuple[str, ...]:
    given = value if isinstance(value, list | tuple) else []
    kept = dict.fromkeys(each for each in given if isinstance(each, str) and each in EXERCISES)
    return tuple(kept)[:MOST_EXTRA]


def _one_of(value: object, known: dict, usual: str) -> str:
    return value if isinstance(value, str) and value in known else usual


def _whole(value: object, usual: int) -> int:
    try:
        return int(value)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        return usual


def machines(profile: Profile) -> list[str]:
    return [
        key for key in MACHINES
        if can_do(profile, key) and f"finisher-{key}" not in profile.avoid
    ]


def focuses(profile: Profile) -> list[str]:
    """Return the focuses this person's setup can cover."""
    return [
        focus for focus in FOCUSES
        if focus not in PATTERNS or any(_able(profile, pattern) for pattern in PATTERNS[focus])
    ]


def offered(profile: Profile) -> list[str]:
    """Return the focuses Create offers: all it can cover but cardio, which classes give in
    their own shapes, on the machine chosen."""
    return [focus for focus in focuses(profile) if focus != "cardio"]


def _able(profile: Profile, pattern: str, wider: bool = False) -> list[Exercise]:
    """Return what the coach may choose for a pattern; ``wider``, reps's second tier too."""
    return [
        exercise for exercise in EXERCISES.values()
        if exercise.pattern == pattern and available(profile, exercise)
        and (exercise.coached or wider and exercise.rank == MORE and not exercise.owner)
    ]


def _choose(
    profile: Profile, pattern: str, taken: set[str], history: History, turn: int,
    today: dt.date, seed: int = 0,
) -> Exercise | None:
    """Return an exercise for a pattern: the one done longest ago of those worth doing, moving
    on one for each ``turn``.

    Worth doing: the coach's best for the person's equipment and its alternatives, and reps's
    second tier, of the same sort as the best (weights, or not), so never a bodyweight
    fallback where there are dumbbells. Those done this week go last; the coach's come before
    the second tier; and the rest are shuffled by the workout's own seed. So a workout made to
    order isn't the same one every time, and Generate again changes each pattern.
    """
    free = [each for each in _able(profile, pattern, wider=True) if each.key not in taken]
    coached = [each for each in free if each.rank < MORE]
    if not free:
        return None
    lead = min(coached or free, key=lambda each: each.rank)
    best, loaded = lead.rank, lead.kind == "load"
    pool = [
        each for each in free
        if (each.kind == "load") == loaded and (each.rank <= best + 1 or each.rank == MORE)
    ]

    monday = today - dt.timedelta(days=today.weekday())

    def order(exercise: Exercise) -> tuple[bool, bool, int]:
        # Not by how long ago beyond this week: with months of history every exercise would
        # have its own week, and the order would never change. Each new workout's own seed.
        past = history.get(exercise.key)
        this_week = bool(past) and past[-1].day >= monday
        shuffled = zlib.crc32(f"{today}:{seed}:{exercise.key}".encode())
        return (this_week, exercise.rank == MORE, shuffled)

    pool.sort(key=order)
    return pool[turn % len(pool)]


def classes(profile: Profile) -> list[str]:
    """Return the classes this person's setup can do."""
    return [key for key in routines.ROUTINES if routines.doable(profile, key)]


def generate(profile: Profile, order: Order, history: History, today: dt.date) -> Session:
    if order.focus == CLASS:
        return _class(profile, order, history, today)
    if order.focus not in focuses(profile):
        order = replace(order, focus="cardio")  # cardio needs no equipment
    profile = replace(profile, minutes=order.minutes, reps=order.reps or profile.reps)
    if order.focus == "cardio":
        items = _cardio_items(profile, order, history)
    else:
        items = _strength_items(profile, order, history, today)
    items += _extra_items(profile, order, history, today, {item.key for item in items})
    # The rules make sound workouts; this catches what a setting could still slip through.
    return Session("core", FOCUSES[order.focus], order.minutes, tuple(realism.mend(items)))


def _extra_items(
    profile: Profile, order: Order, history: History, today: dt.date, taken: set[str]
) -> list[Item]:
    """Return the exercises added for today, each prescribed as the coach would (its weight
    from its history), after what was generated; one that can't be done now is left out."""
    out = []
    for key in order.extra:
        if key in taken or not can_do(profile, key):
            continue
        item, _ = prescribe(profile, EXERCISES[key], history, today)
        out.append(replace(item, why="Added for today."))
        taken.add(key)
    return out


def _class(profile: Profile, order: Order, history: History, today: dt.date) -> Session:
    """Return a class: as written, or (on one machine) stretched to the minutes asked for."""
    key = order.routine
    on_one = routines.on_one_machine(key)
    minutes = order.minutes or routines.nominal_minutes(key)
    profile = replace(profile, minutes=minutes or profile.minutes)

    def choose(movement: str, taken: set[str]) -> Exercise | None:
        return _choose(profile, movement, taken, history, order.turn, today, order.seed)

    items = routines.build(key, profile, order.effort, history, today, minutes if on_one else 0,
                           PATTERNS[order.area], choose, order.cardio)
    if not on_one and order.minutes:  # a mixed class is cut to the minutes asked for
        items = _cut_class(key, order.minutes * 60, items,
                           lambda parts: routines.build_parts(
                               routines.ROUTINES[key] | {"parts": parts}, key, profile,
                               order.effort, history, today, PATTERNS[order.area], choose,
                               order.cardio, "The class you picked."))
    if not on_one:
        laid_out = [asdict(item) for item in items]
        minutes = in_fives(timeline.total(timeline.parts(laid_out))) if items else 0
    used = [item.key.split("#")[0] for item in items if item.kind == "cardio"]
    return Session("core", routines.title(key, used), minutes, tuple(items))


def _cut_class(key: str, room: int, items: list[Item], build) -> list[Item]:
    """Return a mixed class cut as near ``room`` seconds as it goes: shorter a step at a time
    (``routines.shorter``) until it fits, then longer again (``routines.longer``) while it
    still does, since one step off can take a whole block."""
    parts = routines.ROUTINES[key]["parts"]
    while _played(items) > room + FILL_CLOSE:
        less = routines.shorter(parts)
        if less is None:
            return items
        parts, items = less, build(less)
    while _played(items) < room - FILL_CLOSE:
        more = routines.longer(parts)
        if more is None:
            break
        grown = build(more)
        if _played(grown) > room + FILL_CLOSE:
            break
        parts, items = more, grown
    return items


def _cardio_items(profile: Profile, order: Order, history: History) -> list[Item]:
    owned = machines(profile)
    chosen = order.machine if order.machine in owned else ""
    if not chosen:
        chosen = owned[order.turn % len(owned)] if owned else "circuit"
    on, off = STYLES[order.style]
    minutes = order.minutes - STEP  # setting up, and changes of pace
    why = "Cardio, as you asked."
    if order.style in ON_ONE_MACHINE:  # a class's shape, on the machine chosen if it suits
        on = chosen if chosen in routines.suits(order.style) else routines.machine_for(
            order.style, profile)
        if on:
            return [routines.machine_item(on, order.style, minutes, why, profile,
                                          order.effort)]
    if not on:
        return [cardio(chosen, CARDIO[chosen], minutes, why, "", history=history,
                       effort=order.effort)]
    if order.minutes < LEAST_HIIT or chosen == "circuit":
        # Too short for an easy end too: an easy start, then the intervals (none, where the
        # person wants no warm-up). A real class never starts flat out.
        name = CARDIO[chosen]
        hard = cardio(chosen, CARDIO[chosen], minutes, why, "", on, off, history=history,
                      effort=order.effort)
        if profile.warm_up == 0 or minutes <= STEP:
            return [hard]
        warm = cardio(f"{chosen}#0", f"{name}: warm up", STEP, "Easy, before the intervals.",
                      "", level=1, history=history)
        if chosen == "rower":
            warm = replace(warm, spm=strokes(SPM["easy"]))
        return [warm, replace(hard, sets=((hard.sets[0][0], (minutes - STEP) * 60),))]
    # Intervals sit between an easy start and an easy end, and stop at what is sensible. The
    # start is the person's warm-up, where they set one.
    if profile.warm_up < 0:
        hard_minutes = min(MOST_HIIT, minutes - 2 * STEP)
        cool_minutes = (minutes - hard_minutes) // 2 // STEP * STEP
        warm_minutes = minutes - hard_minutes - cool_minutes
    else:
        warm_minutes = min(round(profile.warm_up / 60), minutes - 2 * STEP)
        hard_minutes = min(MOST_HIIT, minutes - warm_minutes - STEP)
        cool_minutes = minutes - warm_minutes - hard_minutes
    name = CARDIO[chosen]
    warm = cardio(chosen, f"{name}: warm up", max(1, warm_minutes),
                  "Easy, before the intervals.", "", level=1, history=history)
    hard = cardio(f"{chosen}#2", f"{name}: intervals", hard_minutes, why, "", on, off,
                  history=history, effort=order.effort)
    cool = cardio(f"{chosen}#3", f"{name}: cool down", cool_minutes, "Easy, to finish.", "",
                  level=1, history=history)
    if chosen == "rower":  # easy rowing at an easy rate
        easy = strokes(SPM["easy"])
        warm, cool = replace(warm, spm=easy), replace(cool, spm=easy)
    return [warm, hard, cool] if warm_minutes else [hard, cool]


def _strength_items(
    profile: Profile, order: Order, history: History, today: dt.date
) -> list[Item]:
    sets = working_sets(profile) + {"easy": -1, "normal": 0, "hard": 1}[order.effort]
    sets = max(1, min(MOST_SETS, sets))
    if order.format == "timed":
        return _circuit_items(profile, order, history, today, sets)
    patterns = PATTERNS[order.focus]
    items: list[Item] = []

    def another(pattern: str, filling: bool = False) -> Item | None:
        taken = {item.key for item in items}
        exercise = _choose(profile, pattern, taken, history, order.turn, today, order.seed)
        if not exercise or (filling and order.turn == 0 and exercise.rank == MORE
                            and pattern != "core"):
            # A first workout keeps to the coach's own (more sets fill it instead); but core,
            # with few of the coach's, may reach reps's second tier (sit-up, V-up…) to fill.
            return None
        item, _ = prescribe(profile, exercise, history, today, sets)
        return replace(item, sets=item.sets[:max(sets, 2)])

    for pattern in patterns:
        item = another(pattern)
        if item:
            items.append(item)
    finisher = LEAST_FINISHER if "fitness" in profile.goals and order.minutes >= 30 else 0
    after: list[Item] = []
    if finisher:
        after.append(finisher_item(profile, order.turn, finisher, history))
    # Out of sensible exercises (an hour of lower body), a trainer gives more sets: up to four,
    # but a new lifter's stay two.
    most = max(sets, 2) if profile.experience == "new" else MOST_SETS
    return _filled(items, after, order.minutes * 60, patterns, another, max(sets, 2), most)


def _played(items: list[Item]) -> int:
    """Return how long items take as played: their timeline, as Today and the player say it."""
    return timeline.length(timeline.parts([asdict(item) for item in items]))


def _filled(items: list[Item], after: list[Item], room: int, patterns: tuple[str, ...],
            another, most_sets: int, last_resort: int) -> list[Item]:
    """Return a workout as close to its time as it can be:
    the focus's movements again, a second exercise each while one fits, then a set back where
    one was taken (never more than the person's sets: a new lifter's are two); or, too long,
    the last exercises and sets taken off."""
    def length(changed: list[Item] | None = None) -> int:
        return _played((items if changed is None else changed) + after)

    # Too long: the last exercises go (three are kept), then sets from the last.
    while len(items) > 3 and length() > room + FILL_CLOSE:
        items.pop()
    for place in reversed(range(len(items))):
        while len(items[place].sets) > 1 and length() > room + FILL_CLOSE:
            items[place] = replace(items[place], sets=items[place].sets[:-1])
    while len(items) > 1 and length() > room + FILL_CLOSE:
        items.pop()
    # Too short: more exercises, the movements in turn (one with fewer sets, where that is
    # nearer), then a set back here and there; each only where it brings the time nearer, so
    # it may end a little over rather than further under.
    def off(changed: list[Item] | None = None) -> int:
        return abs(length(changed) - room)

    for pattern in patterns * 2:
        if off() <= FILL_CLOSE:
            break
        item = another(pattern, filling=True)
        if not item:
            continue
        shorter = [replace(item, sets=item.sets[:count])
                   for count in range(len(item.sets), 1, -1)]
        best = min(shorter, key=lambda each: off(items + [each]))
        if off(items + [best]) < off():
            items.append(best)
    for cap in (most_sets, last_resort):
        grown = True
        while grown and off() > FILL_CLOSE:
            grown = False
            for place, item in enumerate(items):
                if item.kind == "cardio" or len(item.sets) >= cap:
                    continue
                longer = items[:place] + [replace(item, sets=item.sets + item.sets[-1:])]
                longer += items[place + 1:]
                if off(longer) < off():
                    items[:] = longer
                    grown = True
                    break
    return items + after


def _circuit_items(
    profile: Profile, order: Order, history: History, today: dt.date, rounds: int
) -> list[Item]:
    """Return a timed circuit that fills the time: the focus's movements, round and round, and
    more rounds when there are too few exercises to fill it.

    Its sets are seconds, which say nothing of the next weight, so reps's second tier (sit-up,
    V-up, Russian twist…) may be chosen too, as real circuits have them.
    """
    room = order.minutes * 60
    for more in range(rounds, MOST_ROUNDS + 1):
        chosen, filled = _circuit(profile, order, history, today, more, room)
        if filled:
            break
    return timed_circuit(chosen, order.effort)


def _circuit(
    profile: Profile, order: Order, history: History, today: dt.date, rounds: int, room: int
) -> tuple[list[Item], bool]:
    """Return a circuit's exercises, and whether they fill the time (rather than ran out)."""
    chosen: list[Item] = []
    patterns = PATTERNS[order.focus]
    for place in range(len(patterns) * 3):
        taken = {item.key for item in chosen}
        exercise = _choose(profile, patterns[place % len(patterns)], taken, history,
                           order.turn, today, order.seed)
        if exercise is None:
            continue
        item, _ = prescribe(profile, exercise, history, today, rounds)
        trying = [*chosen, replace(item, sets=(item.sets * rounds)[:rounds])]
        laid_out = [asdict(each) for each in timed_circuit(trying, order.effort)]
        if timeline.total(timeline.parts(laid_out)) > room:
            return chosen, True
        chosen = trying
    return chosen, False


def as_parts(session: Session, most: int) -> list[dict]:
    """Return a generated workout as the parts of a saved one: each exercise for its sets,
    each machine for its minutes in its style, at the pace it was set to."""
    parts = []
    for item in session.items:
        key = item.key.split("#")[0].removeprefix("finisher-")
        if key in CARDIO:
            style = (item.routine if item.segments
                     else f"{item.work}-{item.off}" if item.work else "steady")
            asked = pace.as_fields(key, item.sets[0][0], item.incline)
            parts.append({"machine": key, "seconds": max(1, round(item.sets[0][1] / 60)) * 60}
                         | ({"style": style} if style != "steady" else {})
                         | {field: value for field, value in asked.items() if value})
        else:
            parts.append({"exercise": key, "sets": len(item.sets)})
    return parts[:most]
