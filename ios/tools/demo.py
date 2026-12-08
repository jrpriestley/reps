#!/usr/bin/env python3
"""Remake the app's demo data (Reps/Demo/) from reps's own API code, so it always has every
field the app reads. Run after any change to what /api/today, /api/settings or /api/change send:

    cd ../reps && uv run python ../reps-ios/tools/demo.py
"""

import datetime as dt
import json
from pathlib import Path

from reps.coach import custom
from reps.coach.generate import CLASS, LEAST_MINUTES, MOST_MINUTES, Order, generate
from reps.coach.plan import Profile, next_session
from reps.web import app_api, builder

DEMO = Path(__file__).resolve().parent.parent / "Reps" / "Demo"
DAY = dt.date(2026, 11, 27)
OWNED = frozenset({"dumbbells", "tower", "bike", "rower", "treadmill"})
SETUP = {"goals": ["strength", "fitness"], "reps": 0, "hold": 0, "days": [0, 2, 4],
         "minutes": 45, "day_minutes": {"5": 60}, "warm_up": -1, "intervals": 1,
         "experience": "returning", "body_kg": None, "avoid": [], "hurts": [],
         "libraries": ["fedb"], "sounds": "loud", "rest": 0, "awake": 1, "max_hr": 0,
         "equipment": sorted(OWNED), "style": "guided", "heart_name": "", "born": 0, "sex": "",
         "makes": {"treadmill": "Echelon", "rower": "Concept2 RowErg"}}


def kept(name: str, data: dict) -> None:
    (DEMO / f"{name}.json").write_text(json.dumps(data, indent=1) + "\n")


def session(profile, plan) -> dict:
    """Return a workout under way as /api/session sends it (server.send_session)."""
    from dataclasses import asdict

    from reps.coach import pace, timeline
    from reps.coach.intervals import LEVELS, is_levelled
    from reps.guides import guide_for
    from reps.library import EXERCISES
    from reps.web import shown

    items = [asdict(item) for item in plan.items]
    for item in items:
        exercise = EXERCISES.get(item["key"])
        item["loads"] = list(profile.gym.loads(exercise, profile.body_kg)) if exercise else []
        item["swappable"] = exercise is not None
        item["tone"] = shown.tone_of_item(item["key"], item.get("work", 0))
        item["levels"] = list(LEVELS) if is_levelled(item["key"]) else []
        item["pace"] = None
        if item["kind"] == "cardio":
            load, seconds = item["sets"][0]
            item["pace"] = pace.steps(item["key"], pace.Pace(load, item.get("incline", 0)),
                                      profile.experience, seconds / 60, item.get("work", 0) > 0)
        guide = guide_for(item["key"])
        item["how"] = guide.as_dict([]) if guide else None
    first = items[0]
    done = [{"cid": f"demo-{n}", "item": first["key"], "n": n, "load": first["sets"][n][0],
             "amount": first["sets"][n][1]} for n in range(1)]
    return {"id": 0, "title": plan.title, "items": items, "sets": done, "states": {},
            "paused": False, "style": "guided", "timeline": timeline.parts(items),
            "sounds": "off", "awake": False}


