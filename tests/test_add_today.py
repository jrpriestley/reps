"""Adding an exercise to today's generated workout, as a one-off."""

import datetime as dt

from reps.coach.generate import Order, generate
from reps.coach.plan import Profile
from reps.library import EQUIPMENT

EVERYTHING = Profile(equipment=frozenset(EQUIPMENT), body_kg=75)
DAY = dt.date(2026, 11, 27)


def test_an_added_exercise_comes_after_what_was_generated_and_is_prescribed():
    plain = generate(EVERYTHING, Order(focus="upper"), {}, DAY)
    extra = "plank" if "plank" not in [item.key for item in plain.items] else "dead-bug"
    added = generate(EVERYTHING, Order(focus="upper", extra=(extra,)), {}, DAY)
    assert [item.key for item in added.items] == [item.key for item in plain.items] + [extra]
    last = added.items[-1]
    assert last.sets and last.why == "Added for today."


def test_added_ones_survive_another_and_are_never_doubled():
    order = Order(focus="lower", extra=("curl", "curl", "plank"), turn=3)
    keys = [item.key for item in generate(EVERYTHING, order, {}, DAY).items]
    assert keys.count("curl") == 1 and keys[-2:] == ["curl", "plank"]
    assert Order.read({"focus": "lower", "extra": ["curl", "nonsense"]}).extra == ("curl",)


def test_one_that_cant_be_done_now_is_left_out():
    bare = Profile(body_kg=75)  # no equipment
    keys = [item.key for item in generate(bare, Order(focus="core", extra=("curl",)), {},
                                          DAY).items]
    assert "curl" not in keys


