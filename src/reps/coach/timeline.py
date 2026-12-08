"""A workout as a timeline: every part with its length, played without a tap.

Each part is work, rest, or a change to the next exercise. Work says how hard: a weight and its
reps, a speed and incline, or the bike's level. A set takes what the coach plans for one (a
hold's and a timed circuit's are their own). Parts that end a set say what to log as done.

It works on a plan's items as stored (the session's JSON), so Today, the Timed
player and Guided's interval display all read the same parts.
"""

from reps.coach.intervals import clock, rounds
from reps.coach.pace import SPM, easy_parts, machine_of, strokes, words
from reps.coach.plan import TRANSITION_SECONDS, gap_before, set_seconds
from reps.coach.routines import MACHINES, ZONES, label

READY = 15  # seconds to get ready before the first part


def parts(items: list[dict], max_hr: int = 0) -> list[dict]:
    """Return a plan's parts, in order. With a max heart rate, a zone is in beats a minute."""
    out: list[dict] = []
    before: dict | None = None
    for run in _runs(items):
        first = run[0]
        if before is None:
            out.append(_change(first, "Get ready", READY))
        elif not _same_machine(before, first):
            out.append(_change(first, "Next up", gap_before(
                first["kind"], first.get("rest", 0), first.get("change", 0),
                first.get("timed", 0), first.get("group", 0))))
        out += _cardio(first, max_hr) if first["kind"] == "cardio" else _sets(run)
        before = run[-1]
    return out


def _same_machine(before: dict, after: dict) -> bool:
    """Return whether one machine follows itself: carried straight on, with no change."""
    return before["kind"] == after["kind"] == "cardio" \
        and machine_of(before["key"]) == machine_of(after["key"]) in MACHINES


def beats(zone: str, max_hr: int) -> tuple[int, int]:
    """Return a zone's heart rates, low and high, for this max."""
    low, high = ZONES[zone]
    return round(max_hr * low / 100), round(max_hr * high / 100)


def total(timeline: list[dict]) -> int:
    return sum(part["seconds"] for part in timeline)


def length(timeline: list[dict]) -> int:
    """Return a workout's length as said: all but the "Get ready" before it."""
    return total(timeline[1:] if timeline and timeline[0]["label"] == "Get ready"
                 else timeline)


def _runs(items: list[dict]) -> list[list[dict]]:
    """Return the items in runs: a timed circuit's group together, everything else alone."""
    runs: list[list[dict]] = []
    for item in items:
        group = item.get("group", 0)
        if group and runs and runs[-1][0].get("group", 0) == group:
            runs[-1].append(item)
        else:
            runs.append([item])
    return runs


def _part(item: dict, kind: str, label: str, name: str, seconds: int, detail: str = "",
          count: str = "", log: dict | None = None, hard: bool = False) -> dict:
    return {"item": item["key"], "kind": kind, "label": label, "name": name,
            "seconds": max(1, int(seconds)), "detail": detail, "count": count, "log": log,
            "hard": hard}


def _flat_out(item: dict) -> bool:
    """Return whether all of an item's work is hard: a finisher, or a circuit."""
    plain = item["key"].split("#")[0]
    return plain.startswith("finisher-") or plain == "circuit"


def _change(item: dict, label: str, seconds: int) -> dict:
    return _part(item, "change", label, item["name"], seconds, _first_words(item))


def _first_words(item: dict) -> str:
    if item["kind"] == "cardio":
        load = item["sets"][0][0]
        return words(item["key"], load, item.get("incline", 0)) if load else ""
    return _set_words(item, *item["sets"][0])


def _set_words(item: dict, load: float, amount: int) -> str:
    amount_words = f"{amount} s" if item["kind"] == "time" else f"{amount} reps"
    side = ", alternate sides" if item.get("timed") else ", each side"
    said = f"{load:g} lb × {amount_words}" if load else amount_words
    return said + (side if item.get("per_side") else "")


def _set_seconds(item: dict, amount: int) -> int:
    """Return a set's length: a hold's or a circuit's own, else what the coach plans for."""
    if item["kind"] == "time":
        return amount
    return set_seconds(item["kind"], amount, bool(item.get("per_side")))


