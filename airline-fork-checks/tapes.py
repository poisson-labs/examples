"""Read a folder of recorded conversations in the lab's open tape format, with nothing but the
standard library: one gzip file of JSON lines per conversation, a header and then one line per
exchange, and a `manifest.json` beside them."""

from __future__ import annotations

import base64
import gzip
import json
from pathlib import Path
from typing import Any

NAMESPACES = ("agent", "user", "judge", "tool")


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
