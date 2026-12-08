"""The builder: a saved workout as blocks the app can change, and back to parts.

An exercise for sets, a machine for minutes and a machine's steps (a paced stretch) are blocks
the app edits. Any other part (rounds, repeats, a choice of exercise) is **kept**: the app sees
its name and what it is, moves it or takes it out, and sends back only its place in the workout
it came from. A steps block carries its place too, so an app that can't open one sends it back
as it was.
"""

from reps.coach import custom, routines
from reps.coach.custom import (
    CARDIO,
    MOST_BLOCKS,
    MOST_STEPS,
    STEP_FIELDS,
    as_parts,
    clean_block,
    clean_steps,
    name_of,
)
from reps.coach.intervals import LEVELS, STYLES, is_levelled, style_name
from reps.coach.pace import INCLINES, SPEEDS, WATTS
from reps.coach.plan import REPS, Profile
from reps.coach.routines import MACHINES, PACES, TREADMILL_LEAST, pace_of
from reps.library import AREAS, EXERCISES, PATTERNS
from reps.web.shown import icon_of, tone_of

MINUTES = tuple(range(5, 61, 5))
EXERCISE_FIELDS = {"exercise", "sets", "reps", "name", "cue", "music"}
MACHINE_FIELDS = {"machine", "seconds", "style", "level", "speed", "incline", "watts", "name",
                  "cue", "music"}
STRETCH_FIELDS = {"machine", "parts", "name", "cue", "music"}
STEP_MINUTES = 10  # the longest step offered; a longer one already saved stays as it is
# Carried through a block unchanged, for the part it goes back to: what the builder doesn't show.
CARRIED = ("name", "cue", "speed", "incline", "watts")
MOST_WORDS = 160


def _first(chosen: str | list[str]) -> str:
    return chosen[0] if isinstance(chosen, list) else chosen


def _known(key: str) -> bool:
    return key in CARDIO or key in EXERCISES


def blocks_of(parts: list[dict]) -> list[dict]:
    """Return a workout's parts as the builder shows them."""
    blocks = []
    for place, part in enumerate(parts):
        if "exercise" in part and "sets" in part and set(part) <= EXERCISE_FIELDS \
                and _known(_first(part["exercise"])):
            blocks.append(exercise_block(_first(part["exercise"]), part["sets"],
                                         part.get("reps", 0)) | _carried(part))
        elif "machine" in part and "seconds" in part and set(part) <= MACHINE_FIELDS \
                and _first(part["machine"]) in CARDIO:
            blocks.append(machine_block(_first(part["machine"]), part["seconds"] // 60,
                                        part.get("style", "steady"), part.get("level", 0))
                          | _carried(part))
        elif _opens_as_steps(part):
            blocks.append(steps_block(place, part) | _carried(part))
        else:
            blocks.append(kept_block(place, part))
    return blocks


def _opens_as_steps(part: dict) -> bool:
    """Return whether a part is a machine's steps the builder can open: a stretch of named
    paces the machine has a setting for, with no repeat in it."""
    machine = part.get("machine")
    steps = part.get("parts")
    return isinstance(machine, str) and machine in MACHINES and isinstance(steps, list) \
        and bool(steps) and len(steps) <= MOST_STEPS and set(part) <= STRETCH_FIELDS \
        and all(isinstance(step, dict) and set(step) - {"warm"} <= STEP_FIELDS
                and machine in PACES.get(step.get("pace"), {})
                and isinstance(step.get("seconds"), int) for step in steps)


def steps_block(place: int, part: dict) -> dict:
    machine = part["machine"]
    steps = [{field: step[field] for field in STEP_FIELDS if field in step}
             for step in part["parts"]]
    minutes = round(sum(step["seconds"] for step in steps) / 60)
    return {"kind": "steps", "key": machine, "name": name_of(machine), "icon": icon_of(machine),
            "tone": tone_of(machine), "steps": steps, "keep": place,
            "about": f"{len(steps)} steps, {minutes} min"}


def _carried(part: dict) -> dict:
    carried = {field: part[field] for field in CARRIED if field in part}
    return {"carried": carried} if carried else {}


def exercise_block(key: str, sets: int, reps: int = 0) -> dict:
    return {"kind": "exercise", "key": key, "name": name_of(key), "icon": icon_of(key),
            "tone": tone_of(key), "sets": sets, "reps": reps}


def machine_block(key: str, minutes: int, style: str = "steady", level: int = 0) -> dict:
    return {"kind": "machine", "key": key, "name": name_of(key), "icon": icon_of(key),
            "tone": tone_of(key), "minutes": max(1, minutes),
            "style": style if style in STYLES else "steady", "level": level,
            "levelled": is_levelled(key)}


