"""Asking the describe service for a workout: its parts, as a class's are (routines.json).

Claude answers in parts: stretches on a machine (steps at a named pace, or the speed, watts or
level asked for, repeated as intervals) and rounds of exercises with a rest between rounds.
They are checked here as if typed by hand, then built as a class is (routines.build_parts).
"""

import json
import re
import socket
from pathlib import Path

from reps.coach import custom, pace, routines
from reps.coach.intervals import STYLES, style_name
from reps.coach.plan import GOALS, STEP, Profile, working_sets
from reps.library import MACHINES, PATTERNS

ANSWER_SECONDS = 150  # it gives up itself sooner, and may have tried twice
MOST_WORDS = 600
MOST_PARTS = 12
MOST_ROUNDS = 6
MOST_REPEAT = 30
MOST_REST = 180  # seconds between rounds
# Paces every machine has: Claude picks one for each step, the numbers asked for go with it.
PACES = [name for name, setting in routines.PACES.items() if set(MACHINES) <= set(setting)]
TYPED_SETS = re.compile(r"\b\d+\s*(?:x|×|sets?\b)", re.I)


class NotSetUpError(Exception):
    """There is no describe service running."""


def request_for(profile: Profile, words: str, workout: dict | None = None) -> dict:
    """Return what is sent: the words, what this person can do, and their preferences.

    Their weight, what hurts, heart rate, history and name never are.
    """
    groups = {"cardio": "cardio", **PATTERNS}
    exercises = [
        {"key": key, "name": custom.name_of(key), "group": group.lower()}
        for category, group in groups.items()
        for key in custom.choices(profile, category, listed=False)
    ]
    styles = [{"key": key, "name": style_name(key)} for key in STYLES]
    changing = {}
    if workout:
        changing = {
            "parts": [{key: value for key, value in part.items() if key != "music"}
                      for part in workout["parts"]],
            "said": [each["you"] for each in workout["talk"]],
        }
    return changing | {
        "words": words[:MOST_WORDS],
        "exercises": exercises,
        "styles": styles,
        "most_blocks": custom.MOST_BLOCKS,
        "most_parts": MOST_PARTS,
        "machines": [key for key in MACHINES if key in {each["key"] for each in exercises}],
        "paces": PACES,
        "usual": {
            "minutes": profile.minutes,
            "experience": profile.experience,
            "goals": [GOALS[goal] for goal in profile.goals],
        },
    }


def ask(path: Path, request: dict) -> dict:
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as line:
            line.settimeout(ANSWER_SECONDS)
            line.connect(str(path))
            line.sendall(json.dumps(request).encode() + b"\n")
            with line.makefile("rb") as answer:
                return json.loads(answer.readline() or b"{}")
    except TimeoutError:
        return {"error": "Claude took too long. Try again."}
    except OSError as problem:
        raise NotSetUpError from problem
    except ValueError:
        return {"error": "That came back garbled. Try again."}


def blocks_from(answer: dict, profile: Profile) -> list[dict]:
    """Return an answer's blocks, checked as if a person had sent them."""
    blocks = []
    for given in answer.get("blocks", [])[:custom.MOST_BLOCKS]:
        able = [key for key in given.get("options", []) if key in _known(profile)]
        if not able:
            continue
        # One kind to a block, whatever came back.
        able = [key for key in able if (key in custom.CARDIO) == (able[0] in custom.CARDIO)]
        blocks.append(custom.clean_block(given | {"options": able}))
    return blocks


def parts_from(answer: dict, profile: Profile) -> list[dict]:
    """Return an answer's parts, checked as if a person had typed them: only what this person
    can do, numbers kept to sense, a treadmill step never under 30 s (its belt), an exercise
    once. What can't be done is left out."""
    known = _known(profile)
    parts: list[dict] = []
    seen: set[str] = set()
    for given in answer.get("parts", [])[:MOST_PARTS]:
        if given.get("kind") == "cardio" and given.get("machine") in MACHINES:
            part = _stretch(given)
        elif given.get("kind") == "strength":
            part = _rounds(given, known - set(MACHINES) - seen)
            seen |= {each["exercise"] for each in (part or {}).get("parts", [])}
        else:
            part = None
        if part:
            parts.append(part)
    return parts


