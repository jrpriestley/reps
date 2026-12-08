"""What the iOS app is sent: plans, settings and the past, as data.

The app signs in with POST /api/login and sends its token as ``Authorization: Bearer``. Its
workout runs from /api/session and /api/events; docs/spec.md, The API, lists every route.
"""

from dataclasses import asdict

from reps import __version__
from reps.coach import energy, routines, timeline
from reps.coach.custom import CARDIO, FORMATS
from reps.coach.generate import AREAS as BODY_AREAS
from reps.coach.generate import CLASS, EFFORTS, FOCUSES
from reps.coach.intervals import STYLES, style_name
from reps.coach.plan import GOALS, LEAST_MINUTES, MOST_MINUTES, REPS, Session
from reps.coach.stages import STAGES
from reps.gym import pounds
from reps.library import EQUIPMENT, EXERCISES, LIBRARIES, PATTERNS
from reps.web import shown
from reps.web.icons import PATHS
from reps.web.shown import MOST_CHOICES, icon_of, item_shown, part_shown, summary, tone_of

API = 1  # raised when a change would break an app built for the one before


def me(person: str, setup: dict) -> dict:
    """Return who is signed in, the versions, and how they like a workout to play."""
    return {
        "person": person, "version": __version__, "api": API,
        "style": setup["style"], "sounds": setup["sounds"], "rest": setup["rest"],
        "awake": bool(setup["awake"]), "max_hr": setup["max_hr"],
        "heart_source": setup["heart_name"],
    }


def today(plan: Session, pick: dict | None, order: dict | None, setup: dict, *, active: bool,
          counted: int, today_kcal: int | None = None) -> dict:
    """Return Today: the plan, where it came from, its timeline as Timed plays it, the
    workouts counted this week, and today's calories where there are any."""
    a_class = bool(order) and order.get("focus") == CLASS
    source = "class" if a_class else "generated" if order else "saved" if pick else "coach"
    # A class, or a workout with paced parts, stretches or rounds, is listed part by part and
    # plays Timed: only the clock plays those.
    as_parts = a_class or bool(pick and routines.plays_timed(pick["parts"]))
    usual = "timed" if as_parts or setup["style"] == "timed" else "list"
    items = [asdict(item) for item in plan.items]
    shown = [item_shown(item) for item in plan.items]
    parts = timeline.parts(items, setup["max_hr"])
    return {
        "source": source,
        "workout": {"id": pick["id"], "name": pick["name"], "counts": bool(pick["counts"])}
        if pick else None,
        "plan": plan.as_dict(),
        "shown": shown,  # each item as a list says it: load, amount, icon, tone
        "timeline": parts,
        # each part as a list says it: a class, or a workout of parts, lists these, with the
        # pauses between them ("Next up"); getting ready before the first isn't one
        "parts": [part_shown(part) for place, part in enumerate(parts)
                  if place > 0 or part["kind"] != "change"],
        "view": usual,
        "style": "timed" if as_parts else setup["style"],  # how it plays, as last chosen
        "as_parts": as_parts,
        "seconds": timeline.length(parts),  # its true length, as the player counts it
        "minutes": [LEAST_MINUTES, MOST_MINUTES],  # what the coach's plan may be set to
        "active": active,
        # Made today (generated, or described for now): Today offers to keep it.
        "made": bool(order and not a_class) or bool(pick and not pick["kept"]),
        "done_this_week": counted,
        "today_kcal": today_kcal,
    }


def icons() -> dict[str, str]:
    """Return the icons, each an SVG's inside (24 by 24, stroked), for the app's assets."""
    return dict(PATHS)


# Settings: what the app's Settings screens show and save. Each area's save goes through the
# same checks as first-time setup (server.read_setup), so the rules live in one place.
AREAS = {
    "coach": ("goals", "days", "time", "warmup", "intervals", "body", "hurts", "libraries"),
    "workout": ("style", "maxhr", "energy"),
    "equipment": ("equipment",),
}


