"""The HTTPS server: the app's JSON API, sign-in, Spotify linking, fonts and photos."""

import datetime as dt
import hmac
import html
import http.server
import json
import math
import re
import secrets
import socket
import sqlite3
import ssl
import sys
import threading
import time
import urllib.parse
from collections.abc import Callable
from dataclasses import asdict, replace

from reps import describe
from reps.coach import custom, energy, pace, progress, routines, shorthand, stages, timeline
from reps.coach.generate import (
    CLASS,
    FOCUSES,
    Order,
    as_parts,
    classes,
    generate,
    machines,
    offered,
)
from reps.coach.generate import LEAST_MINUTES as ORDER_LEAST
from reps.coach.generate import MOST_MINUTES as ORDER_MOST
from reps.coach.intervals import LEVELS, is_levelled
from reps.coach.plan import (
    CORE_SESSIONS,
    GOALS,
    LEAST_MINUTES,
    MOST_MINUTES,
    REPS,
    Profile,
    Session,
    next_session,
    swap,
)
from reps.conductor import Conductor, is_unseen, unseen
from reps.config import Config, heart_key
from reps.guides import Guide, guide_for
from reps.gym import DIAL_LOADS, KG_PER_LB
from reps.library import EQUIPMENT, EXERCISES, LIBRARIES, MAKE_LENGTH, PATTERNS
from reps.spotify import (
    ARTWORK_HOST,
    FailedError,
    NoDeviceError,
    RefusedError,
    Spotify,
    UnlinkedError,
)
from reps.store import Store, local_day, week_number, week_start
from reps.web import app_api, builder, shown
from reps.web.auth import Lockout, Shadow
from reps.web.heart import LEAST_BPM, MOST_BPM, Heart

COOKIE = "__Host-reps"
THEME_COOKIE = "reps_theme"
HISTORY_COOKIE = "reps_history"
TODAY_COOKIE = "reps_today"  # Today's plan shown as a list or timed
TODAY_VIEWS = ("list", "timed")
ADD_BY_COOKIE = "reps_add_by"
HISTORY_VIEWS = ("calendar", "list", "progress")
MAX_BODY = 64 * 1024
LATER = "/me/describe"  # described to keep, or to have now
DESCRIBE_PATHS = ("/describe", LATER)
SEEKS = {"back": -15, "forward": 15}  # seconds
MOST_TALK = 12
MOST_PROMPTS = 50
MOST_OWN = 60  # exercises a person made
MOST_ASKED = 30  # descriptions sent to Claude, per person and day
TLS_HANDSHAKE = b"\x16"
# TrueType, named, as CoreText needs
EMBER_FILE = re.compile(r"ember-(?:display-)?\d{3}\.(?:woff2|ttf)")
SPOTIFY_LOGO = re.compile(r"spotify-(?:black|white)\.png")  # their files, on homehub only
PHOTO_FILE = re.compile(r"photos/[A-Za-z0-9_-]+/\d\.jpg")  # free-exercise-db's
SCAN_REFRESH_SECONDS = 4

CONTENT_POLICY = (
    f"default-src 'self'; img-src 'self' https://{ARTWORK_HOST}; "
    "object-src 'none'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'"
)


