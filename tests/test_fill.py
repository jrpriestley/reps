"""A generated workout is as long as asked, to within a set or a rest."""

import datetime as dt
import json
from dataclasses import asdict

import pytest

from reps.coach import timeline
from reps.coach.generate import Order, generate
from reps.coach.plan import Profile
from reps.library import EQUIPMENT

DAY = dt.date(2026, 11, 28)
CLOSE = 150  # seconds either way: a set or a rest, no more


def length(session) -> int:
    items = json.loads(json.dumps([asdict(item) for item in session.items]))
    return timeline.length(timeline.parts(items))


@pytest.mark.parametrize("focus", ["full", "upper", "lower", "core"])
@pytest.mark.parametrize("minutes", [20, 30, 45, 60])
@pytest.mark.parametrize("rest", [0, 45, 60, 90])
@pytest.mark.parametrize("goals", [("strength",), ("strength", "fitness")])
def test_a_generated_workout_is_as_long_as_asked(focus, minutes, rest, goals):
    profile = Profile(equipment=frozenset(EQUIPMENT), body_kg=75, rest=rest, goals=goals)
    for seed in range(3):
        session = generate(profile, Order(focus=focus, minutes=minutes, seed=seed), {}, DAY)
        assert abs(length(session) - minutes * 60) <= CLOSE, (seed, length(session) / 60)
