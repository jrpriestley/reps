"""The exercises, and the equipment each one needs."""

import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

# What a home or hotel gym typically has that reps coaches, by generic names; each person may
# say the make of theirs (Settings, Equipment: "Concept2 RowErg").
EQUIPMENT = {
    "dumbbells": "Dumbbells",
    "step": "Aerobic step",
    "tower": "Power tower",
    "bar": "Pull-up bar",
    "treadmill": "Treadmill",
    "rower": "Rowing machine",
    "bike": "Exercise bike",
}
MAKE_LENGTH = 40

PATTERNS = {
    "squat": "Squat",
    "hinge": "Hinge",
    "lunge": "Lunge",
    "hpush": "Push",
    "vpush": "Overhead push",
    "pull": "Pull",
    "core": "Core",
    "arms": "Arms",
    "bar": "Pull-up bar",
}


@dataclass(frozen=True)
class Exercise:
    key: str
    name: str
    pattern: str
    kind: str  # load, reps or time
    needs: frozenset[str] = frozenset()
    rank: int = 0  # lower is preferred; only the best rank available is used
    start: float = 10  # first load to try, pounds on each dial
    dumbbells: int = 2
    per_side: bool = False
    on_step: bool = False  # the person's weight and the dumbbells are on the step
    harder: str = ""
    cue: str = ""
    area: str = ""  # only where it isn't its pattern's: full body
    owner: str = ""  # someone's own, seen only by them
    retired: bool = False  # their own, taken off their lists but kept for their history
    library: str = ""  # another library's (LIBRARIES), its guide not checked like reps's own

    @property
    def listed(self) -> bool:
        return bool(self.library)

    @property
    def coached(self) -> bool:
        """Whether the coach may choose it unasked: only the ones its rules were made with."""
        return self.rank < MORE and not self.owner


def _exercise(key: str, name: str, pattern: str, kind: str, needs: str = "", **more) -> Exercise:
    return Exercise(key, name, pattern, kind, frozenset(needs.split()), **more)


