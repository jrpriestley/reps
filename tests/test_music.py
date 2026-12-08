import json
import time

import pytest

from reps import conductor as module
from reps.coach.stages import playlist_for, stage_of
from reps.conductor import OPEN_SPOTIFY, REFUSED, Conductor
from reps.spotify import FailedError, NoDeviceError, RefusedError, Spotify

EASY, FAST, OTHER = ({"uri": f"spotify:playlist:{name}", "name": name}
                     for name in ("easy", "fast", "other"))
MIX = {"all": [EASY], "flatout": [FAST]}


def item(key, kind="load", sets=2):
    return {"key": key, "kind": kind, "sets": [[10, 8]] * sets}


SESSION = [item("squat"), item("rower", "cardio", 1), item("finisher-bike", "cardio", 1)]


@pytest.mark.parametrize(
    ("sets", "states", "stage"),
    [({}, {}, "warmup"),
     ({"squat": 1}, {}, "lifting"),
     ({"squat": 2}, {}, "lifting"),  # effort not answered yet
     ({"squat": 2}, {"squat": {"rir": 2}}, "steady"),
     ({}, {"squat": {"skipped": 1}}, "steady"),
     ({"squat": 2, "rower": 1}, {"squat": {"rir": 2}}, "flatout"),
     ({"squat": 2, "rower": 1, "finisher-bike": 1}, {"squat": {"rir": 2}}, "cooldown"),
     ({"squat": 2, "rower": 1, "finisher-bike": 1}, {"squat": {"rir": 0}}, "cooldown")],
)
def test_the_stage_follows_the_session(sets, states, stage):
    assert stage_of(SESSION, sets, states) == stage


def test_a_second_rower_block_and_a_circuit():
    assert stage_of([item("rower#2", "cardio", 1)], {}, {}) == "steady"
    assert stage_of([item("circuit", "cardio", 1)], {}, {}) == "flatout"


def test_a_stage_takes_its_own_playlist_else_the_whole_sessions_in_turn():
    assert playlist_for(MIX, "flatout", 0) == FAST
    assert playlist_for(MIX, "lifting", 0) == EASY
    assert playlist_for({"flatout": [FAST]}, "lifting", 0) is None
    turns = [playlist_for({"all": [EASY, OTHER]}, "steady", turn) for turn in range(3)]
    assert turns == [EASY, OTHER, EASY]


class FakeSpotify:
    def __init__(self):
        self.played, self.trouble, self.active = [], None, True

    def play(self, _person, uri, device=""):
        if self.trouble:
            raise self.trouble
        if not device and not self.active:
            raise NoDeviceError
        self.played.append(uri.split(":")[-1] + (f"@{device}" if device else ""))


