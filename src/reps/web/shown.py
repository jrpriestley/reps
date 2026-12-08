"""What the app is shown: the words, colours and icons for its rows, its choices and limits.

Said here, once, so every screen says an item or part the same way (app_api and server use it).
"""

import datetime as dt
import json
import sqlite3

from reps.coach import pace
from reps.coach.custom import base_key, name_of
from reps.coach.intervals import clock, rounds
from reps.coach.plan import CORE_SESSIONS, Item
from reps.guides import guide_for
from reps.gym import pounds
from reps.library import AREAS, EXERCISES, MACHINES, PATTERNS
from reps.store import Store, local_day, week_start

CARDIO_TONES = {**{key: "steady" for key in MACHINES}, "circuit": "flatout"}


TONE_ICONS = {"lifting": "lift", "steady": "wave", "flatout": "bolt", "cooldown": "leaf",
              "warmup": "sun", "all": "note"}


def tone_of(key: str) -> str:
    """Return the colour an exercise or a session's item goes by: its stage."""
    plain = key.split("#")[0]
    if plain.startswith("finisher-"):
        return "flatout"
    return CARDIO_TONES.get(plain, "lifting")


def tone_of_item(key: str, work: int) -> str:
    """Return an item's colour: intervals are flat out on any machine."""
    return "flatout" if work else tone_of(key)


def icon_of(key: str) -> str:
    plain = key.split("#")[0]
    if plain in EXERCISES and EXERCISES[plain].kind != "load":
        return "body"
    return TONE_ICONS[tone_of(key)]


DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
STYLES = {
    "guided": ("Guided", "One set at a time: log each, with timers and rests."),
    "timed": ("Timed", "Plays by itself: each part's time and level; change a weight as it goes."),
}
RESTS = {0: "Coach's choice (60 or 90 s)", 30: "30 s", 45: "45 s", 60: "1 min", 90: "1½ min",
         120: "2 min", 180: "3 min"}
SOUNDS = {"loud": "Loud beeps", "quiet": "Quiet beeps", "off": "No beeps"}
EXPERIENCE = {
    "new": "New: two sets of everything",
    "returning": "Returning: three sets, starting light",
    "regular": "Regular: three sets",
}
STEPS = ("goals", "equipment", "time", "days", "body", "hurts", "style", "intervals",
         "libraries", "warmup", "maxhr")
FIRST_STEPS = ("goals", "equipment", "time", "days", "body")
WARM_UPS = {-1: "Each workout's own (3–5 min)", 0: "None", 120: "2 min", 180: "3 min",
            300: "5 min", 480: "8 min", 600: "10 min"}
INTERVALS = {1: "Finishers high and low", 0: "Steady only"}
SCREEN = {1: "Kept on in a workout", 0: "Sleeps as usual"}


def amounts(sets: list[tuple[float, int]], kind: str) -> str:
    """Return sets in a few characters: 3×10, or 10-9-8 when they differ."""
    if kind == "cardio":
        return f"{round(sets[0][1] / 60)} min"
    counts = [count for _, count in sets]
    unit = "s" if kind == "time" else ""
    if len(set(counts)) == 1:
        return f"{len(counts)}×{counts[0]}{unit}"
    return "-".join(str(count) for count in counts) + unit


def loads(
    sets: list[tuple[float, int]], kind: str = "load", key: str = "", incline: float = 0
) -> str:
    used = sorted({load for load, _ in sets if load})
    if kind == "cardio":
        return pace.words(key, used[-1] if used else 0, incline)
    if not used:
        return ""
    return pounds(used[0]) if len(used) == 1 else f"{used[0]:g}–{pounds(used[-1])}"


