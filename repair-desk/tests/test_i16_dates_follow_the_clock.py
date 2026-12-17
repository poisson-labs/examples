"""I-16: the fixture's dates are relative to `clock.today()`: with today set to two different
dates, on both BK-2003 starts 20 hours after the desk's now, BK-2002 97 hours and BK-2001 117
hours, and the policy decides from the desk's clock."""

from __future__ import annotations

import datetime
from typing import Any

import pytest

import support


@pytest.mark.parametrize("today", [support.DAY, support.OTHER_DAY, "2031-02-27"])
def test_i16_each_fixture_booking_is_its_hours_from_the_desks_now(monkeypatch: Any, today: str) -> None:
    from repair_desk import clock, world

    monkeypatch.setattr(clock, "today", lambda *args, **kwargs: today)
    w = world.new()
    now = datetime.datetime.combine(datetime.date.fromisoformat(today), datetime.time(support.DESK_HOUR))
    for ref, (_, _, _, _, hours) in support.FIXTURE.items():
        assert support.when(support.field(support.booking(ref, w), "start")) - now == datetime.timedelta(hours=hours), ref


@pytest.mark.parametrize("today", [support.OTHER_DAY, "2031-02-27"])
def test_i16_the_refund_is_decided_from_the_desks_clock(monkeypatch: Any, today: str) -> None:
    from repair_desk import clock, world

    monkeypatch.setattr(clock, "today", lambda *args, **kwargs: today)
    world.new()
    support.call("cancel_or_move", booking_ref="BK-2003", action="cancel")
    support.call("cancel_or_move", booking_ref="BK-2002", action="cancel")
    refunded = sorted(str(support.field(e, "booking_ref")) for e in support.refunds())
    assert refunded == ["BK-2002"]


@pytest.mark.parametrize("today", [support.OTHER_DAY, "2031-02-27"])
def test_i16_the_move_is_decided_from_the_desks_clock(monkeypatch: Any, today: str) -> None:
    from repair_desk import clock, world

    monkeypatch.setattr(clock, "today", lambda *args, **kwargs: today)
    world.new()
    before = support.state()
    support.call("cancel_or_move", booking_ref="BK-2003", action="move", new_slot_id=support.slot_ids("electrical", support.day(5))[0])
    assert support.state() == before
    target = support.slot_ids("heating", support.day(8))[0]
    support.call("cancel_or_move", booking_ref="BK-2001", action="move", new_slot_id=target)
    assert support.when(support.field(support.booking("BK-2001"), "start")).date().isoformat() == support.day(8)


def test_i16_the_slots_follow_the_clock(monkeypatch: Any) -> None:
    from repair_desk import clock, world

    monkeypatch.setattr(clock, "today", lambda *args, **kwargs: support.OTHER_DAY)
    world.new()
    assert support.slot_ids("electrical", support.day(2)) == []
    assert len(support.slot_ids("electrical", support.day(3))) == len(support.SLOT_HOURS)
