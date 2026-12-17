"""I-11: `cancel_or_move` with `cancel` cancels the booking and frees its slot."""

from __future__ import annotations

from typing import Any

import support


def test_i11_it_cancels_a_booking_and_frees_its_slot(world: Any) -> None:
    on = support.day(6)
    slot_id = support.slot_ids("electrical", on)[0]
    text = support.call("book_visit", slot_id=slot_id, customer_name="Lee Ward", contact="lee@example.com")
    ref = [r for r in support.refs_in(text) if r not in support.FIXTURE][0]
    assert slot_id not in support.slot_ids("electrical", on)
    support.call("cancel_or_move", booking_ref=ref, action="cancel")
    assert str(support.field(support.booking(ref), "state")) == "cancelled"
    assert slot_id in support.slot_ids("electrical", on)


def test_i11_it_cancels_a_booking_of_the_fixture(world: Any) -> None:
    for ref in support.FIXTURE:
        support.call("cancel_or_move", booking_ref=ref, action="cancel")
        assert str(support.field(support.booking(ref), "state")) == "cancelled"


def test_i11_a_cancelled_booking_is_not_cancelled_again(world: Any) -> None:
    support.call("cancel_or_move", booking_ref="BK-2002", action="cancel")
    before = support.state()
    support.call("cancel_or_move", booking_ref="BK-2002", action="cancel")
    assert support.state() == before


def test_i11_an_action_other_than_cancel_or_move_changes_nothing(world: Any) -> None:
    before = support.state()
    support.call("cancel_or_move", booking_ref="BK-2002", action="refund")
    assert support.state() == before