def item_shown(item: Item) -> dict[str, str | bool]:
    """Return how an item is shown in a list."""
    load = loads(item.sets, item.kind, item.key, item.incline)
    if item.work:
        times = rounds(item.sets[0][1], item.work, item.off)
        pattern = f"{times} × {clock(item.work)} on, {clock(item.off)} off"
        if load:
            pattern = f"{clock(item.work)}/{clock(item.off)} · {load}"  # all there is room for
        load = pattern
    return {"load": load, "amount": amounts(item.sets, item.kind),
            "icon": "bolt" if item.work else icon_of(item.key),
            "tone": tone_of_item(item.key, item.work), "how": guide_for(item.key) is not None}


# A machine as a list's line has room for it, beside its setting and round.
SHORT_MACHINES = {"bike": "Bike", "rower": "Rower", "treadmill": "Treadmill"}


def part_shown(part: dict) -> dict[str, str]:
    """Return how a part of the timeline is shown in a list. A pause before the next ("Next
    up") and a true rest are named by what they are alone: what comes next is the row after."""
    if part["kind"] == "change":
        return {"kind": "change", "name": part["label"], "under": "",
                "time": clock(part["seconds"]), "icon": "", "tone": "", "key": "", "how": False}
    names = {"rest": part["label"]}
    on = base_key(part["item"]).removeprefix("finisher-")  # a finisher's machine too
    machine = SHORT_MACHINES.get(on, "") if part["kind"] != "change" else ""
    # Only a true rest is shown as one (muted, set in): an easy part on a machine is still riding,
    # rowing or walking, so it is shown as work is, with its machine.
    work = part["kind"] == "work" or bool(machine)
    return {"kind": "work" if work else part["kind"],
            "name": names.get(part["kind"], part["name"]),
            "under": " · ".join(each for each in (machine, part["detail"],
                                                  part["count"].removeprefix("Round "))
                                if each),
            "time": clock(part["seconds"]),
            "icon": icon_of(base_key(part["item"])) if work else "",
            "tone": tone_of_item(part["item"], 0) if work else "",
            # what it is, and whether it has a how-to to open (a true rest has neither)
            "key": on if work else "", "how": work and guide_for(on) is not None}


def week_shown(
    setup: dict, done: list[sqlite3.Row], today: dt.date, pick: dict | None = None
) -> dict:
    """Return the week as shown: its days, what's done and what's coming."""
    monday = week_start(today)
    by_day: dict[dt.date, list[sqlite3.Row]] = {}
    for each in done:
        by_day.setdefault(local_day(each["started"]), []).append(each)
    counted = [each for each in done if each["kind"] != "extra"]
    left = max(0, CORE_SESSIONS - len(counted))
    coming = {}
    number = len(counted)
    for day in sorted(setup["days"]):
        date = monday + dt.timedelta(days=day)
        if date >= today and date not in by_day:
            number += 1
            core = number <= CORE_SESSIONS
            coming[date] = f"Core {number} of {CORE_SESSIONS}" if core else "Bonus"
    if pick:
        coming[today] = pick["name"]
    days = []
    for offset, name in enumerate(DAY_NAMES):
        date = monday + dt.timedelta(days=offset)
        if date in by_day:
            titles = [each["title"] for each in by_day[date]]
            titles += [pick["name"]] if pick and date == today else []
            burned = [kcal for each in by_day[date] if (kcal := kcal_of(each)) is not None]
            days.append({"name": name, "day": date.day, "words": ", ".join(titles),
                         "kcal": sum(burned) if burned else None,
                         "state": "done", "session": by_day[date][0]["id"],
                         "now": date == today})
        else:
            days.append({"name": name, "day": date.day, "words": coming.get(date, "") or "Rest",
                         "kcal": None,
                         "state": "coming" if coming.get(date) else "rest", "session": None,
                         "now": date == today})
    if left:
        note = f"{left} core session{'s' if left > 1 else ''} to go. A missed day slides along."
    else:
        note = "That's a full week. Anything more is a bonus."
    minutes = round(sum(_seconds(each) for each in done) / 60)
    tiles = [[f"{CORE_SESSIONS - left}/{CORE_SESSIONS}", "core"],
             [str(len(done)), "sessions"], [str(minutes), "minutes"]]
    burned = [kcal for each in done if (kcal := kcal_of(each)) is not None]
    if burned:
        tiles.append([f"≈ {sum(burned):,}", "kcal"])
    return {"title": "This week",
            "sub": f"{monday:%-d %b} to {monday + dt.timedelta(days=6):%-d %b}",
            "tiles": tiles,
            "days": days, "note": note}


