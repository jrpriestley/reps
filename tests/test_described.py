"""Described workouts as parts: what Claude answers for a description is a routine of the
workout's own, built as a class is, so it plays as it was described."""

import datetime as dt
import json
from dataclasses import asdict

from reps import describe
from reps.coach import realism, routines, timeline
from reps.coach.plan import Profile
from reps.library import EQUIPMENT

EVERYTHING = Profile(equipment=frozenset(EQUIPMENT), body_kg=75)
DAY = dt.date(2026, 11, 28)

# "30 min cardio using treadmill and rower, then 20 min upper body strength", as Claude wrote
# it in a chat of its own.
BO = {"name": "Cardio then upper", "kind": "mixed", "fit": "fixed", "parts": [
    {"machine": "treadmill", "name": "Brisk walk", "parts": [
        {"pace": "easy", "seconds": 300, "speed": 3.4, "incline": 1, "warm": True}]},
    {"machine": "rower", "name": "Easy row", "parts": [
        {"pace": "easy", "seconds": 300, "spm": [18, 20]}]},
    {"machine": "treadmill", "name": "Jog and walk", "parts": [
        {"repeat": 5, "parts": [{"pace": "moderate", "seconds": 60, "speed": 5.6, "name": "Jog"},
                                {"pace": "recovery", "seconds": 60, "speed": 3.1,
                                 "name": "Walk"}]}]},
    {"machine": "rower", "name": "Row intervals", "parts": [
        {"repeat": 5, "parts": [{"pace": "hard", "seconds": 30, "spm": [26, 28]},
                                {"pace": "easy", "seconds": 30}]}]},
    {"machine": "treadmill", "name": "Cool down", "parts": [
        {"pace": "recovery", "seconds": 300, "speed": 3.0}]},
    {"rounds": 4, "rest": 90, "parts": [
        {"exercise": "push-up", "reps": 12}, {"exercise": "one-arm-row", "reps": 12},
        {"exercise": "seated-press", "reps": 10}, {"exercise": "floor-press", "reps": 10}]},
]}


def built(routine=BO, profile=EVERYTHING):
    return routines.build_parts(routine, "", profile, "normal", {}, DAY)


def test_a_described_routine_is_sound():
    assert routines.problems_of("described", BO) == []


def test_it_plays_as_described():
    items = built()
    assert [item.key for item in items][:5] == ["treadmill", "rower", "treadmill#2", "rower#2",
                                                "treadmill#3"]
    jog = items[2]
    assert [part["name"] for part in jog.segments][:2] == ["Jog", "Walk"]
    assert jog.segments[0]["count"] == "Round 1 of 5" and len(jog.segments) == 10
    assert jog.segments[0]["load"] == 5.6 and jog.segments[1]["load"] == 3.1  # as typed
    assert items[3].segments[0]["spm"] == "26–28 spm"
    lifts = items[5:]
    assert [item.key for item in lifts] == ["push-up", "one-arm-row", "seated-press",
                                            "floor-press"]
    assert all(len(item.sets) == 4 and item.group for item in lifts)


def test_what_was_typed_is_still_kept_reasonable():
    sprint = {"name": "x", "kind": "mixed", "fit": "fixed", "parts": [
        {"machine": "treadmill", "parts": [{"pace": "max", "seconds": 60, "speed": 14,
                                            "incline": 15}]},
        {"machine": "rower", "parts": [{"pace": "max", "seconds": 60, "watts": 900}]}]}
    new = Profile(equipment=frozenset(EQUIPMENT), body_kg=75, experience="new")
    run, row = built(sprint, new)
    assert run.segments[0]["load"] < 14 and run.segments[0]["incline"] <= 12
    assert row.segments[0]["load"] < 900


def test_realism_finds_nothing_wrong_in_it():
    items = json.loads(json.dumps([asdict(item) for item in built()]))
    assert realism.problems(items) == []
    assert timeline.total(timeline.parts(items)) > 40 * 60


def test_a_stretch_falls_back_to_the_machine_written_without_the_one_asked():
    rower_only = Profile(equipment=frozenset({"dumbbells", "rower"}), body_kg=75)
    keys = [item.key.split("#")[0] for item in built(profile=rower_only) if item.kind == "cardio"]
    assert set(keys) == {"rower"}  # the treadmill's parts move to the rower