class App:
    """What every request shares."""

    def __init__(self, config: Config) -> None:
        self.config = config
        self.store = Store(config.database)
        self.shadow = Shadow(config.shadow_file, config.users)
        self.lockout = Lockout()
        self.heart = Heart()
        self.heart_key = heart_key()
        self.spotify = Spotify(
            config.spotify_client,
            f"https://{config.host}/spotify/callback",
            self.store.spotify_token,
            self.store.save_spotify_token,
        )
        self.conductor = Conductor(self.spotify)
        self.asked: dict[tuple[str, dt.date], int] = {}
        self.asked_lock = threading.Lock()
        self.hushed: set[str] = set()  # those whose music a workout's pause stopped
        # Runs what may wait on Spotify, without holding up the answer (a test runs it at once).
        self.later: Callable[[Callable[[], None]], None] = lambda work: threading.Thread(
            target=work, daemon=True).start()

    def workout_moved(self, person: str, kind: str, at: float | None = None) -> None:
        """Pause the music as a workout pauses, finishes or is thrown away; play it again as
        it resumes, if a pause stopped it In the background: Spotify takes its time. An
        event sent late (the phone was offline) leaves the music as it is now."""
        if not self.spotify.client_id or not self.store.spotify_token(person):
            return
        if at is not None and abs(time.time() - at) > MUSIC_FOLLOWS_SECONDS:
            return

        def move() -> None:
            if kind == "resume":
                if person in self.hushed:
                    self.hushed.discard(person)
                    self.trying(person, lambda: self.spotify.resume(person))
                return
            song = self.spotify.song(person)
            if song and song["playing"]:
                if self.trying(person, lambda: self.spotify.pause(person)) == "" and \
                        kind == "pause":
                    self.hushed.add(person)

        self.later(move)

    def usual_minutes(self, person: str, today: dt.date) -> int:
        setup = self.store.person(person)
        return setup["day_minutes"].get(str(today.weekday())) or setup["minutes"]

    def plan(self, person: str, minutes: int, today: dt.date) -> Session:
        done = self.store.done_since(person, week_start(today))
        counted = sum(row["kind"] != "extra" for row in done)
        history = self.store.history(person)
        profile = self.store.profile(person, minutes)
        return next_session(profile, counted, week_number(today), history, today)

    def music(self, person: str) -> dict:
        """Return the music widget's state, having moved a session's music on if it is time to."""
        store = self.store
        linked = bool(store.spotify_token(person)) and bool(self.spotify.client_id)
        song, note = self.spotify.song(person), ""
        if song:
            song = song | {"at": round(self.spotify.played(person, song), 1)}
        setup, session = store.person(person), store.active(person)
        mix = store.mix(person, session["mix"] if session else setup["mix"])
        wanted = None
        if linked and session and session["paused_at"] is None:  # paused: the music waits
            moment, wanted = self.cue(session, mix)
            playing = bool(song and song["playing"])
            if wanted or mix:
                note = self.conductor.follow(
                    person, session["id"], moment, wanted, playing, setup["speaker"],
                    on=song.get("context", "") if song else "",
                )
        mixes = [{"id": each["id"], "name": each["name"]} for each in store.mixes(person)]
        shown = {"id": mix["id"], "name": mix["name"]} if mix else None
        after = self.spotify.following(person, song) if linked else None
        soon = self.spotify.ends_in(person) if linked else None
        if not wanted and mix:  # before a workout: the mix's, to start with
            wanted = stages.any_playlist(mix["stages"], int(time.time() // 3600))
        return {"linked": linked, "song": song, "note": note, "mix": shown, "mixes": mixes,
                "next": after, "soon": soon, "unseen": is_unseen(note),
                # For the app to wake Spotify on the phone itself: reps's Spotify app ID
                # (public) and the playlist wanted now.
                "client_id": self.spotify.client_id if linked else "",
                "wanted": {"uri": wanted["uri"], "name": wanted.get("name", "")}
                if wanted else None}

    def cue(self, session: sqlite3.Row, mix: dict | None) -> tuple[str, dict | None]:
        """Return the moment a session is at for music, and its playlist: the block's own first."""
        sets: dict[str, int] = {}
        for row in self.store.logged(session["id"]):
            sets[row["item"]] = sets.get(row["item"], 0) + 1
        items = json.loads(session["plan"])["items"]
        states = self.store.states(session["id"])
        now = stages.current_item(items, sets, states)
        stage = stages.stage_of(items, sets, states)
        if now and now.get("music"):
            return f"{stage} {now['music']['uri']}", now["music"]
        return stage, stages.playlist_for(mix["stages"], stage, session["id"]) if mix else None

    def control_music(self, person: str, action: str, number: object) -> str:
        """Do what a button on the widget asks; return what to tell the person, or ''."""
        if action == "mix":
            return self.use_mix(person, None if number is None else int(number))
        if action == "next":
            return self.changing(person, lambda: self.spotify.skip(person))
        if action == "previous":
            return self.changing(person, lambda: self.spotify.previous(person))
        if action in SEEKS:
            return self.trying(person, lambda: self.spotify.seek(person, SEEKS[action]))
        if action == "toggle":
            return self.trying(person, lambda: self.toggle_music(person))
        if action == "start":  # again, with Spotify just opened on the phone
            return self.trying(person, lambda: self.start_music(person))
        raise ValueError("action")

    def changing(self, person: str, command: Callable[[], None]) -> str:
        """Run a command that changes the song, and wait a moment to be able to show it."""
        before = self.spotify.song(person)
        note = self.trying(person, command)
        if not note:
            self.spotify.settle(person, before)
        return note

    def trying(self, person: str, command: Callable[[], None]) -> str:
        """Run a Spotify command; return what went wrong in words, or ''."""
        try:
            command()
        except NoDeviceError:
            return unseen(self.store.person(person)["speaker"])
        except RefusedError:
            return "Spotify won't do that just now"
        except (FailedError, UnlinkedError):
            return "Spotify didn't answer"
        return ""

    def use_mix(self, person: str, number: int | None) -> str:
        """Choose a mix and start it, or (None) leave the music to the person."""
        if number is not None and self.store.mix(person, number) is None:
            return ""
        self.store.use_mix(person, number)
        if number is None:
            return ""
        return self.trying(person, lambda: self.start_music(person))

    def use_speaker(self, person: str, name: str) -> str:
        """Choose where music starts, and move what is playing there now."""
        self.store.save_person(person, speaker=name)
        song = self.spotify.song(person)
        if not name or not song or not song["playing"]:
            return ""
        return self.trying(person, lambda: self.spotify.move(person, name))

    def toggle_music(self, person: str) -> None:
        song = self.spotify.song(person)
        if song and song["playing"]:
            self.spotify.pause(person)
            return
        try:
            if not song:
                raise NoDeviceError
            self.spotify.resume(person)
        except NoDeviceError:
            self.start_music(person)

    def start_music(self, person: str) -> None:
        """Start the mix on the chosen device; with no mix, just what was playing."""
        setup, session = self.store.person(person), self.store.active(person)
        mix = self.store.mix(person, session["mix"] if session else setup["mix"])
        if session and (mix or self.cue(session, None)[1]):
            self.conductor.restart(person)  # it starts the stage's playlist as the widget asks
            return
        wanted = stages.any_playlist(mix["stages"], int(time.time())) if mix else None
        if wanted:
            self.spotify.play(person, wanted["uri"], setup["speaker"])
        else:
            self.spotify.resume(person)

    def ask_claude(
        self, person: str, profile: Profile, words: str, workout: dict | None = None
    ) -> dict:
        """Ask for a workout, so many times a day: each costs a little."""
        today = dt.date.today()
        with self.asked_lock:
            asked = self.asked.get((person, today), 0)
            if asked >= MOST_ASKED:
                return {"error": "That's enough for today. Build or generate one instead."}
            self.asked = {(person, today): asked + 1} | {
                key: count for key, count in self.asked.items()
                if key[1] == today and key[0] != person
            }
        try:
            return describe.ask(
                self.config.describe_socket, describe.request_for(profile, words, workout)
            )
        except describe.NotSetUpError:
            return {"error": "Describing isn't available now. Short ones still work: "
                             "rower 15, deadlift or curl 3x."}

    def generated(self, person: str, order: Order, today: dt.date) -> Session:
        profile = self.store.profile(person, order.minutes)
        return generate(profile, order, self.store.history(person), today)

    def today_plan(
        self, person: str, today: dt.date, minutes: int
    ) -> tuple[Session, dict | None, dict | None]:
        """Return today's plan, and the saved workout or the order it came from, if either."""
        order = self.store.picked_order(person, today)
        pick = None if order else self.store.picked(person, today)
        plan = self.custom(person, pick, today) if pick else None
        if order:
            plan = self.generated(person, Order.read(order), today)
        if plan is None or not plan.items:  # nothing picked, or nothing in it can be done now
            order, pick, plan = None, None, self.plan(person, minutes, today)
        return plan, pick, order

    def custom(self, person: str, workout: dict, today: dt.date) -> Session:
        profile = self.store.profile(person, self.usual_minutes(person, today))
        counts = bool(workout["counts"])
        history = self.store.history(person)
        profile = replace(profile, reps=workout["reps"] or profile.reps)
        return custom.build(
            profile, workout["name"], workout["parts"], counts, history, today,
            bool(workout["circuit"]),
        )


def player_style(view: str, style: str) -> str:
    """Return how a session plays: Timed if Today showed it timed; from the list, the person's
    own way unless that is Timed, when Guided."""
    if view == "timed":
        return "timed"
    if view == "list" and style == "timed":
        return "guided"
    return style


def clamp_minutes(value: str, usual: int) -> int:
    try:
        minutes = round(int(value) / 5) * 5
    except ValueError:
        return usual
    return max(LEAST_MINUTES, min(MOST_MINUTES, minutes))


class Handler(http.server.BaseHTTPRequestHandler):
    app: App
    server_version = "reps"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 60

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 (stdlib name)
        path = getattr(self, "path", "")
        asked_often = path.startswith(("/feed/", "/api/heart", "/api/music"))
        holds_a_code = path.startswith("/spotify/callback")
        if not asked_often and not holds_a_code:
            sys.stderr.write(f"{self.client_address[0]} {format % args}\n")

    # Requests ---------------------------------------------------------------

    def cookie(self, name: str) -> str | None:
        for part in self.headers.get("Cookie", "").split(";"):
            key, _, value = part.strip().partition("=")
            if key == name:
                return value
        return None

    def known_host(self) -> bool:
        """Refuse other names: homehub's share cookies with its other services."""
        host = urllib.parse.urlsplit(f"//{self.headers.get('Host', '')}").hostname
        return host == self.app.config.host

    def bearer(self) -> str | None:
        """Return the app's token, sent as ``Authorization: Bearer``, or None."""
        given = self.headers.get("Authorization", "")
        return given.removeprefix("Bearer ").strip() if given.startswith("Bearer ") else None

    def signed_in(self) -> str | None:
        """Return who is asking: the app's token, or the cookie its Spotify linking view sends."""
        token = self.bearer()
        person = self.app.store.login_person(token if token is not None else self.cookie(COOKIE))
        return person if person in self.app.config.users else None

    def from_app(self, path: str) -> bool:
        """Whether a request is the app's, which a browser can't forge from another site: a
        token it would never attach, or JSON, which it would have to ask leave to send."""
        if not path.startswith("/api/"):
            return False
        json_sent = self.headers.get("Content-Type", "").startswith("application/json")
        return self.bearer() is not None or (path == "/api/login" and json_sent)

    def same_origin(self) -> bool:
        origin = urllib.parse.urlsplit(self.headers.get("Origin", ""))
        return origin.netloc == self.headers.get("Host", "")

    def body(self) -> bytes | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if not 0 <= length <= MAX_BODY:
            self.close_connection = True
            return None
        return self.rfile.read(length)

    # Responses --------------------------------------------------------------

    def send(
        self,
        status: int,
        data: bytes = b"",
        content_type: str = "",
        headers: dict[str, str] | None = None,
        cache: str = "no-store",
    ) -> None:
        self.send_response(status)
        if content_type:
            self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", CONTENT_POLICY)
        self.send_header("Referrer-Policy", "same-origin")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)


    def send_json(self, data: object, status: int = 200) -> None:
        self.send(status, json.dumps(data).encode(), "application/json")

    def redirect(self, where: str, cookie: str = "") -> None:
        headers = {"Location": where}
        if cookie:
            headers["Set-Cookie"] = cookie
        self.send(303, headers=headers)

    def missing(self) -> None:
        self.send_json({"error": "There's nothing here."}, 404)

    # Routes -----------------------------------------------------------------

    def notice(self, words: str, status: int = 200, back: bool = False) -> None:
        """A page of words: what a browser gets, and how Spotify linking ends if it fails.

        It has its own background in light and dark, so it reads in the app's web view either
        way. Back is a link to "/", which the app's web view takes as home.
        """
        link = '<p><a href="/">Back to reps</a>' if back else ""
        text = ("<!doctype html><meta charset=utf-8><meta name=viewport content="
                '"width=device-width,initial-scale=1">'
                '<meta name=color-scheme content="light dark"><title>reps</title><style>'
                "body{font:17px system-ui;margin:0;padding:2rem;min-height:100vh;"
                "background:#f4f4f0;color:#10201d}h1,a{color:#00796b}a{font-weight:700}"
                "@media(prefers-color-scheme:dark){body{background:#0e1514;color:#e8efed}"
                "h1,a{color:#3ccbb5}}</style>"
                f"<h1>reps</h1><p>{html.escape(words)}</p>{link}")
        self.send(status, text.encode(), "text/html; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802 (stdlib name)
        if not self.known_host():
            self.notice(f"Use https://{self.app.config.host}.", 421)
            return
        url = urllib.parse.urlsplit(self.path)
        query = {key: values[0] for key, values in urllib.parse.parse_qs(url.query).items()}
        if self.send_public(url.path):
            return
        if url.path.startswith("/feed/"):
            self.feed(url.path, None)
            return
        person = self.signed_in()
        if person is None:
            if url.path.startswith("/api/"):
                self.send_json({"error": "signed out"}, 401)
            else:
                self.notice(RETIRED)
            return
        setup = self.app.store.person(person)
        if not setup["ready"] and url.path.startswith("/api/") and url.path != "/api/me":
            self.send_json({"error": "set up first", "setup": True}, 409)
            return
        self.get_page(person, setup, url.path, query)

    do_HEAD = do_GET  # noqa: N815 (stdlib name)

    def send_public(self, path: str) -> bool:
        """What needs no sign-in: Ember and Spotify's logo (the app fetches both before signing
        in, and keeps them; neither is ever in a repo or the app)."""
        month = "max-age=2592000"
        name = path.lstrip("/")
        if EMBER_FILE.fullmatch(name) and (self.app.config.ember_dir / name).is_file():
            font = (self.app.config.ember_dir / name).read_bytes()
            self.send(200, font, f"font/{name.rsplit('.', 1)[1]}", cache=month)
        elif SPOTIFY_LOGO.fullmatch(name) and (self.app.config.spotify_dir / name).is_file():
            logo = (self.app.config.spotify_dir / name).read_bytes()
            self.send(200, logo, "image/png", cache=month)
        else:
            return False
        return True

    def get_page(self, person: str, setup: dict, path: str, query: dict[str, str]) -> None:
        """The app's reads."""
        store, today = self.app.store, dt.date.today()
        if path == "/api/session":
            self.send_session(person)
        elif path == "/api/me":
            self.send_json(app_api.me(person, setup))
        elif path == "/api/week":
            store.reckon(person)
            done = store.done_since(person, week_start(today))
            pick = store.picked(person, today)
            order = store.picked_order(person, today)
            if order:  # what Today says it is: a class by its name, else its focus
                made = Order.read(order)
                pick = {"name": routines.title(made.routine, list(made.cardio))
                        if made.focus == CLASS else FOCUSES[made.focus]}
            self.send_json(shown.week_shown(setup, done, today, pick))
        elif path == "/api/history":
            store.reckon(person)
            self.send_json({"sessions": [shown.session_shown(row)
                                         for row in store.finished(person)]})
        elif path.startswith("/api/history/"):
            store.reckon(person)
            found = self.own_session(person, path.removeprefix("/api/history/"))
            if found is None or found["ended"] is None:
                self.send_json({"error": "no such workout"}, 404)
            else:
                self.send_json(shown.past_shown(store, found))
        elif path == "/api/progress":
            done = store.history(person)
            store.reckon(person)
            burned = energy.by_week(
                [(local_day(row["started"]), row["kcal_cardio"], row["kcal_lifting"])
                 for row in store.finished(person)], today, progress.WEEKS)
            self.send_json(app_api.progress(progress.by_week(done, today), progress.lines(done),
                                            burned))
        elif path == "/api/adjust":
            self.send_json(self.adjust_offered(person, query.get("minutes", "")))
        elif path.startswith("/api/how/"):
            key = path.removeprefix("/api/how/").removeprefix("finisher-")
            guide = guide_for(key)
            if guide is None:
                self.send_json({"error": "no guide"}, 404)
            else:
                name = EXERCISES[key].name if key in EXERCISES else custom.CARDIO.get(key, key)
                # Empty link and source: an app built before guides lost their links reads them.
                how = guide.as_dict(self.photos(guide)) | {"link": "", "source": ""}
                self.send_json({"name": name, "how": how})
        elif path == "/api/devices":
            try:
                found = [each["name"] for each in self.app.spotify.devices(person)]
            except (FailedError, RefusedError, UnlinkedError):
                found = []
            self.send_json({"devices": found, "chosen": setup["speaker"],
                            "linked": bool(store.spotify_token(person))})
        elif path.startswith("/api/builder/"):
            self.builder_opened(person, path.removeprefix("/api/builder/"))
        elif path == "/api/add":
            profile = store.profile(person, LEAST_MINUTES)
            kinds = []
            for kind in shown.MOVEMENTS:
                keys = custom.choices(profile, kind) if kind != "cardio" else []
                if keys:
                    kinds.append({"key": kind, "label": shown.CATEGORIES[kind],
                                  "exercises": [{"key": key, "name": EXERCISES[key].name,
                                                 "icon": shown.icon_of(key),
                                                 "tone": shown.tone_of(key),
                                                 "listed": bool(EXERCISES[key].listed)}
                                                for key in keys if key in EXERCISES]})
            self.send_json({"kinds": kinds})
        elif path == "/api/mixes":
            usual = setup["mix"] if store.mix(person, setup["mix"]) else None
            self.send_json(app_api.mixes(store.mixes(person), usual,
                                         bool(store.spotify_token(person))))
        elif path == "/api/playlists":
            try:
                found = self.app.spotify.playlists(person)
            except (FailedError, RefusedError, UnlinkedError):
                found = []
            self.send_json({"playlists": [{"name": each["name"], "uri": each["uri"]}
                                          for each in found]})
        elif path == "/api/change":
            self.api_change(person)
        elif path == "/api/settings":
            self.send_json(app_api.settings(setup, store.top_bpm(person)))
        elif path == "/api/today":
            self.api_today(person, setup, query)
        elif path == "/api/heart":
            self.app.heart.mark_here(person)
            bpm = self.app.heart.now(person)
            unsure = bpm is None and self.app.heart.unsure(person)
            self.send_json({"set": bool(setup["heart_name"]), "bpm": bpm, "unsure": unsure})
        elif path == "/api/music":
            self.send_json(self.app.music(person))
        elif PHOTO_FILE.fullmatch(path.lstrip("/")) and (
                self.app.config.state_dir / path.lstrip("/")).is_file():
            photo = (self.app.config.state_dir / path.lstrip("/")).read_bytes()
            self.send(200, photo, "image/jpeg", cache="max-age=2592000")
        elif path in ("/spotify/link", "/spotify/callback"):
            self.get_spotify(person, path, query)
        elif path == "/export.json":
            data = json.dumps(store.export(person), indent=1).encode()
            name = {"Content-Disposition": f'attachment; filename="reps-{person}.json"'}
            self.send(200, data, "application/json", name)
        else:
            self.missing()


    def photos(self, guide: Guide) -> list[str]:
        """Return the guide's photos that are on homehub: they're fetched once, apart."""
        folder = self.app.config.state_dir / "photos"
        return [f"/photos/{each}" for each in guide.photos if (folder / each).is_file()]


    def own_session(self, person: str, number: str):
        return self.app.store.session(person, int(number)) if number.isdecimal() else None


    def send_session(self, person: str) -> None:
        store = self.app.store
        active = store.active(person)
        if active is None:
            self.send_json({"error": "no session"}, 404)
            return
        plan, setup = json.loads(active["plan"]), store.person(person)
        profile = store.profile(person, plan["minutes"])
        for item in plan["items"]:
            exercise = EXERCISES.get(item["key"])
            item["loads"] = profile.gym.loads(exercise, profile.body_kg) if exercise else ()
            item["swappable"] = exercise is not None
            item["tone"] = shown.tone_of_item(item["key"], item.get("work", 0))
            item["levels"] = LEVELS if is_levelled(item["key"]) else ()
            item["pace"] = None
            if item["kind"] == "cardio":
                load, seconds = item["sets"][0]
                asked = pace.Pace(load, item.get("incline", 0))
                item["pace"] = pace.steps(
                    item["key"], asked, profile.experience, seconds / 60, item.get("work", 0) > 0
                )
            guide = guide_for(item["key"])
            item["how"] = guide.as_dict(self.photos(guide)) if guide else None
        self.send_json({
            "id": active["id"],
            "title": plan["title"],
            "items": plan["items"],
            "sets": [dict(row) for row in store.logged(active["id"])],
            "states": store.states(active["id"]),
            "paused": active["paused_at"] is not None,
            "style": player_style(plan.get("view", ""), setup["style"]),
            "timeline": timeline.parts(plan["items"], setup["max_hr"]),
            "sounds": setup["sounds"],
            "awake": bool(setup["awake"]),
        })

    def do_POST(self) -> None:  # noqa: N802 (stdlib name)
        data = self.body()
        if data is None:
            self.send(413)
            return
        path = urllib.parse.urlsplit(self.path).path
        if path.startswith("/feed/") and self.known_host():
            self.feed(path, data)
            return
        if not self.known_host() or not (self.same_origin() or self.from_app(path)):
            self.notice("That came from another site.", 403)
            return
        if path.startswith("/api/"):
            self.post_api(path, data)
            return
        self.notice(RETIRED, 404)


    def sign_in(self, given: str, password: str) -> tuple[str, str, int]:
        """Return a new login's token, or '' with what's wrong and the status to say it with."""
        address = self.client_address[0]
        if self.app.lockout.locked(address):
            return "", "Too many tries. Wait ten minutes.", 429
        user = self.app.shadow.person(given.strip().lower())
        if not self.app.shadow.verify(user, password) or user not in self.app.config.users:
            self.app.lockout.record(address)
            return "", "That user and password don't match.", 403
        self.app.lockout.clear(address)
        token = secrets.token_urlsafe(32)
        self.app.store.add_login(token, user)
        return token, "", 200


    # The app's API ------------------------------------------------------------

    def api_today(self, person: str, setup: dict, query: dict[str, str]) -> None:
        today = dt.date.today()
        minutes = clamp_minutes(query.get("minutes", ""), self.app.usual_minutes(person, today))
        plan, pick, order = self.app.today_plan(person, today, minutes)
        self.app.store.reckon(person)
        done = self.app.store.done_since(person, week_start(today))
        burned = [kcal for row in self.app.store.done_since(person, today)
                  if (kcal := shown.kcal_of(row)) is not None]
        self.send_json(app_api.today(
            plan, pick, order, setup,
            active=self.app.store.active(person) is not None,
            counted=sum(row["kind"] != "extra" for row in done),
            today_kcal=sum(burned) if burned else None,
        ))

    def api_change(self, person: str) -> None:
        store, today = self.app.store, dt.date.today()
        profile = store.profile(person, self.app.usual_minutes(person, today))
        plan, pick, order = self.app.today_plan(person, today, profile.minutes)
        if order and order.get("focus") == CLASS:
            source, chosen = "class", f"class-{order.get('routine')}"
        elif order:
            source, chosen = "generated", "made"
        elif pick:
            source = "saved" if pick["kept"] else "described"
            chosen = f"workout-{pick['id']}" if pick["kept"] else "made"
        else:
            source, chosen = "coach", "coach"
        workouts = [(each, self.app.custom(person, each, today))
                    for each in store.workouts(person)]
        # Classes are templates, made in Create on the machine chosen: none is saved as such.
        history = store.history(person)
        lengths = {key: generate(profile, Order(focus=CLASS, routine=key, minutes=0), history,
                                 today).minutes for key in classes(profile)}
        create = app_api.create_choices(offered(profile), machines(profile), classes(profile),
                                        ORDER_LEAST, ORDER_MOST, lengths)
        self.send_json(app_api.change(plan, source, chosen, [], workouts, create))

    def api_choose(self, person: str, what: str, sent: dict) -> None:
        """Choose today's workout from the app: a saved one, a class, one made, or the coach's;
        or keep what was made (save). With `keep`, one made goes among the saved instead."""
        if sent.get("keep"):
            self.keep_new(person, what, sent)
            return
        store, today = self.app.store, dt.date.today()
        if what in ("pick", "create") and (what == "create" or sent.get("class")):
            store.pick_generated(person, self.made_order(person, what, sent).as_dict())
        elif what == "pick":
            number = sent.get("workout")
            if number is None:
                store.pick_workout(person, None)  # the coach's
            elif store.workout(person, int(number)) is None:
                raise ValueError("workout")
            else:
                store.pick_workout(person, int(number))
        elif what == "describe":
            number, problem, said = self.described(person, str(sent.get("words", "")), False)
            if problem:
                self.send_json({"error": problem}, 400)
                return
            store.pick_workout(person, number)
            self.send_json({"said": said})
            return
        elif what == "another":
            # Generate again: the same order, a fresh choice (and its extras kept).
            picked = store.picked_order(person, today)
            if picked is None or picked.get("focus") == CLASS:
                self.send_json({"error": "Only a generated workout is made again."}, 409)
                return
            made = Order.read(picked)
            store.pick_generated(person, replace(made, turn=made.turn + 1).as_dict())
        elif what == "save" and not self.app_save(person, today, str(sent.get("name", ""))):
            self.send_json({"error": "Nothing made today to keep, or no room for it."}, 409)
            return
        self.send_json({})

    def builder_opened(self, person: str, which: str) -> None:
        """Send a saved workout as the builder's blocks (``new``: none), with what it offers."""
        store, today = self.app.store, dt.date.today()
        workout = None if which == "new" else (
            store.workout(person, int(which)) if which.isdecimal() else None)
        if which != "new" and workout is None:
            self.send_json({"error": "no workout"}, 404)
            return
        parts = workout["parts"] if workout else []
        profile = store.profile(person, self.app.usual_minutes(person, today))
        self.send_json({
            "id": workout["id"] if workout else None, "name": workout["name"] if workout else "",
            "blocks": builder.blocks_of(parts),
            "minutes": self.built_minutes(person, workout, parts) if parts else 0,
            "offered": builder.offered(profile),
        })

    def builder_sent(self, person: str, what: str, sent: dict) -> None:
        """The builder's blocks: how long they take (``minutes``), or kept (``save``)."""
        store = self.app.store
        number = sent.get("id")
        workout = store.workout(person, number) if isinstance(number, int) else None
        if number is not None and workout is None:
            self.send_json({"error": "That workout is gone."}, 404)
            return
        try:
            parts = builder.parts_from(sent.get("blocks"), workout["parts"] if workout else [])
        except (ValueError, KeyError, TypeError) as problem:
            said = str(problem)
            self.send_json({"error": said if said.endswith(".") else "That can't be built."}, 400)
            return
        if what == "minutes":
            self.send_json({"minutes": self.built_minutes(person, workout, parts)})
            return
        name = " ".join(str(sent.get("name", "")).split())[:shown.NAME_LENGTH]
        if not name:
            self.send_json({"error": "Give it a name."}, 400)
            return
        if workout is None:
            if len(store.workouts(person)) >= shown.MOST_WORKOUTS:
                self.send_json({"error": "You have as many saved workouts as fit. "
                                         "Delete one first."}, 409)
                return
            workout = store.workout(person, store.add_workout(person, name))
        store.save_workout(person, workout | {"name": name, "parts": parts})
        if sent.get("today"):
            store.pick_workout(person, workout["id"])
        self.send_json({"id": workout["id"]})

    def built_minutes(self, person: str, workout: dict | None, parts: list[dict]) -> int:
        """Return how long parts take as a saved workout plays them."""
        shape = workout or {"name": "", "counts": 1, "reps": 0, "circuit": 0}
        return self.app.custom(person, shape | {"parts": parts}, dt.date.today()).minutes

    def made_order(self, person: str, what: str, sent: dict) -> Order:
        """The order for a class picked, or a workout created: checked against the person."""
        if what == "pick":
            profile = self.app.store.profile(
                person, self.app.usual_minutes(person, dt.date.today()))
            given = {"focus": CLASS, "routine": str(sent["class"]),
                     "minutes": sent.get("minutes", 0), "effort": sent.get("effort", "normal"),
                     "area": sent.get("area", "full"), "cardio": sent.get("cardio", [])}
            order = Order.read(given)
            if order.routine not in classes(profile):
                raise ValueError("class")
            return order
        fields = {key: sent[key] for key in ("focus", "minutes", "effort", "format",
                                             "machine", "style", "reps") if key in sent}
        return replace(Order.read(fields), turn=0, seed=secrets.randbelow(1 << 30))

    def keep_new(self, person: str, what: str, sent: dict) -> None:
        """Make a workout straight into the saved ones (from Workouts), leaving today as it is."""
        store = self.app.store
        if len(store.workouts(person)) >= shown.MOST_WORKOUTS:
            self.send_json({"error": "You have as many saved workouts as fit. Delete one first."},
                           409)
            return
        if what == "describe":
            number, problem, said = self.described(person, str(sent.get("words", "")), True)
            if problem:
                self.send_json({"error": problem}, 400)
                return
            self.send_json({"said": said, "workout": number})
            return
        if what not in ("pick", "create") or (what == "pick" and not sent.get("class")):
            raise ValueError("keep")
        order = self.made_order(person, what, sent)
        number = self.keep_order(person, order, dt.date.today(), "")
        self.send_json({"workout": number})

    def keep_order(self, person: str, made: Order, today: dt.date, called: str) -> int:
        """Save what an order makes among the workouts, by the name given or its own."""
        store = self.app.store
        plan = self.app.generated(person, made, today)
        name = " ".join((called or plan.title).split())[:shown.NAME_LENGTH]
        number = store.add_workout(person, name)
        parts = as_parts(plan, custom.MOST_BLOCKS)
        kept = {"parts": parts, "reps": made.reps, "circuit": int(made.format == "timed")}
        store.save_workout(person, store.workout(person, number) | kept)
        return number

    def app_save(self, person: str, today: dt.date, called: str = "") -> bool:
        """Keep today's made workout among the saved ones, by the name given: generated, a
        class, or described. Also during the workout, and from its finish."""
        store = self.app.store
        if len(store.workouts(person)) >= shown.MOST_WORKOUTS:
            return False
        called = " ".join(called.split())[:shown.NAME_LENGTH]
        picked, order = store.picked(person, today), store.picked_order(person, today)
        if picked and not picked["kept"]:
            store.keep_workout(person, picked["id"])
            if called:
                store.save_workout(person, store.workout(person, picked["id"]) | {"name": called})
            return True
        if not order:
            return False
        made = Order.read(order)
        plan_title = self.app.generated(person, made, today).title
        number = self.keep_order(
            person, made, today, called or f"{plan_title} {today:%-d %b}"[:shown.NAME_LENGTH])
        store.pick_workout(person, number)
        return True

    def api_setup(self, person: str, sent: dict) -> None:
        """A new person's first settings: goals, equipment, time, days, experience; ready."""
        store = self.app.store
        setup = store.person(person)
        form = app_api.as_form("coach", sent)
        fields: dict[str, object] = {}
        problems = []
        for step in shown.FIRST_STEPS:
            found, problem = read_setup(step, form, setup)
            fields |= found
            if problem:
                problems.append(problem)
        if problems:
            self.send_json({"error": " ".join(problems)}, 400)
            return
        store.save_person(person, **fields, ready=1)
        self.send_json(app_api.settings(store.person(person), 0))

    def api_save_settings(self, person: str, area: str, sent: dict) -> None:
        """Save an area's settings from the app: all, or none if any is wrong."""
        store = self.app.store
        setup = store.person(person)
        form = app_api.as_form(area, sent)
        fields: dict[str, object] = {}
        problems = []
        for step in app_api.AREAS[area]:
            found, problem = read_setup(step, form, setup)
            fields |= found
            if problem:
                problems.append(problem)
        if problems:
            self.send_json({"error": " ".join(problems)}, 400)
            return
        store.save_person(person, **fields)
        self.send_json(app_api.settings(store.person(person), store.top_bpm(person)))

    def api_start(self, person: str, sent: dict) -> None:
        """Start what Today shows, for each kind of plan."""
        store, today = self.app.store, dt.date.today()
        if store.active(person) is None:
            minutes = clamp_minutes(str(sent.get("minutes", "")),
                                    self.app.usual_minutes(person, today))
            plan, pick, order = self.app.today_plan(person, today, minutes)
            view = str(sent.get("view", ""))
            view = view if view in TODAY_VIEWS else ""
            style = str(sent.get("style", ""))
            if style in shown.STYLES:  # chosen on Today: played so, and the usual from now
                store.save_person(person, style=style)
                view = "timed" if style == "timed" else "list"
            counts = bool(sent.get("counts", True))
            if pick:
                pick["counts"] = int(counts)
                store.save_workout(person, pick)
                plan = self.app.custom(person, pick, today)
                store.start(person, plan, store.mix_for(person, pick), view)
            else:
                if order:
                    plan = replace(plan, kind="core" if counts else "extra")
                store.start(person, plan, store.mix_for(person), view)
        self.send_session(person)


    # Saved workouts -----------------------------------------------------------


    def addable(self, person: str) -> set[str]:
        profile = self.app.store.profile(person, LEAST_MINUTES)
        return {key for kind in shown.MOVEMENTS for key in custom.choices(profile, kind)
                if kind != "cardio"}


    def adjust_offered(self, person: str, asked: str) -> dict:
        """Return what Adjust offers: each lift's weight now and its choices, and the reps."""
        store, today = self.app.store, dt.date.today()
        minutes = clamp_minutes(asked, self.app.usual_minutes(person, today))
        plan, pick, order = self.app.today_plan(person, today, minutes)
        profile = store.profile(person, minutes)
        lifts = {}  # once each, though a plan may have one twice
        for item in plan.items:
            exercise = EXERCISES.get(custom.base_key(item.key))
            if exercise and exercise.kind == "load" and exercise.key not in lifts:
                lifts[exercise.key] = {
                    "key": exercise.key, "name": exercise.name, "now": item.sets[0][0],
                    "loads": profile.gym.loads(exercise, profile.body_kg),
                }
        coachs = f"Coach's choice ({app_api.coach_reps(list(profile.goals))})"
        if pick or order:
            reps = pick["reps"] if pick else Order.read(order).reps
            usual = f"{profile.reps} (my usual)" if profile.reps else coachs
        else:
            reps, usual = profile.reps, coachs
        whose = "this workout's" if pick or order else "your usual, from now on"
        return {"minutes": minutes, "lifts": list(lifts.values()), "reps": reps, "usual": usual,
                "whose": whose, "choices": sorted({*REPS, reps} - {0})}


    def adjusted(self, person: str, form: dict[str, list[str]]) -> None:
        """Keep the weights changed for next time too, and the reps where they belong."""
        store, today = self.app.store, dt.date.today()
        usual = self.app.usual_minutes(person, today)
        minutes = clamp_minutes(form.get("minutes", [""])[0], usual)
        _plan, pick, order = self.app.today_plan(person, today, minutes)
        reps = read_reps(form)
        if pick:
            store.save_workout(person, pick | {"reps": reps})
        elif order:
            store.pick_generated(person, replace(Order.read(order), reps=reps).as_dict())
        else:
            store.save_person(person, reps=reps)
        profile = store.profile(person, minutes)
        for key, values in form.items():
            exercise = EXERCISES.get(key.removeprefix("load-"))
            if not key.startswith("load-") or exercise is None or exercise.kind != "load":
                continue
            offered = profile.gym.loads(exercise, profile.body_kg)
            load = next((each for each in offered if f"{each:g}" == values[0]), None)
            was = form.get(f"was-{exercise.key}", [""])[0]
            if load is not None and values[0] != was:
                usual = reps or profile.reps
                asked = routines.asked_reps(pick["parts"], exercise.key, usual) if pick else usual
                store.set_weight(person, exercise.key, load, asked)


    def described(self, person: str, words: str, kept: bool) -> tuple[int, str, str]:
        """Return a workout made of a description (its number), what went wrong ('' if
        nothing) and what was said of it."""
        app = self.app
        words = words[:describe.MOST_WORDS]
        profile = app.store.profile(person, app.usual_minutes(person, dt.date.today()))
        blocks, name, said = shorthand.parse(words), "", ""
        problem = "" if words else "Say what you want first."
        parts: list[dict] = []
        if blocks is None and not problem:
            answer = app.ask_claude(person, profile, words)
            problem = str(answer.get("error", ""))
            parts = describe.parts_from(answer, profile) if not problem else []
            blocks = [] if parts else describe.blocks_from(answer, profile) if not problem else []
            name, said = str(answer.get("name", "")), str(answer.get("note", ""))[:160]
        elif blocks:
            blocks = [each for each in blocks if any(
                custom.can_do(profile, key) for key in each["options"])]
        blocks = describe.in_fives(describe.ease(blocks or [], words, profile), words)
        blocks, eased = describe.reasonable(blocks, profile)
        said = " ".join(part for part in (said, eased) if part)
        if not problem and not blocks and not parts:
            problem = "Nothing in that fits your equipment."
        if not problem and kept and len(app.store.workouts(person)) >= shown.MOST_WORKOUTS:
            problem = "You have as many saved workouts as fit. Delete one first."
        if problem:
            return 0, problem, said
        name = " ".join((name or words).split())[:shown.NAME_LENGTH].strip() or "Workout"
        number = app.store.add_workout(person, name, kept)
        app.store.save_workout(person, app.store.workout(person, number)
                               | {"parts": parts or custom.as_parts(blocks)})
        app.store.save_talk(person, number, [{"you": words, "note": said}])
        return number, "", said


    # Music --------------------------------------------------------------------

    def own_mix(self, person: str, path: str) -> tuple[dict | None, list[str]]:
        number, *rest = path.removeprefix("/music/").split("/")
        found = self.app.store.mix(person, int(number)) if number.isdecimal() else None
        return found, rest


    def offered(
        self, person: str, form: dict[str, list[str]]
    ) -> tuple[list[dict], bool]:
        """Return the playlists a form may add from, and whether a pasted link failed."""
        if not form.get("link", [""])[0].strip():  # the box comes along empty when a row is tapped
            return self.app.spotify.playlists(person), False
        found = self.app.spotify.playlist(person, form["link"][0])
        if found is None:
            return [], True
        form["add"] = [found["uri"]]
        return [found], False


    # Heart rate ---------------------------------------------------------------


    def choose_device(self, person: str, form: dict[str, list[str]], answer: bool = False) -> None:
        name = form.get("device", [""])[0]
        try:
            known = {each["name"] for each in self.app.spotify.devices(person)}
        except (FailedError, RefusedError, UnlinkedError):
            known = set()
        if not name or name in known:
            self.app.use_speaker(person, name)
        if answer:  # the app's
            self.send_json({"chosen": self.app.store.person(person)["speaker"]})
        else:
            self.redirect("/spotify/devices")

    def get_spotify(self, person: str, path: str, query: dict[str, str]) -> None:
        spotify = self.app.spotify
        if path == "/spotify/link" and spotify.client_id:
            self.redirect(spotify.link_address(person))
        elif path == "/spotify/callback":
            worked = spotify.linked(person, query.get("state", ""), query.get("code", ""))
            if worked:
                self.app.store.mark_spotify_linked(person)
            if worked:  # straight back: the app's web view takes "/" as home (its Music page)
                self.redirect("/")
            else:
                self.notice("That didn't link. Try again.", back=True)
        else:
            self.missing()

    def feed(self, path: str, data: bytes | None) -> None:
        """Serve the heart rate receiver, which signs each request with its key."""
        app = self.app
        given = self.headers.get("Authorization", "").removeprefix("Bearer ")
        if not app.heart_key or not hmac.compare_digest(given.encode(), app.heart_key.encode()):
            self.send_json({"error": "not allowed"}, 401)
            return
        try:
            sent = json.loads(data) if data else {}
            if path == "/feed/wanted":
                watch = [
                    source | {"here": app.heart.here(source["person"])
                              or app.store.active(source["person"]) is not None}
                    for source in app.store.heart_sources()
                ]
                self.send_json({"watch": watch, "scan": app.heart.scanning()})
            elif path == "/feed/nearby":
                app.heart.found(sent["devices"])
                self.send_json({})
            elif path == "/feed/unsure":
                app.heart.mark_unsure(str(sent["person"]))
                self.send_json({})
            elif path == "/feed/heart":
                self.take_reading(str(sent["person"]), int(sent["bpm"]))
            else:
                self.send_json({"error": "unknown"}, 404)
        except (AttributeError, KeyError, TypeError, ValueError):
            self.send_json({"error": "bad request"}, 400)

    def take_reading(self, person: str, bpm: int, say_active: bool = False) -> None:
        """Keep a reading, from the receiver or from the app (which reads the phone's own)."""
        app = self.app
        if person not in app.config.users or not LEAST_BPM <= bpm <= MOST_BPM:
            raise ValueError("reading")
        app.heart.reading(person, bpm)
        active = app.store.active(person)
        if active:
            app.store.keep_heart(active["id"], bpm)
        if not say_active:
            self.send_json({})
            return
        kcal = kcal_so_far(app.store.person(person), app.store.heart_readings(active["id"])
                           ) if active else None
        self.send_json({"active": active is not None, "kcal": kcal})

    def api_mixes(self, person: str, rest: str, sent: dict) -> None:
        """Make, rename or delete a mix, or change a stage's playlists."""
        store = self.app.store
        name = " ".join(str(sent.get("name", "")).split())[:shown.NAME_LENGTH]
        if not rest:
            if not name or len(store.mixes(person)) >= shown.MOST_MIXES:
                self.send_json({"error": "Give it a name; at most "
                                         f"{shown.MOST_MIXES} mixes."}, 400)
                return
            self.send_json({"id": store.add_mix(person, name)})
            return
        mix, more = self.own_mix(person, "/music/" + rest)
        if mix is None:
            self.send_json({"error": "no such mix"}, 404)
            return
        match more:
            case []:
                mix["name"] = name or mix["name"]
                store.save_mix(person, mix)
            case ["delete"]:
                store.delete_mix(person, mix["id"])
                self.send_json({})
                return
            case [stage] if stage in stages.STAGES:
                form = {key: [str(sent[key])] for key in ("add", "drop", "link") if sent.get(key)}
                playlists, problem = self.offered(person, form)
                if problem:
                    self.send_json({"error": "Spotify didn't open that. Copy the playlist's own "
                                             "link."}, 400)
                    return
                change_stage(mix, stage, form, playlists)
                store.save_mix(person, mix)
            case _:
                self.send_json({"error": "unknown"}, 404)
                return
        self.send_json(app_api.mix_shown(store.mix(person, mix["id"])))


    def post_api(self, path: str, data: bytes) -> None:
        store = self.app.store
        try:
            sent = json.loads(data or b"{}")
            if not isinstance(sent, dict):
                raise TypeError("an object")
        except (TypeError, ValueError) as problem:
            self.send_json({"error": f"bad request: {problem}"}, 400)
            return
        if path == "/api/login":
            token, problem, status = self.sign_in(str(sent.get("user", "")),
                                                  str(sent.get("password", "")))
            person = store.login_person(token) if token else None
            self.send_json({"token": token, "person": person} if token else {"error": problem},
                           status)
            return
        person = self.signed_in()
        if person is None:
            self.send_json({"error": "signed out"}, 401)
            return
        if path == "/api/setup":  # a new person's first settings, from the app
            self.api_setup(person, sent)
            return
        if not store.person(person)["ready"]:
            self.send_json({"error": "set up first", "setup": True}, 409)
            return
        try:
            if path == "/api/logout":
                store.end_login(self.bearer() or self.cookie(COOKIE))
                self.send_json({})
                return
            if path == "/api/start":
                self.api_start(person, sent)
                return
            if path.startswith("/api/history/") and path.endswith("/delete"):
                found = self.own_session(person, path.split("/")[3])
                if found is None:
                    self.send_json({"error": "no such workout"}, 404)
                else:
                    store.delete_session(person, found["id"])
                    self.send_json({})
                return
            if path == "/api/add":
                # One more for today's generated workout, as Today's "Add an exercise".
                picked = store.picked_order(person, dt.date.today())
                key = str(sent.get("key", ""))
                generated = picked is not None and picked.get("focus") != CLASS
                if not generated or key not in self.addable(person):
                    self.send_json({"error": "Only a generated workout takes one more."}, 409)
                    return
                order = Order.read(picked)
                store.pick_generated(person, replace(order, extra=(*order.extra, key)).as_dict())
                self.send_json({})
                return
            if path == "/api/spotify/unlink":
                self.app.spotify.unlink(person)
                self.send_json({})
                return
            if path.startswith("/api/mixes"):
                self.api_mixes(person, path.removeprefix("/api/mixes").strip("/"), sent)
                return
            if path == "/api/devices":
                self.choose_device(person, {"device": [str(sent.get("device", ""))]}, answer=True)
                return
            if path == "/api/adjust":
                # Each changed lift's load-<key>, with was-<key> beside it.
                form = {"minutes": [str(sent.get("minutes", ""))],
                        "reps": [str(sent.get("reps", 0))]}
                for key, load in dict(sent.get("loads", {})).items():
                    form[f"load-{key}"] = [f"{float(load):g}"]
                    form[f"was-{key}"] = [""]
                self.adjusted(person, form)
                self.send_json({})
                return
            if path.startswith("/api/saved/") and path.endswith(("/delete", "/rename")):
                number = path.split("/")[3]
                found = store.workout(person, int(number)) if number.isdecimal() else None
                name = " ".join(str(sent.get("name", "")).split())[:shown.NAME_LENGTH]
                if found is None:
                    self.send_json({"error": "no such workout"}, 404)
                elif path.endswith("/delete"):
                    store.delete_workout(person, found["id"])
                    self.send_json({})
                elif not name:
                    self.send_json({"error": "Give it a name."}, 400)
                else:
                    store.rename_workout(person, found["id"], name)
                    self.send_json({"name": name})
                return
            if path in ("/api/pick", "/api/create", "/api/describe", "/api/save",
                        "/api/another"):
                self.api_choose(person, path.removeprefix("/api/"), sent)
                return
            if path.removeprefix("/api/settings/") in app_api.AREAS:
                self.api_save_settings(person, path.removeprefix("/api/settings/"), sent)
                return
            if path == "/api/heart":
                # The app says whether to go on: its readings are wanted while a workout is.
                self.take_reading(person, int(sent["bpm"]), say_active=True)
                return
            if path == "/api/music":
                note = self.app.control_music(person, str(sent["action"]), sent.get("mix"))
                state = self.app.music(person)
                note = note or state["note"]
                self.send_json(state | {"note": note, "unseen": is_unseen(note)})
                return
            if path in ("/api/builder/minutes", "/api/builder/save"):
                self.builder_sent(person, path.removeprefix("/api/builder/"), sent)
                return
            session = store.session(person, int(sent["session"]))
            if session is None:
                self.send_json({"error": "no session"}, 404)
            elif path == "/api/events":
                for event in sent["events"]:
                    check_event(event, json.loads(session["plan"]))
                    new = store.apply_event(person, session["id"], event)
                    if new and event["type"] in ("pause", "resume", "finish"):
                        self.app.workout_moved(person, event["type"], event.get("at"))
                self.send_json({"kept": [event["cid"] for event in sent["events"]]})
            elif path == "/api/swap":
                self.swap(person, session, str(sent["item"]))
            elif path == "/api/discard":
                if session["ended"] is None:
                    store.discard_active(person)
                    self.app.workout_moved(person, "discard")
                self.send_json({})
            else:
                self.send_json({"error": "unknown"}, 404)
        except (KeyError, TypeError, ValueError) as problem:
            self.send_json({"error": f"bad request: {problem}"}, 400)

    def swap(self, person: str, session, key: str) -> None:
        store = self.app.store
        plan = json.loads(session["plan"])
        used = {item["key"] for item in plan["items"]}
        if key not in used or key not in EXERCISES:
            raise ValueError("not swappable")
        replaced = next(item for item in plan["items"] if item["key"] == key)
        profile = store.profile(person, plan["minutes"])
        profile = replace(profile, reps=replaced.get("reps", 0))
        today = dt.date.today()
        other = swap(profile, key, used, store.history(person), today)
        if other is None:
            self.send_json({"error": "Nothing else for this with your equipment."}, 409)
            return
        plan["items"] = [
            asdict(other) if item["key"] == key else item for item in plan["items"]
        ]
        store.replace_plan(session["id"], plan)
        self.send_session(person)


def read_reps(form: dict[str, list[str]]) -> int:
    given = form.get("reps", [""])[0]
    return custom.clamp_reps(int(given)) if given.isdecimal() else 0


def change_stage(
    mix: dict, stage: str, form: dict[str, list[str]], playlists: list[dict]
) -> None:
    """Add one of the person's own playlists to a stage, or take one out."""
    chosen = mix["stages"].setdefault(stage, [])
    if "drop" in form:
        mix["stages"][stage] = [each for each in chosen if each["uri"] != form["drop"][0]]
        return
    wanted = form.get("add", [""])[0]
    found = next((each for each in playlists if each["uri"] == wanted), None)
    room = len(chosen) < shown.MOST_CHOICES
    if found and room and found not in chosen:
        chosen.append(found)


def check_event(event: dict, plan: dict) -> None:
    """Refuse an event that isn't about this session's exercises, or that can't be true."""
    if not isinstance(event.get("cid"), str) or not 8 <= len(event["cid"]) <= 64:
        raise ValueError("cid")
    if event["type"] == "finish":
        return
    if event["type"] in ("pause", "resume"):
        if not math.isfinite(float(event["at"])):
            raise ValueError("at")
        return
    keys = {item["key"] for item in plan["items"]}
    if event["item"] not in keys:
        raise ValueError("item")
    if event["type"] == "set":
        if not 0 <= int(event["n"]) < 20 or not 0 < int(event["amount"]) <= 7200:
            raise ValueError("set")
        kinds = {item["key"]: item["kind"] for item in plan["items"]}
        load, incline = float(event["load"]), float(event.get("incline", 0))
        if kinds[event["item"]] == "cardio":
            known = pace.possible(event["item"], load, incline)
        else:
            known = load in (0, *DIAL_LOADS) and incline == 0
        if not known:
            raise ValueError("load")


LEAST_MAX_HR, MOST_MAX_HR = 120, 230
MUSIC_FOLLOWS_SECONDS = 60  # a workout's pause older than this leaves the music alone
RETIRED = "reps is the iPhone app now: open it on your phone. (The web pages are retired.)"


def read_setup(
    step: str, form: dict[str, list[str]], setup: dict
) -> tuple[dict[str, object], str]:
    """Return a setup screen's fields, and what's wrong with them ('' if nothing)."""
    if step == "goals":
        goals = [goal for goal in GOALS if goal in form.get("goals", [])]
        kept = [goal for goal in setup["goals"] if goal in goals]
        goals = kept + [goal for goal in goals if goal not in kept]
        fields = {"goals": goals} | ({"reps": read_reps(form)} if "reps" in form else {})
        if "hold" in form:
            fields["hold"] = int(form["hold"][0] == "1")
        return fields, "" if 1 <= len(goals) <= 2 else "Pick one or two goals."
    if step == "equipment":
        equipment = [key for key in EQUIPMENT if key in form.get("equipment", [])]
        makes = {key: " ".join(form[f"make-{key}"][0].split())[:MAKE_LENGTH]
                 for key in equipment if form.get(f"make-{key}", [""])[0].strip()}
        kept = {key: make for key, make in setup.get("makes", {}).items()
                if key in equipment and f"make-{key}" not in form}
        return {"equipment": equipment, "makes": kept | makes}, ""
    if step == "time":
        chosen = {
            str(day): clamp_minutes(form.get(f"day{day}", [""])[0], 0) for day in range(7)
        }
        return {
            "minutes": clamp_minutes(form.get("minutes", [""])[0], 45),
            "day_minutes": {day: minutes for day, minutes in chosen.items() if minutes},
        }, ""
    if step == "days":
        days = [day for day in range(7) if str(day) in form.get("days", [])]
        enough = len(days) >= CORE_SESSIONS
        return {"days": days}, "" if enough else "Pick three days or more."
    if step == "body":
        return _read_body(form)
    if step == "style":
        style, sounds = form.get("style", [""])[0], form.get("sounds", [""])[0]
        rest = form.get("rest", [""])[0]
        return {
            "awake": int(form.get("awake", [""])[0] != "0"),
            "style": style if style in shown.STYLES else setup["style"],
            "sounds": sounds if sounds in shown.SOUNDS else setup["sounds"],
            "rest": int(rest) if rest.isdecimal() and int(rest) in shown.RESTS else setup["rest"],
        }, ""
    if step == "intervals":
        return {"intervals": int(form.get("intervals", [""])[0] != "0")}, ""
    if step == "warmup":
        given = form.get("warm_up", [""])[0]
        known = given.lstrip("-").isdecimal() and int(given) in shown.WARM_UPS
        return {"warm_up": int(given) if known else setup["warm_up"]}, ""
    if step == "maxhr":
        given = form.get("max_hr", [""])[0].strip()
        if not given:
            return {"max_hr": 0}, ""
        if given.isdecimal() and LEAST_MAX_HR <= int(given) <= MOST_MAX_HR:
            return {"max_hr": int(given)}, ""
        return {}, f"A max heart rate is {LEAST_MAX_HR} to {MOST_MAX_HR}, or blank."
    if step == "energy":
        return _read_energy(form)
    if step == "libraries":
        return {"libraries": [key for key in LIBRARIES if key in form.get("libraries", [])]}, ""
    avoid = [key for key in PATTERNS if key in form.get("avoid", [])]
    hurts = [key for key in setup["hurts"] if key in form.get("hurts", [])]
    return {"avoid": avoid, "hurts": hurts}, ""


def _read_body(form: dict[str, list[str]]) -> tuple[dict[str, object], str]:
    experience = form.get("experience", ["returning"])[0]
    fields: dict[str, object] = {
        "experience": experience if experience in shown.EXPERIENCE else "returning"
    }
    typed = form.get("body_kg", [""])[0].strip().replace(",", ".")
    if not typed:
        return fields | {"body_kg": None}, ""
    try:
        weight = float(typed)
    except ValueError:
        weight = 0
    if not 30 <= weight <= 250:
        return fields, "Body weight in kilograms, or leave it empty."
    return fields | {"body_kg": weight}, ""


LEAST_LB, MOST_LB = 66, 550
OLDEST, YOUNGEST = 100, 10  # years


def _read_energy(form: dict[str, list[str]]) -> tuple[dict[str, object], str]:
    """Body weight (typed in pounds, kept in kilograms), year born and sex, for calories: each
    only if sent, so an app that doesn't know them leaves them be."""
    fields: dict[str, object] = {}
    problems = []
    if "body_lb" in form:
        typed = form["body_lb"][0].strip().replace(",", ".")
        try:
            pounds = float(typed) if typed else None
        except ValueError:
            pounds = 0.0
        if pounds is None:
            fields["body_kg"] = None
        elif LEAST_LB <= pounds <= MOST_LB:
            fields["body_kg"] = round(pounds * KG_PER_LB, 2)
        else:
            problems.append(f"Body weight is {LEAST_LB} to {MOST_LB} lb, or blank.")
    if "born" in form:
        born = form["born"][0].strip()
        this_year = dt.date.today().year
        if not born:
            fields["born"] = 0
        elif born.isdecimal() and this_year - OLDEST <= int(born) <= this_year - YOUNGEST:
            fields["born"] = int(born)
        else:
            problems.append(
                f"Year born is {this_year - OLDEST} to {this_year - YOUNGEST}, or blank.")
    if "sex" in form:
        fields["sex"] = form["sex"][0] if form["sex"][0] in energy.SEXES else ""
    return fields, " ".join(problems)


def kcal_so_far(setup: dict, readings: list[tuple[int, int]]) -> int | None:
    """Return the calories a session's readings come to, or None without what it needs."""
    if not (setup["body_kg"] and setup["born"] and setup["sex"] in energy.SEXES):
        return None
    age = dt.date.today().year - setup["born"]
    return round(energy.burned(readings, setup["body_kg"], age, setup["sex"]))


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, config: Config, context: ssl.SSLContext | None) -> None:
        self.context = context
        handler = type("BoundHandler", (Handler,), {"app": App(config)})
        super().__init__((config.bind, config.port), handler)

    def process_request_thread(self, request, client_address) -> None:
        """Shake hands here, in the connection's own thread, so a slow one holds up nobody."""
        if self.context:
            try:
                request.settimeout(20)
                if request.recv(1, socket.MSG_PEEK) != TLS_HANDSHAKE:
                    self.send_to_https(request)
                    return
                request = self.context.wrap_socket(request, server_side=True)
            except OSError:
                request.close()
                return
        super().process_request_thread(request, client_address)


    def handle_error(self, request, client_address) -> None:
        """Browsers drop idle connections all the time; only real faults are worth a trace."""
        if not isinstance(sys.exception(), ConnectionError | TimeoutError):
            super().handle_error(request, client_address)

    def send_to_https(self, connection: socket.socket) -> None:
        """Answer plain HTTP on the HTTPS port (http://reps) with the way in."""
        host = self.RequestHandlerClass.app.config.host
        asked = re.search(
            rb"^Host:[ \t]*[^\s:]+(:\d{1,5})?[ \t]*\r?$", connection.recv(4096), re.M | re.I
        )
        port = asked.group(1).decode() if asked and asked.group(1) else ""
        connection.sendall(
            f"HTTP/1.1 301 Moved Permanently\r\nLocation: https://{host}{port}/\r\n"
            "Content-Length: 0\r\nConnection: close\r\n\r\n".encode()
        )
        connection.close()


def serve(config: Config) -> None:
    context = None
    if config.tls_dir:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(config.tls_dir / "server.crt", config.tls_dir / "server.key")
    server = Server(config, context)
    scheme = "https" if context else "http"
    print(f"reps on {scheme}://{config.host}:{config.port}", file=sys.stderr, flush=True)
    server.serve_forever()