def settings(setup: dict, top_bpm: int) -> dict:
    """Return each setting's value, its choices (key and words) and its note."""
    def pairs(choices: dict) -> list[list]:
        return [[key, words] for key, words in choices.items()]

    counts = {key: sum(each.library == key for each in EXERCISES.built_in.values())
              for key in ("", *LIBRARIES)}
    values = {key: setup[key] for key in (
        "goals", "reps", "hold", "days", "minutes", "day_minutes", "warm_up", "intervals",
        "experience", "body_kg", "avoid", "hurts", "libraries", "sounds", "rest", "awake",
        "max_hr", "equipment", "style", "makes", "born", "sex")}
    return {
        "values": values | {"hold": bool(setup["hold"]), "awake": bool(setup["awake"]),
                            "intervals": bool(setup["intervals"])},
        "choices": {
            "goals": pairs(GOALS), "reps": sorted({*REPS, setup["reps"]} - {0}),
            "days": list(shown.DAY_NAMES),
            "minutes": list(range(LEAST_MINUTES, MOST_MINUTES + 1, 5)),
            "warm_up": pairs(shown.WARM_UPS), "experience": pairs(shown.EXPERIENCE),
            "avoid": [[key, words] for key, words in PATTERNS.items() if key != "bar"],
            "hurts": [[key, EXERCISES[key].name if key in EXERCISES else key]
                      for key in setup["hurts"]],
            "libraries": [["", f"reps's own ({counts['']})"],
                          *([key, f"{name} ({counts[key]})"] for key, name in LIBRARIES.items())],
            "sounds": pairs(shown.SOUNDS), "rest": pairs(shown.RESTS),
            "style": [[key, name, about] for key, (name, about) in shown.STYLES.items()],
            "equipment": pairs(EQUIPMENT),
            "sex": [["", "Not set"], *pairs(energy.SEXES)],
            # What "Coach's choice" means for their goals: said beside it.
            "coach_reps": coach_reps(setup["goals"]),
        },
        "top_bpm": top_bpm,
    }


def coach_reps(goals: list[str]) -> str:
    """Return the coach's reps for these goals, as said beside "Coach's choice": with
    strength, 6–10 on the main lifts and 8–12 on the rest (plan.rep_range)."""
    return "6–12" if "strength" in goals else "8–12"


def as_form(area: str, sent: dict) -> dict[str, list[str]]:
    """Return the app's values as a form's fields, for the same checks as setup."""
    form: dict[str, list[str]] = {}
    for key, value in sent.items():
        if key == "day_minutes" and isinstance(value, dict):
            form |= {f"day{day}": [str(value.get(str(day)) or "")] for day in range(7)}
        elif key == "makes" and isinstance(value, dict):
            form |= {f"make-{kind}": [str(make or "")] for kind, make in value.items()}
        elif isinstance(value, bool):
            form[key] = ["1" if value else "0"]
        elif isinstance(value, list):
            form[key] = [str(each) for each in value]
        else:
            form[key] = ["" if value is None else str(value)]
    if area == "coach":
        form.setdefault("hold", ["0"])
    return form


# Change: what today could be. The coach's plan, then saved workouts, and Create: a workout,
# a class or one described, each with a few simple choices.

def change(today_plan: Session, source: str, chosen: str, classes: list[str],
           workouts: list[tuple[dict, Session]], create: dict,
           lengths: dict[str, int] | None = None) -> dict:
    """Return Change. ``lengths`` are classes' minutes as built for this person: a mixed one
    is written by distance and sets, not time."""
    lengths = lengths or {}

    def class_row(key: str) -> dict:
        routine = routines.ROUTINES[key]
        machines = sorted(routines.machines_of(key))
        return {"key": key, "name": routines.title(key), "about": routine["about"],
                "minutes": lengths.get(key) or routines.nominal_minutes(key),
                "machines": [CARDIO[each] for each in machines],
                "icon": "wave" if routine.get("one_machine") else "stack",
                "tone": tone_of(machines[0]) if routine.get("one_machine") else "lifting"}

    return {
        "today": {"source": source, "title": today_plan.title, "minutes": today_plan.minutes},
        "chosen": chosen,  # "coach", "workout-<id>", "class-<key>", or "made" (created)
        "classes": [class_row(key) for key in classes],
        "workouts": [{"id": workout["id"], "name": workout["name"], "minutes": plan.minutes,
                      "about": summary(workout), "ready": bool(plan.items)}
                     for workout, plan in workouts],
        "create": create,
    }


