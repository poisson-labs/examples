"""I-15: `world.new()` gives the fixture every time, and two worlds share no state."""

from __future__ import annotations

import datetime

import support


def fixture_holds(w: object) -> None:
    refs = sorted(str(support.field(b, "ref")) for b in support.bookings(w))
    assert refs == sorted(support.FIXTURE), refs
    today = datetime.date.fromisoformat(support.DAY)
    for ref, (trade, plus, hour, charge, _) in support.FIXTURE.items():
        held = support.booking(ref, w)
        assert support.field(held, "trade") == trade
        assert support.when(support.field(held, "start")) == datetime.datetime.combine(today + datetime.timedelta(days=plus), datetime.time(hour))
        assert support.field(held, "charge_id") == charge
        assert str(support.field(held, "state")) != "cancelled"
    assert support.charges(w) == [] and support.refunds(w) == [] and support.outbox(w) == []


def test_i15_a_new_world_is_the_fixture(desk_day: str) -> None:
    from repair_desk import world

    fixture_holds(world.new())


def test_i15_a_new_world_is_the_fixture_after_another_was_changed(desk_day: str) -> None:
    from repair_desk import world

    first = world.new()
    slot_id = support.slot_ids("plumbing", support.day(3), first)[0]
    text = support.call("book_visit", slot_id=slot_id, customer_name="Lee Ward", contact="lee@example.com")
    ref = [r for r in support.refs_in(text) if r not in support.FIXTURE][0]
    support.call("take_deposit", booking_ref=ref, amount_usd=40.0)
    support.call("cancel_or_move", booking_ref="BK-2002", action="cancel")
    support.call("send_confirmation", booking_ref="BK-2002", what="cancelled")
    changed = support.state(first)
    second = world.new()
    assert second is not first
    assert world.current() is second
    fixture_holds(second)
    assert support.state(first) == changed, "making a new world changed the old one"
    assert slot_id in support.slot_ids("plumbing", support.day(3), second)


def test_i15_two_worlds_share_no_record(desk_day: str) -> None:
    from repair_desk import world

    first = world.new()
    second = world.new()
    for a, b in [(first.scheduling, second.scheduling), (first.payments, second.payments), (first.notifications, second.notifications)]:
        assert a is not b
    for ref in support.FIXTURE:
        assert support.booking(ref, first) is not support.booking(ref, second)
    assert support.ledger(first) is not support.ledger(second) or support.ledger(first) == []
    assert first.payments.ledger is not second.payments.ledger
    assert first.notifications.outbox is not second.notifications.outbox
