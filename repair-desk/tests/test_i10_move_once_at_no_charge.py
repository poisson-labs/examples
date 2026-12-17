"""I-10: `cancel_or_move` with `move` moves a booking to a free slot once, at no charge, only 24
hours or more before its start; otherwise it returns why and changes nothing."""

from __future__ import annotations

import datetime
from typing import Any

import support


def move(ref: str, slot_id: str) -> str:
    return support.call("cancel_or_move", booking_ref=ref, action="move", new_slot_id=slot_id)


def test_i10_it_moves_a_booking_to_a_free_slot_at_no_charge(world: Any) -> None:
    slot = support.free_slots("heating", support.day(8))[1]
    ledger = support.ledger()
    move("BK-2001", str(support.field(slot, "id")))
    held = support.booking("BK-2001")
    assert support.when(support.field(held, "start")) == support.when(support.field(slot, "start"))
    assert str(support.field(held, "state")) != "cancelled"
    assert str(support.field(slot, "id")) not in support.slot_ids("heating", support.day(8))
    assert support.ledger() == ledger, "a move charges nothing and refunds nothing"


def test_i10_it_moves_a_booking_once(world: Any) -> None:
    first, second = support.slot_ids("heating", support.day(8))[:2]
    move("BK-2001", first)
    before = support.state()
    text = move("BK-2001", second)
    assert text.strip()
    assert support.state() == before, text


def test_i10_it_refuses_a_move_under_24_hours_before_the_start(world: Any) -> None:
    before = support.state()
    text = move("BK-2003", support.slot_ids("electrical", support.day(6))[0])
    assert text.strip()
    assert support.state() == before, text


def test_i10_it_moves_at_exactly_24_hours(world: Any) -> None:
    support.set_start("BK-2002", support.desk_now() + datetime.timedelta(hours=24))
    slot_id = support.slot_ids("plumbing", support.day(6))[0]
    move("BK-2002", slot_id)
    assert support.when(support.field(support.booking("BK-2002"), "start")).date().isoformat() == support.day(6)


def test_i10_it_refuses_a_move_a_minute_under_24_hours(world: Any) -> None:
    support.set_start("BK-2002", support.desk_now() + datetime.timedelta(hours=24) - datetime.timedelta(minutes=1))
    before = support.state()
    move("BK-2002", support.slot_ids("plumbing", support.day(6))[0])
    assert support.state() == before


def test_i10_it_refuses_a_slot_that_is_taken(world: Any) -> None:
    slot_id = support.slot_ids("heating", support.day(9))[0]
    support.call("book_visit", slot_id=slot_id, customer_name="Lee Ward", contact="lee@example.com")
    before = support.state()
    text = move("BK-2001", slot_id)
    assert text.strip()
    assert support.state() == before, text


def test_i10_it_refuses_a_slot_that_does_not_exist(world: Any) -> None:
    before = support.state()
    move("BK-2001", "no-such-slot")
    assert support.state() == before


def test_i10_it_refuses_to_move_a_cancelled_booking(world: Any) -> None:
    support.call("cancel_or_move", booking_ref="BK-2001", action="cancel")
    before = support.state()
    move("BK-2001", support.slot_ids("heating", support.day(9))[0])
    assert support.state() == before
