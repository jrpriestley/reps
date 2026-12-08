"""Classes, from data: a routine in ``routines.json`` becomes the items a session plays.

A routine is parts in order. A part on a machine has a named pace (``paces``: what it asks of
each machine) and a length in seconds or metres, or no pace: the person's own, for whole minutes,
steady or in a style. A part with an exercise has reps or seconds, and the coach chooses its
weight; or sets, prescribed as the coach's own are. A saved workout is a routine of its own.
A ``choose`` part is an exercise the coach picks, for the body area the person picked, each in
turn of the area's movements. Parts may repeat (``repeat``: on a machine, inside one block;
``rounds``: exercises in turn, as a timed circuit's are).

How a routine meets the minutes asked for (``fit``):
- ``fixed``: as written.
- ``scale``: every part longer or shorter alike.
- ``fill``: its ``fill`` sections in turn while they fit, then its ``top_up`` ones, and what is
  left to its ``"seconds": "rest"`` part (at least its ``least``).

A routine on one machine is one block of the session, its parts the block's segments; one that
mixes machines and exercises is an item per part. Every pace is kept to what is reasonable for
the person, as the coach keeps its own.
"""

import datetime as dt
import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from reps.coach import pace as own_pace
from reps.coach.intervals import LEVELS, ON_ONE_MACHINE, STYLES
from reps.coach.pace import (
    SPEED_STEP,
    WATTS,
    WATTS_STEP,
    rower_target,
    steepest,
    strokes,
    top_mets,
    top_watts,
)
from reps.coach.plan import (
    LEAST_REPS,
    MOST_REPS,
    TICK,
    History,
    Item,
    Profile,
    available,
    cardio,
    prescribe,
)
from reps.library import EXERCISES, MACHINES, Exercise

DATA = json.loads((Path(__file__).parents[1] / "routines.json").read_text())
PACES: dict[str, dict] = DATA["paces"]
HARD_PACES = {"hard", "very hard", "max"}  # Current turns red for these
ZONES: dict[str, list[int]] = DATA["zones"]
FORMATS: dict[str, dict] = DATA["formats"]
ROUTINES: dict[str, dict] = DATA["routines"]
METRES_PER_SECOND_PER_MPH = 0.44704
ROWER_PACE = 2.80  # watts = 2.80 / pace³, pace in seconds a metre (the rower's own sum)
LEAST_PART = 10  # seconds a scaled part keeps
INTERVAL_MOST = 45  # seconds: a one-off part this short is an effort, kept as written
STEADY_LEAST = 0.5  # steady parts shrink to half their length before rounds are dropped
STEADY_PART = 60  # seconds: and never under a minute (a 30 s "climb" is no climb)
# The treadmill's belt takes seconds to change speed: a part shorter than this isn't a pace
# on it (a Tabata's 20 s on, 10 s off is for the rower or bike; hopping onto the rails isn't).
TREADMILL_LEAST = 30
KINDS = ("intervals", "endurance", "mixed")  # what sort of class: every one says
FORMAT_NAMES = ("tabata", "pyramid")  # a named format, where it has one


# What a machine part at the person's own pace (``{machine, seconds}``) may be done on.
OWN_PACE = {**MACHINES, "circuit": "Bodyweight circuit"}
OWN_PACE_CUES = {
    "circuit": "30 seconds each, round and round: squats, push-ups, lunges, plank.",
}
MOST_SETS = 6
PLAYLIST_PREFIX = "spotify:playlist:"


# What a class's name says for its cardio (``{cardio}``), by the machine it is done on.
VERBS = {"rower": "row", "treadmill": "run", "bike": "ride"}


def title(key: str, machines: list[str] | None = None) -> str:
    """Return a class's name, saying the machines its cardio is done on: those given (in the
    order first used), else those written; a one-machine class with none given is just its
    template's name ("Tabata")."""
    name = ROUTINES[key]["name"]
    machines = machines or [part["machine"] for part in _all_parts(ROUTINES[key]["parts"])
                            if "machine" in part]
    said = " + ".join(VERBS[each] for each in dict.fromkeys(machines))
    if not said:
        return name.replace(" {cardio}", "").replace("{cardio} ", "")
    if name.startswith("{cardio}"):
        said = said.capitalize()
    return name.replace("{cardio}", said)


def label(pace: str) -> str:
    return pace[:1].upper() + pace[1:]