@pytest.fixture
def scene(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(module.time, "time", lambda: now[0])
    spotify = FakeSpotify()
    leader = Conductor(spotify)

    def follow(stage, playing=True, session=1, mix=MIX, device="", on=""):
        wanted = playlist_for(mix, stage, session)
        return leader.follow("al", session, stage, wanted, playing, device, on)

    return follow, spotify, now


def test_it_starts_and_changes_with_the_stage_only(scene):
    follow, spotify, _now = scene
    for stage in ("warmup", "warmup", "lifting", "lifting", "flatout", "flatout", "cooldown"):
        follow(stage)
    assert spotify.played == ["easy", "fast", "easy"]  # lifting shares warm-up's playlist


def test_a_single_playlist_starts_once(scene):
    follow, spotify, _now = scene
    for stage in ("warmup", "lifting", "flatout", "cooldown"):
        follow(stage, mix={"all": [EASY]})
    assert spotify.played == ["easy"]


def test_a_playlist_already_playing_is_not_started_over(scene):
    follow, spotify, now = scene
    spotify.trouble = NoDeviceError()  # the phone's Spotify still waking
    follow("warmup", playing=False)
    spotify.trouble = None
    now[0] += module.DEVICE_RETRY_SECONDS  # the phone's app has started it meanwhile
    assert follow("warmup", on=EASY["uri"]) == ""
    follow("lifting", on=EASY["uri"])
    assert spotify.played == []
    follow("flatout", on=EASY["uri"])  # a stage wanting another playlist still changes it
    assert spotify.played == ["fast"]


def test_music_they_stopped_stays_stopped_until_they_resume(scene):
    follow, spotify, _now = scene
    follow("lifting")
    follow("flatout", playing=False)
    assert spotify.played == ["easy"]
    follow("flatout", playing=True)
    assert spotify.played == ["easy", "fast"]


def test_with_nothing_open_it_says_so_and_tries_again(scene):
    follow, spotify, now = scene
    spotify.trouble = NoDeviceError()
    assert follow("warmup", playing=False) == OPEN_SPOTIFY
    spotify.trouble = None
    assert follow("warmup", playing=False) == OPEN_SPOTIFY  # not asked again yet
    now[0] += module.DEVICE_RETRY_SECONDS
    assert follow("warmup", playing=False) == "" and spotify.played == ["easy"]


def test_music_starts_on_the_chosen_device_then_stays_where_they_have_it(scene):
    follow, spotify, _now = scene
    follow("warmup", playing=False, device="Gym")
    follow("flatout", device="Gym")
    spotify.active = False
    follow("cooldown", device="Gym")
    assert spotify.played == ["easy@Gym", "fast", "easy@Gym"]


def test_a_chosen_device_that_is_missing_is_named_and_nothing_plays_elsewhere(scene):
    follow, spotify, _now = scene
    spotify.trouble = NoDeviceError()
    assert follow("warmup", device="Gym") == "Spotify can't see Gym"
    assert spotify.played == []


def test_a_failure_is_quiet_and_tried_again(scene):
    follow, spotify, now = scene
    spotify.trouble = FailedError()
    assert follow("warmup") == ""
    spotify.trouble = None
    now[0] += module.DEVICE_RETRY_SECONDS
    follow("warmup")
    assert spotify.played == ["easy"]


def test_a_refusal_is_said_and_not_repeated(scene):
    follow, spotify, _now = scene
    spotify.trouble = RefusedError()
    assert follow("warmup") == REFUSED
    spotify.trouble = None
    follow("warmup")
    assert spotify.played == []


def test_a_new_session_starts_afresh(scene):
    follow, spotify, _now = scene
    follow("warmup")
    follow("warmup", playing=False, session=2)
    assert spotify.played == ["easy", "easy"]


# Spotify's side --------------------------------------------------------------


def service(answers, sent):
    def send(request):
        sent.append((request.get_method(), request.full_url, request.data))
        if "api/token" in request.full_url:
            return 200, b'{"access_token": "a", "expires_in": 3600}', {}
        return answers.pop(0)

    return Spotify("client", "https://reps/x", lambda _who: "r", lambda _who, _token: None, send)


@pytest.mark.parametrize(
    ("status", "error"),
    [(204, None), (404, NoDeviceError), (403, RefusedError), (429, FailedError),
     (500, FailedError)],
)
def test_starting_a_playlist(status, error):
    sent = []
    spotify = service([(status, b"", {})], sent)
    if error:
        with pytest.raises(error):
            spotify.play("al", EASY["uri"])
    else:
        spotify.play("al", EASY["uri"])
    method, url, data = sent[-1]
    assert (method, url) == ("PUT", "https://api.spotify.com/v1/me/player/play")
    assert json.loads(data) == {"context_uri": EASY["uri"]}


def test_playlists_come_in_pages_and_odd_ones_are_left_out():
    first = {"items": [{**EASY}, None, {"uri": "spotify:album:1", "name": "x"}], "next": "more"}
    last = {"items": [{**FAST, "name": ""}], "next": None}
    sent = []
    spotify = service([(200, json.dumps(each).encode(), {}) for each in (first, last)], sent)
    assert spotify.playlists("al") == [EASY, {**FAST, "name": "Untitled"}]
    spotify.playlists("al")
    assert len(sent) == 3  # a token and two pages, then from memory


def test_devices_leave_out_those_it_may_not_control():
    body = {"devices": [
        {"id": "1", "name": "Gym", "is_active": True, "is_restricted": False},
        {"id": "2", "name": "Car", "is_restricted": True},
        {"id": None, "name": "Ghost", "is_restricted": False},
    ]}
    spotify = service([(200, json.dumps(body).encode(), {})], [])
    assert spotify.devices("al") == [{"id": "1", "name": "Gym", "active": True}]


def test_playing_on_a_device_finds_its_id_by_name():
    body = json.dumps({"devices": [{"id": "a b", "name": "Gym"}]}).encode()
    sent = []
    service([(200, body, {}), (204, b"", {})], sent).play("al", EASY["uri"], "Gym")
    assert sent[-1][1] == "https://api.spotify.com/v1/me/player/play?device_id=a+b"
    with pytest.raises(NoDeviceError):
        service([(200, body, {})], []).play("al", EASY["uri"], "Kitchen")


def test_a_link_made_before_the_permission_is_refused():
    with pytest.raises(RefusedError):
        service([(403, b"{}", {})], []).devices("al")


LINK = "https://open.spotify.com/playlist/37i9dQZF1FwPcjAujYI8WH?si=abc"
NAMED = "spotify:playlist:37i9dQZF1FwPcjAujYI8WH"


@pytest.mark.parametrize(
    "link", [LINK, NAMED, f"  {LINK}", LINK.replace(".com/", ".com/intl-fr/")]
)
def test_a_pasted_link_opens_a_playlist_the_list_leaves_out(link):
    sent = []
    body = json.dumps({"name": "Most Played", "uri": NAMED}).encode()
    spotify = service([(200, body, {})], sent)
    assert spotify.playlist("al", link) == {"uri": NAMED, "name": "Most Played"}
    assert sent[-1][1].startswith("https://api.spotify.com/v1/playlists/37i9dQZF1FwPcjAujYI8WH?")


@pytest.mark.parametrize(
    "link",
    ["", "hello", "https://evil.example/playlist/37i9dQZF1FwPcjAujYI8WH",
     "https://open.spotify.com/track/37i9dQZF1FwPcjAujYI8WH",
     "https://open.spotify.com/playlist/../me", "spotify:playlist:short"],
)
def test_other_links_are_never_asked_about(link):
    sent = []
    assert service([], sent).playlist("al", link) is None and sent == []


@pytest.mark.parametrize("status", [403, 404, 429, 500])
def test_a_playlist_spotify_will_not_open(status):
    assert service([(status, b"{}", {})], []).playlist("al", LINK) is None


# Through the pages -----------------------------------------------------------


@pytest.fixture
def app(server, monkeypatch):
    app = server.RequestHandlerClass.app
    app.spotify.client_id = "client"
    app.store.save_spotify_token("al", "token")
    app.store.save_spotify_token("bo", "token")
    many = [EASY, FAST, OTHER] + [{"uri": f"spotify:playlist:{n}", "name": f"List {n}"}
                                  for n in range(10)]
    app.played = []
    monkeypatch.setattr(app.spotify, "playlists", lambda _who: many)
    monkeypatch.setattr(app.spotify, "song", lambda _who: None)
    monkeypatch.setattr(
        app.spotify, "play", lambda who, uri, device="": app.played.append((who, uri))
    )
    return app


def built(client, name="Gym"):
    """A mix made in the app: a whole-session playlist, and a flat-out one."""
    number = client.api("/api/mixes", {"name": name})[1]["id"]
    client.api(f"/api/mixes/{number}/all", {"add": EASY["uri"]})
    client.api(f"/api/mixes/{number}/flatout", {"add": FAST["uri"]})
    return f"/music/{number}"


# The widget -------------------------------------------------------------------


@pytest.fixture
def player(app, monkeypatch):
    """A pretend player: what is on, and the commands it was given."""
    app.song, app.commands, app.settled = None, [], []
    monkeypatch.setattr(app.spotify, "song", lambda _who: app.song)
    monkeypatch.setattr(app.spotify, "move", lambda _who, name: app.commands.append(f"to {name}"))
    monkeypatch.setattr(app.spotify, "settle", lambda _who, _before: app.settled.append(_before))
    monkeypatch.setattr(app.spotify, "following", lambda _who, _song: None)
    monkeypatch.setattr(app.spotify, "seek", lambda _who, by: app.commands.append(f"seek {by}"))
    for name in ("pause", "resume", "skip", "previous"):
        monkeypatch.setattr(app.spotify, name, lambda _who, name=name: app.commands.append(name))
    return app


def press(client, action, **more):
    return client.api("/api/music", {"action": action, **more})


def song(playing):
    return {"title": "Song", "by": "One", "link": "https://open.spotify.com/track/1", "art": "",
            "playing": playing}


def test_only_a_changed_song_is_waited_for(client, player):
    client.set_up()
    player.song = song(True)
    for action in ("toggle", "back", "forward"):
        press(client, action)
    assert player.settled == []
    press(client, "next")
    press(client, "previous")
    assert player.settled == [player.song, player.song]


def test_back_and_forward(client, player):
    client.set_up()
    player.song = song(True)
    press(client, "back")
    press(client, "forward")
    press(client, "previous")
    assert player.commands == ["seek -15", "seek 15", "previous"] and player.played == []


def test_play_pause_and_next(client, player):
    client.set_up()
    player.song = song(True)
    press(client, "toggle")
    player.song = song(False)
    press(client, "toggle")
    press(client, "next")
    assert player.commands == ["pause", "resume", "skip"] and player.played == []


def test_play_with_nothing_on_starts_the_mix(client, player):
    client.set_up()
    number = int(built(client).split("/")[-1])
    press(client, "mix", mix=number)
    press(client, "toggle")
    assert player.played == [("al", EASY["uri"])] * 2 and player.commands == []


def test_a_mix_that_is_not_theirs_is_ignored(client, other, player):
    client.set_up("al")
    number = int(built(client).split("/")[-1])
    other.set_up("bo")
    assert press(other, "mix", mix=number)[1]["mix"] is None


@pytest.mark.parametrize(
    ("trouble", "note"),
    [(NoDeviceError, OPEN_SPOTIFY), (RefusedError, "Spotify won't do that just now"),
     (FailedError, "Spotify didn't answer")],
)
def test_the_widget_says_what_went_wrong(client, player, monkeypatch, trouble, note):
    client.set_up()

    def fail(_who):
        raise trouble

    monkeypatch.setattr(player.spotify, "skip", fail)
    assert press(client, "next")[1]["note"] == note


def test_a_phone_spotify_cant_see_says_so_and_start_tries_again(client, player, monkeypatch):
    client.set_up()
    number = int(built(client).split("/")[-1])
    press(client, "mix", mix=number)
    played = list(player.played)

    def unseen(_who, _uri, _device=""):
        raise NoDeviceError

    found = player.spotify.play
    monkeypatch.setattr(player.spotify, "play", unseen)
    answer = press(client, "toggle")[1]
    assert answer["unseen"] is True and answer["note"] == OPEN_SPOTIFY
    monkeypatch.setattr(player.spotify, "play", found)  # the app opened: the phone shows
    answer = press(client, "start")[1]  # back from opening Spotify on the phone
    assert answer["unseen"] is False and player.played[len(played):] == [("al", EASY["uri"])]


@pytest.mark.parametrize("sent", [{"action": "dance"}, {}, {"action": "mix", "mix": "x"}])
def test_odd_controls_are_refused(client, player, sent):
    client.set_up()
    assert client.api("/api/music", sent)[0] == 400


def test_the_widget_needs_sign_in_and_its_own_site(client, player):
    assert client.api("/api/music", {"action": "next"})[0] == 401
    client.set_up()
    body = json.dumps({"action": "next"})
    response, _ = client.send("POST", "/api/music", body, {"Origin": "https://evil.example"})
    assert response.status == 403 and player.commands == []


def test_moving_finds_the_device_and_leaves_an_active_one_alone():
    def listing(active):
        return json.dumps({"devices": [{"id": "7", "name": "Gym", "is_active": active}]}).encode()

    sent = []
    service([(200, listing(False), {}), (204, b"", {})], sent).move("al", "Gym")
    assert sent[-1][:2] == ("PUT", "https://api.spotify.com/v1/me/player")
    assert json.loads(sent[-1][2]) == {"device_ids": ["7"]}
    sent = []
    service([(200, listing(True), {})], sent).move("al", "Gym")
    assert len(sent) == 2


def test_the_app_is_told_what_to_wake_spotify_with(client, player):
    """The app wakes Spotify on the phone itself (App Remote) with the playlist wanted."""
    client.set_up()
    number = int(built(client).split("/")[-1])
    press(client, "mix", mix=number)
    music = json.loads(client.get("/api/music")[1])
    assert music["client_id"] and music["wanted"]["uri"].startswith("spotify:playlist:")


@pytest.fixture
def workout(client, player, monkeypatch):
    """A workout under way with music playing; the pretend token says Spotify is linked."""
    monkeypatch.setattr(player, "later", lambda work: work())  # at once, to be seen
    monkeypatch.setattr(player.store, "spotify_token", lambda _who: "token")
    client.set_up()
    client.api("/api/start", {})
    player.song = {"title": "Song", "by": "Band", "art": "", "playing": True, "length": 200,
                   "at": 10}
    return json.loads(client.get("/api/session")[1])["id"]


def moved(client, session, kind, at, cid):
    return client.api("/api/events", {"session": session, "events": [
        {"cid": f"music-{cid:04}", "type": kind, "at": at}]})


def test_music_pauses_and_resumes_with_the_workout(client, player, workout):
    """Music pauses with the workout and plays again as it resumes."""
    moved(client, workout, "pause", time.time(), 1)
    assert player.commands == ["pause"]
    player.song = player.song | {"playing": False}
    moved(client, workout, "resume", time.time(), 2)
    assert player.commands == ["pause", "resume"]


def test_resume_plays_only_what_a_pause_stopped(client, player, workout):
    player.song = player.song | {"playing": False}
    moved(client, workout, "pause", time.time(), 1)
    moved(client, workout, "resume", time.time(), 2)
    assert player.commands == []  # nothing was playing: nothing is started


def test_a_pause_sent_late_leaves_the_music_alone(client, player, workout):
    moved(client, workout, "pause", time.time() - 3600, 1)  # the phone was offline
    assert player.commands == []


def test_finishing_or_discarding_stops_the_music(client, player, workout):
    client.api("/api/discard", {"session": workout})
    assert player.commands == ["pause"]


def test_a_paused_workout_doesnt_start_its_music_again(client, player, workout, monkeypatch):
    played = []
    monkeypatch.setattr(player.conductor, "follow", lambda *args: played.append(args) or "")
    moved(client, workout, "pause", time.time(), 1)
    client.get("/api/music")
    assert played == []


def test_a_pause_sent_again_leaves_the_music_alone(client, player, workout):
    """The phone sends an event again when unsure it arrived: only the first moves the music."""
    pause = {"cid": "music-0001", "type": "pause", "at": time.time()}
    client.api("/api/events", {"session": workout, "events": [pause]})
    moved(client, workout, "resume", time.time(), 2)
    player.commands.clear()
    client.api("/api/events", {"session": workout, "events": [pause]})  # sent again
    assert player.commands == []