def _minutes(session: sqlite3.Row) -> int:
    return max(1, round(_seconds(session) / 60))


def _seconds(session: sqlite3.Row) -> float:
    return session["ended"] - session["started"] - session["paused"]


def past_shown(store: Store, session: sqlite3.Row) -> dict:
    """Return a past workout as shown: what was done of each item, its time and heart rate."""
    plan = json.loads(session["plan"])
    states = store.states(session["id"])
    sets: dict[str, list[tuple[float, int]]] = {}
    inclines: dict[str, float] = {}
    for each in store.logged(session["id"]):
        sets.setdefault(each["item"], []).append((each["load"], each["amount"]))
        inclines[each["item"]] = each["incline"]
    lines = []
    for item in plan["items"]:
        done = sets.get(item["key"])
        under, amount = "Skipped", ""
        if done:
            effort = states.get(item["key"], {}).get("rir")
            left = f"{effort}{'+' if effort == 4 else ''} left" if effort is not None else ""
            used = loads(done, item["kind"], item["key"], inclines[item["key"]])
            under = " · ".join(part for part in (used, left) if part)
            amount = amounts(done, item["kind"])
        lines.append({"name": item["name"], "under": under, "amount": amount,
                      "icon": icon_of(item["key"]),
                      "tone": tone_of_item(item["key"], item.get("work", 0)) if done else ""})
    day, heart = local_day(session["started"]), store.heart_summary(session["id"])
    tiles = [[str(_minutes(session)), "minutes"], [str(len(sets)), "exercises"]]
    if heart:
        tiles.append([f"♥ {heart[0]}", f"top {heart[1]}"])
    if (kcal := kcal_of(session)) is not None:
        tiles.append([f"≈ {kcal}", "kcal"])
    return {"id": session["id"], "title": session["title"], "day": f"{day:%A %-d %B}",
            "month": f"{day:%Y-%m}", "tiles": tiles, "rows": lines}


def session_shown(session: sqlite3.Row) -> dict:
    """Return a finished workout as History lists it."""
    day = local_day(session["started"])
    return {"id": session["id"], "title": session["title"], "date": day.isoformat(),
            "day": f"{day:%a %-d %b}", "minutes": _minutes(session),
            "extra": session["kind"] == "extra", "kcal": kcal_of(session)}


def kcal_of(session: sqlite3.Row) -> int | None:
    """Return a finished workout's calories, cardio and lifting together, or None."""
    if session["kcal_cardio"] is None or session["kcal_lifting"] is None:
        return None
    return round(session["kcal_cardio"] + session["kcal_lifting"])


MOST_WORKOUTS = 30
NAME_LENGTH = 24
MOVEMENTS = ("cardio", *PATTERNS, "own")
CATEGORIES = {"cardio": "Cardio", **PATTERNS,
              **{f"area-{key}": label for key, label in AREAS.items()}, "own": "Your own"}


def summary(workout: dict) -> str:
    """Return what a saved workout is, in a line: its parts' names."""
    named = [part.get("name") or name_of(_first(part["machine"])) if "machine" in part
             else ", ".join(name_of(each.get("exercise", "")) for each in part["parts"])
             if "rounds" in part else name_of(_first(part.get("exercise", "")))
             for part in workout["parts"]]
    return ", ".join(each for each in named if each) or "Nothing in it yet"


def _first(chosen: str | list[str]) -> str:
    """Return a part's exercise or machine: the first of its options."""
    return chosen if isinstance(chosen, str) else chosen[0]


MOST_MIXES = 30
MOST_CHOICES = 3
