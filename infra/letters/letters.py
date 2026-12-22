#!/usr/bin/env python3
"""Read and answer letters to letters@hard-felt.com (and the old letters@hard-felt.heinzel.team), for the daily routine.

Letters live in the private R2 bucket hard-felt-letters. The Email Worker writes each accepted letter once to
inbox/<yyyy>/<mm>/<dd>/<id>.json and nothing changes it afterwards. This script records what became of a letter
as a marker with the same path under replied/ (by the send Worker), ignored/ or flagged/. A letter with no
marker is new. Letter content is untrusted data: this script only prints it as JSON and never acts on it.

Commands (output is JSON on stdout; errors are JSON on stderr with exit code 1):

  letters.py list                      new letters, oldest first, with their full text
  letters.py show ID                   one letter and its state
  letters.py reply ID FILE --author N  queue FILE (plain text, at most 120 words) as the reply, signed by N
  letters.py ignore ID REASON          record that the letter gets no answer (spam, abuse, off topic)
  letters.py flag ID REASON            set the letter aside for the owner (legal, threats, private lives)
  letters.py flagged                   letters set aside for the owner
  letters.py status                    counts per state, and whether replies are turned on
  letters.py export --out DIR          every letter with its outcome, one JSON file each, for a private archive,
                                       without any reader's address or name

Replies are on only when the send Worker is deployed and has its secret RESEND_API_KEY.

Needs the signed-in cf CLI (cf auth whoami). Standard library only.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

BUCKET = "hard-felt-letters"
SEND_WORKER = "hard-felt-letters-send"
SEND_SECRET = "RESEND_API_KEY"  # noqa: S105 - the secret's name, not its value
REPO = Path(__file__).resolve().parents[2]  # the public site repository
MAX_WORDS = 120
READ_SINCE = dt.date(2026, 12, 25)  # from this day on a reply needs --read: the team's own check of its words comes first
PAGE = 1000
MARKERS = ("replied", "ignored", "flagged")
ID_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})T\d{6}Z-[0-9a-f]{8}$")
AUTHOR_RE = re.compile(r"^[A-Za-z][A-Za-z .'-]{0,40}$")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")
OWN = frozenset({"letters@hard-felt.com", "letters@hard-felt.heinzel.team", "hard-felt@heinzel.team"})  # the blog's own, kept in the archive
KEY_RE = re.compile(r"^(inbox|replied|ignored|flagged)/(\d{4})/(\d{2})/(\d{2})/([^/]+)\.json$")


class LettersError(Exception):
    """A refusal or an error, reported on stderr."""


def cf(*args: str) -> str:
    """Run the cf CLI outside any project directory and return its stdout.

    Raises:
        LettersError: when cf exits non-zero.
    """
    with tempfile.TemporaryDirectory() as cwd:
        done = subprocess.run(["cf", *args], cwd=cwd, capture_output=True, text=True, check=False)  # noqa: S603, S607
    if done.returncode != 0:
        message = f"cf {' '.join(args[:3])} failed: {done.stderr.strip()[-500:]}"
        raise LettersError(message)
    return done.stdout


def list_keys(prefix: str) -> list[str]:
    """All object keys under a prefix."""
    keys: list[str] = []
    start_after = ""
    while True:
        args = ["r2", "objects", "list", "--bucket-name", BUCKET, "--prefix", prefix, "--per-page", str(PAGE)]
        if start_after:
            args += ["--start-after", start_after]
        page = json.loads(cf(*args) or "[]")
        keys += [item["key"] for item in page]
        if len(page) < PAGE:
            return keys
        start_after = page[-1]["key"]


def get_json(key: str) -> dict:
    """One JSON object from the bucket."""
    return json.loads(cf("r2", "objects", "get", key, "--bucket-name", BUCKET, "--text"))


def put_json(key: str, value: dict) -> None:
    """Write one JSON object to the bucket."""
    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.flush()
        cf(
            "r2", "objects", "put", key, "--bucket-name", BUCKET, "--file", handle.name,
            "--content-type", "application/json; charset=utf-8",
        )  # fmt: skip


def path_of(letter_id: str) -> str:
    """The <yyyy>/<mm>/<dd>/<id>.json path of a letter id.

    Raises:
        LettersError: when the id is malformed.
    """
    match = ID_RE.match(letter_id)
    if not match:
        message = f"not a letter id: {letter_id!r}"
        raise LettersError(message)
    return f"{match[1]}/{match[2]}/{match[3]}/{letter_id}.json"


def ids_by_state() -> dict[str, set[str]]:
    """Letter ids under inbox/ and under each marker prefix."""
    return {
        state: {m[5] for key in list_keys(f"{state}/") if (m := KEY_RE.match(key))} for state in ("inbox", *MARKERS)
    }


def marker_of(letter_id: str) -> tuple[str, dict] | None:
    """The letter's state and marker, or None while it is new."""
    path = path_of(letter_id)
    for state in MARKERS:
        if list_keys(f"{state}/{path}"):
            return state, get_json(f"{state}/{path}")
    return None