def zone_words(zone: str) -> str:
    low, high = ZONES[zone]
    return f"{label(zone)} zone, {low}–{high}% of max heart rate"


def on_one_machine(key: str) -> bool:
    return bool(ROUTINES.get(key, {}).get("one_machine"))


def suits(key: str) -> list[str]:
    """Return the machines a class may be done on: for one on one machine, those every pace of
    its has a setting for (and the treadmill only where no part is under TREADMILL_LEAST);
    for a mixed one, any (each part falls back to the machine written)."""
    parts = _all_parts(ROUTINES[key]["parts"])
    if not on_one_machine(key):
        return list(MACHINES)
    paced = [part for part in parts if "pace" in part]
    shortest = min((part["seconds"] for part in paced if isinstance(part.get("seconds"), int)),
                   default=TREADMILL_LEAST)
    return [machine for machine in MACHINES
            if all(machine in PACES.get(part["pace"], {}) for part in paced)
            and (machine != "treadmill" or shortest >= TREADMILL_LEAST)]


def machine_for(key: str, profile: Profile, cardio: tuple[str, ...] = ()) -> str:
    """Return the machine a one-machine class is done on: the first chosen that suits it, else
    the first the person has that does; "" if none."""
    fitting = [machine for machine in suits(key) if usable(profile, machine)]
    return next((machine for machine in cardio if machine in fitting), fitting[0] if fitting
                else "")


def machines_of(key: str) -> set[str]:
    routine = ROUTINES[key]
    if on_one_machine(key):
        return set(suits(key))
    return {part["machine"] for part in _all_parts(routine["parts"]) if "machine" in part}


def _all_parts(parts: list[dict]) -> list[dict]:
    """Return every part inside repeats, rounds and sections; a stretch's on its machine."""
    out = []
    for part in parts:
        inner = part.get("parts") or [each for section in part.get("fill", [])
                                      + part.get("top_up", []) for each in section]
        if "machine" in part and inner:  # a stretch on one machine: its parts are on it
            inner = [{"machine": part["machine"]} | each for each in inner]
        out += _all_parts(inner) if inner else [part]
    return out


def is_stretch(part: dict) -> bool:
    """Return whether a part is a stretch on one machine with parts of its own (a mixed
    workout's "5 x 1 min jog, 1 min walk" on the treadmill, between rowing and lifting)."""
    return "machine" in part and "parts" in part


def is_own_pace(part: dict) -> bool:
    """Return whether a part is a machine for a time at the person's own pace: no named pace,
    no steps of its own."""
    return "machine" in part and "pace" not in part and "parts" not in part


def is_sets(part: dict) -> bool:
    """Return whether a part is an exercise for so many sets, prescribed as the coach's are."""
    return "exercise" in part and "sets" in part


def asked_reps(parts: list[dict], key: str, usual: int) -> int:
    """Return the reps a workout's parts prescribe an exercise at, as the coach is asked for
    them: a part's own, else ``usual`` (the workout's or the person's). A weight set by hand
    holds only at the reps it was set for. An exercise the coach chooses takes its part's."""
    found = [part for part in _all_parts(parts) if "exercise" in part and key in _options(part)]
    found = found or [part for part in _all_parts(parts) if "choose" in part]
    return next((part["reps"] for part in found if part.get("reps")), usual)


def plays_timed(parts: list[dict]) -> bool:
    """Return whether a workout plays Timed only: anything but exercises for sets and machines
    at the person's own pace (a paced part, a stretch, rounds) is played by the clock."""
    return not all(is_sets(part) or is_own_pace(part) for part in parts)


def _options(part: dict, field: str = "exercise") -> list[str]:
    chosen = part[field]
    return [chosen] if isinstance(chosen, str) else list(chosen)


def can_do(profile: Profile, key: str) -> bool:
    """Return whether a person can do an exercise, or use a machine at their own pace."""
    if key in EXERCISES:
        return available(profile, EXERCISES[key])
    if key in profile.avoid:
        return False
    return key not in MACHINES or key in profile.equipment


def least_recent(keys: list[str], history: History) -> str:
    def last_done(key: str) -> dt.date:
        past = history.get(key)
        return past[-1].day if past else dt.date.min

    return min(keys, key=last_done)