_ALL = [
    _exercise("goblet-squat", "Goblet squat", "squat", "load", "dumbbells", start=15,
              dumbbells=1, harder="split-squat", cue="One dumbbell held at the chest."),
    _exercise("front-squat", "Dumbbell front squat", "squat", "load", "dumbbells", start=10,
              harder="split-squat", cue="Dumbbells at the shoulders, elbows up."),
    _exercise("air-squat", "Air squat", "squat", "reps", rank=2, cue="Slow down, quick up."),
    _exercise("romanian-deadlift", "Romanian deadlift", "hinge", "load", "dumbbells", start=20,
              harder="one-leg-deadlift", cue="Hips back, flat back, soft knees."),
    _exercise("deadlift", "Dumbbell deadlift", "hinge", "load", "dumbbells", rank=1, start=20,
              cue="Dumbbells beside the feet; flat back; stand tall."),
    _exercise("one-leg-deadlift", "One-leg deadlift", "hinge", "load", "dumbbells", rank=1,
              start=10, per_side=True, cue="Hips square; touch down if you wobble."),
    _exercise("glute-bridge", "Glute bridge", "hinge", "reps", rank=2,
              cue="Squeeze for a second at the top."),
    _exercise("split-squat", "Split squat", "lunge", "load", "dumbbells", start=10,
              per_side=True, cue="Back knee straight down."),
    _exercise("step-up", "Step-up", "lunge", "load", "dumbbells step", start=10,
              per_side=True, on_step=True, cue="Whole foot on the step; drive through the heel."),
    _exercise("bodyweight-lunge", "Reverse lunge", "lunge", "reps", rank=2, per_side=True,
              cue="Step back, knee straight down."),
    _exercise("floor-press", "Floor press", "hpush", "load", "dumbbells", start=15,
              cue="Elbows 45 degrees from the body; pause on the floor."),
    _exercise("step-press", "Press on the step", "hpush", "load", "dumbbells step", start=15,
              on_step=True, cue="Back rest flat. Feet planted."),
    _exercise("tower-push-up", "Push-up on the tower", "hpush", "reps", "tower", rank=1,
              harder="feet-up-push-up", cue="Body in one line."),
    _exercise("feet-up-push-up", "Feet-up push-up", "hpush", "reps", "step", rank=3,
              harder="slow-push-up", cue="Feet on the step, body in one line."),
    _exercise("slow-push-up", "Slow push-up", "hpush", "reps", rank=3,
              cue="Three seconds down."),
    _exercise("push-up", "Push-up", "hpush", "reps", rank=2, harder="feet-up-push-up",
              cue="Body in one line. Knees down if needed."),
    _exercise("shoulder-press", "Standing shoulder press", "vpush", "load", "dumbbells",
              start=10, cue="Ribs down; don't lean back."),
    _exercise("seated-press", "Seated press", "vpush", "load", "dumbbells step", start=10,
              on_step=True, cue="Back rest up. Feet planted."),
    _exercise("pike-push-up", "Pike push-up", "vpush", "reps", rank=2,
              cue="Hips high, head toward the floor."),
    _exercise("one-arm-row", "One-arm row", "pull", "load", "dumbbells", start=15,
              dumbbells=1, per_side=True, cue="Hand braced on your knee; pull to the hip."),
    _exercise("bent-row", "Bent-over row", "pull", "load", "dumbbells", start=15,
              cue="Flat back; pull to the ribs."),
    _exercise("supported-row", "Supported row", "pull", "load", "dumbbells step", start=15,
              on_step=True, cue="Chest on the raised back rest."),
    _exercise("prone-raise", "Prone Y-raise", "pull", "reps", rank=2,
              cue="Face down, thumbs up, lift the arms."),
    _exercise("knee-raise", "Knee raise", "core", "reps", "tower", harder="leg-raise",
              cue="Back against the tower; no swing."),
    _exercise("leg-raise", "Leg raise", "core", "reps", "tower", rank=3,
              harder="slow-leg-raise", cue="Legs straight; no swing."),
    _exercise("slow-leg-raise", "Slow leg raise", "core", "reps", "tower", rank=3,
              cue="Three seconds down."),
    _exercise("dead-bug", "Dead bug", "core", "reps", per_side=True,
              cue="Lower back stays on the floor."),
    _exercise("plank", "Plank", "core", "time", cue="Squeeze glutes; breathe."),
    _exercise("curl", "Curl", "arms", "load", "dumbbells", start=10, cue="Elbows still."),
    _exercise("triceps-press", "Lying triceps press", "arms", "load", "dumbbells", start=5,
              cue="On the floor; elbows still."),
    _exercise("lateral-raise", "Lateral raise", "arms", "load", "dumbbells", start=5,
              cue="Lead with the elbows, to shoulder height."),
    _exercise("pull-up", "Pull-up", "bar", "reps", "bar",
              cue="Lower slowly; a jump up is fine."),
]

