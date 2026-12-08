"""How to do each exercise: steps, what to watch for, and photos from one source."""

from dataclasses import dataclass, replace

from reps.library import REFERENCE


@dataclass(frozen=True)
class Guide:
    steps: tuple[str, ...]
    watch: str
    photos: tuple[str, ...] = ()  # free-exercise-db's, as photos/<its id>/<number>.jpg

    def as_dict(self, photos: list[str] | None = None) -> dict:
        return {"steps": self.steps, "watch": self.watch, "photos": photos or []}


def _guide(*steps: str, watch: str) -> Guide:
    return Guide(steps, watch)


GUIDES = {
    "goblet-squat": _guide(
        "Hold one dumbbell upright at your chest, elbows down.",
        "Feet a little wider than your hips, toes slightly out.",
        "Sit down between your knees, chest up, as low as your back stays flat.",
        "Drive through your whole foot to stand.",
        watch="Heels lifting, knees falling in, or the lower back rounding."),
    "front-squat": _guide(
        "Rest a dumbbell on the front of each shoulder, chest up, middle braced.",
        "Feet slightly wider than your hips.",
        "Hips back and down, back flat, until your thighs are about level.",
        "Push up through your heels, hips and chest rising together.",
        watch="Elbows dropping, chest tipping forward, or heels lifting. Stop before they do."),
    "air-squat": _guide(
        "Feet a little wider than your hips, arms out in front.",
        "Hips back and down, chest up, for about three seconds.",
        "Keep your knees in line with your toes.",
        "Stand up quickly and squeeze at the top.",
        watch="Heels lifting or knees falling in."),
    "romanian-deadlift": _guide(
        "Stand tall, dumbbells in front of your thighs, knees soft.",
        "Push your hips straight back; the dumbbells slide down your legs.",
        "Stop when your hamstrings are tight, around mid-shin, back flat.",
        "Push your hips forward to stand.",
        watch="Rounding your back, or bending the knees into a squat."),
    "deadlift": _guide(
        "Dumbbells on the floor beside your feet, feet hip-width.",
        "Hips back, knees bent, back flat, and take hold.",
        "Brace, then push the floor away, dumbbells close to your legs.",
        "Stand tall, then lower the same way.",
        watch="A rounded back, or hips shooting up before the chest."),
    "one-leg-deadlift": _guide(
        "Stand on one leg, knee soft, dumbbells in front.",
        "Tip forward from the hip as the other leg goes back.",
        "Stop when your back is nearly level, hips square to the floor.",
        "Squeeze the standing side to come up.",
        watch="Twisting the hips open. Touch a toe down for balance."),
    "glute-bridge": _guide(
        "Lie on your back, knees bent, feet flat and close to you.",
        "Press through your heels and lift your hips.",
        "Squeeze for a second, body straight from knee to shoulder.",
        "Lower slowly.",
        watch="Arching the lower back instead of squeezing the glutes."),
    "split-squat": _guide(
        "Long stance, one foot in front, back heel up, dumbbells at your sides.",
        "Drop your back knee straight down, body upright.",
        "Stop just above the floor.",
        "Push up through the front foot.",
        watch="The front knee falling in, or a stance too short to balance."),
    "step-up": _guide(
        "Step flat and steady, dumbbells at your sides.",
        "Put your whole foot on the step.",
        "Lean in a little and stand up on that leg.",
        "Lower under control, same leg.",
        watch="Bouncing off the back foot, or the step sliding: check its feet first."),
    "bodyweight-lunge": _guide(
        "Stand tall, feet hip-width.",
        "Step one foot back and drop that knee toward the floor.",
        "Keep your front foot flat and chest up.",
        "Push through the front foot to stand.",
        watch="A narrow stance that wobbles, or the front knee falling in."),
    "floor-press": _guide(
        "Sit with the dumbbells on your thighs, then lie back with them at your chest.",
        "Knees bent, upper arms on the floor, elbows about 45 degrees out.",
        "Press up until your arms are straight.",
        "Lower until your upper arms touch the floor, and pause.",
        watch="Elbows flared wide, or wrists bending back."),
    "step-press": _guide(
        "Back rest flat and locked. Lie with head and back supported, feet planted.",
        "Dumbbells at your chest, elbows about 45 degrees out, shoulder blades back.",
        "Press up without locking hard.",
        "Lower to chest height under control.",
        watch="Feet lifting."),
    "tower-push-up": _guide(
        "Hands on the tower's handles, feet back, body in one line.",
        "Lower until your chest is level with your hands.",
        "Elbows about 45 degrees from your body.",
        "Press up, middle tight.",
        watch="Hips sagging, or going lower than is comfortable for your shoulders."),
    "push-up": _guide(
        "Hands a little wider than your shoulders, body in one line.",
        "Lower your chest toward the floor, elbows about 45 degrees out.",
        "Press up, middle tight.",
        "Knees down if your body stops being straight.",
        watch="Hips sagging or neck poking forward."),
    "feet-up-push-up": _guide(
        "Feet on the step, hands on the floor, body in one line.",
        "Lower your chest, elbows about 45 degrees out.",
        "Keep your middle tight so your hips stay level.",
        "Press up.",
        watch="Hips sagging, or the step sliding."),
    "slow-push-up": _guide(
        "Set up as for a push-up.",
        "Lower for three seconds.",
        "Pause just above the floor.",
        "Press up smoothly.",
        watch="Rushing the last part, or hips sagging."),
    "shoulder-press": _guide(
        "Stand tall, dumbbells at your shoulders, middle and glutes tight.",
        "Press up until your arms are straight by your ears.",
        "Keep your ribs down.",
        "Lower to your shoulders under control.",
        watch="Leaning back. If you must, the weight is too heavy."),
    "seated-press": _guide(
        "Back rest up and locked. Sit against it, feet planted.",
        "Dumbbells at your shoulders.",
        "Press up until your arms are straight.",
        "Lower under control.",
        watch="Lower back arching off the rest."),
    "pike-push-up": _guide(
        "Hands and feet on the floor, hips high, in an upside-down V.",
        "Bend your elbows and lower your head toward the floor.",
        "Keep your hips high.",
        "Press back up.",
        watch="Turning it into a flat push-up, or landing on your head."),
    "one-arm-row": _guide(
        "Split stance, tip forward, free hand braced on your front knee.",
        "Back flat, dumbbell hanging under your shoulder.",
        "Pull it to your hip, elbow close.",
        "Lower slowly.",
        watch="Twisting to heave it up."),
    "bent-row": _guide(
        "Hips back, knees soft, back flat and close to level.",
        "Dumbbells hanging under your shoulders.",
        "Pull to your ribs and squeeze your shoulder blades.",
        "Lower slowly.",
        watch="Standing up as you pull, or rounding your back."),
    "supported-row": _guide(
        "Back rest raised and locked. Lie chest down on it, feet planted.",
        "Dumbbells hanging straight down.",
        "Pull to your ribs and squeeze your shoulder blades.",
        "Lower slowly.",
        watch="Lifting your chest to cheat."),
    "prone-raise": _guide(
        "Lie face down, arms overhead in a Y, thumbs up.",
        "Lift your arms a little, shoulder blades down and back.",
        "Hold for a second.",
        "Lower slowly.",
        watch="Shrugging, or lifting your chest instead of your arms."),
    "knee-raise": _guide(
        "Back against the tower, forearms on its pads.",
        "Curl your hips up and bring your knees to your chest.",
        "Pause.",
        "Lower slowly until your legs hang still.",
        watch="Swinging, or sinking into your shoulders."),
    "leg-raise": _guide(
        "Back against the tower, forearms on its pads.",
        "Legs nearly straight, lift them to hip height or above.",
        "Pause.",
        "Lower slowly.",
        watch="Swinging, or the lower back arching away. Bend your knees if it does."),
    "slow-leg-raise": _guide(
        "Back against the tower, forearms on its pads.",
        "Lift straight legs to hip height or above.",
        "Lower for three seconds.",
        "Stop fully before the next.",
        watch="Dropping the last part."),
    "dead-bug": _guide(
        "On your back, arms up, knees over hips.",
        "Press your lower back into the floor.",
        "Lower one arm and the opposite leg toward the floor.",
        "Come back, then the other side.",
        watch="Your lower back lifting. Go only as low as it stays down."),
    "plank": _guide(
        "Forearms on the floor, elbows under your shoulders.",
        "Legs back, body in one line from head to heels.",
        "Squeeze your glutes, brace your middle, breathe.",
        "Stop when your hips drop.",
        watch="Hips sagging or piking up."),
    "curl": _guide(
        "Stand tall, dumbbells at your sides, palms forward.",
        "Curl up with your elbows still.",
        "Squeeze at the top.",
        "Lower for two seconds.",
        watch="Swinging, or elbows drifting forward."),
    "triceps-press": _guide(
        "Lie on your back, dumbbells over your shoulders, palms facing.",
        "Bend only your elbows; lower beside your head.",
        "Keep your upper arms still.",
        "Straighten your arms.",
        watch="Elbows flaring, or dumbbells over your face: keep them beside it."),
    "lateral-raise": _guide(
        "Stand tall, dumbbells at your sides, elbows slightly bent.",
        "Lift out to the sides, leading with your elbows.",
        "Stop at shoulder height.",
        "Lower slowly.",
        watch="Shrugging or swinging. Go lighter."),
    "pull-up": _guide(
        "Hang with hands a little wider than your shoulders.",
        "Pull your shoulder blades down, then your chest toward the bar.",
        "Chin over the bar.",
        "Lower slowly all the way. A small jump up is fine.",
        watch="Kicking, or stopping halfway down."),
    "sumo-squat": _guide(
        "Feet wide, toes turned out, one dumbbell held by its end between your legs.",
        "Sit straight down, knees following your toes, chest up.",
        "Go as low as your back stays flat.",
        "Push through your heels to stand.",
        watch="Knees falling in, or the dumbbell pulling you forward."),
    "jump-squat": _guide(
        "Feet hip-width, arms ready to swing.",
        "Squat to about half depth.",
        "Jump straight up.",
        "Land softly through the whole foot and sink into the next.",
        watch="Stiff, loud landings or knees falling in. Squat without the jump if they hurt."),
    "wall-sit": _guide(
        "Back flat against a wall, feet a stride out from it.",
        "Slide down until your thighs are about level.",
        "Knees over your ankles, weight in your heels.",
        "Hold, breathing, then slide up.",
        watch="Knees going past your toes. Sit higher if they complain."),
    "thruster": _guide(
        "Dumbbells at your shoulders, feet a little wider than your hips.",
        "Squat down, chest up, elbows up.",
        "Drive up and use that push to press the dumbbells overhead.",
        "Lower them to your shoulders as you sink into the next.",
        watch="Arching your back at the top, or letting the elbows drop in the squat."),
    "swing": _guide(
        "Feet a little wider than your hips, one dumbbell held by its end in both hands.",
        "Hips back, the dumbbell between your legs, back flat.",
        "Snap your hips forward so it swings up to chest height.",
        "Let it fall back between your legs and go again.",
        watch="Lifting with your arms or squatting it up. The hips do the work; clear space."),
    "hip-thrust": _guide(
        "Step flat and steady. Sit with your shoulder blades against its edge.",
        "A dumbbell held across your hips, feet flat, knees bent.",
        "Drive through your heels until your body is level from knee to shoulder.",
        "Squeeze, then lower slowly.",
        watch="Arching your lower back at the top, or the step sliding: check its feet first."),
    "good-morning": _guide(
        "Stand tall, one dumbbell held upright at your chest, knees soft.",
        "Push your hips straight back, chest forward, back flat.",
        "Stop when your hamstrings are tight.",
        "Push your hips forward to stand.",
        watch="Rounding your back. Keep it light: this is about the stretch."),
    "one-leg-bridge": _guide(
        "Lie on your back, knees bent, one foot flat and the other leg straight.",
        "Press through the heel on the floor and lift your hips.",
        "Squeeze for a second, hips level.",
        "Lower slowly. All the reps, then the other side.",
        watch="One hip dropping, or the lower back arching."),
    "dumbbell-lunge": _guide(
        "Stand tall, dumbbells at your sides.",
        "Step one foot back and drop that knee towards the floor.",
        "Front foot flat, chest up.",
        "Push through the front foot to stand. All the reps, then the other side.",
        watch="A narrow stance that wobbles, or the front knee falling in."),
    "walking-lunge": _guide(
        "Dumbbells at your sides, with clear floor ahead.",
        "Take a long step and drop your back knee towards the floor.",
        "Push up and bring the back foot through into the next step.",
        "Count each leg; turn around if you run out of room.",
        watch="Short steps that put your knee past your toes, or losing balance."),
    "side-lunge": _guide(
        "Feet together, hands at your chest.",
        "Take a wide step to one side and sit back into that hip.",
        "The other leg stays straight, both feet flat.",
        "Push back to the middle. All the reps, then the other side.",
        watch="The bent knee falling in, or the heel lifting."),
    "curtsy-lunge": _guide(
        "Stand tall, hands at your hips.",
        "Step one foot behind and across the other, as in a curtsy.",
        "Bend both knees, hips facing forward.",
        "Push through the front foot to stand. All the reps, then the other side.",
        watch="Twisting at the hips, or the front knee falling in."),
    "incline-press": _guide(
        "Back rest raised and locked. Lie back on it, feet planted.",
        "Dumbbells at your chest, elbows about 45 degrees out.",
        "Press up until your arms are straight.",
        "Lower to your chest under control.",
        watch="Feet lifting."),
    "floor-fly": _guide(
        "Lie on your back, knees bent, dumbbells over your chest, palms facing.",
        "Elbows slightly bent, open your arms out to the sides.",
        "Stop when your upper arms touch the floor.",
        "Bring them back up together, as if hugging.",
        watch="Straight arms or heavy weights: it strains the shoulder. Go light."),
    "close-push-up": _guide(
        "Hands under your shoulders, body in one line.",
        "Lower, elbows brushing your sides.",
        "Chest towards your hands.",
        "Press up. Knees down if your body stops being straight.",
        watch="Elbows flaring out, or hips sagging."),
    "arnold-press": _guide(
        "Sit or stand tall, dumbbells at your shoulders, palms towards you.",
        "Press up, turning your palms to face forward as you go.",
        "Arms straight at the top.",
        "Turn them back as you lower.",
        watch="Leaning back. Go lighter than your shoulder press."),
    "one-arm-press": _guide(
        "Stand tall, one dumbbell at your shoulder, the other hand on your hip.",
        "Brace your middle and press straight up.",
        "Keep your ribs down and your body still.",
        "Lower under control. All the reps, then the other side.",
        watch="Leaning away from the dumbbell. That means it is too heavy."),
    "push-press": _guide(
        "Dumbbells at your shoulders, feet hip-width.",
        "Dip your knees a little.",
        "Drive up through your legs and press the dumbbells overhead.",
        "Lower them to your shoulders under control.",
        watch="A deep squat instead of a small dip, or arching your back."),
    "reverse-fly": _guide(
        "Hips back, knees soft, chest towards the floor, back flat.",
        "Dumbbells hanging below you, elbows slightly bent.",
        "Lift them out to the sides, squeezing your shoulder blades.",
        "Lower slowly.",
        watch="Shrugging, or standing up as you lift. Go light."),
    "pullover": _guide(
        "Lie on your back, knees bent, one dumbbell held over your chest with both hands.",
        "Arms nearly straight, lower it back over your head.",
        "Only as far as your shoulders and lower back allow.",
        "Pull it back over your chest.",
        watch="Your lower back arching off the floor, or any pinch in the shoulder."),
    "superman": _guide(
        "Lie face down, arms stretched in front.",
        "Lift your arms, chest and legs a little off the floor.",
        "Hold for a second, eyes on the floor.",
        "Lower slowly.",
        watch="Craning your neck, or lifting so high it pinches your lower back."),
    "side-plank": _guide(
        "Lie on your side, elbow under your shoulder, feet stacked.",
        "Lift your hips so your body is in one line.",
        "Breathe and hold.",
        "Lower, then the other side. Knees down makes it easier.",
        watch="Hips sagging or rolling forward."),
    "russian-twist": _guide(
        "Sit, knees bent, heels on the floor, leaning back a little.",
        "Hands together in front of your chest.",
        "Turn from your ribs to one side, then the other.",
        "Count each side.",
        watch="Rounding your back, or turning only your arms."),
    "bird-dog": _guide(
        "On hands and knees, hands under shoulders, knees under hips.",
        "Reach one arm forward and the opposite leg back.",
        "Hold for a second, hips level.",
        "Come back, then the other side.",
        watch="Hips tipping or the back sagging. Reach long, not high."),
    "hollow-hold": _guide(
        "Lie on your back and press your lower back into the floor.",
        "Lift your shoulders, arms and legs a little.",
        "Hold the shape and breathe.",
        "Bend your knees to make it easier.",
        watch="Your lower back lifting off the floor."),
    "bicycle-crunch": _guide(
        "On your back, hands lightly by your head, legs lifted.",
        "Bring one elbow towards the opposite knee as the other leg straightens.",
        "Switch sides slowly.",
        "Count each side.",
        watch="Pulling on your neck, or rushing."),
    "mountain-climber": _guide(
        "Start at the top of a push-up, hands under your shoulders.",
        "Drive one knee towards your chest.",
        "Switch legs, steady and quick.",
        "Hips stay level with your shoulders.",
        watch="Hips bouncing up, or hands drifting forward."),
    "burpee": _guide(
        "Stand, then squat and put your hands on the floor.",
        "Jump or step your feet back to a plank.",
        "Jump or step them back in.",
        "Stand up, or jump.",
        watch="Sagging in the plank, or landing stiff. Stepping counts just as well."),
    "bear-crawl": _guide(
        "On hands and feet, knees just off the floor, under your hips.",
        "Move one hand and the opposite foot a short step.",
        "Then the other pair, back flat.",
        "Forwards, then backwards, in the space you have.",
        watch="Hips rising high, or knees touching down."),
    "hammer-curl": _guide(
        "Stand tall, dumbbells at your sides, palms facing in.",
        "Curl up with your elbows still.",
        "Squeeze at the top.",
        "Lower for two seconds.",
        watch="Swinging, or elbows drifting forward."),
    "overhead-triceps": _guide(
        "Sit or stand tall, one dumbbell held by its end overhead with both hands.",
        "Bend only your elbows, lowering it behind your head.",
        "Elbows point up and stay close.",
        "Straighten your arms.",
        watch="Elbows flaring, or arching your back."),
    "kickback": _guide(
        "Hinge forward with a flat back, a dumbbell in each hand.",
        "Upper arms by your sides, elbows bent.",
        "Straighten your arms back until they are in line with your body.",
        "Bend them slowly back.",
        watch="Swinging the upper arm, or rounding your back."),
    "front-raise": _guide(
        "Stand tall, dumbbells in front of your thighs.",
        "Lift them in front of you, arms nearly straight.",
        "Stop at shoulder height.",
        "Lower slowly.",
        watch="Swinging or leaning back. Go lighter."),
    "shrug": _guide(
        "Stand tall, dumbbells at your sides.",
        "Lift your shoulders straight up towards your ears.",
        "Hold for a second.",
        "Lower slowly.",
        watch="Rolling your shoulders, or bending your elbows."),
    "chin-up": _guide(
        "Hang with your palms towards you, hands shoulder-width.",
        "Pull your shoulder blades down, then your chest towards the bar.",
        "Chin over the bar.",
        "Lower slowly all the way. A small jump up is fine.",
        watch="Kicking, or stopping halfway down."),
    "dead-hang": _guide(
        "Take hold of the bar, hands shoulder-width.",
        "Lift your feet and hang, arms straight.",
        "Shoulders pulled down a little, breathing.",
        "Step down before your grip gives.",
        watch="Dropping off suddenly. Have something to step down to."),
    "hanging-knee-raise": _guide(
        "Hang from the bar, arms straight, shoulders down a little.",
        "Bring your knees up towards your chest.",
        "Pause.",
        "Lower slowly until your legs hang still.",
        watch="Swinging. Stop each rep before the next."),
    "woodchop": _guide(
        "Feet wide, one dumbbell held by its ends in both hands beside one hip.",
        "Turn and lift it up and across to above the other shoulder.",
        "Pivot the back foot; arms stay long.",
        "Bring it back down under control. All the reps, then the other side.",
        watch="Twisting from the lower back alone, or swinging something too heavy."),
    "halo": _guide(
        "Stand tall, one dumbbell held upright by its ends at your chest.",
        "Circle it around your head, close to it.",
        "Ribs down, hips still.",
        "Change direction each rep.",
        watch="Arching your back, or letting it drift far from your head."),
    "weighted-crunch": _guide(
        "On your back, knees bent, a dumbbell held on your chest.",
        "Curl your ribs towards your hips, shoulders off the floor.",
        "Pause.",
        "Lower slowly.",
        watch="Pulling with the neck, or the dumbbell sliding up to your face."),
    "side-bend": _guide(
        "Stand tall, a dumbbell in one hand, the other hand at your head.",
        "Bend straight to the dumbbell's side.",
        "Come back up past straight, squeezing the other side.",
        "All the reps, then the other side.",
        watch="Leaning forward or back. Keep it in one plane."),
    "weighted-twist": _guide(
        "Sit, knees bent, heels down, leaning back a little.",
        "A dumbbell held upright at your chest.",
        "Turn from your ribs to one side, then the other.",
        "Count each side.",
        watch="Rounding your back. Go without the dumbbell if it does."),
    "dumbbell-dead-bug": _guide(
        "On your back, light dumbbells over your shoulders, knees over hips.",
        "Press your lower back into the floor.",
        "Lower one arm back and the opposite leg towards the floor.",
        "Come back, then the other side.",
        watch="Your lower back lifting, or the dumbbells drifting over your face."),
    "crunch": _guide(
        "On your back, knees bent, hands lightly by your head.",
        "Curl your ribs towards your hips, shoulders off the floor.",
        "Pause.",
        "Lower slowly.",
        watch="Pulling on your neck. Look at the ceiling."),
    "reverse-crunch": _guide(
        "On your back, knees bent over your hips, arms by your sides.",
        "Curl your hips off the floor, knees towards your chest.",
        "Pause.",
        "Lower slowly.",
        watch="Swinging the legs to get up."),
    "sit-up": _guide(
        "On your back, knees bent, feet flat.",
        "Arms crossed at your chest.",
        "Roll up until you're sitting.",
        "Roll down slowly.",
        watch="Yanking up from the neck, or a sore lower back. Do crunches instead."),
    "v-up": _guide(
        "On your back, arms overhead, legs long.",
        "Lift arms and legs together to meet over your middle.",
        "Balance for a moment.",
        "Lower slowly. Bend your knees to make it easier.",
        watch="Crashing down, or the lower back arching as you lower."),
    "toe-touch": _guide(
        "On your back, legs straight up over your hips.",
        "Reach for your toes, shoulders lifting.",
        "Pause.",
        "Lower your shoulders slowly.",
        watch="Pulling with your neck, or legs drifting away."),
    "heel-tap": _guide(
        "On your back, knees bent, feet flat, shoulders lifted.",
        "Reach one hand along your side to tap that heel.",
        "Then the other side.",
        "Count each side.",
        watch="Dropping your shoulders between taps."),
    "flutter-kick": _guide(
        "On your back, hands under your hips, legs straight and lifted.",
        "Press your lower back down.",
        "Kick small and quick, one leg then the other.",
        "Lift the legs higher to make it easier.",
        watch="Your lower back arching off the floor."),
    "shoulder-tap": _guide(
        "Top of a push-up, feet wider than your hips.",
        "Lift one hand and tap the other shoulder.",
        "Hips stay still and level.",
        "Then the other side.",
        watch="Hips rocking side to side. Widen your feet."),
    "plank-up-down": _guide(
        "Start in a plank on your forearms.",
        "Push up onto one hand, then the other.",
        "Lower back onto one forearm, then the other.",
        "Lead with the other arm each time.",
        watch="Hips rocking or sagging."),
    "side-knee-raise": _guide(
        "Back against the tower, forearms on its pads.",
        "Lift your knees up and across towards one side.",
        "Pause.",
        "Lower slowly, then the other side.",
        watch="Swinging, or sinking into your shoulders."),
    "toes-to-bar": _guide(
        "Hang from the bar, shoulders pulled down a little.",
        "Lift straight legs as high as you can, towards the bar.",
        "Pause.",
        "Lower slowly until your legs hang still.",
        watch="Swinging or kipping. Hanging knee raises first."),
    "skater-hop": _guide(
        "Stand on one leg, knee soft.",
        "Bound sideways onto the other foot.",
        "Land softly, swing the free leg behind.",
        "Bound back. Count each side.",
        watch="Landing on a straight knee, or slipping: clear floor only."),
    "side-step-up": _guide(
        "Step flat and steady, side on to you, dumbbells at your sides.",
        "Put your whole near foot on the step.",
        "Stand up on that leg.",
        "Lower under control. All the reps, then the other side.",
        watch="Pushing off the floor foot, or the step sliding: check its feet."),
    "squat-jack": _guide(
        "Feet together, hands at your chest.",
        "Jump your feet wide and sink into a squat.",
        "Jump them back together, standing.",
        "Keep a steady rhythm.",
        watch="Knees falling in, or stiff landings."),
    "rower": _guide(
        "Straps over the widest part of your feet. Sit tall, arms straight.",
        "Push with your legs first.",
        "Then swing your back, then pull the handle to your lower ribs.",
        "Go back in the opposite order: arms, back, legs.",
        watch="Pulling with the arms early, or a rounded back."),
    "bike": _guide(
        "Saddle about hip height when you stand beside it.",
        "At the bottom of the pedal stroke your knee is slightly bent.",
        "Handlebars where your shoulders stay relaxed.",
        "Push smoothly, hips still.",
        watch="Hips rocking (saddle too high) or sore knees (often too low)."),
    "treadmill": _guide(
        "Start slow, clip the safety cord on.",
        "Stand tall, eyes forward, shoulders relaxed.",
        "Short, quick steps under your hips.",
        "Slow down for a minute before stopping.",
        watch="Holding the rails, or stepping off while it moves."),
    "circuit": _guide(
        "30 seconds each: squats, push-ups, lunges, plank.",
        "Move straight to the next; rest only between rounds if you need to.",
        "Keep every rep tidy, even when tired.",
        "Ease off if your form goes.",
        watch="Speed over form."),
}




def _photos(listed: dict) -> tuple[str, ...]:
    return tuple(f"{listed['id']}/{number}.jpg" for number in range(listed["photos"]))


# free-exercise-db's own words, and its photos, which reps's guides borrow too.
GUIDES |= {
    each["key"]: Guide(tuple(each["steps"]), "", _photos(each))
    for each in REFERENCE["exercises"]
}
GUIDES |= {
    key: replace(GUIDES[key], photos=_photos(listed))
    for key, listed in REFERENCE["same"].items() if key in GUIDES
}


def guide_for(key: str) -> Guide | None:
    """Return the guide for an exercise or a session's item (``finisher-bike``, ``rower#2``)."""
    return GUIDES.get(key.split("#")[0].removeprefix("finisher-"))
