"""The builder: parts shown as blocks, and blocks back to the same parts."""

import pytest

from reps.coach import custom, routines
from reps.web import builder


@pytest.mark.parametrize("key", list(routines.ROUTINES))
def test_every_class_opens_as_blocks_each_named(key):
    parts = routines.ROUTINES[key]["parts"]
    blocks = builder.blocks_of(parts)
    assert len(blocks) == len(parts)
    assert all(block["name"] for block in blocks)


@pytest.mark.parametrize("parts", [
    [{"exercise": "goblet-squat", "sets": 3}],
    [{"exercise": "floor-press", "sets": 2, "reps": 10}],
    [{"machine": "rower", "seconds": 900}],
    [{"machine": "bike", "seconds": 600, "style": "30-30", "level": 4}],
    [{"machine": "treadmill", "seconds": 1200, "speed": 3.5, "incline": 6, "name": "Hike"}],
    [{"rounds": 3, "rest": 60, "parts": [{"exercise": "goblet-squat", "reps": 10}]}],
    [{"machine": "treadmill", "name": "Hike", "parts": [
        {"pace": "moderate", "seconds": 180, "speed": 3.2, "incline": 6, "name": "Climb"},
        {"pace": "very hard", "seconds": 240, "speed": 3.4, "incline": 12}]}],
    [{"machine": "rower", "parts": [{"pace": "hard", "seconds": 45, "watts": 180,
                                     "spm": [26, 28]}, {"pace": "easy", "seconds": 60}]}],
    [{"machine": "bike", "parts": [{"pace": "hard", "seconds": 120, "level": 4}]}],
])
def test_a_workout_unchanged_comes_back_as_it_was(parts):
    assert builder.parts_from(builder.blocks_of(parts), parts) == parts


@pytest.mark.parametrize(("part", "kind"), [
    ({"machine": "bike", "parts": [{"pace": "hard", "seconds": 60}]}, "steps"),
    ({"machine": "bike", "parts": [{"repeat": 2, "parts": [{"pace": "hard", "seconds": 60}]}]},
     "kept"),
    ({"machine": "rower", "parts": [{"pace": "hard", "metres": 500}]}, "kept"),
    ({"machine": "circuit", "parts": [{"pace": "hard", "seconds": 60}]}, "kept"),
])
def test_a_machines_steps_open_only_where_each_is_a_pace_for_a_time(part, kind):
    assert builder.blocks_of([part])[0]["kind"] == kind


@pytest.mark.parametrize(("machine", "given", "made"), [
    ("treadmill", {"pace": "hard", "seconds": 10}, {"pace": "hard", "seconds": 30}),
    ("rower", {"pace": "hard", "seconds": 10}, {"pace": "hard", "seconds": 15}),
    ("bike", {"pace": "hard", "seconds": 62}, {"pace": "hard", "seconds": 60}),
    ("treadmill", {"pace": "hard", "seconds": 60, "speed": 14, "incline": 20},
     {"pace": "hard", "seconds": 60, "speed": 10.0, "incline": 12}),
    ("treadmill", {"pace": "hard", "seconds": 60, "incline": 8},
     {"pace": "hard", "seconds": 60}),
    ("bike", {"pace": "hard", "seconds": 60, "level": 9}, {"pace": "hard", "seconds": 60,
                                                           "level": 5}),
    ("rower", {"pace": "hard", "seconds": 60, "watts": 183, "speed": 4},
     {"pace": "hard", "seconds": 60, "watts": 180}),
    ("bike", {"pace": "hard", "seconds": 60, "name": "  Up   the  hill "},
     {"pace": "hard", "seconds": 60, "name": "Up the hill"}),
])
def test_a_step_is_kept_to_what_its_machine_can_be_set_to(machine, given, made):
    assert custom.clean_steps(machine, [given]) == [made]
