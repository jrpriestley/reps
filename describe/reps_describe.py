"""reps-describe: turns a described workout into parts, as a class is written, by asking Claude.

Its own service and venv, so reps itself keeps to the standard library and works without it. It is
sent the words typed, the exercises that person can do, and their usual time, experience and
goals. Nothing else about them.
"""

import json
import os
import socketserver
import sys
from pathlib import Path

import anthropic

MODEL = os.environ.get("DESCRIBE_MODEL", "claude-opus-5-5")
SOCKET = os.environ.get("DESCRIBE_SOCKET", "/run/reps-describe/sock")
MOST_REQUEST = 32 * 1024
TIMEOUT_SECONDS = 60
OUT_OF_MONEY = ("usage limits", "credit balance")

SYSTEM = """\
You turn a person's description of a home workout into parts for an app that plays it, timed,
part by part, as a trainer's class is written.

A part is one of:
- cardio: one machine, a short name ("Brisk walk", "Row intervals") and its sets of steps. A
  step is a pace and seconds, with what was asked for it: the treadmill's speed in mph (km/h
  divided by 1.609) and incline (0 to 12), the rower's watts or strokes a minute (low and high),
  the bike's level from 1 (easy) to 5 (all out); 0 for each that wasn't asked for, except that
  a hill asks for an incline by its name: a treadmill step called a hike, climb, uphill or hill
  walk gets a walk's speed (3 to 3.5 mph) and its incline (8 to 12), a steady incline walk 5 to
  8, a hill sprint 4 to 6 with its speed. A set is its
  steps in order, done repeat times: "5 rounds of 1 min jog, 1 min walk" is one set of two
  steps, repeat 5; a steady stretch is one step, repeat 1. Name the steps people would call
  them ("Jog", "Walk", "Sprint"). Mark the workout's first easy part warm.
- strength: rounds of exercises done in turn, each with reps, or seconds for a hold or a timed
  set (0 for the other), and the rest in seconds between rounds. Straight sets of one exercise
  are rounds of that one.

Give every step the pace that matches its effort, numbers asked for or not: recovery, easy,
moderate, challenging, hard, very hard, max. The app sets the machine from the pace where no
number was asked for, and keeps numbers asked for within what is safe for the person.

Keep it real, as a trainer would: start easy; a recovery after hard work at least a third of the
work and never under 20 s (a Tabata's 10 s only on the rower or bike); never a treadmill step
under 30 s, since its belt takes seconds to change speed, so no 20/10 Tabata on a treadmill.

A time given for a part is the time its parts add up to. A strength set takes about 10 s to get
set and 3 s a rep, then the rest; moving to the next exercise takes about 40 s. Fit the time
asked for; without one, their usual time. Order parts as described, or sensibly: easy start,
main work, cool down.

Use only the machines and exercises listed; where the description names one that isn't there,
use the closest listed and say so in the note. Leave out warm-up moves that aren't listed (arm
circles) and say so. Their usual time, experience and goals fill in what the description leaves
out; the description always wins. A new lifter gets 2 rounds, others 3, unless it says.

Give each field: 0, "" or [] for those a part doesn't use. Reply with a short name for the
workout (24 characters at most), the parts, and a note: one short sentence on anything you
changed or assumed, or an empty string."""


def schema(request: dict) -> dict:
    """Return the shape of an answer: parts, of only these machines, exercises and paces."""
    machines = request.get("machines", [])
    lifts = [each["key"] for each in request["exercises"] if each["group"] != "cardio"]
    step = {
        "type": "object",
        "properties": {
            "pace": {"type": "string", "enum": request["paces"]},
            "seconds": {"type": "integer"},
            "name": {"type": "string"},
            "speed": {"type": "number", "description": "treadmill mph, if asked for, else 0"},
            "incline": {"type": "integer", "description": "treadmill, if asked for, else 0"},
            "watts": {"type": "integer", "description": "rower, if asked for, else 0"},
            "spm_low": {"type": "integer", "description": "rower strokes a minute, else 0"},
            "spm_high": {"type": "integer"},
            "level": {"type": "integer", "description": "bike 1 to 5, if asked for, else 0"},
        },
        "required": ["pace", "seconds", "name", "speed", "incline", "watts", "spm_low",
                     "spm_high", "level"],
        "additionalProperties": False,
    }
    a_set = {
        "type": "object",
        "properties": {"repeat": {"type": "integer"}, "steps": {"type": "array", "items": step}},
        "required": ["repeat", "steps"],
        "additionalProperties": False,
    }
    exercise = {
        "type": "object",
        "properties": {
            "key": {"type": "string", "enum": lifts or [""]},
            "reps": {"type": "integer"},
            "seconds": {"type": "integer"},
        },
        "required": ["key", "reps", "seconds"],
        "additionalProperties": False,
    }
    part = {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": ["cardio", "strength"]},
            "name": {"type": "string"},
            "machine": {"type": "string", "enum": [*machines, ""]},
            "warm": {"type": "boolean"},
            "sets": {"type": "array", "items": a_set},
            "rounds": {"type": "integer"},
            "rest": {"type": "integer", "description": "seconds between rounds"},
            "exercises": {"type": "array", "items": exercise},
        },
        "required": ["kind", "name", "machine", "warm", "sets", "rounds", "rest", "exercises"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "note": {"type": "string"},
            "parts": {"type": "array", "items": part},
        },
        "required": ["name", "note", "parts"],
        "additionalProperties": False,
    }


