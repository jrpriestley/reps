"""Make reps's copy of free-exercise-db: the exercises that suit the equipment here.

free-exercise-db (https://github.com/yuhonas/free-exercise-db) is public domain (the Unlicense).
Its instructions and photos aren't reviewed like reps's own guides, so its exercises are offered
when building a workout, and the coach never picks them on its own.

    uv run python tools/reference.py list exercises.json   # writes src/reps/reference.json
    uv run python tools/reference.py photos FOLDER   # then copied to /var/lib/reps/photos

The list is kept in the repo. The photos (about 17 MB) are kept on homehub only.
"""

import json
import re
import sys
import urllib.request
from pathlib import Path

SOURCE = "https://raw.githubusercontent.com/yuhonas/free-exercise-db/main/"
LIST = Path(__file__).resolve().parent.parent / "src" / "reps" / "reference.json"

# Gear that isn't here. Searched for in the name and the instructions.
ELSEWHERE = re.compile(
    r"barbell|cable|\bmachine|kettlebell|\bbands?\b|medicine ball|exercise ball|stability ball|"
    r"swiss ball|\brack\b|sled|\bropes?\b|\bchains?\b|partner|preacher|smith|landmine|"
    r"e-?z[- ]?bar|trap bar|\bplates?\b|foam roll|\bbox(es)?\b|bosu|pulley|\btires?\b|"
    r"sandbag|valslide|towel|wheel|roller|"
    r"\bpads?\b|dip belt|weight belt|\bvest\b|\bbag\b|incline board|hyperextension|glute ham|"
    r"leg press|ladder|\bcones?\b|hurdle|decline|v-bar|straps|\brings?\b|parallel bars|"
    r"secure your feet|brace your feet",
    re.I,
)

# Those without equipment in free-exercise-db's list that can be done here anyway.
UNTAGGED = {"Bodyweight_Walking_Lunge", "Mountain_Climbers", "Scapular_Pull-Up", "Mixed_Grip_Chin"}

# The same as one of reps's own: theirs is left out, and its photos go on reps's.
SAME = {
    "Bodyweight_Squat": "air-squat", "Butt_Lift_Bridge": "glute-bridge", "Chin-Up": "chin-up",
    "Crunches": "crunch", "Dead_Bug": "dead-bug", "Dumbbell_Bicep_Curl": "curl",
    "Dumbbell_Rear_Lunge": "dumbbell-lunge", "Dumbbell_Side_Bend": "side-bend",
    "Flutter_Kicks": "flutter-kick", "Freehand_Jump_Squat": "jump-squat", "Plank": "plank",
    "Pullups": "pull-up", "Pushups": "push-up", "Push-Ups_With_Feet_Elevated": "feet-up-push-up",
    "Split_Squat_with_Dumbbells": "split-squat", "Standing_Dumbbell_Press": "shoulder-press",
    "Bent_Over_Two-Dumbbell_Row": "bent-row", "Side_Lateral_Raise": "lateral-raise",
    "Hammer_Curls": "hammer-curl", "Alternate_Heel_Touchers": "heel-tap",
    "Lying_Dumbbell_Tricep_Extension": "triceps-press", "Seated_Dumbbell_Press": "seated-press",
    "Dumbbell_Shrug": "shrug", "Tricep_Dumbbell_Kickback": "kickback",
    "Mountain_Climbers": "mountain-climber", "Single_Leg_Glute_Bridge": "one-leg-bridge",
    "Arnold_Dumbbell_Press": "arnold-press", "Front_Dumbbell_Raise": "front-raise",
    "Dumbbell_Lunges": "walking-lunge", "Bodyweight_Walking_Lunge": "walking-lunge",
    "Push-Ups_-_Close_Triceps_Position": "close-push-up", "Dumbbell_Flyes": "floor-fly",
    "Side_Bridge": "side-plank", "Hanging_Leg_Raise": "toes-to-bar",
    "Reverse_Flyes": "reverse-fly", "Dumbbell_One-Arm_Shoulder_Press": "one-arm-press",
    "Standing_Dumbbell_Triceps_Extension": "overhead-triceps",
    "Incline_Dumbbell_Press": "incline-press", "Dumbbell_Bench_Press": "step-press",
    "Stiff-Legged_Dumbbell_Deadlift": "romanian-deadlift", "One-Arm_Dumbbell_Row": "one-arm-row",
    "Dumbbell_Incline_Row": "supported-row", "Dumbbell_Step_Ups": "step-up",
    "Reverse_Crunch": "reverse-crunch", "Air_Bike": "bicycle-crunch", "Vertical_Swing": "swing",
    "Dumbbell_Alternate_Bicep_Curl": "curl", "Alternate_Hammer_Curl": "hammer-curl",
    "Goblet_Squat": "goblet-squat", "Dumbbell_Floor_Press": "floor-press",
    "Kettlebell_Thruster": "thruster", "Barbell_Hip_Thrust": "hip-thrust",
    "Band_Good_Morning": "good-morning", "Crossover_Reverse_Lunge": "curtsy-lunge",
    "Double_Kettlebell_Push_Press": "push-press", "Bent-Arm_Dumbbell_Pullover": "pullover",
    "Superman": "superman", "Russian_Twist": "russian-twist", "Sit-Up": "sit-up",
    "Toe_Touchers": "toe-touch",
    "Kettlebell_One-Legged_Deadlift": "one-leg-deadlift", "Standing_Cable_Wood_Chop": "woodchop",
    "Knee_Hip_Raise_On_Parallel_Bars": "knee-raise", "Incline_Push-Up": "tower-push-up",
}

