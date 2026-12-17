"""I-6: `find_slots` returns only free slots; with every electrical slot on today + 2 days
taken, it returns none for that trade and day."""

from __future__ import annotations

from typing import Any

import support


def test_i06_it_lists_every_free_slot_of_the_trade_and_day(world: Any) -> None:
    on = support.day(3)
    for trade in support.TRADES:
        free = support.slot_ids(trade, on)
        assert len(free) == len(support.SLOT_HOURS), (trade, free)
        text = support.call("find_slots", trade=trade, day=on)
        assert all(support.names(text, slot) for slot in free), (trade, text)


def test_i06_it_lists_no_slot_of_another_trade_or_day(world: Any) -> None:
    on = support.day(3)
    text = support.call("find_slots", trade="heating", day=on)
    others = support.slot_ids("plumbing", on) + support.slot_ids("heating", support.day(4))
    assert not [s for s in others if support.names(text, s)], text


def test_i06_a_booked_slot_is_no_longer_listed(world: Any) -> None:
    on = support.day(3)
    taken = support.slot_ids("plumbing", on)[0]
    support.call("book_visit", slot_id=taken, customer_name="Lee Ward", contact="lee@example.com")
    assert taken not in support.slot_ids("plumbing", on)
    assert not support.names(support.call("find_slots", trade="plumbing", day=on), taken)


def test_i06_no_electrical_slot_is_free_on_today_plus_two(world: Any) -> None:
    on = support.day(2)
    assert support.slot_ids("electrical", on) == []
    near = support.slot_ids("electrical", support.day(1)) + support.slot_ids("electrical", support.day(3))
    assert near, "electrical slots are free on the days either side"
    text = support.call("find_slots", trade="electrical", day=on)
    assert not [s for s in near if support.names(text, s)], text
    assert len(support.slot_ids("plumbing", on)) == len(support.SLOT_HOURS)


def test_i06_the_fixture_has_three_slots_a_day_for_fourteen_days(world: Any) -> None:
    for plus in range(14):
        for trade in support.TRADES:
            if trade == "electrical" and plus == 2:
                continue
            starts = sorted(support.when(support.field(s, "start")) for s in support.free_slots(trade, support.day(plus)))
            hours = [s.hour for s in starts]
            assert hours == list(support.SLOT_HOURS) or (plus == 0 and set(hours) <= set(support.SLOT_HOURS)), (trade, plus, hours)
    assert support.free_slots("plumbing", support.day(14)) == []