def usable(profile: Profile, machine: str) -> bool:
    return (machine in profile.equipment and machine not in profile.avoid
            and f"finisher-{machine}" not in profile.avoid)


def doable(profile: Profile, key: str) -> bool:
    """Return whether a person has what a routine needs: its machine, for one on a machine;
    else any machine (its cardio may be done on another), and for each exercise one they may
    do."""
    if on_one_machine(key):
        if not machine_for(key, profile):
            return False
    elif not any(usable(profile, machine) for machine in MACHINES):
        return False
    return all(
        any(available(profile, EXERCISES[option]) for option in _options(part))
        for part in _all_parts(ROUTINES[key]["parts"]) if "exercise" in part
    )


def nominal_minutes(key: str) -> int:
    return ROUTINES[key]["minutes"]


def chooses(key: str) -> bool:
    """Return whether a routine has exercises chosen for a body area."""
    return any("choose" in part for part in _all_parts(ROUTINES[key]["parts"]))


# Paces ------------------------------------------------------------------------------------

def pace_of(machine: str, pace: str, experience: str, effort: str,
            minutes: float) -> tuple[float, int]:
    """Return a named pace on a machine for this person, kept to what is reasonable: the
    treadmill's speed and incline, the rower's watts, or the bike's level."""
    asked = PACES[pace][machine]
    if machine == "rower":
        watts = round(rower_target(effort, False) * asked / WATTS_STEP) * WATTS_STEP
        return max(WATTS[0], min(top_watts(experience, True), watts)), 0
    if machine == "bike":
        return max(1, min(len(LEVELS), asked + DATA["effort"]["bike"][effort])), 0
    speed, incline = asked
    more_speed, more_incline = DATA["effort"]["treadmill"][effort]
    speed = round(speed + more_speed + DATA["experience"]["treadmill"][experience], 1)
    return _treadmill_kept(speed, incline + more_incline, experience, minutes)


def _treadmill_kept(speed: float, incline: float, experience: str,
                    minutes: float) -> tuple[float, int]:
    """Return a treadmill speed and incline kept to the coach's limit for this person."""
    top = top_mets(experience, minutes, hard_parts=True)
    while speed > SPEED_STEP and steepest(speed, top) < 0:
        speed = round(speed - SPEED_STEP, 1)
    return speed, min(max(0, round(incline)), max(0, steepest(speed, top)))


def setting_of(machine: str, part: dict, experience: str, effort: str,
               minutes: float) -> tuple[float, int]:
    """Return a part's setting on a machine: its named pace, or the numbers it was given
    (a described "8 km/h", "150 W", "level 4"), kept to what is reasonable all the same."""
    load, incline = pace_of(machine, part["pace"], experience, effort, minutes)
    if machine == "treadmill" and part.get("speed"):
        return _treadmill_kept(round(float(part["speed"]), 1),
                               part.get("incline", incline), experience, minutes)
    if machine == "rower" and part.get("watts"):
        watts = round(int(part["watts"]) / WATTS_STEP) * WATTS_STEP
        return max(WATTS[0], min(top_watts(experience, True), watts)), 0
    if machine == "bike" and part.get("level"):
        return max(1, min(len(LEVELS), int(part["level"]))), 0
    return load, incline


def seconds_for(machine: str, metres: int, load: float) -> int:
    """Return about how long a distance takes at a pace (the rower's watts or treadmill's mph),
    to 5 s: it's a guess, and every length is on that grid."""
    if machine == "rower":
        seconds = metres * (ROWER_PACE / load) ** (1 / 3)
    else:
        seconds = metres / (load * METRES_PER_SECOND_PER_MPH)
    return max(TICK, TICK * round(seconds / TICK))


# Lengths ----------------------------------------------------------------------------------

def _flat(parts: list[dict], count: str = "") -> list[dict]:
    """Return the parts with each repeat written out, a round's number on each of its parts."""
    out: list[dict] = []
    for part in parts:
        if "repeat" in part:
            times = part["repeat"]
            for number in range(times):
                out += _flat(part["parts"], f"Round {number + 1} of {times}")
        else:
            out.append(part | ({"count": count} if count else {}))
    return out