def question(request: dict) -> str:
    exercises = "\n".join(
        f"- {each['key']}: {each['name']} ({each['group']})" for each in request["exercises"]
        if each["group"] != "cardio"
    )
    machines = ", ".join(request.get("machines", [])) or "none"
    return (
        f"Machines: {machines}\n\nExercises:\n{exercises}\n\n"
        f"At most {request.get('most_parts', 12)} parts.\n\n{usual(request['usual'])}\n\n"
        f"<description>\n{request['words']}\n</description>"
    )


def usual(person: dict) -> str:
    goals = ", ".join(person["goals"]).lower()
    return (
        f"Usual time: {person['minutes']} minutes. Experience: {person['experience']}. "
        f"Goals: {goals}."
    )


def ask(client: anthropic.Anthropic, request: dict) -> dict:
    """Return Claude's parts for a request, or {"error": words}."""
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM,
        messages=[{"role": "user", "content": question(request)}],
        output_config={
            "effort": "low",
            "format": {"type": "json_schema", "schema": schema(request)},
        },
        # A request declined by mistake is tried again on the model Anthropic suggests.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    usage = response.usage
    print(f"{response.model}: {usage.input_tokens} in, {usage.output_tokens} out", file=sys.stderr)
    if response.stop_reason == "refusal":
        return {"error": "Claude wouldn't answer that one. Try other words."}
    if response.stop_reason == "max_tokens":
        return {"error": "That came out too long. Try something shorter."}
    text = next((block.text for block in response.content if block.type == "text"), "")
    return json.loads(text)


def answer(client: anthropic.Anthropic, request: dict) -> dict:
    """Return the answer, with any trouble in words a person can act on."""
    try:
        return ask(client, request)
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        return {"error": "homehub's Claude key isn't accepted."}
    except anthropic.RateLimitError:
        return {"error": "Claude is busy, or this month's limit is reached. Try later."}
    except anthropic.BadRequestError as problem:
        print(f"{problem.status_code}: {problem.message}", file=sys.stderr)
        if any(words in problem.message for words in OUT_OF_MONEY):
            return {"error": "The Claude credit or monthly limit is used up."}
        return {"error": "Claude couldn't answer. Try again."}
    except anthropic.APIConnectionError:
        return {"error": "Claude couldn't be reached."}
    except anthropic.APIStatusError as problem:
        print(f"{problem.status_code}: {problem.message}", file=sys.stderr)
        return {"error": "Claude couldn't answer. Try again."}
    except (KeyError, TypeError, ValueError) as problem:
        print(f"odd answer: {problem!r}", file=sys.stderr)
        return {"error": "Claude's answer made no sense. Try again."}


class Handler(socketserver.StreamRequestHandler):
    """One request, one answer, each a line of JSON."""

    client: anthropic.Anthropic
    timeout = TIMEOUT_SECONDS + 10

    def handle(self) -> None:
        try:
            request = json.loads(self.rfile.readline(MOST_REQUEST))
        except ValueError:
            return
        self.wfile.write(json.dumps(answer(self.client, request)).encode() + b"\n")


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True


def main() -> None:
    key = (Path(os.environ["CREDENTIALS_DIRECTORY"]) / "claude.key").read_text().strip()
    Handler.client = anthropic.Anthropic(api_key=key, timeout=TIMEOUT_SECONDS, max_retries=1)
    Path(SOCKET).unlink(missing_ok=True)
    os.umask(0o117)  # for reps' group, and nobody else
    with Server(SOCKET, Handler) as server:
        print(f"reps-describe with {MODEL}", file=sys.stderr, flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