def kept_block(place: int, part: dict) -> dict:
    """A part the builder only moves or takes out: its name and, in a few words, what it is."""
    machine = _first(part.get("machine", "")) if "machine" in part else ""
    if "rounds" in part:
        names = [name_of(_first(each["exercise"])) for each in part["parts"]
                 if "exercise" in each and _known(_first(each["exercise"]))]
        rounds = f"{part['rounds']} rounds"
        name, about = part.get("name") or "Rounds", (
            f"{rounds}: " + ", ".join(names) if names else rounds)
    elif "repeat" in part:
        name, about = part.get("name") or "Repeats", f"{part['repeat']} times over"
    elif "choose" in part:
        area = AREAS.get(str(part["choose"]), PATTERNS.get(str(part["choose"]), "the body"))
        name, about = part.get("name") or "Coach's choice", f"An exercise for {area.lower()}"
    elif machine and "parts" in part:
        name = part.get("name") or name_of(machine)
        about = f"{len(part['parts'])} steps on the {name_of(machine).lower()}"
    elif machine:
        name = part.get("name") or name_of(machine)
        about = f"{routines.label(part['pace'])}" if "pace" in part else name_of(machine)
    elif "exercise" in part and _known(_first(part["exercise"])):
        name = part.get("name") or name_of(_first(part["exercise"]))
        about = f"{part['reps']} reps" if "reps" in part else f"{part.get('seconds', 0)} s"
    else:
        name, about = part.get("name") or "Part", ""
    if "seconds" in part and "rounds" not in part and "exercise" not in part:
        about = ", ".join(each for each in (about, f"{round(part['seconds'] / 60)} min") if each)
    key = machine or _first(part.get("exercise", "")) or ""
    return {"kind": "kept", "keep": place, "name": name, "about": about,
            "icon": icon_of(key) if _known(key) else "stack",
            "tone": tone_of(key) if _known(key) else "lifting"}


def parts_from(sent: object, before: list[dict]) -> list[dict]:
    """Return the blocks the app sent as parts, or raise ValueError. A kept block is the part
    at its place in ``before``, the workout as saved."""
    if not isinstance(sent, list) or not sent:
        raise ValueError("Add a block first.")
    if len(sent) > MOST_BLOCKS:
        raise ValueError(f"A workout holds {MOST_BLOCKS} blocks at most.")
    parts = []
    for block in sent:
        if not isinstance(block, dict):
            raise ValueError("block")
        if block.get("kind") == "kept":
            place = block.get("keep")
            if not isinstance(place, int) or not 0 <= place < len(before):
                raise ValueError("kept")
            parts.append(before[place])
            continue
        carried = block.get("carried") if isinstance(block.get("carried"), dict) else {}
        words = {field: str(carried[field])[:MOST_WORDS] for field in ("name", "cue")
                 if carried.get(field)}
        if block.get("kind") == "steps":
            parts.append(_steps_part(block, before) | words)
            continue
        given = {"options": [str(block.get("key", ""))]}
        given |= {field: block[field] for field in ("sets", "reps", "minutes", "style", "level")
                  if field in block}
        given |= {field: carried[field] for field in ("speed", "incline", "watts")
                  if field in carried}
        parts.append(as_parts([clean_block(given)])[0] | words)
    return parts


def _steps_part(block: dict, before: list[dict]) -> dict:
    """Return a steps block as a stretch on its machine; sent without its steps, the part at
    its place as saved."""
    if "steps" not in block:
        place = block.get("keep")
        if not isinstance(place, int) or not 0 <= place < len(before):
            raise ValueError("steps")
        return {field: each for field, each in before[place].items()
                if field not in ("name", "cue")}
    machine = str(block.get("key", ""))
    return {"machine": machine, "parts": clean_steps(machine, block["steps"])}


def offered(profile: Profile) -> dict:
    """Return what the builder offers: what may be added, by movement, and each setting's
    choices."""
    groups = []
    for kind, label in (("cardio", "Cardio"), *PATTERNS.items(), ("own", "Your own")):
        keys = custom.choices(profile, kind)
        if keys:
            groups.append({"title": label, "items": [
                {"key": key, "name": name_of(key), "icon": icon_of(key), "tone": tone_of(key),
                 "machine": key in CARDIO, "levelled": key in CARDIO and is_levelled(key),
                 "listed": key in CARDIO or bool(EXERCISES[key].listed)}
                for key in sorted(keys, key=name_of)]})
    return {"groups": groups,
            "sets": list(range(1, routines.MOST_SETS + 1)), "reps": list(REPS),
            "minutes": list(MINUTES),
            "styles": [{"key": key, "name": style_name(key)} for key in STYLES],
            "levels": list(LEVELS), "most": MOST_BLOCKS, "steps": steps_offered(profile)}


def steps_offered(profile: Profile) -> dict:
    """Return what a step may be: its lengths on each machine, the paces and this person's
    setting for each (a guide: as it plays, a setting is kept to what suits the whole
    block), and the machines' own settings."""
    seconds = {machine: list(range(TREADMILL_LEAST if machine == "treadmill" else 15,
                                   STEP_MINUTES * 60 + 1,
                                   TREADMILL_LEAST if machine == "treadmill" else 15))
               for machine in MACHINES}
    settings = {machine: {pace: list(pace_of(machine, pace, profile.experience, "normal", 10))
                          for pace, asked in PACES.items() if machine in asked}
                for machine in MACHINES}
    return {"most": MOST_STEPS, "seconds": seconds, "settings": settings,
            "paces": [{"key": pace, "name": routines.label(pace)} for pace in PACES],
            "speeds": list(SPEEDS), "inclines": list(INCLINES), "watts": list(WATTS)}
