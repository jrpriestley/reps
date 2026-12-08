"""The iOS app's API: a token instead of a cookie, Today and starting it as data."""

import datetime as dt
import http.client
import json

import pytest

from reps import __version__
from reps.web import app_api


class App:
    """The iOS app: no cookies, no Origin, JSON in and out, its token once signed in."""

    def __init__(self, server):
        self.port, self.token = server.server_address[1], None
        self.host = f"reps.test:{self.port}"

    def call(self, method, path, data=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        sent = {"Host": self.host, "Content-Type": "application/json"}
        if self.token:
            sent["Authorization"] = f"Bearer {self.token}"
        body = None if data is None else json.dumps(data)
        connection.request(method, path, body, sent | headers)
        response = connection.getresponse()
        text = response.read().decode()
        connection.close()
        try:
            return response.status, json.loads(text)
        except ValueError:
            return response.status, text

    def sign_in(self, user="al", password="right"):
        status, sent = self.call("POST", "/api/login", {"user": user, "password": password})
        self.token = sent.get("token")
        return status, sent


@pytest.fixture
def app(server, client):
    client.set_up()  # set up in the web first, as the app expects
    return App(server)


def test_the_app_signs_in_for_a_token(app):
    assert app.call("GET", "/api/me")[0] == 401
    status, sent = app.sign_in(password="wrong")
    assert status == 403 and "token" not in sent
    status, sent = app.sign_in()
    assert status == 200 and sent["person"] == "al" and len(sent["token"]) > 30
    status, me = app.call("GET", "/api/me")
    assert status == 200 and me["person"] == "al"
    assert (me["version"], me["api"]) == (__version__, app_api.API)


def test_a_token_ends_with_sign_out(app):
    app.sign_in()
    assert app.call("POST", "/api/logout", {})[0] == 200
    assert app.call("GET", "/api/me")[0] == 401


def test_another_site_still_cant_post_without_a_token(client, app):
    # A browser elsewhere can send a form, but not a token, nor JSON without asking first.
    response, _ = client.send("POST", "/api/discard", "{}",
                              {"Origin": "https://elsewhere.example",
                               "Content-Type": "text/plain"})
    assert response.status == 403
    response, _ = client.send("POST", "/api/login", '{"user":"al","password":"right"}',
                              {"Origin": "https://elsewhere.example",
                               "Content-Type": "text/plain"})
    assert response.status == 403


def test_today_is_the_plan_and_its_timeline(app):
    app.sign_in()
    status, today = app.call("GET", "/api/today?minutes=30")
    assert status == 200 and today["source"] == "coach" and not today["active"]
    assert today["plan"]["minutes"] == 30 and today["plan"]["items"]
    assert today["timeline"][0]["label"] == "Get ready" and today["view"] in ("list", "timed")


def test_starting_today_plays_it_and_logs_like_the_web(app, store):
    app.sign_in()
    status, session = app.call("POST", "/api/start", {"minutes": 30, "view": "timed"})
    assert status == 200 and session["timeline"] and session["items"]
    assert app.call("GET", "/api/today")[1]["active"]
    again = app.call("POST", "/api/start", {"minutes": 45})[1]
    assert again["id"] == session["id"]  # never a second at once
    item = next(each for each in session["items"] if each["kind"] != "cardio")
    load, amount = item["sets"][0]
    event = {"cid": "app-set-1", "type": "set", "item": item["key"], "n": 0, "load": load,
             "amount": amount, "at": 0}
    status, kept = app.call("POST", "/api/events", {"session": session["id"],
                                                   "events": [event]})
    assert status == 200 and kept["kept"] == ["app-set-1"]
    assert len(store.logged(session["id"])) == 1


def test_the_phones_heart_rate_is_taken_in_a_workout(app, store):
    app.sign_in()
    session = app.call("POST", "/api/start", {})[1]
    assert app.call("POST", "/api/heart", {"bpm": 131}) == (200, {"active": True, "kcal": None})
    assert app.call("POST", "/api/heart", {"bpm": 900})[0] == 400
    assert store.heart_summary(session["id"]) == (131, 131)
    app.call("POST", "/api/discard", {"session": session["id"]})
    assert app.call("POST", "/api/heart", {"bpm": 120}) == (
        200, {"active": False, "kcal": None})  # so stop


def test_calories_come_with_each_reading_once_weight_age_and_sex_are_set(app, store):
    app.sign_in()
    session = app.call("POST", "/api/start", {})[1]
    born = dt.date.today().year - 40
    status, _ = app.call("POST", "/api/settings/workout", {
        "sounds": "loud", "rest": 0, "awake": True, "max_hr": "", "body_lb": "176.4",
        "born": str(born), "sex": "male"})
    assert status == 200
    person = store.person("al")
    assert (round(person["body_kg"]), person["born"], person["sex"]) == (80, born, "male")
    store.keep_heart(session["id"], 140)  # as if a reading came 5 s before the next
    store.run("UPDATE heart SET at = at - 5 WHERE session = ?", session["id"])
    status, said = app.call("POST", "/api/heart", {"bpm": 140})
    # 80 kg, 40, 140 bpm: Keytel's 13.7 kcal a minute, for 5 s.
    assert status == 200 and said == {"active": True, "kcal": 1}


def test_an_app_that_doesnt_send_weight_age_or_sex_leaves_them_be(app, store):
    app.sign_in()
    store.save_person("al", body_kg=70.0, born=1980, sex="female")
    status, _ = app.call("POST", "/api/settings/workout",
                         {"sounds": "loud", "rest": 0, "awake": True, "max_hr": ""})
    person = store.person("al")
    assert status == 200 and (person["body_kg"], person["born"], person["sex"]) == (
        70.0, 1980, "female")


@pytest.mark.parametrize(("sent", "wrong"), [
    ({"body_lb": "20"}, "Body weight"),
    ({"born": "1800"}, "Year born"),
])
def test_weight_and_year_born_are_checked(app, store, sent, wrong):
    app.sign_in()
    status, said = app.call("POST", "/api/settings/workout", {
        "sounds": "loud", "rest": 0, "awake": True, "max_hr": ""} | sent)
    assert status == 400 and wrong in said["error"]


def test_one_persons_token_is_never_anothers(server, client, other):
    client.set_up()
    other.set_up("bo")
    al, bo = App(server), App(server)
    al.sign_in()
    bo.sign_in("bo")
    started = al.call("POST", "/api/start", {})[1]
    assert bo.call("POST", "/api/discard", {"session": started["id"]})[0] == 404
    assert bo.call("GET", "/api/me")[1]["person"] == "bo"


@pytest.mark.parametrize(("sets", "kind", "shown"), [
    ([(10, 8)] * 3, "load", "3×8"),
    ([(10, 7), (10, 6), (10, 6)], "load", "7-6-6"),
    ([(0, 30), (0, 25)], "time", "30-25s"),
    ([(5, 300)], "cardio", "5 min"),
])
def test_sets_are_said_as_the_web_and_the_app_show_them(sets, kind, shown):
    from reps.web.shown import amounts
    assert amounts(sets, kind) == shown


def test_settings_come_with_their_choices(app):
    app.sign_in()
    status, given = app.call("GET", "/api/settings")
    assert status == 200 and given["values"]["goals"] == ["strength", "fitness"]
    assert ["guided", "Guided", "One set at a time: log each, with timers and rests."] in (
        given["choices"]["style"])
    assert given["choices"]["days"][0] == "Mon" and 45 in given["choices"]["minutes"]


def test_an_area_saves_all_or_none_through_the_webs_own_checks(app, store):
    app.sign_in()
    values = app.call("GET", "/api/settings")[1]["values"]
    coach = {key: values[key] for key in ("goals", "reps", "hold", "days", "minutes",
                                          "day_minutes", "warm_up", "intervals", "experience",
                                          "body_kg", "avoid", "hurts", "libraries")}
    status, saved = app.call("POST", "/api/settings/coach", coach | {"warm_up": 300,
                                                                      "days": [1, 3, 5]})
    assert status == 200 and saved["values"]["warm_up"] == 300
    assert store.person("al")["days"] == [1, 3, 5]
    status, said = app.call("POST", "/api/settings/coach", coach | {"days": [1]})
    assert status == 400 and "three days" in said["error"]
    assert store.person("al")["days"] == [1, 3, 5]  # nothing saved
    status, _ = app.call("POST", "/api/settings/workout",
                         {"sounds": "quiet", "rest": 45, "awake": False, "max_hr": 180})
    person = store.person("al")
    assert (person["sounds"], person["rest"], person["awake"], person["max_hr"]) == (
        "quiet", 45, 0, 180)
    assert person["style"] == "guided"  # how it plays is chosen on Today, not here


def test_how_it_plays_is_chosen_at_start_and_remembered(app, store):
    app.sign_in()
    session = app.call("POST", "/api/start", {"style": "timed"})[1]
    assert session["style"] == "timed" and store.person("al")["style"] == "timed"
    assert app.call("GET", "/api/today")[1]["style"] == "timed"


def test_a_style_no_longer_offered_plays_guided(app, store):
    app.sign_in()
    assert app.call("POST", "/api/start", {"style": "simple"})[1]["style"] == "guided"


def test_change_lists_the_coachs_then_ones_own_workouts(server, client, other):
    client.set_up()
    other.set_up("bo")
    al, bo = App(server), App(server)
    al.sign_in()
    bo.sign_in("bo")
    mine = al.call("GET", "/api/change")[1]
    assert mine["chosen"] == "coach" and mine["today"]["source"] == "coach"
    assert mine["classes"] == []  # classes are templates, made in Create: none is saved
    assert mine["create"]["focuses"] and mine["create"]["classes"]
    theirs = bo.call("GET", "/api/change")[1]
    assert theirs["create"]["classes"]  # anyone can create any class
    key = theirs["create"]["classes"][0][0]
    assert bo.call("POST", "/api/pick", {"class": key})[0] == 200
    assert bo.call("POST", "/api/pick", {"class": "no-such"})[0] == 400


def test_a_class_a_made_workout_and_back_to_the_coachs(app, store):
    app.sign_in()
    key = app.call("GET", "/api/change")[1]["create"]["classes"][0][0]
    assert app.call("POST", "/api/pick", {"class": key, "minutes": 30})[0] == 200
    assert app.call("GET", "/api/today")[1]["source"] == "class"
    assert app.call("GET", "/api/change")[1]["chosen"] == f"class-{key}"
    app.call("POST", "/api/create", {"focus": "upper", "minutes": 30, "effort": "hard"})
    today = app.call("GET", "/api/today")[1]
    assert today["source"] == "generated" and today["plan"]["minutes"] == 30 and today["made"]
    assert app.call("POST", "/api/save", {})[0] == 200
    change = app.call("GET", "/api/change")[1]
    saved = change["workouts"]
    assert len(saved) == 1 and change["chosen"] == f"workout-{saved[0]['id']}"
    app.call("POST", "/api/pick", {"workout": None})
    assert app.call("GET", "/api/change")[1]["chosen"] == "coach"


def test_described_is_for_today_until_saved(app, store):
    app.sign_in()
    status, said = app.call("POST", "/api/describe", {"words": "rower 15, curl 3x, rower 10"})
    assert status == 200 and store.workouts("al") == []  # for now, not saved
    assert app.call("GET", "/api/change")[1]["chosen"] == "made"
    app.call("POST", "/api/save", {})
    assert len(store.workouts("al")) == 1
    assert app.call("POST", "/api/describe", {"words": ""})[0] == 400


@pytest.mark.parametrize(("path", "sent"), [
    ("/api/create", {"focus": "lower", "minutes": 30}),
    ("/api/pick", {"class": "tempo", "minutes": 30}),
    ("/api/describe", {"words": "rower 15, curl 3x, rower 10"}),
])
def test_one_made_from_workouts_is_saved_and_today_is_left_alone(app, store, path, sent):
    app.sign_in()
    before = app.call("GET", "/api/change")[1]["chosen"]
    status, answer = app.call("POST", path, sent | {"keep": True})
    saved = store.workouts("al")
    assert status == 200 and [each["id"] for each in saved] == [answer["workout"]]
    assert saved[0]["kept"] and saved[0]["name"]
    assert app.call("GET", "/api/change")[1]["chosen"] == before


def test_week_history_and_progress_as_the_web_shows_them(app, store):
    app.sign_in()
    week = app.call("GET", "/api/week")[1]
    assert week["title"] == "This week" and len(week["days"]) == 7
    assert week["tiles"][0][1] == "core"
    assert app.call("GET", "/api/history")[1] == {"sessions": []}
    session = app.call("POST", "/api/start", {})[1]
    item = next(each for each in session["items"] if each["kind"] != "cardio")
    load, amount = item["sets"][0]
    app.call("POST", "/api/events", {"session": session["id"], "events": [
        {"cid": "history-set-1", "type": "set", "item": item["key"], "n": 0, "load": load,
         "amount": amount, "at": 0},
        {"cid": "history-finish", "type": "finish"}]})
    listed = app.call("GET", "/api/history")[1]["sessions"]
    assert len(listed) == 1 and listed[0]["minutes"] >= 1
    past = app.call("GET", f"/api/history/{listed[0]['id']}")[1]
    assert past["title"] == session["title"] and past["rows"][0]["amount"]
    assert any(day["state"] == "done" for day in app.call("GET", "/api/week")[1]["days"])
    shown = app.call("GET", "/api/progress")[1]
    assert shown["lines"][0]["key"] == item["key"] and len(shown["weeks"]) > 1
    assert app.call("POST", f"/api/history/{listed[0]['id']}/delete", {})[0] == 200
    assert app.call("GET", "/api/history")[1] == {"sessions": []}


def test_adjust_changes_todays_weights_and_reps(app, store):
    app.sign_in()
    given = app.call("GET", "/api/adjust")[1]
    lift = given["lifts"][0]
    heavier = next(load for load in lift["loads"] if load > lift["now"])
    assert app.call("POST", "/api/adjust", {"minutes": given["minutes"], "reps": 10,
                                            "loads": {lift["key"]: heavier}})[0] == 200
    assert store.person("al")["reps"] == 10
    again = app.call("GET", "/api/adjust")[1]
    assert next(each for each in again["lifts"] if each["key"] == lift["key"])["now"] == heavier


def test_a_guide_for_the_app(app):
    app.sign_in()
    status, guide = app.call("GET", "/api/how/goblet-squat")
    assert status == 200 and guide["name"] == "Goblet squat" and guide["how"]["steps"]
    assert app.call("GET", "/api/how/nothing")[0] == 404


def test_an_exercise_added_to_a_generated_today(app, store):
    app.sign_in()
    kinds = app.call("GET", "/api/add")[1]["kinds"]
    core = next(kind for kind in kinds if kind["key"] == "core")
    plank = next(each for each in core["exercises"] if each["key"] == "plank")
    assert plank["name"] == "Plank" and "cardio" not in [kind["key"] for kind in kinds]
    assert app.call("POST", "/api/add", {"key": "plank"})[0] == 409  # the coach's: none
    app.call("POST", "/api/create", {"focus": "upper", "minutes": 30})
    assert app.call("POST", "/api/add", {"key": "plank"})[0] == 200
    assert store.picked_order("al", dt.date.today())["extra"] == ["plank"]


def test_mixes_made_renamed_changed_and_deleted_from_the_app(app, store):
    app.sign_in()
    assert app.call("GET", "/api/mixes")[1]["mixes"] == []
    assert app.call("POST", "/api/mixes", {"name": ""})[0] == 400
    number = app.call("POST", "/api/mixes", {"name": "Gym"})[1]["id"]
    shown = app.call("POST", f"/api/mixes/{number}", {"name": "Morning"})[1]
    assert shown["name"] == "Morning" and set(shown["stages"]) >= {"all", "lifting"}
    mix = store.mix("al", number)
    mix["stages"]["lifting"] = [{"name": "Loud", "uri": "spotify:playlist:1"}]
    store.save_mix("al", mix)
    status, shown = app.call("POST", f"/api/mixes/{number}/lifting",
                             {"drop": "spotify:playlist:1"})
    assert status == 200 and shown["stages"]["lifting"] == []
    assert app.call("POST", f"/api/mixes/{number}/delete", {})[0] == 200
    assert app.call("GET", "/api/mixes")[1]["mixes"] == []


def test_saved_by_a_name_of_ones_own_a_class_too(app, store):
    app.sign_in()
    key = app.call("GET", "/api/change")[1]["create"]["classes"][0][0]
    app.call("POST", "/api/pick", {"class": key, "minutes": 30})
    assert app.call("POST", "/api/save", {"name": "  My   ride "})[0] == 200
    assert store.workouts("al")[0]["name"] == "My ride"
    app.call("POST", "/api/create", {"focus": "upper", "minutes": 30})
    app.call("POST", "/api/start", {})  # saved during the workout, as from its finish
    assert app.call("POST", "/api/save", {"name": "Arms day"})[0] == 200
    assert "Arms day" in [each["name"] for each in store.workouts("al")]


def test_create_says_what_each_class_takes(app):
    app.sign_in()
    create = app.call("GET", "/api/change")[1]["create"]
    info = {each["key"]: each for each in create["class_info"]}
    assert info["tempo"]["mixed"] is False and info["tempo"]["chooses"] is False
    assert info["row-strength"]["mixed"] and info["row-strength"]["chooses"]
    assert info["thirty-thirty"]["kind"] == "intervals"
    assert info["tabata"]["machines"] == ["bike"]  # the test's: it has a bike and treadmill
    assert all(each["minutes"] > 0 for each in info.values())  # "As written (30 min)"


def test_a_saved_workout_is_deleted_from_the_app(app, other, store):
    app.sign_in()
    app.call("POST", "/api/create", {"focus": "upper", "minutes": 30})
    app.call("POST", "/api/save", {"name": "Mine"})
    number = store.workouts("al")[0]["id"]
    assert app.call("POST", f"/api/saved/{number + 1}/delete", {})[0] == 404
    assert app.call("POST", f"/api/saved/{number}/delete", {})[0] == 200
    assert store.workouts("al") == []


def test_generate_again_makes_a_fresh_one(app, store):
    app.sign_in()
    assert app.call("POST", "/api/another", {})[0] == 409  # the coach's: nothing to remake
    app.call("POST", "/api/create", {"focus": "full", "minutes": 30})
    turn = store.picked_order("al", dt.date.today())["turn"]
    assert app.call("POST", "/api/another", {})[0] == 200
    assert store.picked_order("al", dt.date.today())["turn"] == turn + 1


def test_equipment_keeps_each_ones_make(app, store):
    app.sign_in()
    sent = {"equipment": ["dumbbells", "treadmill", "rower"],
            "makes": {"treadmill": "  Echelon ", "rower": "Concept2 RowErg", "bike": "Gone"}}
    status, saved = app.call("POST", "/api/settings/equipment", sent)
    assert status == 200
    assert saved["values"]["makes"] == {"treadmill": "Echelon", "rower": "Concept2 RowErg"}
    app.call("POST", "/api/settings/equipment", {"equipment": ["dumbbells", "rower"]})
    assert store.person("al")["makes"] == {"rower": "Concept2 RowErg"}  # kept, unless sent
    names = dict(app.call("GET", "/api/settings")[1]["choices"]["equipment"])
    assert names["rower"] == "Rowing machine" and names["bike"] == "Exercise bike"


def test_a_class_is_made_on_the_machine_chosen(app):
    app.sign_in()
    assert app.call("POST", "/api/pick", {"class": "tempo", "cardio": ["bike"]})[0] == 200
    today = app.call("GET", "/api/today")[1]
    assert today["plan"]["title"] == "Tempo ride"


def test_week_names_a_class_picked_for_today(app):
    """Week names a class on Today by its title."""
    app.sign_in()
    app.call("POST", "/api/pick", {"class": "tempo", "cardio": ["bike"]})
    status, week = app.call("GET", "/api/week")
    assert status == 200 and "Tempo ride" in str(week)


def a_finished_workout_with_readings(app, store) -> int:
    session = app.call("POST", "/api/start", {})[1]["id"]
    item = json.loads(store.rows("SELECT plan FROM session WHERE id = ?", session)[0]["plan"]
                      )["items"][0]["key"]
    store.apply_event("al", session, {"cid": f"s{session}", "type": "set", "item": item, "n": 0,
                                      "load": 0, "amount": 8, "incline": 0})
    for at in (0, 10, 20):
        store.run("INSERT INTO heart VALUES (?, ?, 140)", session, 1_000_000 + at)
    store.finish(session)
    return session


def test_a_workout_is_reckoned_once_set_up_and_never_again(app, store):
    app.sign_in()
    session = a_finished_workout_with_readings(app, store)
    assert app.call("GET", "/api/history")[1]["sessions"][0]["kcal"] is None  # not set up
    store.save_person("al", body_kg=80.0, born=dt.date.today().year - 40, sex="male")
    first = app.call("GET", "/api/history")[1]["sessions"][0]["kcal"]
    assert first == 5  # 20 s at Keytel's 13.7 kcal a minute
    store.save_person("al", body_kg=120.0)
    assert app.call("GET", "/api/history")[1]["sessions"][0]["kcal"] == first
    past = app.call("GET", f"/api/history/{session}")[1]
    assert ["≈ 5", "kcal"] in past["tiles"]


def test_progress_has_each_weeks_calories_apart(app, store):
    app.sign_in()
    store.save_person("al", body_kg=80.0, born=dt.date.today().year - 40, sex="male")
    a_finished_workout_with_readings(app, store)
    weeks = app.call("GET", "/api/progress")[1]["weeks"]
    assert weeks[-1]["cardio_kcal"] + weeks[-1]["lifting_kcal"] == 5
    assert weeks[0]["cardio_kcal"] is None and weeks[0]["lifting_kcal"] is None


def test_the_week_says_its_calories_and_each_days(app, store):
    app.sign_in()
    store.save_person("al", body_kg=80.0, born=dt.date.today().year - 40, sex="male")
    a_finished_workout_with_readings(app, store)
    week = app.call("GET", "/api/week")[1]
    assert ["≈ 5", "kcal"] in week["tiles"]
    assert [day["kcal"] for day in week["days"] if day["kcal"] is not None] == [5]


def test_today_says_todays_calories_alone(app, store):
    app.sign_in()
    assert app.call("GET", "/api/today")[1]["today_kcal"] is None
    store.save_person("al", body_kg=80.0, born=dt.date.today().year - 40, sex="male")
    yesterday = a_finished_workout_with_readings(app, store)
    store.run("UPDATE session SET started = started - 86400 WHERE id = ?", yesterday)
    assert app.call("GET", "/api/today")[1]["today_kcal"] is None
    a_finished_workout_with_readings(app, store)
    assert app.call("GET", "/api/today")[1]["today_kcal"] == 5


def test_a_week_without_calories_has_no_tile_for_them(app, store):
    app.sign_in()
    a_finished_workout_with_readings(app, store)  # weight, year born and sex not set
    assert all(tile[1] != "kcal" for tile in app.call("GET", "/api/week")[1]["tiles"])


def test_a_class_lists_the_pauses_between_its_parts_but_not_getting_ready(app):
    from reps.coach.routines import ROUTINES

    app.sign_in()
    mixed = next(key for key, routine in ROUTINES.items() if not routine.get("one_machine"))
    assert app.call("POST", "/api/pick", {"class": mixed, "minutes": 30})[0] == 200
    parts = app.call("GET", "/api/today")[1]["parts"]
    assert parts[0]["kind"] != "change"
    pauses = [part for part in parts if part["kind"] == "change"]
    assert pauses and all(part["name"] == "Next up" and not part["under"] for part in pauses)


def test_the_builder_saves_a_new_workout_and_picks_it_for_today_when_asked(app, store):
    app.sign_in()
    status, opened = app.call("GET", "/api/builder/new")
    assert status == 200 and opened["blocks"] == [] and opened["id"] is None
    groups = {group["title"]: group["items"] for group in opened["offered"]["groups"]}
    cardio = {each["key"] for each in groups["Cardio"]}
    assert "bike" in cardio and "rower" not in cardio  # only what they have
    blocks = [{"kind": "exercise", "key": "goblet-squat", "sets": 3, "reps": 0},
              {"kind": "machine", "key": "bike", "minutes": 10, "style": "30-30", "level": 0}]
    status, sized = app.call("POST", "/api/builder/minutes", {"blocks": blocks})
    assert status == 200 and sized["minutes"] > 10
    assert app.call("POST", "/api/builder/save", {"blocks": blocks, "name": " "})[0] == 400
    status, saved = app.call("POST", "/api/builder/save",
                             {"blocks": blocks, "name": "Squat and spin", "today": True})
    assert status == 200
    workout = store.workout("al", saved["id"])
    assert workout["name"] == "Squat and spin"
    assert workout["parts"] == [{"exercise": "goblet-squat", "sets": 3},
                                {"machine": "bike", "seconds": 600, "style": "30-30"}]
    assert app.call("GET", "/api/change")[1]["chosen"] == f"workout-{saved['id']}"


def test_the_builder_changes_a_saved_workout_keeping_what_it_cannot_open(app, store):
    app.sign_in()
    number = store.add_workout("al", "Mixed")
    paced = {"machine": "bike", "name": "Climb", "parts": [
        {"repeat": 3, "parts": [{"pace": "hard", "seconds": 60},
                                {"pace": "easy", "seconds": 60}]}]}
    store.save_workout("al", store.workout("al", number) | {"parts": [
        {"exercise": ["goblet-squat", "split-squat"], "sets": 2, "name": "Legs"}, paced]})
    opened = app.call("GET", f"/api/builder/{number}")[1]
    first, second = opened["blocks"]
    assert (first["kind"], first["key"], first["carried"]) == ("exercise", "goblet-squat",
                                                               {"name": "Legs"})
    assert (second["kind"], second["keep"], second["name"]) == ("kept", 1, "Climb")
    moved = [second, first | {"sets": 4}]
    status, _ = app.call("POST", "/api/builder/save",
                         {"id": number, "name": "Mixed", "blocks": moved})
    assert status == 200
    assert store.workout("al", number)["parts"] == [
        paced, {"exercise": "goblet-squat", "sets": 4, "name": "Legs"}]
    assert store.workouts("al")[0]["id"] == number and len(store.workouts("al")) == 1


HIKE = {"machine": "treadmill", "name": "Hike", "parts": [
    {"pace": "easy", "seconds": 300, "speed": 3.0, "incline": 2, "name": "Warm up"},
    {"pace": "very hard", "seconds": 240, "speed": 3.4, "incline": 12, "name": "Peak"},
]}


def test_the_builder_opens_a_machines_steps_and_saves_them_changed(app, store):
    app.sign_in()
    number = store.add_workout("al", "Hike")
    store.save_workout("al", store.workout("al", number) | {"parts": [HIKE]})
    opened = app.call("GET", f"/api/builder/{number}")[1]
    (block,) = opened["blocks"]
    assert (block["kind"], block["key"], block["carried"]) == ("steps", "treadmill",
                                                               {"name": "Hike"})
    assert block["steps"] == HIKE["parts"]
    assert opened["offered"]["steps"]["seconds"]["treadmill"][0] == 30
    climbed = block["steps"] + [{"pace": "hard", "seconds": 180, "speed": 3.3, "incline": 10}]
    status, _ = app.call("POST", "/api/builder/save",
                         {"id": number, "name": "Hike", "blocks": [block | {"steps": climbed}]})
    assert status == 200
    assert store.workout("al", number)["parts"] == [HIKE | {"parts": climbed}]


def test_a_saved_workout_is_renamed_and_keeps_its_parts(app, store):
    app.sign_in()
    number = store.add_workout("al", "Hike")
    store.save_workout("al", store.workout("al", number) | {"parts": [HIKE]})
    assert app.call("POST", f"/api/saved/{number}/rename", {"name": "  "})[0] == 400
    assert app.call("POST", "/api/saved/999/rename", {"name": "Climb"})[0] == 404
    status, said = app.call("POST", f"/api/saved/{number}/rename",
                            {"name": "  Hill   climb, thirty minutes long "})
    assert status == 200 and said["name"] == "Hill climb, thirty minut"
    assert store.workout("al", number)["name"] == said["name"]
    assert store.workout("al", number)["parts"] == [HIKE]


def test_steps_sent_back_without_their_steps_stay_as_saved(app, store):
    app.sign_in()
    number = store.add_workout("al", "Hike")
    store.save_workout("al", store.workout("al", number) | {"parts": [HIKE]})
    (block,) = app.call("GET", f"/api/builder/{number}")[1]["blocks"]
    del block["steps"]
    status, _ = app.call("POST", "/api/builder/save",
                         {"id": number, "name": "Hike", "blocks": [block]})
    assert status == 200 and store.workout("al", number)["parts"] == [HIKE]


@pytest.mark.parametrize("blocks", [
    [],
    [{"kind": "exercise", "key": "not-an-exercise", "sets": 3}],
    [{"kind": "kept", "keep": 5}],
    [{"kind": "steps", "key": "treadmill", "steps": []}],
    [{"kind": "steps", "key": "circuit", "steps": [{"pace": "easy", "seconds": 60}]}],
    [{"kind": "steps", "key": "rower", "steps": [{"pace": "sprint", "seconds": 60}]}],
    [{"kind": "steps", "key": "bike", "steps": [{"pace": "hard", "seconds": 600}] * 7}],
    [{"kind": "steps", "key": "bike", "steps": [{"pace": "hard", "seconds": 60}] * 21}],
    [{"kind": "exercise", "key": "goblet-squat", "sets": 3}] * 11,
])
def test_the_builder_refuses_what_cannot_be_built(app, blocks):
    app.sign_in()
    status, said = app.call("POST", "/api/builder/save", {"blocks": blocks, "name": "No"})
    assert status == 400 and said["error"]


@pytest.mark.parametrize("today", ["coach", "saved", "generated"])
@pytest.mark.parametrize("usual", [0, 10])
@pytest.mark.parametrize("own", [0, 12])
def test_adjust_changes_the_weights_of_todays_workout(app, store, today, usual, own):
    app.sign_in()
    store.save_person("al", reps=usual)
    if today == "saved":
        blocks = [{"kind": "exercise", "key": "goblet-squat", "sets": 3}]
        app.call("POST", "/api/builder/save", {"blocks": blocks, "name": "Squats", "today": True})
    elif today == "generated":
        app.call("POST", "/api/create", {"focus": "lower", "minutes": 30})
    shown = app.call("GET", "/api/today")[1]
    given = app.call("GET", f"/api/adjust?minutes={shown['plan']['minutes']}")[1]
    lift = given["lifts"][0]
    heavier = next(load for load in lift["loads"] if load > lift["now"])
    reps = own if today != "coach" else given["reps"]
    assert app.call("POST", "/api/adjust", {"minutes": given["minutes"], "reps": reps,
                                            "loads": {lift["key"]: heavier}})[0] == 200
    after = app.call("GET", "/api/today")[1]
    item = next(each for each in after["plan"]["items"] if each["key"] == lift["key"])
    assert item["sets"][0][0] == heavier


@pytest.mark.parametrize("parts", [
    [{"rounds": 3, "rest": 60, "parts": [{"exercise": "floor-press", "reps": 10},
                                         {"exercise": "bent-row", "reps": 10}]},
     {"machine": "bike", "seconds": 600}],
    [{"exercise": "floor-press", "reps": 12}],
    [{"exercise": "floor-press", "sets": 3, "reps": 15}],
])
def test_adjust_changes_a_weight_whose_part_asks_its_own_reps(app, store, parts):
    app.sign_in()
    number = store.add_workout("al", "Upper body spin")
    store.save_workout("al", store.workout("al", number) | {"parts": parts})
    store.pick_workout("al", number)
    shown = app.call("GET", "/api/today")[1]
    given = app.call("GET", f"/api/adjust?minutes={shown['plan']['minutes']}")[1]
    lift = next(each for each in given["lifts"] if each["key"] == "floor-press")
    heavier = next(load for load in lift["loads"] if load > lift["now"])
    assert app.call("POST", "/api/adjust", {"minutes": given["minutes"], "reps": given["reps"],
                                            "loads": {"floor-press": heavier}})[0] == 200
    after = app.call("GET", "/api/today")[1]
    item = next(each for each in after["plan"]["items"] if each["key"] == "floor-press")
    assert item["sets"][0][0] == heavier
