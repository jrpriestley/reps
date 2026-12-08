"""A person's own workouts: built from their parts, with the coach's loads.

Typed shorthand and an answer from Claude may come as blocks (``{options, sets}``,
``{options, minutes, style}``): a block is checked here (``clean_block``) and kept as a part
(``as_parts``), the one shape a workout is saved and played in.
"""

import datetime as dt
import re
from dataclasses import asdict, replace

from reps.coach import pace, routines, timeline
from reps.coach.intervals import LEVELS, STYLES
from reps.coach.plan import (
    LEAST_REPS,
    MOST_REPS,
    TICK,
    History,
    Item,
    Profile,
    Session,
    in_fives,
)
from reps.coach.routines import MOST_SETS, can_do
from reps.coach.routines import OWN_PACE as CARDIO
from reps.library import EXERCISES, area_of

MOST_BLOCKS = 10
MOST_OPTIONS = 3
MOST_MINUTES = 60
MOST_STEPS = 20
LEAST_STEP = 15  # seconds; the treadmill's are longer, as its belt takes seconds to change
STEP_NAME_LENGTH = 30
STEP_FIELDS = {"pace", "seconds", "speed", "incline", "watts", "level", "spm", "name"}


def base_key(key: str) -> str:
    """Return what an item is: the second rower block of a workout is ``rower#2``."""
    return key.split("#")[0]


def is_cardio(block: dict) -> bool:
    return block["options"][0] in CARDIO


def name_of(key: str) -> str:
    return CARDIO.get(key) or EXERCISES[key].name


def choices(profile: Profile, category: str, listed: bool = True) -> list[str]:
    """Return what a person could put in a block: for a pattern, an area (``area-upper``) or
    ``cardio``. Without ``listed``, free-exercise-db's are left out."""
    area = category.removeprefix("area-") if category.startswith("area-") else ""
    keys = CARDIO if category == "cardio" else [
        exercise.key for exercise in EXERCISES.values()
        if (bool(exercise.owner) if category == "own"
            else area_of(exercise) == area if area else exercise.pattern == category)
    ]
    return [
        key for key in keys
        if can_do(profile, key) and (listed or key not in EXERCISES or not EXERCISES[key].listed)
    ]


def new_block(key: str) -> dict:
    if key in CARDIO:
        return {"options": [key], "minutes": 15, "style": "steady", "level": 0}
    return {"options": [key], "sets": 3}


FORMATS = {"sets": "Sets and reps", "timed": "Timed circuit"}
# A timed circuit (routines.json): seconds of work a set, of rest after each round, by effort;
# and how many exercises a round takes in turn.
TIMED = routines.FORMATS["timed"]
TIMED_WORK, TIMED_REST, TOGETHER = TIMED["work"], TIMED["rest"], TIMED["together"]


def timed_circuit(items: list[Item], effort: str = "normal") -> list[Item]:
    """Return exercises as a timed circuit: each set so many seconds, done in pairs (or as
    many as ``TOGETHER``).

    Cardio stays as it is and keeps its place; the exercises around it pair up.
    """
    work, rest = TIMED_WORK[effort], TIMED_REST[effort]
    out, place = [], 0
    for item in items:
        if item.kind == "cardio":
            out.append(item)
            place += -place % TOGETHER  # a round never spans cardio
            continue
        out.append(replace(
            item, kind="time", sets=tuple((load, work) for load, _ in item.sets), rest=rest,
            timed=work, group=place // TOGETHER + 1,
            why=f"{work} seconds, as many as you can do well, then the next.",
        ))
        place += 1
    return out


def build(
    profile: Profile,
    name: str,
    parts: list[dict],
    counts: bool,
    history: History,
    today: dt.date,
    circuit: bool = False,
) -> Session:
    """Return a saved workout ready to do. A part nothing can be done for is left out."""
    routine = {"name": name or "Workout", "kind": "mixed", "fit": "fixed", "parts": parts}
    items = routines.build_parts(routine, "", profile, "normal", history, today)
    if circuit:
        items = timed_circuit(items)
    played = timeline.parts([asdict(item) for item in items])
    minutes = in_fives(timeline.total(played)) if items else 0
    return Session("core" if counts else "extra", name, minutes, tuple(items))


def as_parts(blocks: list[dict]) -> list[dict]:
    """Return blocks as parts: an exercise for its sets, a machine for its minutes at the
    person's own pace, each with its options and music."""
    parts = []
    for block in blocks:
        options = block["options"]
        chosen = options[0] if len(options) == 1 else list(options)
        if is_cardio(block):
            part = {"machine": chosen, "seconds": block["minutes"] * 60}
            if block.get("style", "steady") != "steady":
                part["style"] = block["style"]
            part |= {field: block[field] for field in ("level", "speed", "incline", "watts")
                     if block.get(field)}
        else:
            part = {"exercise": chosen, "sets": block["sets"]}
            if block.get("reps"):
                part["reps"] = block["reps"]
        if block.get("music"):
            part["music"] = block["music"]
        parts.append(part)
    return parts