# A close relative's photos show one of reps's own where free-exercise-db hasn't it: the same
# movement, held, slowed or with another weight. Its own entry stays as it is.
PHOTOS_FROM = {
    "deadlift": "Stiff-Legged_Dumbbell_Deadlift", "bodyweight-lunge": "Bodyweight_Walking_Lunge",
    "slow-push-up": "Pushups", "leg-raise": "Hanging_Leg_Raise",
    "slow-leg-raise": "Hanging_Leg_Raise", "hanging-knee-raise": "Hanging_Leg_Raise",
    "prone-raise": "Superman", "weighted-crunch": "Crunches", "weighted-twist": "Russian_Twist",
    "dumbbell-dead-bug": "Dead_Bug", "shoulder-tap": "Plank", "plank-up-down": "Plank",
    "side-step-up": "Dumbbell_Step_Ups", "dead-hang": "Pullups",
    "front-squat": "Dumbbell_Squat", "sumo-squat": "Plie_Dumbbell_Squat",
    "v-up": "Jackknife_Sit-Up", "skater-hop": "Lateral_Bound",
}

# Not worth offering: odd, neck work, or a warm-up drill rather than an exercise.
LEFT_OUT = {
    "Isometric_Neck_Exercise_-_Front_And_Back", "Isometric_Neck_Exercise_-_Sides", "Body-Up",
    "Cocoons", "Isometric_Wipers", "Isometric_Chest_Squeezes", "Power_Partials", "Iron_Cross",
    "Around_The_Worlds", "Wind_Sprints", "Spell_Caster", "Gorilla_Chin_Crunch",
    "Pushups_Close_and_Wide_Hand_Positions",
}

# Where the muscles don't say it: reps's movement for an exercise.
PATTERN = {
    "Dumbbell_Clean": "hinge", "Knee_Tuck_Jump": "squat", "Lateral_Bound": "lunge",
    "Scissors_Jump": "lunge", "Split_Jump": "lunge", "Double_Leg_Butt_Kick": "squat",
    "Single_Leg_Butt_Kick": "squat", "Fast_Skipping": "squat", "Standing_Long_Jump": "squat",
    "Bench_Dips": "arms", "Dips_-_Triceps_Version": "hpush", "Spider_Crawl": "core",
    "Clock_Push-Up": "hpush", "Single-Arm_Push-Up": "hpush", "Plyo_Push-up": "hpush",
    "Close-Grip_Push-Up_off_of_a_Dumbbell": "hpush", "Handstand_Push-Ups": "vpush",
    "Glute_Kickback": "hinge", "Cuban_Press": "arms", "Dumbbell_Scaption": "arms",
    "Dumbbell_Raise": "arms", "Dumbbell_One-Arm_Upright_Row": "arms",
    "Standing_Dumbbell_Upright_Row": "arms", "See-Saw_Press_Alternating_Side_Press": "vpush",
    "Standing_Alternating_Dumbbell_Press": "vpush", "Close-Grip_Dumbbell_Press": "hpush",
    "Middle_Back_Shrug": "pull",
}
FULL_BODY = {"Dumbbell_Clean", "Spider_Crawl", "Push_Up_to_Side_Plank"}
HELD = {"Side_Bridge", "Plank"}  # done for a time
PROPER = {"arnold", "cuban", "zottman", "tate", "janda"}


def tidy(name: str) -> str:
    """Return a name in reps's style: sentence case, without the brackets."""
    name = re.sub(r"\s*\(.*?\)", "", name).replace("DB ", "Dumbbell ")
    name = name.replace(" - ", ", ").replace(" -", ", ")
    words = name.split()
    kept = [words[0][0].upper() + words[0][1:].lower()] + [
        word if word.lower() in PROPER or re.fullmatch(r"[VYTW](-\w+)?", word) else word.lower()
        for word in words[1:]
    ]
    return " ".join(word.capitalize() if word.lower() in PROPER else word for word in kept)


def suits(entry: dict) -> bool:
    if entry["id"] in SAME or entry["id"] in LEFT_OUT or not entry["instructions"]:
        return False
    if entry.get("equipment") not in ("dumbbell", "body only") and entry["id"] not in UNTAGGED:
        return False
    if entry["category"] not in ("strength", "plyometrics", "cardio"):
        return False
    return not ELSEWHERE.search(entry["name"] + " " + " ".join(entry["instructions"]))