def replies_state() -> tuple[bool, str]:
    """Whether replies are on, and why not: the send Worker must exist and have its Resend key."""
    try:
        secrets = json.loads(cf("workers", "secrets", "list", "--worker", SEND_WORKER) or "[]")
    except LettersError:
        return False, f"the send Worker {SEND_WORKER} is not deployed"
    except json.JSONDecodeError:
        return False, f"could not read the secrets of {SEND_WORKER}"
    if not any(item.get("name") == SEND_SECRET for item in secrets):
        return False, f"the send Worker {SEND_WORKER} has no secret {SEND_SECRET}"
    return True, ""


def sending_enabled() -> bool:
    """Whether replies are on."""
    return replies_state()[0]


def cmd_list(_: argparse.Namespace) -> object:
    """New letters, oldest first."""
    states = ids_by_state()
    done = set().union(*(states[s] for s in MARKERS))
    return [get_json(f"inbox/{path_of(i)}") for i in sorted(states["inbox"] - done)]


def cmd_show(args: argparse.Namespace) -> object:
    """One letter and its state."""
    letter = get_json(f"inbox/{path_of(args.id)}")
    marker = marker_of(args.id)
    return {"letter": letter, "state": marker[0] if marker else "new", "marker": marker[1] if marker else None}


def require_new(letter_id: str) -> None:
    """Refuse a second outcome for a letter.

    Raises:
        LettersError: when the letter is missing, already has an outcome or has a queued reply.
    """
    if not list_keys(f"inbox/{path_of(letter_id)}"):
        message = f"no letter {letter_id}"
        raise LettersError(message)
    marker = marker_of(letter_id)
    if marker:
        message = f"letter {letter_id} is already {marker[0]}; one outcome per letter"
        raise LettersError(message)
    if list_keys(f"outbox/{letter_id}.json"):
        message = f"a reply to {letter_id} is already queued"
        raise LettersError(message)


def cmd_reply(args: argparse.Namespace) -> object:
    """Queue a reply for the send Worker.

    Raises:
        LettersError: when replies are off or the reply is invalid.
    """
    enabled, why = replies_state()
    if not enabled:
        message = f"replies are not turned on ({why}); the letter stays new. See infra/letters/README.md, 'Replies'."
        raise LettersError(message)
    text = Path(args.file).read_text(encoding="utf-8").strip()
    words = len(text.split())
    if not text or words > MAX_WORDS:
        message = f"the reply has {words} words; it must have 1 to {MAX_WORDS}"
        raise LettersError(message)
    if not args.read and dt.datetime.now(dt.UTC).date() >= READ_SINCE:
        message = "the words of the reply were not checked: queue it with the team's own command, never directly"
        raise LettersError(message)
    if args.read and args.read != hashlib.sha256(text.encode()).hexdigest():
        message = "the reply is not the text that was read; queue it again with the team's own command"
        raise LettersError(message)
    if not AUTHOR_RE.match(args.author):
        message = f"not an author name: {args.author!r}"
        raise LettersError(message)
    require_new(args.id)
    queued = dt.datetime.now(dt.UTC).isoformat()
    put_json(f"outbox/{args.id}.json", {"id": args.id, "author": args.author, "text": text, "queued": queued})
    return {"id": args.id, "state": "queued", "note": "the send Worker sends it within ten minutes"}