# What the app may send back ----------------------------------------------------

PLAYLIST = re.compile(r"spotify:playlist:\w{1,40}")
MOST_NAME = 100


def clean_music(given: object) -> dict | None:
    if not isinstance(given, dict):
        return None
    uri, name = str(given.get("uri", "")), str(given.get("name", ""))[:MOST_NAME]
    return {"uri": uri, "name": name or "Playlist"} if PLAYLIST.fullmatch(uri) else None


def clamp_reps(reps: int) -> int:
    """Return reps a set can have; 0 stays 0, for the usual."""
    return max(LEAST_REPS, min(MOST_REPS, reps)) if reps > 0 else 0


def _between(value: object, least: int, most: int, usual: int) -> int:
    return max(least, min(most, value)) if isinstance(value, int) else usual


def clean_block(given: object) -> dict:
    """Return a block made sense of, or raise ValueError if it can't be."""
    if not isinstance(given, dict) or not isinstance(given.get("options"), list):
        raise ValueError("block")
    options = list(dict.fromkeys(str(key) for key in given["options"]))[:MOST_OPTIONS]
    if not options or any(key not in CARDIO and key not in EXERCISES for key in options):
        raise ValueError("options")
    if len({key in CARDIO for key in options}) > 1:
        raise ValueError("cardio and exercises don't share a block")
    block = new_block(options[0]) | {"options": options}
    if is_cardio(block):
        block["minutes"] = _between(given.get("minutes"), 1, MOST_MINUTES, block["minutes"])
        style = given.get("style")
        block["style"] = style if isinstance(style, str) and style in STYLES else "steady"
        block["level"] = _between(given.get("level"), 0, len(LEVELS), 0)
        block |= {field: each for field, each in pace.clean(given).items() if each}
    else:
        block["sets"] = _between(given.get("sets"), 1, MOST_SETS, block["sets"])
        reps = given.get("reps")
        if isinstance(reps, int) and reps > 0:
            block["reps"] = clamp_reps(reps)
    music = clean_music(given.get("music"))
    return block | ({"music": music} if music else {})


def clean_steps(machine: str, given: object) -> list[dict]:
    """Return a machine's steps made sense of, played back to back, or raise ValueError: each
    a named pace the machine has a setting for, for its seconds, at that pace's setting or its
    own."""
    if machine not in routines.MACHINES:
        raise ValueError("machine")
    if not isinstance(given, list) or not given:
        raise ValueError("Add a step first.")
    if len(given) > MOST_STEPS:
        raise ValueError(f"A block holds {MOST_STEPS} steps at most.")
    least = routines.TREADMILL_LEAST if machine == "treadmill" else LEAST_STEP
    steps = []
    for each in given:
        if not isinstance(each, dict) or machine not in routines.PACES.get(each.get("pace"), {}):
            raise ValueError("step")
        seconds = _between(each.get("seconds"), least, MOST_MINUTES * 60, least)
        step = {"pace": each["pace"], "seconds": TICK * round(seconds / TICK)}
        step |= _own_setting(machine, each)
        name = " ".join(str(each.get("name") or "").split())[:STEP_NAME_LENGTH]
        steps.append(step | ({"name": name} if name else {}))
    if sum(step["seconds"] for step in steps) > MOST_MINUTES * 60:
        raise ValueError(f"A block of steps is {MOST_MINUTES} minutes at most.")
    return steps


def _own_setting(machine: str, given: dict) -> dict:
    """Return the setting a step asks for in place of its pace's, to the machine's own steps."""
    if machine == "treadmill":
        speed = pace.snap(given.get("speed"), pace.SPEED_STEP, pace.LEAST_SPEED, pace.MOST_SPEED)
        incline = int(pace.snap(given.get("incline"), 1, 0, pace.MOST_INCLINE))
        return {"speed": speed, "incline": incline} if speed else {}
    if machine == "bike":
        level = int(pace.snap(given.get("level"), 1, 1, len(LEVELS)))
        return {"level": level} if level else {}
    watts = int(pace.snap(given.get("watts"), pace.WATTS_STEP, pace.WATTS[0], pace.MOST_WATTS))
    spm = given.get("spm")
    strokes = isinstance(spm, list) and len(spm) == 2 \
        and all(isinstance(each, int) for each in spm) and 10 <= spm[0] <= spm[1] <= 40
    return ({"watts": watts} if watts else {}) | ({"spm": spm} if strokes else {})


SCOPES = {"one": "This block", "on": "From here on", "all": "Whole workout"}