def _stretch(given: dict) -> dict | None:
    machine = given["machine"]
    inner: list[dict] = []
    for group in given.get("sets", []):
        steps = [_step(each, machine) for each in group.get("steps", [])
                 if each.get("pace") in PACES and _whole(each.get("seconds")) > 0]
        if not steps:
            continue
        times = max(1, min(MOST_REPEAT, _whole(group.get("repeat")) or 1))
        inner += steps if times == 1 else [{"repeat": times, "parts": steps}]
    if not inner:
        return None
    if given.get("warm") and "pace" in inner[0]:
        inner[0] = inner[0] | {"warm": True}
    name = " ".join(str(given.get("name", "")).split())[:40]
    return {"machine": machine, "parts": inner} | ({"name": name} if name else {})


def _step(given: dict, machine: str) -> dict:
    least = routines.TREADMILL_LEAST if machine == "treadmill" else routines.LEAST_PART
    step = {"pace": given["pace"],
            "seconds": max(least, min(3600, _whole(given["seconds"])))}
    name = " ".join(str(given.get("name", "")).split())[:30]
    if name:
        step["name"] = name
    if machine == "treadmill" and _number(given.get("speed")) > 0:
        step["speed"] = min(12.0, _number(given["speed"]))
        step["incline"] = max(0, min(12, _whole(given.get("incline"))))
    if machine == "rower" and _whole(given.get("watts")) > 0:
        step["watts"] = _whole(given["watts"])
    if machine == "rower" and 10 <= _whole(given.get("spm_low")) <= _whole(
            given.get("spm_high")) <= 40:
        step["spm"] = [_whole(given["spm_low"]), _whole(given["spm_high"])]
    if machine == "bike" and 1 <= _whole(given.get("level")) <= 5:
        step["level"] = _whole(given["level"])
    return step


def _rounds(given: dict, able: set[str]) -> dict | None:
    exercises: list[dict] = []
    for each in given.get("exercises", []):
        key = each.get("key")
        if key not in able or key in {done["exercise"] for done in exercises}:
            continue
        seconds, reps = _whole(each.get("seconds")), _whole(each.get("reps"))
        exercises.append({"exercise": key} | (
            {"seconds": max(10, min(120, seconds))} if seconds > 0
            else {"reps": max(1, min(30, reps or 10))}))
    if not exercises:
        return None
    rest = max(0, min(MOST_REST, round(_whole(given.get("rest")) / 15) * 15))
    rounds = max(1, min(MOST_ROUNDS, _whole(given.get("rounds")) or 3))
    return {"rounds": rounds, "rest": rest, "parts": exercises}


def _whole(value: object) -> int:
    try:
        return int(float(value))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0


def _number(value: object) -> float:
    try:
        return round(float(value), 1)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0.0


def as_routine(name: str, parts: list[dict]) -> dict:
    """Return a workout's parts as a routine of its own, to be built as a class is."""
    return {"name": name or "Workout", "kind": "mixed", "fit": "fixed", "parts": parts}


def ease(blocks: list[dict], words: str, profile: Profile) -> list[dict]:
    """Keep a new lifter to the coach's sets, unless they typed how many they want."""
    if profile.experience != "new" or TYPED_SETS.search(words):
        return blocks
    most = working_sets(profile)
    return [
        block | {"sets": min(block["sets"], most)} if "sets" in block else block
        for block in blocks
    ]


def reasonable(blocks: list[dict], profile: Profile) -> tuple[list[dict], str]:
    """Keep paces to what is sensible for them, saying what was eased."""
    eased = [
        pace.ease(block, profile.experience) if custom.is_cardio(block) else (block, "")
        for block in blocks
    ]
    return [block for block, _ in eased], " ".join(said for _, said in eased if said)


def in_fives(blocks: list[dict], words: str) -> list[dict]:
    """Put cardio in fives of minutes, but for a time they typed."""
    typed = {int(number) for number in re.findall(r"\d+", words)}
    return [
        block | {"minutes": max(STEP, STEP * round(block["minutes"] / STEP))}
        if "minutes" in block and block["minutes"] not in typed else block
        for block in blocks
    ]


def _known(profile: Profile) -> set[str]:
    return {each["key"] for each in request_for(profile, "")["exercises"]}