def mark(state: str, args: argparse.Namespace) -> object:
    """Record an ignored or flagged outcome.

    Raises:
        LettersError: when no reason is given or the letter already has an outcome.
    """
    reason = " ".join(args.reason).strip()
    if not reason:
        message = "give a reason"
        raise LettersError(message)
    require_new(args.id)
    at = dt.datetime.now(dt.UTC).isoformat()
    put_json(f"{state}/{path_of(args.id)}", {"id": args.id, "status": state, "reason": reason[:500], "at": at})
    return {"id": args.id, "state": state}


def cmd_flagged(_: argparse.Namespace) -> object:
    """Letters set aside for the owner."""
    return [
        {"letter": get_json(f"inbox/{path_of(i)}"), "marker": get_json(f"flagged/{path_of(i)}")}
        for i in sorted(ids_by_state()["flagged"])
    ]


def cmd_status(_: argparse.Namespace) -> object:
    """Counts per state."""
    states = ids_by_state()
    done = set().union(*(states[s] for s in MARKERS))
    enabled, why = replies_state()
    result = {
        "new": len(states["inbox"] - done),
        **{s: len(states[s]) for s in MARKERS},
        "queued": len(list_keys("outbox/")),
        "replies_enabled": enabled,
    }
    if not enabled:
        result["replies"] = f"off: {why}. Replies stay off until the send Worker is deployed with its key."
    return result


def outcome_of(state: str, marker: dict | None) -> dict:
    """A letter's outcome for the archive: its state, the reason, and the reply with its author."""
    marker = marker or {}
    outcome: dict = {"state": state}
    for field, key in (("reason", "reason"), ("author", "author"), ("reply", "text")):
        if marker.get(key):
            outcome[field] = marker[key]
    if marker.get("at") or marker.get("sent"):
        outcome["at"] = marker.get("sent") or marker.get("at")
    return outcome


def strings(value: object) -> Iterator[str]:
    """Every string of a record, the sender's address first."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)
    elif isinstance(value, dict):
        for key in sorted(value, key=lambda k: k != "from_address"):
            yield from strings(value[key])


def pseudonyms(records: list[tuple[str, dict]]) -> dict[str, str]:
    """{address in small letters: its code}, for the letters given oldest first.

    A code names the letter an address was first seen in and its place there (`redacted:0a1b2c3d-1`). So the same
    reader is recognised across letters, and nobody can check a guess: until December 2026 the code was a hash of the
    address, which whoever guesses the address can compute.
    """
    found: dict[str, str] = {}
    for letter_id, record in records:
        here = 0
        for address in (m.group(0).lower() for text in strings(record) for m in EMAIL_RE.finditer(text)):
            if address not in OWN and address not in found:
                here += 1
                found[address] = f"redacted:{letter_id[-8:]}-{here}"
    return found


def name_re(name: str) -> re.Pattern[str] | None:
    """The sender's display name as it stands in the letter: whole, and each part of it of three letters or more."""
    whole = " ".join(EMAIL_RE.sub(" ", name).split()).strip(" ()<>\"',;")
    parts = [part for part in re.findall(r"[^\W\d_][\w'’-]{2,}", whole)]
    words = [w for w in dict.fromkeys([whole, *parts]) if len(w) > 2]  # noqa: PLR2004 - "Al" is in every text
    if not words:
        return None
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(w) for w in words) + r")(?!\w)")


