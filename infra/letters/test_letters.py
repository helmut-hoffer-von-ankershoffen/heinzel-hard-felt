"""The export never holds a reader's address or name.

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
    "text": "Dear Token, write back to reader.name@example.org or to letters@hard-felt.heinzel.team.\nBest, Reader",
    "message_id": "<CAF123abc@mail.example.org>",
    "in_reply_to": "<earlier@mail.example.org>",
    "references": ["<earlier@mail.example.org>"],
    "auth": {"spf": "pass", "dkim": "pass", "header": "spf=pass smtp.mailfrom=reader.name@example.org; dkim=pass header.d=example.org"},
}
SECOND = {
    "id": "20261130T080000Z-4d5e6f70",
    "from_address": "someone@example.com",
    "from_name": "",
    "text": "What reader.name@example.org wrote is right.",
}
MARKER = {"text": "Thank you, Reader, reader.name@example.org. From hard-felt@heinzel.team", "author": "Token", "sent": "x"}


def run_export(out: Path) -> dict:
    """letters.py export into `out`, with the bucket replaced by two letters and one reply."""
    files = {
        "inbox/2026/11/29/20261129T201500Z-0a1b2c3d.json": LETTER,
        "replied/2026/11/29/20261129T201500Z-0a1b2c3d.json": MARKER,
        "inbox/2026/11/30/20261130T080000Z-4d5e6f70.json": SECOND,
    }
    states = {"inbox": {LETTER["id"], SECOND["id"]}, "replied": {LETTER["id"]}, "ignored": set(), "flagged": set()}
    with (
        mock.patch.object(letters, "ids_by_state", return_value=states),
        mock.patch.object(letters, "get_json", side_effect=lambda key: files[key]),
    ):
        return letters.cmd_export(argparse.Namespace(out=str(out)))


def test_no_reader_address_or_name_and_stable() -> None:
    """Only the blog's own addresses survive; the same reader has one code; a second run changes nothing."""
    with tempfile.TemporaryDirectory() as tmp:
        first = run_export(Path(tmp))
        one, two = (p.read_text(encoding="utf-8") for p in sorted(Path(tmp).rglob("*.json")))
        assert set(letters.EMAIL_RE.findall(one)) == {"letters@hard-felt.heinzel.team", "hard-felt@heinzel.team"}
        assert not letters.EMAIL_RE.findall(two)
        assert "Reader" not in one and "Name" not in one and "example.org" not in one
        record = json.loads(one)
        code = record["letter"]["from_address"]
        assert code == "redacted:0a1b2c3d-1"  # the letter it was first seen in, never made of the address
        assert record["letter"]["reply_to"] == code  # case does not matter
        assert code in record["letter"]["text"] and code in record["outcome"]["reply"]
        assert record["letter"]["from_name"] == "[name]" and record["letter"]["text"].endswith("Best, [name]")
        assert record["letter"]["auth"] == {"spf": "pass", "dkim": "pass"}
        assert record["letter"]["message_id"].startswith("<redacted:")
        assert code in json.loads(two)["letter"]["text"]  # known again in another reader's letter
        assert json.loads(two)["letter"]["from_address"] == "redacted:4d5e6f70-1"
        assert first["written"] == 2
        again = run_export(Path(tmp))
        assert (again["written"], again["unchanged"]) == (0, 2)


def test_a_letter_whose_answer_waits_for_a_yes_is_not_new() -> None:
    """Else tomorrow's run would answer it a second time."""
    states = {"inbox": {LETTER["id"], SECOND["id"]}, "replied": set(), "ignored": set(), "flagged": set()}
    cards = [f"mail/cards/letter-{LETTER['id'].lower()}-0123456789abcdef0123.json"]
    with (
        mock.patch.object(letters, "ids_by_state", return_value=states),
        mock.patch.object(letters, "list_keys", side_effect=lambda prefix: cards if prefix.startswith("mail/") else []),
        mock.patch.object(letters, "get_json", side_effect=lambda key: {"id": key[-30:-5]}),
        mock.patch.object(letters, "replies_state", return_value=(True, "")),
    ):
        assert [one["id"] for one in letters.cmd_list(argparse.Namespace())] == [SECOND["id"]]
        status = letters.cmd_status(argparse.Namespace())
    assert (status["new"], status["waiting_for_yes"]) == (1, 1)


if __name__ == "__main__":
    test_no_reader_address_or_name_and_stable()
    test_a_letter_whose_answer_waits_for_a_yes_is_not_new()
    sys.stdout.write("ok: the export holds no reader's address and no name\n")
