import datetime as dt
import json

from reps.coach.custom import CARDIO
from reps.guides import GUIDES, guide_for
from reps.library import EXERCISES


def add(store, person, day, title="Core 1 of 3", kind="core"):
    start = dt.datetime.combine(day, dt.time(7, 0)).timestamp()
    return store.run(
        "INSERT INTO session (person, started, ended, kind, title, plan, coach)"
        " VALUES (?, ?, ?, ?, ?, ?, 1)",
        person, start, start + 1800, kind, title, json.dumps({"items": []}),
    )


DAY = dt.date(2026, 3, 10)


def test_the_calendar_is_each_persons_own(client, other, store):
    client.set_up("al")
    add(store, "al", DAY, "Secret")
    other.set_up("bo")
    for address in ("/history?month=2026-03", "/history?day=2026-03-10", "/history?view=list"):
        assert "Secret" not in other.get(address)[1]


# Guides ----------------------------------------------------------------------


def _checked(key: str) -> bool:
    return key in CARDIO or not EXERCISES[key].listed


def test_everything_that_can_be_prescribed_has_a_guide():
    for key in [*EXERCISES, *CARDIO, "finisher-bike", "finisher-circuit", "rower#2"]:
        guide = guide_for(key)
        assert guide and guide.steps, key
        if _checked(key.split("#")[0].removeprefix("finisher-")):
            assert len(guide.steps) == 4 and guide.watch, key
        else:
            assert not guide.watch and guide.photos, key  # free-exercise-db's own
    assert set(GUIDES) == {*EXERCISES.built_in, *CARDIO}


def test_reps_guides_fit_a_phone_and_link_nowhere():
    """A guide is reps's steps and one source's photos: no links out to others."""
    for key, guide in GUIDES.items():
        if not _checked(key):
            continue
        assert all(len(step) <= 80 for step in guide.steps) and len(guide.watch) <= 90, key
        assert set(guide.as_dict()) == {"steps", "watch", "photos"}, key


