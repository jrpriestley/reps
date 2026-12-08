
import datetime as dt

import pytest

from reps.coach.energy import LONGEST, burned, by_week, per_minute, split


@pytest.mark.parametrize(("bpm", "kg", "age", "sex", "kcal"), [
    # Keytel's equations by hand: kJ a minute, over 4.184.
    (140, 80, 40, "male", (-55.0969 + 0.6309 * 140 + 0.1988 * 80 + 0.2017 * 40) / 4.184),
    (140, 60, 40, "female", (-20.4022 + 0.4472 * 140 - 0.1263 * 60 + 0.074 * 40) / 4.184),
    (60, 40, 20, "male", 0.0),  # below what the equation can mean: nothing, never less
])
def test_a_minute_is_keytels_equation_never_below_nothing(bpm, kg, age, sex, kcal):
    assert per_minute(bpm, kg, age, sex) == pytest.approx(kcal)


def test_a_harder_heart_burns_more():
    assert per_minute(150, 70, 35, "female") > per_minute(110, 70, 35, "female")


def test_each_reading_counts_until_the_next():
    minute = per_minute(130, 70, 35, "male")
    readings = [(0, 130), (5, 130), (10, 130)]
    assert burned(readings, 70, 35, "male") == pytest.approx(minute * 10 / 60)


def test_a_gap_counts_only_as_long_as_a_reading_lasts():
    minute = per_minute(130, 70, 35, "male")
    assert burned([(0, 130), (600, 130)], 70, 35, "male") == pytest.approx(
        minute * LONGEST / 60)


@pytest.mark.parametrize("readings", [[], [(0, 130)]])
def test_without_two_readings_nothing_is_burned(readings):
    assert burned(readings, 70, 35, "male") == 0


MINUTE = per_minute(130, 70, 35, "male")


def test_each_reading_goes_with_the_set_logged_next_and_after_the_last_with_the_last():
    readings = [(0, 130), (10, 130), (20, 130), (30, 130), (40, 130)]
    sets = [(12, False), (25, True)]  # a lift logged at 12 s, then cardio at 25 s
    cardio, lifting = split(readings, sets, 70, 35, "male", all_cardio=False)
    # 0 and 10 lead to the lift; 20 and 30 to the cardio, the last of them after it.
    assert (cardio, lifting) == pytest.approx((MINUTE * 20 / 60, MINUTE * 20 / 60))


@pytest.mark.parametrize(("all_cardio", "expected"), [(True, (1, 0)), (False, (0, 1))])
def test_without_sets_a_workout_goes_all_one_way(all_cardio, expected):
    cardio, lifting = split([(0, 130), (10, 130)], [], 70, 35, "male", all_cardio)
    assert (cardio, lifting) == pytest.approx(tuple(MINUTE * 10 / 60 * x for x in expected))


def test_a_week_sums_its_workouts_and_one_without_any_has_none():
    today = dt.date(2026, 12, 2)  # a Wednesday
    weeks = by_week([(dt.date(2026, 11, 30), 50, 200), (dt.date(2026, 12, 1), 30, 0),
                     (dt.date(2026, 11, 24), None, None)], today, 2)
    assert weeks == [(dt.date(2026, 11, 23), None, None), (dt.date(2026, 11, 30), 80, 200)]
