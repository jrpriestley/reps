"""The exercises: more of them, found by movement or by body area, and the rest between sets."""

import datetime as dt

import pytest

from reps import describe
from reps.coach import custom
from reps.coach.generate import Order, _choose, generate
from reps.coach.plan import Profile, candidates, next_session, swap
from reps.coach.progression import Performance
from reps.library import AREAS, EQUIPMENT, EXERCISES, MORE, PATTERNS, area_of

EVERYTHING = Profile(equipment=frozenset(EQUIPMENT), body_kg=75)


def test_every_exercise_has_an_area_and_a_place_by_movement():
    for exercise in EXERCISES.values():
        assert area_of(exercise) in AREAS and exercise.pattern in PATTERNS


def test_the_coachs_own_plans_never_reach_for_the_extra_ones():
    for pattern in PATTERNS:
        assert all(each.rank < MORE for each in candidates(EVERYTHING, pattern)), pattern


def test_by_area_and_by_movement_find_the_same_exercises():
    by_area = {key for area in AREAS for key in custom.choices(EVERYTHING, f"area-{area}")}
    by_movement = {key for pattern in PATTERNS for key in custom.choices(EVERYTHING, pattern)}
    assert by_area == by_movement
    assert {"thruster", "burpee"} <= set(custom.choices(EVERYTHING, "area-full"))
    assert "thruster" in custom.choices(EVERYTHING, "squat")
    assert "sumo-squat" in custom.choices(EVERYTHING, "area-lower")
    assert "chin-up" not in custom.choices(Profile(), "area-upper")  # no bar


def test_generated_workouts_start_from_the_first_tier_and_another_goes_further():
    """A first pick is the coach's own; Another may reach reps's second tier, never another
    library's, and never a bodyweight fallback where there are dumbbells."""
    for focus in ("full", "upper", "lower", "core"):
        first = generate(EVERYTHING, Order(focus=focus), {}, dt.date(2026, 11, 25))
        assert all(EXERCISES[item.key].coached for item in first.items  # but core, to fill
                   if item.key in EXERCISES and EXERCISES[item.key].pattern != "core"), focus
        for turn in range(12):
            plan = generate(EVERYTHING, Order(focus=focus, turn=turn), {}, dt.date(2026, 11, 25))
            chosen = [EXERCISES[item.key] for item in plan.items if item.key in EXERCISES]
            assert not any(each.listed or each.owner for each in chosen)
            assert not any(each.rank in (2, 3) and each.pattern != "core" for each in chosen)


@pytest.mark.parametrize("pattern", ["squat", "hinge", "lunge", "hpush", "pull", "vpush"])
def test_another_changes_every_movement(pattern):
    """Generate again changes each movement's exercise."""
    picks = {_choose(EVERYTHING, pattern, set(), {}, turn, dt.date(2026, 11, 25)).key
             for turn in range(3)}
    assert len(picks) == 3


def test_what_was_done_lately_comes_last():
    day = dt.date(2026, 11, 25)
    done = {"romanian-deadlift": [Performance(day - dt.timedelta(days=2), ((30, 8),), 2)]}
    assert _choose(EVERYTHING, "hinge", set(), done, 0, day).key != "romanian-deadlift"


def test_the_coachs_plan_never_chooses_the_second_tier():
    for done in range(6):
        for week in range(8):
            plan = next_session(EVERYTHING, done, week, {}, dt.date(2026, 11, 25))
            keys = [custom.base_key(item.key) for item in plan.items]
            assert all(EXERCISES[key].coached for key in keys if key in EXERCISES), keys


def workout_of(client, store):
    client.post("/workouts", {"name": "Mine"})
    return store.workouts("al")[0]["id"]


# free-exercise-db's --------------------------------------------------------------------


def test_free_exercise_dbs_are_offered_after_reps_own_and_never_coached():
    core = custom.choices(EVERYTHING, "core")
    listed = [EXERCISES[key].listed for key in core]
    assert any(listed) and listed == sorted(listed)  # reps's first
    assert "fedb-tuck-crunch" in core
    assert all(not EXERCISES[key].coached for key in core if EXERCISES[key].listed)
    for pattern in PATTERNS:
        assert not any(each.listed for each in candidates(EVERYTHING, pattern))
        for each in EXERCISES.values():
            if each.pattern == pattern and not each.owner:
                other = swap(EVERYTHING, each.key, {each.key}, {}, dt.date(2026, 11, 26))
                assert other is None or not EXERCISES[other.key].listed


def test_free_exercise_dbs_names_are_new_and_their_gear_is_here():
    names = [each.name.lower() for each in EXERCISES.built_in.values()]
    assert len(names) == len(set(names))
    for each in EXERCISES.built_in.values():
        assert each.needs <= set(EQUIPMENT), each.key


def test_claude_is_offered_only_reps_own():
    sent = describe.request_for(EVERYTHING, "core please")["exercises"]
    assert sent and not any(EXERCISES[each["key"]].listed for each in sent if
                            each["key"] in EXERCISES)


def coach_form(**changed):
    form = {"goals": ["strength", "fitness"], "minutes": "45", "days": ["0", "2", "4"],
            "warm_up": "-1", "intervals": "1", "experience": "returning", "body_kg": "",
            "libraries": ["fedb"]}
    return form | changed


def test_each_new_generated_workout_starts_its_own_way():
    """Each new generated workout for a body area starts its own way."""
    day = dt.date(2026, 11, 27)
    firsts = {tuple(item.key for item in generate(EVERYTHING, Order(focus="lower", seed=seed),
                                                  {}, day).items)
              for seed in range(6)}
    assert len(firsts) > 1
    again = generate(EVERYTHING, Order(focus="lower", seed=3), {}, day).items
    assert [item.key for item in again] == [item.key for item in generate(
        EVERYTHING, Order(focus="lower", seed=3), {}, day).items]  # one workout stays itself


def test_a_history_doesnt_fix_the_first_exercises():
    """With months of history every exercise has its own week last done; anything not done
    this week is still shuffled, so the order isn't fixed by it."""
    day = dt.date(2026, 11, 27)
    history = {key: [Performance(day - dt.timedelta(weeks=2 + n), ((10, 8),))]
               for n, key in enumerate(EXERCISES)}
    firsts = {generate(EVERYTHING, Order(focus="lower", seed=seed), history, day).items[0].key
              for seed in range(12)}
    assert len(firsts) > 1
    done_now = generate(EVERYTHING, Order(focus="lower", seed=0), history, day).items[0].key
    this_week = history | {done_now: [Performance(day - dt.timedelta(days=1), ((10, 8),))]}
    for seed in range(12):  # done this week: last, whatever the seed
        assert generate(EVERYTHING, Order(focus="lower", seed=seed), this_week,
                        day).items[0].key != done_now
