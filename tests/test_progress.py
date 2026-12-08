"""What has been lifted over time, and its charts."""

import datetime as dt

import pytest

from reps.coach.progress import by_week, lifted, lines
from reps.coach.progression import Performance
from reps.library import EXERCISES

TODAY = dt.date(2026, 11, 25)  # a Wednesday


def done(ago, *sets):
    return Performance(TODAY - dt.timedelta(days=ago), sets, 2)


def test_a_line_takes_each_days_best():
    history = {"floor-press": [done(5, (20, 10), (25, 8), (25, 9)), done(0, (30, 8), (25, 12))]}
    line = lines(history)[0]
    assert [(point.value, point.reps) for point in line.points] == [(25, 9), (30, 8)]
    assert line.unit == "lb"


def test_two_sessions_in_a_day_are_one_point():
    history = {"curl": [done(1, (20, 10)), done(1, (25, 6)), done(1, (25, 5))]}
    assert [(point.value, point.reps) for point in lines(history)[0].points] == [(25, 6)]


def test_without_a_weight_the_most_reps_or_seconds_count():
    history = {"push-up": [done(1, (0, 12), (0, 15))], "plank": [done(0, (0, 40), (0, 35))]}
    plank, press = lines(history)
    assert (plank.points[0].value, plank.unit) == (40, "s")
    assert (press.points[0].value, press.unit) == (15, "reps")


def test_cardio_and_what_was_never_lifted_have_no_line():
    assert lines({"rower": [done(0, (100, 600))], "curl": [done(0, (0, 0))]}) == []


@pytest.mark.parametrize("key, total", [
    ("floor-press", 2 * 20 * 10),  # two dumbbells
    ("goblet-squat", 20 * 10),  # one
    ("one-arm-row", 2 * 20 * 10),  # one, on both sides
    ("split-squat", 4 * 20 * 10),  # two, on both sides
    ("push-up", 0),
])
def test_every_dumbbell_rep_and_side_is_counted(key, total):
    assert lifted(EXERCISES[key], done(0, (20, 10))) == total


def test_weeks_begin_on_monday_and_empty_ones_are_kept():
    history = {"goblet-squat": [done(2, (20, 10)), done(3, (30, 10)), done(400, (50, 10))]}
    weeks = by_week(history, TODAY)
    assert len(weeks) == 12 and weeks[-1] == (dt.date(2026, 11, 23), 200)
    assert weeks[-2] == (dt.date(2026, 11, 16), 300) and weeks[0][1] == 0