def test_bad_parts_are_named():
    broken = BO | {"parts": [{"machine": "treadmill", "parts": [{"pace": "sprint",
                                                                  "seconds": 60}]}]}
    assert any("sprint" in problem for problem in routines.problems_of("described", broken))


def step(pace, seconds, **asked):
    return {"pace": pace, "seconds": seconds, "name": asked.pop("name", ""), "speed": 0,
            "incline": 0, "watts": 0, "level": 0, "spm_low": 0, "spm_high": 0} | asked


# Claude's answer, as the describe service's schema has it.
ANSWER = {"name": "Cardio then upper", "note": "", "parts": [
    {"kind": "cardio", "machine": "treadmill", "name": "Brisk walk", "warm": True, "sets": [
        {"repeat": 1, "steps": [step("easy", 300, speed=3.4, incline=1)]}],
     "rounds": 0, "rest": 0, "exercises": []},
    {"kind": "cardio", "machine": "treadmill", "name": "Jog and walk", "warm": False, "sets": [
        {"repeat": 5, "steps": [step("moderate", 60, speed=5.6, name="Jog"),
                                step("recovery", 20, speed=3.1, name="Walk")]}],
     "rounds": 0, "rest": 0, "exercises": []},
    {"kind": "cardio", "machine": "rower", "name": "Row intervals", "warm": False, "sets": [
        {"repeat": 5, "steps": [step("hard", 30, spm_low=26, spm_high=28),
                                step("easy", 30)]}],
     "rounds": 0, "rest": 0, "exercises": []},
    {"kind": "strength", "machine": "", "name": "", "warm": False, "sets": [],
     "rounds": 4, "rest": 95, "exercises": [
         {"key": "push-up", "reps": 12, "seconds": 0},
         {"key": "one-arm-row", "reps": 12, "seconds": 0},
         {"key": "push-up", "reps": 8, "seconds": 0},  # twice: once is enough
         {"key": "no-such-thing", "reps": 10, "seconds": 0}]},
    {"kind": "cardio", "machine": "elliptical", "name": "", "warm": False, "sets": [],
     "rounds": 0, "rest": 0, "exercises": []},
]}


def test_an_answer_becomes_parts_checked_as_if_typed():
    parts = describe.parts_from(ANSWER, EVERYTHING)
    assert len(parts) == 4  # no elliptical here
    walk, jog, row, lifts = parts
    assert walk == {"machine": "treadmill", "name": "Brisk walk", "parts": [
        {"pace": "easy", "seconds": 300, "speed": 3.4, "incline": 1, "warm": True}]}
    assert jog["parts"][0]["repeat"] == 5
    assert jog["parts"][0]["parts"][1]["seconds"] == 30  # a belt can't change in 20 s
    assert row["parts"][0]["parts"][0]["spm"] == [26, 28]
    assert lifts == {"rounds": 4, "rest": 90, "parts": [
        {"exercise": "push-up", "reps": 12}, {"exercise": "one-arm-row", "reps": 12}]}
    routine = describe.as_routine("Cardio then upper", parts)
    assert routines.problems_of("described", routine) == []
    assert built(routine)


def test_what_this_person_cant_do_is_left_out():
    rower_only = Profile(equipment=frozenset({"rower"}), body_kg=75)
    parts = describe.parts_from(ANSWER, rower_only)
    assert all("rounds" not in part or part["parts"] for part in parts)
    assert {part.get("machine") for part in parts if "machine" in part} <= {"treadmill",
                                                                           "rower"}


def test_a_description_is_made_saved_and_played_as_parts(client, store, monkeypatch):
    monkeypatch.setattr(describe, "ask", lambda _path, _request: ANSWER)
    client.set_up(equipment=("dumbbells", "rower", "treadmill"))
    status, _ = client.api("/api/describe", {"words": "30 min cardio, then 20 min upper"})
    assert status == 200
    today = json.loads(client.get("/api/today")[1])
    assert today["plan"]["title"] == "Cardio then upper" and today["as_parts"]
    assert today["style"] == "timed"
    keys = [item["key"] for item in today["plan"]["items"]]
    assert keys[:3] == ["treadmill", "treadmill#2", "rower"] and "push-up" in keys
    assert any(part["count"] == "Round 5 of 5" for part in today["timeline"])
    assert client.api("/api/save", {"name": "Cardio then upper"})[0] == 200
    saved = store.workouts("al")[0]
    assert saved["parts"] and "blocks" not in saved
    assert client.api("/api/start", {"style": "timed"})[0] == 200
