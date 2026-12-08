"""What the equipment can do: the dumbbells' loads."""

from dataclasses import dataclass

from reps.library import Exercise

# Bowflex 552, pounds on the dial: the 15 settings Bowflex lists (its model 52 has the same).
DIAL_LOADS = (5, 7.5, 10, 12.5, 15, 17.5, 20, 22.5, 25, 30, 35, 40, 45, 50, 52.5)

KG_PER_LB = 0.45359237


@dataclass(frozen=True)
class Gym:
    def loads(self, exercise: Exercise, body_kg: float | None = None) -> tuple[float, ...]:
        """Return the dial settings an exercise may use: all of them, the step's weight being
        no concern (``body_kg`` is unused)."""
        return DIAL_LOADS if exercise.kind == "load" else ()


def pounds(load: float) -> str:
    return f"{load:g} lb"