def past(profile, coach) -> None:
    """Week, History, a past workout, Progress, Adjust and a guide: from a throwaway store
    with three workouts done, as reps's own pages make them."""
    import tempfile
    import time
    from dataclasses import replace

    from reps.coach import progress
    from reps.coach.plan import CORE_SESSIONS  # noqa: F401
    from reps.guides import guide_for
    from reps.store import Store
    from reps.web import shown

    with tempfile.TemporaryDirectory() as folder:
        store = Store(Path(folder) / "demo.db")
        store.person("al")
        store.save_person("al", ready=1, days=[0, 2, 4], equipment=sorted(OWNED))
        days_ago = [9, 7, 1]
        for number, ago in enumerate(days_ago):
            session = store.start("al", replace(coach, title=f"Core {number % 3 + 1} of 3"))
            for item in coach.items:
                for n, (load, amount) in enumerate(item.sets):
                    store.apply_event("al", session, {"cid": f"d{number}-{item.key}-{n}",
                                                      "type": "set", "item": item.key, "n": n,
                                                      "load": load + number * 2.5,
                                                      "amount": amount, "incline": 0})
                store.apply_event("al", session, {"cid": f"d{number}-{item.key}-rir",
                                                  "type": "rir", "item": item.key, "value": 2})
            store.apply_event("al", session, {"cid": f"d{number}-end", "type": "finish"})
            started = time.time() - ago * 86400
            store.run("UPDATE session SET started = ?, ended = ?, kcal_cardio = ?,"
                      " kcal_lifting = ?, reckoned = 1 WHERE id = ?", started, started + 41 * 60,
                      60 + number * 25, 210 + number * 15, session)
        finished = store.finished("al")
        kept("demo-history", {"sessions": [shown.session_shown(row) for row in finished]})
        kept(f"demo-history-{finished[0]['id']}", shown.past_shown(store, finished[0]))
        today = dt.date.today()
        done = store.done_since("al", today - dt.timedelta(days=today.weekday()))
        kept("demo-week", shown.week_shown(store.person("al"), done, today))
        history = store.history("al")
        from reps.coach import energy
        from reps.store import local_day
        burned = energy.by_week([(local_day(row["started"]), row["kcal_cardio"],
                                  row["kcal_lifting"]) for row in finished], today, progress.WEEKS)
        kept("demo-progress", app_api.progress(progress.by_week(history, today),
                                               progress.lines(history), burned))
    lifts = [{"key": item.key, "name": item.name, "now": item.sets[0][0],
              "loads": list(profile.gym.loads(__import__("reps.library").library.EXERCISES[
                  item.key], profile.body_kg))}
             for item in coach.items if item.kind == "load"]
    kept("demo-adjust", {"minutes": 45, "lifts": lifts, "reps": 0, "usual": "Coach's choice",
                         "whose": "your usual, from now on", "choices": [5, 6, 8, 10, 12, 15]})
    from reps.coach import custom
    from reps.library import EXERCISES
    from reps.web import shown
    kinds = [{"key": kind, "label": shown.CATEGORIES[kind],
              "exercises": [{"key": key, "name": EXERCISES[key].name, "icon": shown.icon_of(key),
                             "tone": shown.tone_of(key), "listed": bool(EXERCISES[key].listed)}
                            for key in custom.choices(profile, kind) if key in EXERCISES]}
             for kind in shown.MOVEMENTS
             if kind != "cardio" and custom.choices(profile, kind)]
    kept("demo-add", {"kinds": kinds})
    stages = {"all": [{"name": "Gym hits", "uri": "spotify:playlist:a"}],
              "lifting": [{"name": "Heavy", "uri": "spotify:playlist:b"},
                          {"name": "Loud and proud", "uri": "spotify:playlist:c"}],
              "flatout": [{"name": "Sprint", "uri": "spotify:playlist:d"}]}
    mix = app_api.mix_shown({"id": 1, "name": "Gym", "stages": stages})
    kept("demo-mixes", {"mixes": [mix, app_api.mix_shown({"id": 2, "name": "Easy",
                                                          "stages": {}})],
                        "usual": 1, "linked": True,
                        "stages": [[key, words] for key, words in app_api.STAGES.items()],
                        "most": 3})
    kept("demo-playlists", {"playlists": [{"name": name, "uri": f"spotify:playlist:{n}"}
                                          for n, name in enumerate(
                                              ["Morning run", "Focus", "Cool down", "Rock"])]})
    kept("demo-devices", {"devices": ["Kitchen speaker", "Living room TV"], "chosen": "",
                          "linked": True})
    kept("demo-music", {"linked": True, "song": None, "note": "", "next": None, "soon": None,
                        "unseen": False, "mix": {"id": 1, "name": "Gym"},
                        "mixes": [{"id": 1, "name": "Gym"}, {"id": 2, "name": "Easy"}],
                        "client_id": "", "wanted": None})
    guide = guide_for("goblet-squat")
    kept("demo-how-goblet-squat", {"name": "Goblet squat", "how": guide.as_dict([])})


def main() -> None:
    profile = Profile(goals=("strength", "fitness"), equipment=OWNED, minutes=45,
                      experience="returning", body_kg=75, person="al")
    coach = next_session(profile, 2, 0, {}, DAY)
    kept("demo-me", app_api.me("al", SETUP))
    kept("demo-today", app_api.today(coach, None, None, SETUP, active=False, counted=2,
                                       today_kcal=350))
    order = Order(focus=CLASS, routine="thirty-thirty", minutes=30, cardio=("bike",))
    a_class = generate(profile, order, {}, DAY)
    kept("demo-today-class", app_api.today(a_class, None, order.as_dict(), SETUP,
                                           active=False, counted=1))
    kept("demo-settings", app_api.settings(SETUP, 171))
    classes = list(app_api.routines.ROUTINES)
    legs = [{"exercise": "goblet-squat", "sets": 3}, {"exercise": "romanian-deadlift", "sets": 3}]
    push_pull = [{"exercise": "floor-press", "sets": 3}, {"exercise": "bent-row", "sets": 3}]
    climb = {"machine": "bike", "name": "Hill climb", "parts": [
        {"pace": "moderate", "seconds": 120}, {"pace": "hard", "seconds": 60},
        {"pace": "very hard", "seconds": 60}, {"pace": "recovery", "seconds": 120}]}
    legs = [*legs, {"machine": "rower", "seconds": 600, "style": "30-30"}, climb]
    saved = [({"id": 1, "name": "Leg day", "parts": legs}, coach),
             ({"id": 2, "name": "Push and pull", "parts": push_pull}, coach)]
    create = app_api.create_choices(["full", "upper", "lower", "core"],
                                    ["rower", "treadmill", "bike"], classes, LEAST_MINUTES,
                                    MOST_MINUTES)
    kept("demo-change", app_api.change(coach, "coach", "coach", [], saved, create))
    kept("demo-session", session(profile, coach))
    offered = builder.offered(profile)
    leg_day = custom.build(profile, "Leg day", legs, True, {}, DAY)
    kept("demo-builder-1", {"id": 1, "name": "Leg day", "blocks": builder.blocks_of(legs),
                            "minutes": leg_day.minutes, "offered": offered})
    kept("demo-builder-new", {"id": None, "name": "", "blocks": [], "minutes": 0,
                              "offered": offered})
    kept("demo-session-class", session(profile, a_class))
    hill = [{"machine": "treadmill", "name": "Incline pyramid", "parts": [
        {"name": name, "pace": "moderate", "seconds": 180, "speed": 3.0, "incline": incline}
        for name, incline in (("Base", 6), ("Build", 8), ("Peak", 10), ("Ease off", 8),
                              ("Base", 6))]}]
    kept("demo-session-hill", session(profile, custom.build(profile, "Hill", hill, True, {}, DAY)))
    past(profile, coach)
    print("demo data remade in", DEMO)


if __name__ == "__main__":
    main()
