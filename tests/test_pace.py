import json
import sqlite3
from contextlib import closing

import pytest

from reps.coach import pace, shorthand
from reps.coach.custom import as_parts, build, clean_block
from reps.coach.generate import Order, generate
from reps.coach.generate import as_parts as saved_parts
from reps.coach.pace import ease, mets, steepest, top_mets
from reps.coach.plan import Profile
from reps.describe import reasonable
from reps.library import EQUIPMENT

EVERYTHING = Profile(equipment=frozenset(EQUIPMENT), body_kg=85)


def belt(minutes=15, style="steady", **asked):
    return clean_block({"options": ["treadmill"], "minutes": minutes, "style": style} | asked)


def rower(minutes=15, style="steady", **asked):
    return clean_block({"options": ["rower"], "minutes": minutes, "style": style} | asked)


def test_the_energy_of_a_pace_matches_the_published_equations():
    assert mets(3.0, 0) == pytest.approx(3.3, abs=0.1)  # mph
    assert mets(7.5, 0) == pytest.approx(12.5, abs=0.1)
    assert mets(8.0, 12) == pytest.approx(19.9, abs=0.1)


@pytest.mark.parametrize("experience", ["new", "returning", "regular"])
@pytest.mark.parametrize("style", ["steady", "60-60"])
def test_eight_miles_an_hour_at_twelve_percent_is_never_allowed(experience, style):
    eased, said = ease(belt(speed=8.0, incline=12, style=style), experience)
    assert eased["incline"] <= 4 and "too much" in said
    assert mets(eased["speed"], eased["incline"]) <= top_mets(experience, 15, style != "steady")


def test_running_up_the_steepest_is_never_allowed():
    for experience in ("new", "returning", "regular"):
        eased, _ = ease(belt(speed=6.2, incline=12, style="60-60"), experience)
        assert eased["incline"] < 12


@pytest.mark.parametrize("experience", ["new", "returning", "regular"])
def test_the_incline_comes_down_before_the_speed_and_steeper_is_always_slower(experience):
    top = top_mets(experience, 30, False)
    most = [steepest(speed, top) for speed in pace.SPEEDS]
    assert most == sorted(most, reverse=True) and most[0] == 12
    eased, _ = ease(belt(30, speed=5.6, incline=12), experience)
    if steepest(5.6, top) >= 0:
        assert eased["speed"] == 5.6


def test_a_sensible_pace_is_left_alone():
    for block in (belt(speed=3.1, incline=4), belt(speed=6.2), belt(incline=3), belt(),
                  rower(watts=100), rower()):
        assert ease(block, "returning") == (block, "")


def test_a_lot_of_watts_is_eased_but_rounds_may_have_more():
    eased, said = ease(rower(30, watts=400), "new")
    assert eased["watts"] == 150 and said == "400 W is a lot for 30 minutes: eased to 150 W."
    assert ease(rower(style="30-30", watts=240), "new") == (rower(style="30-30", watts=240), "")


@pytest.mark.parametrize(("given", "kept"), [
    ({"watts": 104}, {"watts": 100}), ({"speed": 5.13}, {"speed": 5.1}),
    ({"incline": 40}, {"incline": 12}), ({"watts": "lots"}, {}), ({"speed": -1}, {}),
    ({"speed": float("nan")}, {}), ({"speed": float("inf")}, {}), ({"watts": True}, {"watts": 20}),
])
def test_paces_are_made_sense_of(given, kept):
    block = clean_block({"options": ["rower", "treadmill"]} | given)
    assert {key: block[key] for key in ("watts", "speed", "incline") if key in block} == kept


def test_a_block_asks_only_its_own_machine():
    block = clean_block({"options": ["treadmill"], "watts": 100, "speed": 3.7, "incline": 2})
    item = build(EVERYTHING, "x", as_parts([block]), True, {}, None).items[0]
    assert (item.sets[0][0], item.incline) == (3.7, 2)
    block = clean_block({"options": ["bike"], "watts": 100, "speed": 6, "level": 2})
    item = build(EVERYTHING, "x", as_parts([block]), True, {}, None).items[0]
    assert (item.sets[0][0], item.incline) == (2, 0)


def test_what_is_built_is_eased_even_if_saved_before():
    block = {"options": ["treadmill"], "minutes": 15, "style": "steady", "level": 0,
             "speed": 8.1, "incline": 12}
    item = build(EVERYTHING, "x", as_parts([block]), True, {}, None).items[0]
    assert item.incline < 12


@pytest.mark.parametrize(("words", "asked"), [
    ("rower 15 100w", {"watts": 100}), ("rower 15 at 100 watts avg", {"watts": 100}),
    ("treadmill 20 9 km/h", {"speed": 5.6}), ("treadmill 20 5 mph", {"speed": 5.0}),
    ("treadmill 20 5kmh 4 deg", {"speed": 3.1, "incline": 4}),
    ("walk 20 incline 6", {"incline": 6}), ("walk 20 3% incline", {"incline": 3}),
])
def test_paces_are_read_in_short(words, asked):
    (block,) = shorthand.parse(words)
    assert block["minutes"] in (15, 20)
    assert {key: block[key] for key in ("watts", "speed", "incline") if key in block} == asked