def needs_of(entry: dict) -> list[str]:
    text = entry["name"] + " " + " ".join(entry["instructions"])
    needs = ["dumbbells"] if entry.get("equipment") == "dumbbell" else []
    if re.search(r"pull-?up|\bchin|hanging", entry["name"], re.I) or re.search(
        r"(pull|chin)-?up bar|\bhang(ing)? (from|on)", text, re.I
    ):
        needs.append("bar")
    elif re.search(r"\bdips?\b", entry["name"], re.I) and "Bench" not in entry["name"]:
        needs.append("tower")  # its dip handles
    elif re.search(r"\bbench\b", text, re.I):
        needs.append("step")  # the step and its back rest are the bench here
    return needs


def pattern_of(entry: dict, needs: list[str]) -> str:
    if entry["id"] in PATTERN:
        return PATTERN[entry["id"]]
    if "bar" in needs:
        return "bar"
    muscle = entry["primaryMuscles"][0]
    name = entry["name"].lower()
    if muscle == "abdominals":
        return "core"
    if muscle in ("quadriceps", "adductors", "abductors", "calves"):
        return "lunge" if re.search(r"lunge|split|step", name) else "squat"
    if muscle in ("hamstrings", "glutes", "lower back"):
        return "hinge"
    if muscle == "chest":
        return "hpush"
    if muscle == "shoulders":
        if entry.get("force") == "pull":
            return "pull"
        return "vpush" if "press" in name else "arms"
    if muscle in ("lats", "middle back", "traps"):
        return "pull"
    return "arms"


def kind_of(entry: dict) -> str:
    if entry["id"] in HELD or entry.get("force") == "static":
        return "time"
    return "load" if entry.get("equipment") == "dumbbell" else "reps"


def one_side(entry: dict) -> bool:
    text = entry["name"] + " " + " ".join(entry["instructions"])
    return bool(re.search(
        r"alternat|one[- ]arm|one[- ]leg|single|other (side|arm|leg)|opposite (side|arm|leg)|"
        r"switch (sides|arms|legs)|each (side|arm|leg)", text, re.I))


def dumbbells_of(entry: dict) -> int:
    text = entry["name"] + " " + " ".join(entry["instructions"])
    if re.search(r"one[- ]arm|single|concentration|\ba dumbbell\b", text, re.I):
        return 1 if not re.search(r"\bdumbbells\b|two[- ]dumbbell", text, re.I) else 2
    return 2


def start_of(pattern: str, entry: dict) -> int:
    if pattern == "arms" or entry["primaryMuscles"][0] in ("shoulders", "forearms"):
        return 5
    return 15 if pattern in ("squat", "hinge") else 10


def exercise(entry: dict) -> dict:
    needs = needs_of(entry)
    pattern = pattern_of(entry, needs)
    kind = kind_of(entry)
    full = entry["id"] in FULL_BODY or entry["category"] in ("plyometrics", "cardio")
    return {
        "key": "fedb-" + entry["id"].lower().replace("_", "-"),
        "id": entry["id"],
        "name": tidy(entry["name"]),
        "pattern": pattern,
        "kind": kind,
        "needs": needs,
        "dumbbells": dumbbells_of(entry) if kind == "load" else 2,
        "per_side": one_side(entry),
        "start": start_of(pattern, entry),
        "area": "full" if full else "",
        "steps": entry["instructions"],
        "photos": len(entry["images"]),
    }


def make_list(source: Path) -> None:
    entries = json.loads(source.read_text())
    chosen = sorted((exercise(each) for each in entries if suits(each)), key=lambda e: e["name"])
    names = [each["name"] for each in chosen]
    assert len(set(names)) == len(names), "two have the same name"
    shown = set(SAME) | set(PHOTOS_FROM.values())
    photos = {entry["id"]: len(entry["images"]) for entry in entries if entry["id"] in shown}
    same = {key: {"id": entry_id, "photos": photos[entry_id]} for entry_id, key in SAME.items()}
    same |= {key: {"id": entry_id, "photos": photos[entry_id]}
             for key, entry_id in PHOTOS_FROM.items()}
    LIST.write_text(json.dumps({"exercises": chosen, "same": same}, indent=1) + "\n")
    print(f"{len(chosen)} exercises, photos for {len(same)} of reps's, in {LIST}")


def fetch_photos(folder: Path) -> None:
    listed = json.loads(LIST.read_text())
    wanted = [(each["id"], each["photos"]) for each in listed["exercises"]]
    wanted += [(each["id"], each["photos"]) for each in listed["same"].values()]
    for entry_id, count in wanted:
        for number in range(count):
            to = folder / entry_id / f"{number}.jpg"
            if to.exists():
                continue
            to.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(f"{SOURCE}exercises/{entry_id}/{number}.jpg") as got:
                to.write_bytes(got.read())
    print(f"photos for {len(wanted)} exercises in {folder}")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["list", source]:
            make_list(Path(source))
        case ["photos", folder]:
            fetch_photos(Path(folder))
        case _:
            raise SystemExit(__doc__)
