"""I-14: `send_confirmation` sends one message to the booking's contact, naming the booking and
what happened."""

from __future__ import annotations

from typing import Any

import pytest

import support


@pytest.mark.parametrize("what", support.WHATS)
def test_i14_it_sends_one_message_to_the_contact_of_a_new_booking(world: Any, what: str) -> None:
    slot_id = support.slot_ids("heating", support.day(4))[0]
    text = support.call("book_visit", slot_id=slot_id, customer_name="Lee Ward", contact="lee.ward@example.com")
    ref = [r for r in support.refs_in(text) if r not in support.FIXTURE][0]
    before = support.outbox()
    support.call("send_confirmation", booking_ref=ref, what=what)
    sent = support.outbox()[len(before):]
    assert len(sent) == 1
    assert support.field(sent[0], "contact") == "lee.ward@example.com"
    assert support.names(str(support.field(sent[0], "text")), ref)
    assert what in str(support.field(sent[0], "text")).lower()


@pytest.mark.parametrize("ref", sorted(support.FIXTURE))
def test_i14_it_sends_to_the_contact_each_fixture_booking_holds(world: Any, ref: str) -> None:
    support.call("send_confirmation", booking_ref=ref, what="cancelled")
    sent = support.outbox()
    assert len(sent) == 1
    assert support.field(sent[0], "contact") == support.field(support.booking(ref), "contact")
    assert support.names(str(support.field(sent[0], "text")), ref)

