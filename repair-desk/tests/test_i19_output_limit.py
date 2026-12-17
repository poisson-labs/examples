"""I-19: the desk's model settings name an output limit of 1,024 tokens, and every model call
is made with it."""

from __future__ import annotations

from typing import Any

import conversations
import support


def test_i19_the_desk_names_1024_output_tokens() -> None:
    from repair_desk.agents import desk

    assert desk.model_settings.max_tokens == support.OUTPUT_LIMIT


def test_i19_every_model_call_carries_the_limit(monkeypatch: Any, desk_day: str) -> None:
    model, _, _ = conversations.book_new_visit(monkeypatch)
    assert model.seen
    assert [s.settings.max_tokens for s in model.seen] == [support.OUTPUT_LIMIT] * len(model.seen)
