"""Energy from heart rate: Keytel et al., "Prediction of energy expenditure from heart rate
monitoring during submaximal exercise", J Sports Sci 23 (2005), the equations without VO2max.

Gross energy, resting included, as the equations were fitted; an estimate good to about 15-25 %
in steady cardio and worse in lifting, where heart rate rises more than the work does.
"""

import bisect
import datetime as dt
import itertools

KJ_PER_KCAL = 4.184

# Seconds a reading counts for at most: an older one is no reading, as the app shows it.
LONGEST = 15

# kJ a minute = constant + heart rate, weight (kg) and age (years) each by its factor.
EQUATIONS = {
    "female": (-20.4022, 0.4472, -0.1263, 0.074),
    "male": (-55.0969, 0.6309, 0.1988, 0.2017),
}
SEXES = {"female": "Female", "male": "Male"}


def per_minute(bpm: int, body_kg: float, age: int, sex: str) -> float:
    """Return the kcal a minute burned at a heart rate, never below none."""
    constant, heart, weight, years = EQUATIONS[sex]
    return max(0.0, constant + heart * bpm + weight * body_kg + years * age) / KJ_PER_KCAL


def burned(readings: list[tuple[int, int]], body_kg: float, age: int, sex: str) -> float:
    """Return the kcal burned over readings (time in seconds, bpm), oldest first: each counts
    until the next, for at most ``LONGEST`` seconds; the last, having no next, counts nothing."""
    return sum(kcal for _, kcal in _stretches(readings, body_kg, age, sex))


def split(readings: list[tuple[int, int]], sets: list[tuple[float, bool]], body_kg: float,
          age: int, sex: str, all_cardio: bool) -> tuple[float, float]:
    """Return the kcal burned on cardio and on lifting. ``sets`` are when each set was logged
    and whether it was cardio, oldest first: a reading goes with the set logged next (the work
    it led to, and the rest before it), and after the last with the last. Without sets, all
    goes one way, as ``all_cardio`` says."""
    times = [at for at, _ in sets]
    cardio = lifting = 0.0
    for at, kcal in _stretches(readings, body_kg, age, sex):
        if sets:
            on_cardio = sets[min(bisect.bisect_left(times, at), len(sets) - 1)][1]
        else:
            on_cardio = all_cardio
        if on_cardio:
            cardio += kcal
        else:
            lifting += kcal
    return cardio, lifting


def by_week(done: list[tuple[dt.date, float | None, float | None]], today: dt.date,
            weeks: int) -> list[tuple[dt.date, float | None, float | None]]:
    """Return the kcal of cardio and of lifting in each week to this one, by its Monday, from
    workouts' days and calories: None in a week where no workout had any."""
    this = today - dt.timedelta(days=today.weekday())
    totals: dict[dt.date, list[float | None]] = {
        this - dt.timedelta(weeks=ago): [None, None] for ago in reversed(range(weeks))}
    for day, cardio, lifting in done:
        week = totals.get(day - dt.timedelta(days=day.weekday()))
        if week is None or cardio is None or lifting is None:
            continue
        week[0] = (week[0] or 0) + cardio
        week[1] = (week[1] or 0) + lifting
    return [(monday, cardio, lifting) for monday, (cardio, lifting) in totals.items()]


def _stretches(readings: list[tuple[int, int]], body_kg: float, age: int,
               sex: str) -> list[tuple[int, float]]:
    """Return each reading's time and the kcal until the next, the last having none."""
    return [(at, per_minute(bpm, body_kg, age, sex) * min(after - at, LONGEST) / 60)
            for (at, bpm), (after, _) in itertools.pairwise(readings)]