# More to choose from when describing, adding to or swapping in a workout. Ranked last, the
# coach's own plans never reach for them: its rules and its simulated lifters were made with the
# ones above.
MORE = 4
LISTED = 6  # another library's: offered to those who want them
OWN = 9  # someone's own: after everything
_ALL += [
    _exercise("sumo-squat", "Sumo squat", "squat", "load", "dumbbells", rank=MORE, start=20,
              dumbbells=1, cue="Wide stance, toes out; the dumbbell hangs between the legs."),
    _exercise("jump-squat", "Jump squat", "squat", "reps", rank=MORE,
              cue="Land softly, straight into the next."),
    _exercise("wall-sit", "Wall sit", "squat", "time", rank=MORE,
              cue="Thighs level, back flat on the wall."),
    _exercise("thruster", "Thruster", "squat", "load", "dumbbells", rank=MORE, start=10,
              area="full", cue="Squat, then drive the dumbbells overhead in one move."),
    _exercise("swing", "Dumbbell swing", "hinge", "load", "dumbbells", rank=MORE, start=15,
              dumbbells=1, cue="Snap the hips; the arms only guide it."),
    _exercise("hip-thrust", "Hip thrust", "hinge", "load", "dumbbells step", rank=MORE,
              start=20, dumbbells=1, on_step=True,
              cue="Shoulders on the step, dumbbell on the hips; squeeze at the top."),
    _exercise("good-morning", "Good morning", "hinge", "load", "dumbbells", rank=MORE,
              start=10, dumbbells=1, cue="Dumbbell at the chest; hips back, back flat."),
    _exercise("one-leg-bridge", "One-leg glute bridge", "hinge", "reps", rank=MORE,
              per_side=True, cue="Hips level as you lift."),
    _exercise("dumbbell-lunge", "Dumbbell reverse lunge", "lunge", "load", "dumbbells",
              rank=MORE, start=10, per_side=True, cue="Step back, knee straight down."),
    _exercise("walking-lunge", "Walking lunge", "lunge", "load", "dumbbells", rank=MORE,
              start=10, per_side=True, cue="Long steps, chest up."),
    _exercise("side-lunge", "Side lunge", "lunge", "reps", rank=MORE, per_side=True,
              cue="Sit into one hip, the other leg straight."),
    _exercise("curtsy-lunge", "Curtsy lunge", "lunge", "reps", rank=MORE, per_side=True,
              cue="Step behind and across; hips square."),
    _exercise("incline-press", "Incline press on the step", "hpush", "load", "dumbbells step",
              rank=MORE, start=12.5, on_step=True, cue="Back rest raised and locked."),
    _exercise("floor-fly", "Floor fly", "hpush", "load", "dumbbells", rank=MORE, start=5,
              cue="Soft elbows; open until the upper arms touch the floor."),
    _exercise("close-push-up", "Close-grip push-up", "hpush", "reps", rank=MORE,
              cue="Hands under the shoulders, elbows close."),
    _exercise("arnold-press", "Arnold press", "vpush", "load", "dumbbells", rank=MORE,
              start=10, cue="Palms in at the bottom, turning out as you press."),
    _exercise("one-arm-press", "One-arm press", "vpush", "load", "dumbbells", rank=MORE,
              start=10, dumbbells=1, per_side=True, cue="Ribs down; don't lean away."),
    _exercise("push-press", "Push press", "vpush", "load", "dumbbells", rank=MORE, start=12.5,
              cue="A small dip of the knees drives it up."),
    _exercise("reverse-fly", "Reverse fly", "pull", "load", "dumbbells", rank=MORE, start=5,
              cue="Hinged forward; lead with the elbows."),
    _exercise("pullover", "Dumbbell pullover", "pull", "load", "dumbbells", rank=MORE,
              start=15, dumbbells=1, cue="Lying down, arms long; only as far back as is easy."),
    _exercise("superman", "Superman", "pull", "reps", rank=MORE,
              cue="Lift arms and legs a little; eyes on the floor."),
    _exercise("side-plank", "Side plank", "core", "time", rank=MORE, per_side=True,
              cue="Hips high, body in one line."),
    _exercise("russian-twist", "Russian twist", "core", "reps", rank=MORE, per_side=True,
              cue="Lean back a little; turn from the ribs."),
    _exercise("bird-dog", "Bird dog", "core", "reps", rank=MORE, per_side=True,
              cue="Reach long; hips stay level."),
    _exercise("hollow-hold", "Hollow hold", "core", "time", rank=MORE,
              cue="Lower back pressed down; arms and legs long."),
    _exercise("bicycle-crunch", "Bicycle crunch", "core", "reps", rank=MORE, per_side=True,
              cue="Elbow towards the other knee, slowly."),
    _exercise("mountain-climber", "Mountain climber", "core", "time", rank=MORE, area="full",
              cue="Hands under the shoulders; knees drive in."),
    _exercise("burpee", "Burpee", "core", "reps", rank=MORE, area="full",
              cue="Step back instead of jumping if you need to."),
    _exercise("bear-crawl", "Bear crawl", "core", "time", rank=MORE, area="full",
              cue="Knees just off the floor; small steps."),
    _exercise("hammer-curl", "Hammer curl", "arms", "load", "dumbbells", rank=MORE, start=10,
              cue="Palms facing in; elbows still."),
    _exercise("overhead-triceps", "Overhead triceps extension", "arms", "load", "dumbbells",
              rank=MORE, start=15, dumbbells=1, cue="Elbows point up; only the forearms move."),
    _exercise("kickback", "Triceps kickback", "arms", "load", "dumbbells", rank=MORE, start=5,
              cue="Hinged forward, upper arm still; straighten fully."),
    _exercise("front-raise", "Front raise", "arms", "load", "dumbbells", rank=MORE, start=5,
              cue="To shoulder height, no swing."),
    _exercise("shrug", "Shrug", "arms", "load", "dumbbells", rank=MORE, start=20,
              cue="Straight up and down; no rolling."),
    # Core, many with a dumbbell.
    _exercise("woodchop", "Dumbbell woodchop", "core", "load", "dumbbells", rank=MORE, start=10,
              dumbbells=1, per_side=True, cue="Turn from the hips and ribs; arms stay long."),
    _exercise("halo", "Dumbbell halo", "core", "load", "dumbbells", rank=MORE, start=10,
              dumbbells=1, cue="Circle it close around your head; ribs down."),
    _exercise("weighted-crunch", "Weighted crunch", "core", "load", "dumbbells", rank=MORE,
              start=10, dumbbells=1, cue="Dumbbell on the chest; curl the ribs to the hips."),
    _exercise("side-bend", "Dumbbell side bend", "core", "load", "dumbbells", rank=MORE,
              start=20, dumbbells=1, per_side=True, cue="Bend straight to the side, not forward."),
    _exercise("weighted-twist", "Weighted Russian twist", "core", "load", "dumbbells",
              rank=MORE, start=5, dumbbells=1, per_side=True,
              cue="Dumbbell held at the chest; turn from the ribs."),
    _exercise("dumbbell-dead-bug", "Dumbbell dead bug", "core", "load", "dumbbells", rank=MORE,
              start=5, per_side=True, cue="Dumbbells over the shoulders; lower back stays down."),
    _exercise("crunch", "Crunch", "core", "reps", rank=MORE,
              cue="Curl the ribs towards the hips; chin off the chest."),
    _exercise("reverse-crunch", "Reverse crunch", "core", "reps", rank=MORE,
              cue="Curl the hips off the floor; no swing."),
    _exercise("sit-up", "Sit-up", "core", "reps", rank=MORE,
              cue="Feet flat; roll up and down slowly."),
    _exercise("v-up", "V-up", "core", "reps", rank=MORE,
              cue="Arms and legs meet over the middle; bend the knees to make it easier."),
    _exercise("toe-touch", "Toe touch", "core", "reps", rank=MORE,
              cue="Legs up; reach for the toes with the shoulders lifting."),
    _exercise("heel-tap", "Heel tap", "core", "reps", rank=MORE, per_side=True,
              cue="Shoulders lifted; reach side to side."),
    _exercise("flutter-kick", "Flutter kicks", "core", "time", rank=MORE,
              cue="Lower back pressed down; small quick kicks."),
    _exercise("shoulder-tap", "Plank shoulder tap", "core", "reps", rank=MORE, per_side=True,
              cue="Feet wide; hips still as each hand taps."),
    _exercise("plank-up-down", "Plank up-down", "core", "reps", rank=MORE, area="full",
              cue="Elbows to hands and back; hips level."),
    _exercise("side-knee-raise", "Side knee raise", "core", "reps", "tower", rank=MORE,
              per_side=True, cue="Knees up and across; no swing."),
    _exercise("toes-to-bar", "Toes to bar", "bar", "reps", "bar", rank=MORE,
              cue="Hang still; lift straight legs as high as you can."),
    # And a few more for the legs and the whole body.
    _exercise("skater-hop", "Skater hop", "lunge", "reps", rank=MORE, per_side=True,
              area="full", cue="Bound side to side; land softly on one leg."),
    _exercise("side-step-up", "Side step-up", "lunge", "load", "dumbbells step", rank=MORE,
              start=10, per_side=True, on_step=True,
              cue="Step on from the side; stand up through that heel."),
    _exercise("squat-jack", "Squat jack", "squat", "reps", rank=MORE, area="full",
              cue="Jump the feet wide into a squat, then together."),
    _exercise("chin-up", "Chin-up", "bar", "reps", "bar", rank=MORE,
              cue="Palms towards you; lower slowly."),
    _exercise("dead-hang", "Dead hang", "bar", "time", "bar", rank=MORE,
              cue="Shoulders pulled down a little; breathe."),
    _exercise("hanging-knee-raise", "Hanging knee raise", "bar", "reps", "bar", rank=MORE,
              cue="Knees up without swinging."),
]

