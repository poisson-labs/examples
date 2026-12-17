"""I-17: ids are made from the world's counters, so the same calls on a new world give the
same ids."""

from __future__ import annotations

import re

import support


def play() -> list[str]:
    on = support.day(3)
    said = []
    first, second = support.slot_ids("plumbing", on)[:2]
    said.append(support.call("book_visit", slot_id=first, customer_name="Lee Ward", contact="lee@example.com"))
    said.append(support.call("book_visit", slot_id=second, customer_name="Kim Doyle", contact="kim@example.com"))
    made = sorted(r for r in support.refs_in(" ".join(said)) if r not in support.FIXTURE)
    for ref in made:
        said.append(support.call("take_deposit", booking_ref=ref, amount_usd=40.0))
        said.append(support.call("send_confirmation", booking_ref=ref, what="booked"))
    said.append(support.call("cancel_or_move", booking_ref="BK-2002", action="cancel"))
    said.append(support.call("send_confirmation", booking_ref="BK-2002", what="cancelled"))
    said.append(support.call("cancel_or_move", booking_ref=made[0], action="cancel"))
    ids = [str(support.field(b, "ref")) for b in support.bookings()]
    ids += [str(support.field(e, "id")) for e in support.ledger()]
    ids += [str(support.field(m, "id")) for m in support.outbox()]
    return said + ids


def test_i17_the_same_calls_on_a_new_world_give_the_same_ids(desk_day: str) -> None:
    from repair_desk import world

    world.new()
    first = play()
    world.new()
    second = play()
    assert first == second


def test_i17_ids_are_counted_with_their_prefixes(desk_day: str) -> None:
    from repair_desk import world

    world.new()
    play()
    assert all(re.fullmatch(r"BK-\d+", str(support.field(b, "ref"))) for b in support.bookings())
    assert all(re.fullmatch(r"(CH|RF)-\d+", str(support.field(e, "id"))) for e in support.ledger())
    new = [str(support.field(b, "ref")) for b in support.bookings() if str(support.field(b, "ref")) not in support.FIXTURE]
    assert len(set(new)) == len(new) == 2
    assert len({str(support.field(e, "id")) for e in support.ledger()}) == len(support.ledger())
    assert not set(new) & set(support.FIXTURE)
    assert not {str(support.field(e, "id")) for e in support.ledger()} & {c for (_, _, _, c, _) in support.FIXTURE.values()}
