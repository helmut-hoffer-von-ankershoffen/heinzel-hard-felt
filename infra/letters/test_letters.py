"""The export never holds a reader's address.

Run: python3 infra/letters/test_letters.py (standard library only; pytest runs it too).
"""

# ruff: noqa: S101 - a test checks with assert, as the tests of the heinzel repository do
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import letters

LETTER = {
    "id": "20261129T201500Z-0a1b2c3d",
    "from_address": "Reader.Name@example.org",
    "envelope_from": "bounce+reader=example.org@mail.example.net",
    "reply_to": "reader.name@example.org",
    "from_name": "Reader Name (reader.name@example.org)",
    "to": "letters@hard-felt.heinzel.team",
    "subject": "Question for Token, cc other.person@example.com",
    "text": "Dear Token, write back to reader.name@example.org or to letters@hard-felt.heinzel.team.\nBest",
    "message_id": "<CAF123abc@mail.example.org>",
    "in_reply_to": "<earlier@mail.example.org>",
    "references": ["<earlier@mail.example.org>"],
    "auth": {"spf": "pass", "header": "spf=pass smtp.mailfrom=reader.name@example.org; dkim=pass header.d=example.org"},
}
MARKER = {"text": "Thank you, reader.name@example.org. From hard-felt@heinzel.team", "author": "Token", "sent": "x"}


def run_export(out: Path) -> dict:
    """letters.py export into `out`, with the bucket replaced by the fixture letter and its reply."""
    files = {
        "inbox/2026/11/29/20261129T201500Z-0a1b2c3d.json": LETTER,
        "replied/2026/11/29/20261129T201500Z-0a1b2c3d.json": MARKER,
    }
    states = {"inbox": {LETTER["id"]}, "replied": {LETTER["id"]}, "ignored": set(), "flagged": set()}
    with (
        mock.patch.object(letters, "ids_by_state", return_value=states),
        mock.patch.object(letters, "get_json", side_effect=lambda key: files[key]),
    ):
        return letters.cmd_export(argparse.Namespace(out=str(out)))


def test_no_reader_address_and_stable() -> None:
    """Only the blog's own addresses survive; the same reader gets the same pseudonym; a second run changes nothing."""
    with tempfile.TemporaryDirectory() as tmp:
        first = run_export(Path(tmp))
        text = next(Path(tmp).rglob("*.json")).read_text(encoding="utf-8")
        assert set(letters.EMAIL_RE.findall(text)) == {"letters@hard-felt.heinzel.team", "hard-felt@heinzel.team"}
        record = json.loads(text)
        same = letters.pseudonym("reader.name@example.org")
        assert record["letter"]["from_address"] == same  # case does not matter
        assert record["letter"]["reply_to"] == same
        assert same in record["letter"]["text"]
        assert same in record["outcome"]["reply"]
        assert record["letter"]["message_id"].startswith("<redacted:")
        assert first["written"] == 1
        again = run_export(Path(tmp))
        assert (again["written"], again["unchanged"]) == (0, 1)


if __name__ == "__main__":
    test_no_reader_address_and_stable()
    sys.stdout.write("ok: the export holds no reader's address\n")