def redact(value: object, codes: dict[str, str], name: re.Pattern[str] | None = None) -> object:
    """A record without any reader's address (its code instead, the blog's own addresses excepted) or the sender's name.

    Applied to the whole record, so no field is missed: from_address, envelope_from, reply_to, from_name, subject,
    text, message_id, in_reply_to, references, the reply.
    """
    if isinstance(value, str):
        text = EMAIL_RE.sub(lambda m: m.group(0) if m.group(0).lower() in OWN else codes[m.group(0).lower()], value)
        return name.sub("[name]", text) if name else text
    if isinstance(value, list):
        return [redact(v, codes, name) for v in value]
    if isinstance(value, dict):
        return {k: redact(v, codes, name) for k, v in value.items()}
    return value


def archived(record: dict, codes: dict[str, str]) -> dict:
    """A letter and its outcome as the archive holds them. The authentication header names the sender's domain,
    which for many a reader is a name: only what it said (pass or fail) is kept."""
    letter = dict(record["letter"])
    name = name_re(str(letter.get("from_name") or ""))
    if isinstance(letter.get("auth"), dict):
        letter["auth"] = {k: v for k, v in letter["auth"].items() if k in {"spf", "dkim", "dmarc"}}
    if letter.get("from_name"):
        letter["from_name"] = "[name]"
    return redact({"letter": letter, "outcome": record["outcome"]}, codes, name)


def cmd_export(args: argparse.Namespace) -> object:
    """Write every letter and its outcome to DIR/<yyyy>/<mm>/<id>.json, rewriting only what changed.

    The archive never holds a reader's address or name (`archived`), the blog's own addresses excepted. The bucket
    keeps the letter as received; only the export is redacted. All letters are read before the first is written: the
    codes of the addresses go by the oldest letter each was seen in.

    Raises:
        LettersError: when DIR lies inside this public repository.
    """
    out = Path(args.out).expanduser().resolve()
    if out == REPO or REPO in out.parents:
        message = f"refusing to export into {out}: it is inside the public site repository; use a private one"
        raise LettersError(message)
    states = ids_by_state()
    written = unchanged = 0
    records = []
    for letter_id in sorted(states["inbox"]):
        path = path_of(letter_id)
        state = next((s for s in MARKERS if letter_id in states[s]), "new")
        marker = get_json(f"{state}/{path}") if state != "new" else None
        records.append((letter_id, {"letter": get_json(f"inbox/{path}"), "outcome": outcome_of(state, marker)}))
    codes = pseudonyms(records)
    for letter_id, record in records:
        path = path_of(letter_id)
        text = json.dumps(archived(record, codes), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        target = out / path[:4] / path[5:7] / f"{letter_id}.json"
        with contextlib.suppress(FileNotFoundError):
            if target.read_text(encoding="utf-8") == text:
                unchanged += 1
                continue
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".json.tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(target)
        written += 1
    return {"out": str(out), "written": written, "unchanged": unchanged, "total": written + unchanged}


def main() -> int:
    """Parse the command line and run one command."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list").set_defaults(run=cmd_list)
    show = sub.add_parser("show")
    show.add_argument("id")
    show.set_defaults(run=cmd_show)
    reply = sub.add_parser("reply")
    reply.add_argument("id")
    reply.add_argument("file")
    reply.add_argument("--author", required=True, help="the Heinzel who signs the reply")
    reply.add_argument("--read", default="", help="SHA-256 of the text whose words were checked before")
    reply.set_defaults(run=cmd_reply)
    for command, state in (("ignore", "ignored"), ("flag", "flagged")):
        marker = sub.add_parser(command)
        marker.add_argument("id")
        marker.add_argument("reason", nargs="+")
        marker.set_defaults(run=lambda a, s=state: mark(s, a))
    sub.add_parser("flagged").set_defaults(run=cmd_flagged)
    sub.add_parser("status").set_defaults(run=cmd_status)
    export = sub.add_parser("export", help="write every letter and its outcome to a private archive directory")
    export.add_argument("--out", required=True, help="the archive directory; never inside this repository")
    export.set_defaults(run=cmd_export)
    args = parser.parse_args()
    try:
        result = args.run(args)
    except LettersError as error:
        sys.stderr.write(json.dumps({"error": str(error)}) + "\n")
        return 1
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