def create_choices(profile_focuses: list[str], machines: list[str], classes: list[str],
                   least: int, most: int, lengths: dict[str, int] | None = None) -> dict:
    """Return what Create offers: for a workout and for a class, a few simple choices.
    ``lengths`` are classes' minutes as written, built for this person (a mixed one is
    written by distance and sets, not time)."""
    lengths = lengths or {}
    styles = [key for key in STYLES if key not in routines.ROUTINES or key in classes]
    return {
        "focuses": [[key, FOCUSES[key]] for key in profile_focuses],
        "efforts": [[key, words] for key, words in EFFORTS.items()],
        "minutes": list(range(least, most + 1, 5)),
        "formats": [[key, words] for key, words in FORMATS.items()],
        # "Auto" says the machine it starts on: each Generate again takes the next.
        "machines": [["", f"Auto ({CARDIO[machines[0]]})" if machines else "Any machine"],
                     *([key, CARDIO[key]] for key in machines)],
        "styles": [[key, style_name(key)] for key in styles],
        "areas": [[key, words] for key, words in BODY_AREAS.items()],
        "cardio": [[key, CARDIO[key]] for key in machines],
        "classes": [[key, routines.title(key)] for key in classes],
        # What each class takes: the machines it suits that the person has (one, for a class
        # on one machine; any of them in turn, for a mixed one); a body area only if it chooses.
        "class_info": [{"key": key, "name": routines.title(key),
                        "kind": routines.ROUTINES[key]["kind"],
                        "about": routines.ROUTINES[key]["about"],
                        "mixed": not routines.on_one_machine(key),
                        "minutes": lengths.get(key) or routines.nominal_minutes(key),
                        "machines": [machine for machine in routines.suits(key)
                                     if machine in machines],
                        "chooses": bool(routines.chooses(key))} for key in classes],
    }


# Week and History (shown.week_shown, past_shown, session_shown).

def progress(weeks: list, lines: list, burned: list) -> dict:
    """Return Progress: the total lifted each week, the calories burned on cardio and on
    lifting each week (None where no workout had any), and each exercise's line."""
    kcal = {monday: (cardio, lifting) for monday, cardio, lifting in burned}
    def amount(line, point) -> str:
        if line.unit == "lb":
            return pounds(point.value)
        return f"{point.value:g} {line.unit}" if line.unit == "reps" else f"{point.value:g}s"

    return {
        "weeks": [{"monday": monday.isoformat(), "label": f"{monday:%-d %b}", "total": total,
                   "cardio_kcal": _whole(kcal.get(monday, (None, None))[0]),
                   "lifting_kcal": _whole(kcal.get(monday, (None, None))[1])}
                  for monday, total in weeks],
        "lines": [{"key": line.exercise.key, "name": line.exercise.name, "unit": line.unit,
                   "icon": icon_of(line.exercise.key), "tone": tone_of(line.exercise.key),
                   "latest": amount(line, line.points[-1]),
                   "points": [{"day": point.day.isoformat(), "label": f"{point.day:%a %-d %b}",
                               "value": point.value, "reps": point.reps,
                               "said": amount(line, point)} for point in line.points]}
                  for line in lines],
    }


def _whole(number: float | None) -> int | None:
    return None if number is None else round(number)


# Music mixes and the step.

def mix_shown(mix: dict) -> dict:
    return {"id": mix["id"], "name": mix["name"],
            "stages": {stage: [{"name": each["name"], "uri": each["uri"]}
                               for each in mix["stages"].get(stage, [])]
                       for stage in STAGES}}


def mixes(found: list[dict], usual: int | None, linked: bool) -> dict:
    """Return the person's mixes, the one that plays, and the stages a mix can have."""
    return {"mixes": [mix_shown(each) for each in found], "usual": usual, "linked": linked,
            "stages": [[key, words] for key, words in STAGES.items()],
            "most": MOST_CHOICES}