# free-exercise-db's that suit the equipment here, made by tools/reference.py. Their keys stay
# the same from one import to the next: history names them.
REFERENCE = json.loads((Path(__file__).parent / "reference.json").read_text())
_ALL += [
    Exercise(
        each["key"], each["name"], each["pattern"], each["kind"], frozenset(each["needs"]),
        rank=LISTED, start=each["start"], dumbbells=each["dumbbells"],
        per_side=each["per_side"], area=each["area"], library="fedb",
    )
    for each in REFERENCE["exercises"]
]


# Other libraries each person may add exercises from. Another is one more entry here, and its
# exercises with that ``library``.
LIBRARIES = {"fedb": "free-exercise-db"}


def own_exercise(
    number: int, person: str, name: str, pattern: str, kind: str, dumbbells: int,
    per_side: bool, retired: bool = False,
) -> Exercise:
    """Return an exercise someone made: theirs alone, never chosen by the coach unasked."""
    needs = frozenset({"dumbbells"}) if kind == "load" else frozenset()
    return Exercise(
        f"own-{number}", name, pattern, kind, needs, rank=OWN, start=10,
        dumbbells=dumbbells if kind == "load" else 2, per_side=per_side, owner=person,
        retired=retired,
    )


class Library(Mapping[str, Exercise]):
    """The built-in exercises and everyone's own. Each change makes a new dict rather than
    changing the one being read, so a request reading it never sees one half made."""

    def __init__(self, built_in: dict[str, Exercise]) -> None:
        self.built_in = built_in
        self._all = dict(built_in)

    def __getitem__(self, key: str) -> Exercise:
        return self._all[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._all)

    def __len__(self) -> int:
        return len(self._all)

    def values(self) -> list[Exercise]:  # type: ignore[override]
        return list(self._all.values())

    def items(self) -> list[tuple[str, Exercise]]:  # type: ignore[override]
        return list(self._all.items())

    def set_own(self, own: list[Exercise]) -> None:
        self._all = {**self.built_in, **{each.key: each for each in own}}

    def add_own(self, exercise: Exercise) -> None:
        self._all = {**self._all, exercise.key: exercise}


EXERCISES = Library({exercise.key: exercise for exercise in _ALL})

# Another way to find them: by the part of the body worked.
AREAS = {"upper": "Upper body", "lower": "Lower body", "core": "Core", "full": "Full body"}
PATTERN_AREAS = {
    "squat": "lower", "hinge": "lower", "lunge": "lower", "hpush": "upper", "vpush": "upper",
    "pull": "upper", "core": "core", "arms": "upper", "bar": "upper",
}


def area_of(exercise: Exercise) -> str:
    return exercise.area or PATTERN_AREAS[exercise.pattern]

MACHINES = {"bike": "Exercise bike", "rower": "Rower", "treadmill": "Treadmill"}
