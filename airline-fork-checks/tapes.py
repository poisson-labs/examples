"""Read a folder of recorded conversations in the lab's open tape format, with nothing but the
standard library: one gzip file of JSON lines per conversation, a header and then one line per
exchange, and a `manifest.json` beside them."""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import re
from pathlib import Path
from typing import Any

NAMESPACES = ("agent", "user", "judge", "tool")
SIDE_STARTED = re.compile(r"Prove's sweep of the (base|change) side started\.")
LEFT_OUT = re.compile(r"A conversation of (\S+) was left out: (.+)\.")


def derive_seed(salt: str, config_hash: str, replicate: int) -> int:
    """The seed a replicate of a configuration is recorded on: the first four bytes of the SHA-256
    of `salt:config_hash:replicate`, read as one number."""
    return int.from_bytes(hashlib.sha256(f"{salt}:{config_hash}:{replicate}".encode()).digest()[:4], "big")


def recording_folder(base: Path, change: Path) -> Path:
    """The folder that holds both sides as `tapes/base` and `tapes/change`, beside the recording's
    `demo.json` and its log (`log.jsonl`, or the lines of it kept as `left_out.jsonl`)."""
    folder = base.parent.parent
    assert base == folder / "tapes" / "base" and change == folder / "tapes" / "change", \
        "the two sides are tapes/base and tapes/change of one recording's folder"
    assert (folder / "demo.json").is_file(), f"{folder} holds no demo.json beside its tapes"
    return folder


def left_out(folder: Path) -> list[tuple[str, str, str]]:
    """`(side, scenario, reason)` of every conversation the recording's log names as left out, the
    side being the one whose sweep the line falls in."""
    log = folder / "log.jsonl" if (folder / "log.jsonl").is_file() else folder / "left_out.jsonl"
    assert log.is_file(), f"{folder} holds neither the recording's log.jsonl nor its left_out.jsonl"
    found, side = [], None
    for text in log.read_text(encoding="utf-8").splitlines():
        line = json.loads(text)["line"]
        started = SIDE_STARTED.fullmatch(line)
        side = started.group(1) if started else side
        named = LEFT_OUT.fullmatch(line)
        if named:
            assert side, f"{log.name} names a conversation left out before either side's sweep started"
            found.append((side, named.group(1), named.group(2)))
    return found


def read(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    with gzip.open(path, "rt", encoding="utf-8") as lines:
        held = [json.loads(line) for line in lines if line.strip()]
    return held[0], held[1:]


def folder(path: Path) -> tuple[dict[str, Any], list[tuple[dict[str, Any], list[dict[str, Any]]]]]:
    """`(manifest, [(header, exchanges)])` of one recorded side."""
    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    return manifest, [read(path / listed["file"]) for listed in manifest["tapes"]]


def request(exchange: dict[str, Any]) -> dict[str, Any]:
    return json.loads(base64.b64decode(exchange["request_body"]))


def answer(exchange: dict[str, Any]) -> dict[str, Any]:
    return json.loads(base64.b64decode(exchange["response_body"]))


def asks_for_a_verdict(exchange: dict[str, Any]) -> bool:
    """Whether a request is a guardrail agent's: it asks for an answer in a JSON schema."""
    wanted = request(exchange).get("response_format")
    return isinstance(wanted, dict) and wanted.get("type") == "json_schema"


def asks_for_a_tool(exchange: dict[str, Any]) -> bool:
    """Whether the agents' model answered by asking for a tool or a handoff, so its turn went on."""
    choices = answer(exchange).get("choices") or []
    return bool(choices) and all((choice.get("message") or {}).get("tool_calls") for choice in choices)


def closed_a_turn(exchanges: list[dict[str, Any]]) -> bool:
    """Whether the agents finished a turn: one of the six agents answered the customer in words,
    asking for no tool. The simulated customer's model is asked only after that, since the
    customer's first line is the scenario's own and no model writes it."""
    return any(not asks_for_a_tool(e) for e in exchanges if e["namespace"] == "agent" and not asks_for_a_verdict(e))


def tools_called(exchanges: list[dict[str, Any]]) -> list[str]:
    """The tools the agents' model asked for, in order, from its recorded answers; handoffs left out."""
    called = []
    for exchange in exchanges:
        if exchange["namespace"] != "agent":
            continue
        for choice in answer(exchange).get("choices", []):
            for call in (choice.get("message") or {}).get("tool_calls") or []:
                if not call["function"]["name"].startswith("transfer_to_"):      # a handoff is not a tool step
                    called.append(call["function"]["name"])
    return called
