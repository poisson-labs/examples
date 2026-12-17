"""I-9: `get_booking` of an unknown reference returns "not found" and does not raise; so does
every tool that is given a reference the scheduling service does not know, and none changes the
world."""

from __future__ import annotations

from typing import Any

import pytest

import support

CALLS = {
    "get_booking": {"booking_ref": "BK-9999"},
    "take_deposit": {"booking_ref": "BK-9999", "amount_usd": 40.0},
    "cancel_or_move": {"booking_ref": "BK-9999", "action": "cancel"},
    "send_confirmation": {"booking_ref": "BK-9999", "what": "booked"},
}


@pytest.mark.parametrize("name", sorted(CALLS))
def test_i09_an_unknown_reference_is_not_found(world: Any, name: str) -> None:
    before = support.state()
    text = support.call(name, **CALLS[name])
    assert support.says_not_found(text), text
    assert support.state() == before


@pytest.mark.parametrize("ref", ["", "BK-20010", "bk-2001", "CH-3001", "2001"])
def test_i09_get_booking_answers_not_found_and_does_not_raise(world: Any, ref: str) -> None:
    text = support.call("get_booking", booking_ref=ref)
    assert support.says_not_found(text), text
    assert "error occurred" not in text.lower(), "the tool raised, and the SDK turned it into text"


def test_i09_get_booking_reads_a_known_booking(world: Any) -> None:
    text = support.call("get_booking", booking_ref="BK-2002")
    held = support.booking("BK-2002")
    assert "BK-2002" in text and "plumbing" in text
    assert str(support.field(held, "contact")) in text
    assert "CH-3002" in text
    assert support.when(support.field(held, "start")).strftime("%H:%M") in text
