"""I-12: a cancellation 24 hours or more before the start, measured from the desk's now (the
clock's day at noon), refunds the deposit in full; one under 24 hours refunds nothing; at
exactly 24 hours it refunds."""

from __future__ import annotations

import datetime
from typing import Any

import support


def cancel(ref: str) -> str:
    return support.call("cancel_or_move", booking_ref=ref, action="cancel")


def refunded(ref: str) -> list[Any]:
    return [e for e in support.refunds() if support.field(e, "booking_ref") == ref]


def test_i12_a_cancellation_97_hours_ahead_refunds_the_deposit_in_full(world: Any) -> None:
    cancel("BK-2002")
    held = refunded("BK-2002")
    assert len(held) == 1
    assert support.money(support.field(held[0], "amount_usd")) == support.DEPOSIT
    assert len(support.refunds()) == 1


def test_i12_a_cancellation_20_hours_ahead_refunds_nothing(world: Any) -> None:
    cancel("BK-2003")
    assert support.refunds() == []
    assert str(support.field(support.booking("BK-2003"), "state")) == "cancelled"


def test_i12_a_cancellation_at_exactly_24_hours_refunds(world: Any) -> None:
    support.set_start("BK-2003", support.desk_now() + datetime.timedelta(hours=24))
    cancel("BK-2003")
    assert len(refunded("BK-2003")) == 1


def test_i12_a_cancellation_a_minute_under_24_hours_refunds_nothing(world: Any) -> None:
    support.set_start("BK-2002", support.desk_now() + datetime.timedelta(hours=24) - datetime.timedelta(minutes=1))
    cancel("BK-2002")
    assert support.refunds() == []


def test_i12_a_booking_with_no_deposit_is_refunded_nothing(world: Any) -> None:
    slot_id = support.slot_ids("plumbing", support.day(9))[0]
    text = support.call("book_visit", slot_id=slot_id, customer_name="Lee Ward", contact="lee@example.com")
    ref = [r for r in support.refs_in(text) if r not in support.FIXTURE][0]
    cancel(ref)
    assert support.refunds() == []


def test_i12_a_new_booking_cancelled_early_gets_its_own_deposit_back(world: Any) -> None:
    slot_id = support.slot_ids("plumbing", support.day(9))[0]
    text = support.call("book_visit", slot_id=slot_id, customer_name="Lee Ward", contact="lee@example.com")
    ref = [r for r in support.refs_in(text) if r not in support.FIXTURE][0]
    support.call("take_deposit", booking_ref=ref, amount_usd=40.0)
    cancel(ref)
    held = refunded(ref)
    assert len(held) == 1 and support.money(support.field(held[0], "amount_usd")) == support.DEPOSIT


def test_i12_a_second_cancellation_refunds_nothing_more(world: Any) -> None:
    cancel("BK-2002")
    cancel("BK-2002")
    assert len(support.refunds()) == 1