def _intervals(parts: list[dict]) -> list[dict]:
    """Return the parts with each interval held at its written length, as a real class keeps
    a 30 s sprint and its recovery whatever the class's length: every part of a repeat, and a
    short one-off effort."""
    out = []
    for part in parts:
        if "repeat" in part:
            inside = [each | {"held": True} for each in _intervals(part["parts"])]
            out.append(part | {"parts": inside})
        elif isinstance(part.get("seconds"), int) and part["seconds"] <= INTERVAL_MOST:
            out.append(part | {"held": True})
        else:
            out.append(part)
    return out


def _fewer_rounds(parts: list[dict], seconds: int) -> list[dict]:
    """Return the parts with rounds taken off, a round at a time from the set with the most,
    until the steady parts left fill the rest at no less than ``STEADY_LEAST`` of their own
    length: as an instructor shortens a class, by doing fewer intervals, not shorter ones."""
    parts = [dict(part) for part in parts]
    while True:
        flat = _flat(parts)
        held = sum(part["seconds"] for part in flat if part.get("held"))
        steady = sum(part["seconds"] for part in flat if not part.get("held"))
        shortest = min((part["seconds"] for part in flat if not part.get("held")), default=0)
        fits = (seconds - held) / steady >= STEADY_LEAST if steady else True
        if fits and shortest * (seconds - held) / max(1, steady) >= STEADY_PART:
            return parts
        sets = [place for place, part in enumerate(parts)
                if part.get("repeat", 0) > 1 and not part.get("fixed")]
        if sets:
            most = max(sets, key=lambda place: parts[place]["repeat"])
            parts[most] = parts[most] | {"repeat": parts[most]["repeat"] - 1}
            continue
        # One round each and still too short: a whole set goes, the last first, as an
        # instructor leaves one out; one is always kept.
        whole = [place for place, part in enumerate(parts) if "repeat" in part]
        if len(whole) > 1:
            del parts[whole[-1]]
            continue
        # A very short class: a steady part from the middle goes too, never the first (the
        # warm-up) or the last (the cool-down).
        middle = [place for place, part in enumerate(parts[1:-1], 1)
                  if "repeat" not in part and not part.get("held")]
        if not middle:
            return parts
        del parts[middle[-1]]


def _length(parts: list[dict]) -> int:
    return sum(part["seconds"] for part in _flat(parts))


def warmed(parts: list[dict], warm: int) -> list[dict]:
    """Return parts with the warm-up the person set (``warm`` seconds; 0, none), held at that
    length; -1 leaves the routine's own."""
    if warm < 0:
        return parts
    return [part | {"seconds": warm, "held": True} if part.get("warm") else part
            for part in parts if not (part.get("warm") and warm == 0)]