@pytest.mark.parametrize("words", ["rower 15 9kmh", "bike 10 100w", "treadmill 10 100 watts"])
def test_a_pace_a_machine_lacks_is_not_plain(words):
    assert shorthand.parse(words) is None


def test_an_or_still_reads_beside_a_speed():
    (block,) = shorthand.parse("rower/bike 15")
    assert block["options"] == ["rower", "bike"]


def test_generated_cardio_keeps_its_levels_when_saved():
    plan = generate(EVERYTHING, Order(focus="cardio", machine="bike"), {}, None)
    assert saved_parts(plan, 8)[0]["level"] > 0
    plan = generate(EVERYTHING, Order(focus="cardio", machine="treadmill"), {}, None)
    assert "speed" not in saved_parts(plan, 8)[0]


def test_strength_blocks_have_no_pace():
    block = clean_block({"options": ["curl"], "sets": 3, "watts": 100})
    assert "watts" not in block and reasonable([block], EVERYTHING) == ([block], "")


def test_the_treadmill_is_in_mph_as_it_shows():
    assert pace.words("treadmill#2", 3.4, 3) == "3.4 mph, incline 3"
    assert pace.words("treadmill", 0, 3) == "incline 3"
    assert pace.treadmill_words(3.4, 3) == "3.4 mph, incline 3"
    assert pace.words("rower", 100) == "100 W" and pace.words("rower", 0) == ""
    assert pace.words("bike", 4) == "Hard effort"  # by feel: never a bare "Hard"


# On the page ----------------------------------------------------------------------


def with_block(client, store, key):
    """A saved workout of one block, made as the app's are (generated, then kept)."""
    client.set_up("al", equipment=("rower", "treadmill", "dumbbells"))
    client.api("/api/create", {"focus": "cardio", "machine": key, "minutes": 20})
    return key


def begun(client, store, base):
    client.api("/api/start", {})
    return store.active("al")["id"]


@pytest.mark.parametrize(("load", "incline"), [(3.75, 0), (40, 0), (3.7, 13), (3.7, 1.5)])
def test_an_impossible_pace_is_not_logged(client, store, load, incline):
    base = with_block(client, store, "treadmill")
    session = begun(client, store, base)
    event = {"cid": "pace-0001", "type": "set", "item": "treadmill", "n": 0, "load": load,
             "incline": incline, "amount": 900}
    assert client.api("/api/events", {"session": session, "events": [event]})[0] == 400


# The rower's target, intervals high and low, and mph ------------------------------------------

def test_the_rower_always_has_a_watts_target():
    steady = generate(EVERYTHING, Order(focus="cardio", machine="rower", minutes=20), {}, None)
    assert steady.items[0].sets[0][0] == 100
    hard = generate(EVERYTHING, Order(focus="cardio", machine="rower", effort="hard",
                                      style="30-30", minutes=30), {}, None)
    assert [item.sets[0][0] for item in hard.items] == [100, 150, 100]  # easy ends, hard rounds
    block = clean_block({"options": ["rower"], "minutes": 10, "watts": 140})
    assert build(EVERYTHING, "x", as_parts([block]), True, {}, None).items[0].sets[0][0] == 140


@pytest.mark.parametrize(("key", "load", "incline", "easy"), [
    ("rower", 130, 0, (80, 0)), ("rower", 20, 0, (20, 0)), ("treadmill", 5.0, 2, (3.0, 0)),
    ("treadmill#2", 2.5, 8, (2.5, 0)), ("treadmill", 0, 0, (0, 0)), ("bike", 4, 0, (1, 0)),
])
def test_an_intervals_easy_parts_have_their_own_target(key, load, incline, easy):
    assert pace.easy_parts(key, load, incline) == easy


def test_treadmill_speeds_kept_in_km_h_become_mph(tmp_path):
    from reps.store import MIGRATIONS

    (place,) = [number for number, each in enumerate(MIGRATIONS)
                if isinstance(each, str) and "in mph" in each]
    with closing(sqlite3.connect(tmp_path / "reps.db", isolation_level=None)) as db:
        for script in MIGRATIONS[:place]:
            db.executescript(f"BEGIN; {script}; COMMIT;")
        blocks = [{"options": ["treadmill"], "minutes": 5, "speed": 5.5, "incline": 10},
                  {"options": ["curl"], "sets": 3}]
        db.execute("INSERT INTO person (name) VALUES ('al')")
        db.execute("INSERT INTO workout (person, name, blocks) VALUES ('al', 'Hill', ?)",
                   (json.dumps(blocks),))
        db.execute("INSERT INTO session (person, started, kind, title, plan, coach)"
                   " VALUES ('al', 0, 'core', 'x', '{}', '')")
        db.execute("INSERT INTO set_log (session, item, n, load, incline, amount, cid, at)"
                   " VALUES (1, 'treadmill#2', 0, 4.5, 12, 900, 'c1', 0)")
        db.executescript(f"BEGIN; {MIGRATIONS[place]}; COMMIT;")
        assert json.loads(db.execute("SELECT blocks FROM workout").fetchone()[0]) == [
            {"options": ["treadmill"], "minutes": 5, "speed": 3.4, "incline": 10},
            {"options": ["curl"], "sets": 3}]
        assert db.execute("SELECT load FROM set_log").fetchone()[0] == 2.8
