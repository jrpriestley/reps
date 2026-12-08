"""What a real class or trainer would never do, checked on what the person will live through.

Such as a 15 s rest after a hard 45 s, or a class squeezed out of shape. Every workout reps
makes is held to these, part by part, on its timeline: the coach's plans,
generated ones, classes and saved ones alike. The tests sweep every kind reps can make; ``mend``
puts right what slips through at run time.
"""

from dataclasses import replace

from reps.coach import timeline
from reps.coach.plan import Item
from reps.coach.routines import ROUTINES, STEADY_PART
from reps.library import EXERCISES

RECOVERY_LEAST = 20  # seconds: a recovery after hard work is never shorter
RECOVERY_SHARE = 3  # and never less than a third of the work before it
STEADY_LEAST = STEADY_PART  # seconds: a steady part on a machine is at least a minute
SAME_MOVEMENT_MOST = 2  # exercises in a row for one movement
EASY = {"easy", "light", "recovery", "recovery walk", "easy walk", "rest", "off"}


def problems(items: list[dict], warm_up: int = -1) -> list[str]:
    """Return what a real class or trainer wouldn't do, in plain words; none, if it's sound.
    ``items`` are a plan's items as dicts; ``warm_up`` is the person's (0: none wanted)."""
    found: list[str] = []
    parts = timeline.parts(items)
    # A Tabata's rests are 10 s by design: 20 on, 10 off, eight times.
    tabata = {item["key"] for item in items
              if ROUTINES.get(item.get("routine") or "", {}).get("format") == "tabata"}
    for before, after in zip(parts, parts[1:], strict=False):
        if before["kind"] != "work" or after["kind"] != "rest":
            continue
        if _is_set(before) or before["item"] in tabata:
            continue  # rest between one exercise's sets: the person's own setting
        least = max(RECOVERY_LEAST, before["seconds"] // RECOVERY_SHARE)
        if after["seconds"] < least:
            found.append(f"{after['name']}: {after['seconds']} s rest after "
                         f"{before['seconds']} s of work")
    for item in items:
        for part in item.get("segments") or []:
            if not part["rest"] and part["seconds"] < STEADY_LEAST and not part["count"] \
                    and not _effort(part):
                found.append(f"{item['name']}: a steady {part['name'].lower()} of "
                             f"{part['seconds']} s")
        if item["kind"] == "cardio" and _intervals(item) and warm_up != 0:
            if not _starts_easy(items, item):
                found.append(f"{item['name']}: intervals with no easy start")
    found += _movements(items)
    return found


def mend(items: list[Item]) -> list[Item]:
    """Return items with any recovery that is too short made long enough: the one thing that
    could slip through from a setting (an effort's timed rest, an interval's off)."""
    out = []
    for item in items:
        if item.work and item.off < _least(item.work):
            item = replace(item, off=_least(item.work))
        if item.timed and item.rest < _least(item.timed):
            item = replace(item, rest=_least(item.timed))
        out.append(item)
    return out


def _least(work: int) -> int:
    return max(RECOVERY_LEAST, work // RECOVERY_SHARE)


def _is_set(part: dict) -> bool:
    """Whether a work part is a set of one exercise (whose rest the person sets), not cardio
    or a circuit's round."""
    return part.get("count", "").startswith("Set")


def _effort(part: dict) -> bool:
    """Whether a class's part is a short effort (kept short on purpose), not steady riding."""
    return part["seconds"] <= 45


def _intervals(item: dict) -> bool:
    if item.get("work"):
        return True
    segments = item.get("segments") or []
    return sum(1 for part in segments if part.get("count")) >= 2


def _starts_easy(items: list[dict], item: dict) -> bool:
    """Whether intervals come after something easy: their own first part, or an easy item
    (a warm-up) just before them, or lifting done first (already warm), or a stretch of
    their own after other cardio (a described workout's walk, then its jog intervals)."""
    segments = item.get("segments") or []
    place = items.index(item)
    if segments:
        return segments[0]["rest"] or not segments[0].get("count") or place > 0
    return place > 0 and (items[place - 1]["kind"] != "cardio" or
                          "warm" in items[place - 1]["name"].lower())


def _movements(items: list[dict]) -> list[str]:
    found, run, last = [], 0, ""
    for item in items:
        exercise = EXERCISES.get(item["key"].split("#")[0])
        # A core workout is core after core, as a real one is: the rule is for the others.
        pattern = exercise.pattern if exercise and exercise.pattern != "core" else ""
        run = run + 1 if pattern and pattern == last else 1
        last = pattern
        if pattern and run > SAME_MOVEMENT_MOST:
            found.append(f"{item['name']}: {run} {pattern} exercises in a row")
    return found