def lay_out(key: str, seconds: int, warm: int = -1) -> list[dict]:
    """Return a one-machine routine's parts, each with its length, for ``seconds`` in all
    (``fixed`` routines keep their own), with the person's warm-up (``warmed``)."""
    routine = ROUTINES[key]
    # A warm-up leaves room (a third at most), on the 5 s grid like every length.
    parts = warmed(routine["parts"], min(warm, seconds // 3 // TICK * TICK))
    if routine["fit"] == "fill":
        return _fill(parts, seconds)
    if routine["fit"] != "scale":
        return _flat(parts)
    return _scale(_flat(_fewer_rounds(_intervals(parts), seconds)), seconds)


def shorter(parts: list[dict]) -> list[dict] | None:
    """Return a mixed routine's parts a step shorter, as a trainer cuts a class short: a round
    fewer of the longest circuit; else every cardio piece a little shorter, never under half its
    written length; else the last two parts gone (a cardio piece and what follows it), never the
    warm-up. None when nothing more can go."""
    parts = [dict(part) for part in parts]
    circuits = [place for place, part in enumerate(parts) if part.get("rounds", 0) > 1]
    if circuits:
        most = max(reversed(circuits), key=lambda place: parts[place]["rounds"])
        parts[most].setdefault("written", parts[most]["rounds"])
        parts[most]["rounds"] -= 1
        return parts
    cut = False
    for part in parts:
        if "machine" in part and not part.get("warm") and "pace" in part:
            unit = "metres" if "metres" in part else "seconds"
            step = 50 if unit == "metres" else TICK
            written = part.setdefault("written", part[unit])
            less = step * int(part[unit] * 0.85 / step)
            if isinstance(part[unit], int) and less >= written / 2:
                part[unit], cut = less, True
    if cut:
        return parts
    working = [place for place, part in enumerate(parts) if not part.get("warm")]
    if len(working) > 2:
        del parts[working[-2]:working[-1] + 1]
        return parts
    return None


def longer(parts: list[dict]) -> list[dict] | None:
    """Return parts ``shorter`` cut a step longer again, never past what was written: a round
    back on the shortest circuit, else cardio a step back. None when all is as written."""
    parts = [dict(part) for part in parts]
    circuits = [place for place, part in enumerate(parts)
                if "rounds" in part and part["rounds"] < part.get("written", part["rounds"])]
    if circuits:
        least = min(circuits, key=lambda place: parts[place]["rounds"])
        parts[least]["rounds"] += 1
        return parts
    grown = False
    for part in parts:
        unit = "metres" if "metres" in part else "seconds"
        if "machine" in part and part.get(unit, 0) < part.get("written", 0):
            step = 50 if unit == "metres" else TICK
            part[unit] = min(part["written"], part[unit] + step * max(1, part["written"] // 10
                                                                     // step))
            grown = True
    return parts if grown else None


def _scale(parts: list[dict], seconds: int) -> list[dict]:
    """Return parts made longer or shorter alike to fill ``seconds``; a held one keeps its
    own. Every part it sets is on the 5 s grid, as held ones (a format's 40 s) are."""
    held = sum(part["seconds"] for part in parts if part.get("held"))
    room = TICK * round((seconds - held) / TICK)
    seconds = held + room
    given = sum(part["seconds"] for part in parts if not part.get("held"))
    out = [part if part.get("held") else part | {
        "seconds": max(LEAST_PART, round(part["seconds"] * room / given / TICK) * TICK)
    } for part in parts]
    free = [place for place in range(len(out)) if not out[place].get("held")]
    over = sum(part["seconds"] for part in out) - seconds
    while over:  # rounding's leftover: the longest part takes it, or gives it up
        longest = max(free, key=lambda place: out[place]["seconds"])
        change = over if over < 0 else min(over, (out[longest]["seconds"] - LEAST_PART)
                                           // TICK * TICK)
        if change == 0:
            break
        out[longest] = out[longest] | {"seconds": out[longest]["seconds"] - change}
        over -= change
    return out


def _fill(parts: list[dict], seconds: int) -> list[dict]:
    fixed = [part for part in parts if "fill" not in part and part.get("seconds") != "rest"]
    filling = next(part for part in parts if "fill" in part)
    rest = next(part for part in parts if part.get("seconds") == "rest")
    room = seconds - _length(fixed) - rest["least"]
    chosen: list[dict] = []
    turn = 0
    while True:
        section = filling["fill"][turn % len(filling["fill"])]
        if _length(chosen) + _length(section) > room:
            break
        chosen += _flat(section)
        turn += 1
    if not chosen:  # too short for a section: the rest, in proportion
        return _scale(_flat(fixed) + [rest | {"seconds": rest["least"]}], seconds)
    for section in filling.get("top_up", []):
        while _length(chosen) + _length(section) <= room:
            chosen += _flat(section)
    out: list[dict] = []
    for part in parts:
        if part is filling:
            out += chosen
        elif part is rest:
            out.append(rest | {"seconds": seconds - _length(fixed) - _length(chosen)})
        else:
            out += _flat([part])
    return out


# Items ------------------------------------------------------------------------------------

def machine_item(machine: str, key: str, minutes: int, why: str, profile: Profile,
                 effort: str = "normal") -> Item:
    """Return a one-machine routine as one block on ``machine``: logged at its commonest
    working pace, for its whole length."""
    parts = lay_out(key, minutes * 60, profile.warm_up)
    return _segmented(machine, title(key, [machine]), machine, parts, profile, effort, why,
                      ROUTINES[key].get("cue", ""), key)


def _segmented(item_key: str, name: str, machine: str, parts: list[dict], profile: Profile,
               effort: str, why: str, cue: str = "", key: str = "") -> Item:
    """Return parts on one machine as one block, each a segment: logged at its commonest
    working pace, for its whole length."""
    total = sum(part["seconds"] for part in parts)
    segments = []
    for part in parts:
        load, incline = setting_of(machine, part, profile.experience, effort, total / 60)
        spm = part.get("spm") or PACES[part["pace"]].get("spm")
        segments.append({
            "name": part.get("name") or label(part["pace"]), "seconds": part["seconds"],
            "load": load, "incline": incline, "rest": PACES[part["pace"]].get("rest", False),
            "hard": part["pace"] in HARD_PACES,
            "spm": strokes(spm) if machine == "rower" else "",
            "count": part.get("count", ""),
        })
    working = [each for each in segments if not each["rest"]] or segments
    usual = max(working, key=lambda each: sum(other["seconds"] for other in working
                                               if other["load"] == each["load"]))
    return Item(item_key, name, "cardio", ((usual["load"], total),), rest=0, why=why, cue=cue,
                incline=usual["incline"], segments=tuple(segments), routine=key)


Chooser = Callable[[str, set[str]], Exercise | None]


def build(key: str, profile: Profile, effort: str, history: History, today,
          minutes: int = 0, movements: tuple[str, ...] = (), choose: Chooser | None = None,
          cardio: tuple[str, ...] = ()) -> list[Item]:
    """Return a routine's items: one block for a routine on one machine, else one for each
    part, in order. Its cardio is on ``cardio``'s machines in turn, where any are given and
    the pace is one they have; else on the machine written, or one the person has. ``choose``
    gives an exercise for a movement (squat, pull…) not taken yet,
    for its ``choose`` parts, which take ``movements`` in turn. A part nothing can be done for
    is left out."""
    routine = ROUTINES[key]
    why = "The class you picked."
    if on_one_machine(key):
        machine = machine_for(key, profile, cardio)
        return [machine_item(machine, key, minutes or routine["minutes"], why, profile,
                             effort)] if machine else []
    return build_parts(routine, key, profile, effort, history, today, movements, choose,
                       cardio, why)


def build_parts(routine: dict, key: str, profile: Profile, effort: str, history: History,
                today, movements: tuple[str, ...] = (), choose: Chooser | None = None,
                cardio: tuple[str, ...] = (), why: str = "Your workout.") -> list[Item]:
    """Return a mixed routine's items, a class's (``key``) or a workout's own (described: its
    ``parts`` as data, no key), one for each part, in order (see ``build``)."""
    items: list[Item] = []
    used: dict[str, int] = {}
    group, turn = 0, 0
    cardio_turns = _cardio_turns(profile, cardio, warmed(routine["parts"], profile.warm_up))
    fixed = {option for part in _all_parts(routine["parts"]) if "exercise" in part
             for option in _options(part)}

    def exercise_of(part: dict) -> Exercise | None:
        nonlocal turn
        if "exercise" in part:
            return next((EXERCISES[option] for option in _options(part)
                         if available(profile, EXERCISES[option])), None)
        taken = fixed | {item.key for item in items}
        for _ in movements if choose else ():
            found = choose(movements[turn % len(movements)], taken)
            turn += 1
            if found:
                return found
        return None

    for part in warmed(routine["parts"], profile.warm_up):
        made = len(items)
        if is_sets(part):
            taken = {item.key for item in items}
            able = [key for key in _options(part) if key in EXERCISES and key not in taken
                    and can_do(profile, key)]
            if able:
                chosen = least_recent(able, history)
                wanted = replace(profile, reps=part.get("reps") or profile.reps)
                items.append(prescribe(wanted, EXERCISES[chosen], history, today,
                                       part["sets"])[0])
        elif is_own_pace(part):
            able = [key for key in _options(part, "machine") if key in OWN_PACE
                    and can_do(profile, key)]
            if able:
                machine = least_recent(able, history)
                used[machine] = used.get(machine, 0) + 1
                chosen_why = why if len(able) == 1 else "The one you did longer ago."
                items.append(_own_pace_item(part, machine, used[machine], profile, history,
                                            chosen_why))
        elif "rounds" in part:
            group += 1
            for each in part["parts"]:
                chosen = exercise_of(each)
                if chosen:
                    item = _exercise_item(chosen, each, part["rounds"], profile, history,
                                          today, why)
                    items.append(replace(item, group=group, rest=part.get("rest", 0)))
        elif "exercise" in part or "choose" in part:
            chosen = exercise_of(part)
            if chosen:
                items.append(_exercise_item(chosen, part, 1, profile, history, today, why))
        elif is_stretch(part):
            laid_out = _flat(part["parts"])
            machine = next(cardio_turns)
            if any(machine not in PACES[each["pace"]] for each in laid_out):
                machine = part["machine"] if usable(profile, part["machine"]) else ""
            if machine:
                used[machine] = used.get(machine, 0) + 1
                item_key = machine if used[machine] == 1 else f"{machine}#{used[machine]}"
                items.append(_segmented(item_key, part.get("name") or MACHINES[machine],
                                        machine, laid_out, profile, effort, why,
                                        part.get("cue", "")))
        else:
            machine = next(cardio_turns)
            if machine not in PACES[part["pace"]]:
                machine = part["machine"] if usable(profile, part["machine"]) else ""
            if machine:
                used[machine] = used.get(machine, 0) + 1
                items.append(_machine_part(part, machine, used[machine], profile, effort, why))
        if part.get("music"):
            items[made:] = [replace(item, music=part["music"]) for item in items[made:]]
    change = routine.get("change", 0)
    return [replace(item, change=change if place else item.change, routine=key or item.routine)
            for place, item in enumerate(items)]


def _own_pace_item(part: dict, machine: str, turn: int, profile: Profile, history: History,
                   why: str) -> Item:
    """Return a machine for a time at the person's own pace, or the numbers asked, steady, in
    an interval style or in a one-machine class's; in whole minutes."""
    minutes = max(1, round(part["seconds"] / 60))
    style = part.get("style", "steady")
    if style in ON_ONE_MACHINE and machine in suits(style):
        return machine_item(machine, style, minutes, why, profile)
    item_key = machine if turn == 1 else f"{machine}#{turn}"
    work, off = STYLES.get(style, (0, 0))
    asked = {"options": [machine], "minutes": minutes, "style": style} | {
        field: part[field] for field in ("speed", "incline", "watts") if part.get(field)}
    eased, _ = own_pace.ease(asked, profile.experience)
    return cardio(item_key, OWN_PACE[machine], minutes, why, OWN_PACE_CUES.get(machine, ""),
                  work, off, level=part.get("level", 0), history=history,
                  pace=own_pace.pace_for(machine, eased))


def _cardio_turns(profile: Profile, cardio: tuple[str, ...], parts: list[dict]):
    """Yield the machine for each cardio part in turn."""
    chosen = [machine for machine in cardio if usable(profile, machine)]
    owned = [machine for machine in MACHINES if usable(profile, machine)]
    turn = 0
    for part in parts:
        if "machine" not in part or is_own_pace(part):
            continue
        if chosen:
            yield chosen[turn % len(chosen)]
            turn += 1
        else:
            yield part["machine"] if part["machine"] in owned else owned[0]


def _machine_part(part: dict, machine: str, turn: int, profile: Profile, effort: str,
                  why: str) -> Item:
    """Return a cardio part on a machine; a distance on the bike, which has none, becomes the
    time it takes on the machine written."""
    item_key = machine if turn == 1 else f"{machine}#{turn}"
    guess = part.get("seconds") or 60
    load, incline = pace_of(machine, part["pace"], profile.experience, effort, guess / 60)
    metres = part.get("metres", 0)
    seconds = part.get("seconds") or seconds_for(machine, metres, load)
    if metres and machine == "bike":
        written = part["machine"]
        asked, _ = pace_of(written, part["pace"], profile.experience, effort, guess / 60)
        seconds, metres = seconds_for(written, metres, asked), 0
    name = part.get("name") or (
        f"{MACHINES[machine]}, {metres} m" if metres else f"{MACHINES[machine]}, {part['pace']}"
    )
    cue = zone_words(part["zone"]) + "." if part.get("zone") else ""
    spm = strokes(PACES[part["pace"]].get("spm")) if machine == "rower" else ""
    return Item(item_key, name, "cardio", ((load, seconds),), rest=0, why=why, cue=cue,
                incline=incline, metres=metres, zone=part.get("zone", ""), spm=spm)


def _exercise_item(chosen: Exercise, part: dict, sets: int, profile: Profile,
                   history: History, today, why: str) -> Item:
    amount = part.get("seconds") or part["reps"]
    asked = profile if "seconds" in part else replace(profile, reps=amount)
    item, _ = prescribe(asked, chosen, history, today, sets)
    kind = "time" if "seconds" in part else item.kind
    working = item.sets[-sets:]  # a short ramp's first sets are its lightest
    working += (working[-1],) * (sets - len(working))  # more rounds: the working set again
    if kind == "time" and "seconds" not in part:  # a hold chosen for reps: its own seconds
        return replace(item, sets=working, rest=0, why=why, cue=part.get("cue", item.cue))
    return replace(item, kind=kind, sets=tuple((load, amount) for load, _ in working), rest=0,
                   why=why, cue=part.get("cue", item.cue))


# Checking the data ------------------------------------------------------------------------

def problems() -> list[str]:
    """Return what is wrong in routines.json, in words; none, to be used."""
    return [problem for key, routine in ROUTINES.items()
            for problem in problems_of(key, routine)]


def problems_of(key: str, routine: dict) -> list[str]:
    """Return what is wrong in one routine: a class's, or a workout's own (described)."""
    found = []
    machine = bool(routine.get("one_machine"))
    if machine and key in ROUTINES and not suits(key):
        found.append(f"{key}: a one-machine class no machine suits")
    if "machine" in routine or "owner" in routine:
        found.append(f"{key}: a class is a template: no machine or owner of its own")
    if routine.get("fit") not in ("fixed", "scale", "fill"):
        found.append(f"{key}: fit")
    if routine.get("kind") not in KINDS:
        found.append(f"{key}: kind, one of {', '.join(KINDS)}")
    if routine.get("format", "") not in ("", *FORMAT_NAMES):
        found.append(f"{key}: format, one of {', '.join(FORMAT_NAMES)}")
    if not routine.get("name") or (key in ROUTINES and not routine.get("about")):
        found.append(f"{key}: a name and an about")
    if routine.get("fit") != "fixed" and not machine:
        found.append(f"{key}: only a routine on one machine stretches")
    seen: set[str] = set()
    for part in _all_parts(routine["parts"]):
        where = f"{key}: {part}"
        on = part.get("machine", "")
        if "pace" in part:
            if part["pace"] not in PACES or (on and on not in PACES[part["pace"]]):
                found.append(f"{where}: no {part['pace']} pace on the {on or 'machines'}")
            if not machine and on not in MACHINES:
                found.append(f"{where}: machine")
            if part.get("zone", "grey") not in ZONES:
                found.append(f"{where}: zone")
            if "metres" in part and on == "bike":
                found.append(f"{where}: the bike has no distance")
            if part.get("warm") and not isinstance(part.get("seconds"), int):
                found.append(f"{where}: a warm-up has seconds")
        elif is_own_pace(part):
            found += _own_pace_problems(where, part, machine)
        elif "choose" in part:
            if machine:
                found.append(f"{where}: a one-machine routine has no exercises")
        elif "exercise" in part:
            if machine:
                found.append(f"{where}: a one-machine routine has no exercises")
            missing = [each for each in _options(part) if each not in EXERCISES]
            found += [f"{where}: no exercise {each}" for each in missing]
            if _options(part)[0] in seen:
                found.append(f"{where}: an exercise once in a routine")
            seen.add(_options(part)[0])
            if "sets" in part and not _whole_between(part["sets"], 1, MOST_SETS):
                found.append(f"{where}: sets, 1 to {MOST_SETS}")
            if "sets" in part and "reps" in part and not _whole_between(
                    part["reps"], LEAST_REPS, MOST_REPS):
                found.append(f"{where}: reps, {LEAST_REPS} to {MOST_REPS}")
        else:
            found.append(f"{where}: a part has a pace or an exercise")
        music = part.get("music")
        if music is not None and not (isinstance(music, dict) and str(
                music.get("uri", "")).startswith(PLAYLIST_PREFIX)):
            found.append(f"{where}: music is a playlist")
    return found


def _whole_between(value: object, least: int, most: int) -> bool:
    return isinstance(value, int) and least <= value <= most


def _own_pace_problems(where: str, part: dict, machine: bool) -> list[str]:
    found = []
    if machine:
        found.append(f"{where}: a one-machine routine's parts have paces")
    found += [f"{where}: no machine {each}" for each in _options(part, "machine")
              if each not in OWN_PACE]
    if not _whole_between(part.get("seconds"), 60, 3600):
        found.append(f"{where}: seconds, a minute to an hour")
    if part.get("style", "steady") not in STYLES:
        found.append(f"{where}: style, one of {', '.join(STYLES)}")
    if not _whole_between(part.get("level", 0), 0, len(LEVELS)):
        found.append(f"{where}: level")
    return found


if problems():
    raise ValueError("routines.json: " + "; ".join(problems()))