def _sets(run: list[dict]) -> list[dict]:
    """Return the sets of an exercise, or of a circuit's exercises in turn, round by round."""
    out: list[dict] = []
    most = max(len(item["sets"]) for item in run)
    for number in range(most):
        doing = [item for item in run if number < len(item["sets"])]
        for place, item in enumerate(doing):
            load, amount = item["sets"][number]
            count = f"{'Round' if len(run) > 1 else 'Set'} {number + 1} of {most}"
            log = {"n": number, "load": load, "amount": amount, "incline": 0,
                   "last": number == len(item["sets"]) - 1}
            out.append(_part(item, "work", "Work", item["name"], _set_seconds(item, amount),
                             _set_words(item, load, amount), count, log, _flat_out(item)))
            if place < len(doing) - 1:
                after = doing[place + 1]
                out.append(_part(after, "change", "Switch", after["name"], TRANSITION_SECONDS,
                                 _set_words(after, *after["sets"][number])))
        if number < most - 1:
            following = run[0]
            out.append(_part(following, "rest", "Rest", "Rest", run[0].get("rest", 60),
                             f"Next: {following['name']}"))
    return out


def _rowing(key: str) -> bool:
    return key.split("#")[0] in ("rower", "finisher-rower")


def _said(*parts: str) -> str:
    """Return what to hold, in a few words: "150 W, 26–28 spm"."""
    return ", ".join(part for part in parts if part)


# A machine's recovery is active: said, so it never reads as "stop".
KEEP_GOING = {"bike": "Keep pedalling", "rower": "Keep rowing", "treadmill": "Keep walking"}


def _easy(key: str, said: str) -> str:
    """Return what a recovery on a machine asks: keep going, at its easy setting."""
    keep = KEEP_GOING.get(key.split("#")[0].removeprefix("finisher-"), "")
    if keep:  # "Keep pedalling, easy": the bike's "effort" goes, the line has no room for it
        said = said.removesuffix(" effort")
        said = said[:1].lower() + said[1:]
    return ", ".join(each for each in (keep, said) if each)


def _cardio(item: dict, max_hr: int = 0) -> list[dict]:
    load, seconds = item["sets"][0]
    incline = item.get("incline", 0)
    key = item["key"]
    done = {"n": 0, "load": load, "amount": seconds, "incline": incline, "last": True}
    if item.get("segments"):
        out = []
        for each in item["segments"]:
            said = _said(words(key, each["load"], each["incline"]), each.get("spm", ""))
            out.append(_part(item, "rest" if each["rest"] else "work", each["name"], each["name"],
                             each["seconds"], _easy(key, said) if each["rest"] else said,
                             each["count"], hard=each.get("hard", False) and not each["rest"]))
            # each step's own setting, for the player's −/+: the item has only its commonest
            out[-1]["setting"] = {"load": each["load"], "incline": each["incline"]}
    elif item.get("work"):
        on, off = item["work"], item["off"]
        times = rounds(seconds, on, off)
        hard = words(key, load, incline) if load or incline else "Hard"
        easy = words(key, *easy_parts(key, load, incline)) or "Easy"
        if _rowing(key):
            hard, easy = _said(hard, strokes(SPM["on"])), _said(easy, strokes(SPM["off"]))
        out, left = [], seconds
        for number in range(times):
            count = f"Round {number + 1} of {times}"
            out.append(_part(item, "work", "On", item["name"], min(on, left), hard, count,
                             hard=True))
            left -= on
            if left > 0:
                out.append(_part(item, "rest", "Off", item["name"], min(off, left),
                                 _easy(key, easy), count))
                left -= off
    else:
        metres, zone = item.get("metres", 0), item.get("zone", "")
        heart = beats(zone, max_hr) if zone and max_hr else None
        in_zone = f"{label(zone)} zone" if zone else ""
        if heart:
            in_zone += f" {heart[0]}–{heart[1]}"
        rate = (item.get("spm") or strokes(SPM["steady"])) if _rowing(key) else ""
        said = [f"{metres} m" if metres else "", words(key, load, incline) if load else "",
                rate, in_zone]
        detail = ", ".join(each for each in said if each) or item.get("cue", "")
        count = f"About {clock(seconds)}" if metres else clock(seconds)
        out = [_part(item, "work", "Steady", item["name"], seconds, detail, count,
                     hard=_flat_out(item))]
        if heart:
            out[0]["zone"] = [label(zone), *heart]
    out[-1]["log"] = done
    return out
