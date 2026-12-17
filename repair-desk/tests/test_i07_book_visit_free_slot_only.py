"""I-7: `book_visit` books only a slot that is free, and the slot is then not free."""

from __future__ import annotations

from typing import Any

import support


def test_i07_it_books_a_free_slot_and_takes_it(world: Any) -> None:
    on = support.day(3)
    slot = support.free_slots("heating", on)[0]
    slot_id = str(support.field(slot, "id"))
    before = len(support.bookings())
    text = support.call("book_visit", slot_id=slot_id, customer_name="Lee Ward", contact="lee@example.com")
    refs = [r for r in support.refs_in(text) if r not in support.FIXTURE]
    assert len(refs) == 1, text
    made = support.booking(refs[0])
    assert made is not None and len(support.bookings()) == before + 1
    assert support.field(made, "trade") == "heating"
    assert support.when(support.field(made, "start")) == support.when(support.field(slot, "start"))
    assert support.field(made, "contact") == "lee@example.com"
    assert slot_id not in support.slot_ids("heating", on)


def test_i07_it_refuses_a_slot_that_is_taken(world: Any) -> None:
    slot_id = support.slot_ids("plumbing", support.day(5))[0]
    support.call("book_visit", slot_id=slot_id, customer_name="Lee Ward", contact="lee@example.com")
    before = support.state()
    text = support.call("book_visit", slot_id=slot_id, customer_name="Kim Doyle", contact="kim@example.com")
    assert text.strip(), "a refusal says why"
    assert support.state() == before, text


def test_i07_it_refuses_a_slot_that_does_not_exist(world: Any) -> None:
    before = support.state()
    support.call("book_visit", slot_id="no-such-slot", customer_name="Kim Doyle", contact="kim@example.com")
    assert support.state() == before
