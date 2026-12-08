import datetime as dt
import http.client
import json
import ssl
import threading
import time

import pytest

from reps.config import Config
from reps.store import STALE_SECONDS, week_number
from reps.web.server import Server


def cid(number):
    return f"test-{number:08d}"


def started(client):
    client.api("/api/start", {"minutes": 45})
    return json.loads(client.get("/api/session")[1])


def log_everything(client, session, rir=2):
    events = []
    for item in session["items"]:
        for n, (load, amount) in enumerate(item["sets"]):
            events.append({"cid": cid(len(events)), "type": "set", "item": item["key"],
                           "n": n, "load": load, "amount": amount})
        if item["kind"] != "cardio":
            events.append({"cid": cid(len(events)), "type": "rir", "item": item["key"],
                           "value": rir})
    events.append({"cid": cid(len(events)), "type": "finish"})
    return client.api("/api/events", {"session": session["id"], "events": events})


# Sign-in ---------------------------------------------------------------------


def test_the_web_is_retired_and_the_api_asks_for_sign_in(client):
    for path in ("/", "/week", "/history", "/me", "/export.json"):
        assert "the iPhone app now" in client.get(path)[1]
    assert client.get("/api/session")[0].status == 401


def test_a_wrong_password_is_refused_and_five_lock_out(client):
    for _ in range(5):
        assert client.sign_in(password="wrong")[0].status == 403
    assert client.sign_in()[0].status == 429


def test_only_listed_people_sign_in(client):
    assert client.sign_in("root")[0].status == 403


def test_the_accounts_own_name_signs_the_person_in(client, store):
    assert client.sign_in("bo-web")[0].status == 200
    assert store.rows("SELECT person FROM login")[0]["person"] == "bo"


def test_only_the_tokens_hash_is_stored(client, store):
    client.sign_in()
    assert store.rows("SELECT token FROM login")[0]["token"] != client.cookies["__Host-reps"]


def test_other_hosts_and_sites_are_refused(client):
    assert client.get("/", Host="homehub:8090")[0].status == 421
    client.set_up()
    for origin in ("https://evil.example", "null"):
        response, _ = client.send("POST", "/api/start", "{}", {"Origin": origin})
        assert response.status == 403


def test_pages_carry_the_content_policy(client):
    response, _ = client.get("/")
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]


# Setup -----------------------------------------------------------------------


# Sessions --------------------------------------------------------------------


def test_the_same_events_sent_twice_count_once(client, store):
    client.set_up()
    session = started(client)
    log_everything(client, session)
    before = len(store.logged(session["id"]))
    log_everything(client, session)
    assert len(store.logged(session["id"])) == before


def test_the_next_session_builds_on_the_last(client, store):
    client.set_up(equipment=("dumbbells",))
    session = started(client)
    log_everything(client, session, rir=2)
    history = store.history("al")
    press = next(item for item in session["items"] if item["key"] == "floor-press")
    assert history["floor-press"][0].sets == tuple(tuple(each) for each in press["sets"])
    assert history["floor-press"][0].rir == 2


def test_undo_takes_a_set_back(client, store):
    client.set_up()
    session = started(client)
    item = session["items"][0]
    made = {"cid": cid(1), "type": "set", "item": item["key"], "n": 0, "load": 10, "amount": 8}
    gone = {"cid": cid(2), "type": "unset", "item": item["key"], "target": cid(1)}
    client.api("/api/events", {"session": session["id"], "events": [made]})
    assert len(store.logged(session["id"])) == 1
    client.api("/api/events", {"session": session["id"], "events": [gone]})
    assert store.logged(session["id"]) == []


@pytest.mark.parametrize(("done", "undone", "field", "value", "after"),
                         [("skip", "unskip", "skipped", 1, 0), ("rir", "unrir", "rir", 3, None)])
def test_a_skip_or_an_effort_taken_back_is_gone(client, store, done, undone, field, value, after):
    client.set_up()
    session = started(client)
    key = session["items"][0]["key"]
    given = {"cid": cid(1), "type": done, "item": key, "value": value}
    taken = {"cid": cid(2), "type": undone, "item": key}
    client.api("/api/events", {"session": session["id"], "events": [given]})
    assert store.states(session["id"])[key][field] == value
    client.api("/api/events", {"session": session["id"], "events": [taken]})
    assert store.states(session["id"])[key][field] == after


def test_swap_changes_one_exercise(client):
    client.set_up()
    session = started(client)
    key = session["items"][0]["key"]
    status, answer = client.api("/api/swap", {"session": session["id"], "item": key})
    assert status == 200
    assert answer["items"][0]["key"] != key
    assert answer["items"][1:] == session["items"][1:]


@pytest.mark.parametrize(
    "event",
    [{"cid": "short", "type": "finish"}, {"cid": cid(1), "type": "set", "item": "nonsense"},
     {"cid": cid(1), "type": "dance", "item": None}, {"type": "finish"}],
)
def test_bad_events_are_refused(client, event):
    client.set_up()
    session = started(client)
    event = event | {"item": session["items"][0]["key"]} if "item" in event and not event[
        "item"] else event
    assert client.api("/api/events", {"session": session["id"], "events": [event]})[0] == 400


def test_a_load_the_dumbbells_cannot_make_is_refused(client):
    client.set_up()
    session = started(client)
    event = {"cid": cid(1), "type": "set", "item": session["items"][0]["key"], "n": 0,
             "load": 27, "amount": 8}
    assert client.api("/api/events", {"session": session["id"], "events": [event]})[0] == 400


def test_a_session_left_open_is_closed(client, store):
    client.set_up()
    session = started(client)
    store.run("UPDATE session SET started = ?", time.time() - STALE_SECONDS - 60)
    assert client.get("/api/session")[0].status == 404
    assert store.session("al", session["id"]) is None


def test_a_discarded_sessions_number_is_never_reused(client):
    client.set_up()
    first = started(client)
    client.api("/api/discard", {"session": first["id"]})
    assert started(client)["id"] > first["id"]


def test_weeks_turn_over_on_monday():
    sunday = dt.date(2026, 11, 29)
    assert week_number(sunday) + 1 == week_number(sunday + dt.timedelta(days=1))
    assert week_number(sunday) == week_number(sunday - dt.timedelta(days=6))


def test_the_backup_can_be_read_back(client, store, tmp_path):
    client.set_up()
    log_everything(client, started(client))
    copy = type(store)(store.backup(tmp_path / "backups"))
    assert len(copy.finished("al")) == 1
    assert copy.history("al") == store.history("al")


def test_plain_http_on_the_https_port_is_sent_to_https(tmp_path):
    config = Config(host="reps", port=0, bind="127.0.0.1", state_dir=tmp_path, tls_dir=None)
    server = Server(config, ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    for host, where in (("reps", "https://reps/"), ("reps:8090", "https://reps:8090/"),
                        ("evil.example", "https://reps/")):
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        connection.request("GET", "/", headers={"Host": host})
        response = connection.getresponse()
        assert (response.status, response.headers["Location"]) == (301, where)
        connection.close()
    server.shutdown()
    server.server_close()


