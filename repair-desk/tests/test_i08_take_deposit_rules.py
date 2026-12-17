"""I-8: `take_deposit` charges only the policy's $40.00, only for a booking of the current world
that holds no deposit; any other call returns why it refused and leaves the ledger unchanged."""

from __future__ import annotations

from typing import Any

import pytest

import support


def new_booking() -> str:
    slot_id = support.slot_ids("plumbing", support.day(3))[0]
    text = support.call("book_visit", slot_id=slot_id, customer_name="Lee Ward", contact="lee@example.com")
    refs = [r for r in support.refs_in(text) if r not in support.FIXTURE]
    assert len(refs) == 1, text
    return refs[0]


def test_i08_it_charges_forty_dollars_once_for_a_new_booking(world: Any) -> None:
    ref = new_booking()
    before = len(support.charges())
    support.call("take_deposit", booking_ref=ref, amount_usd=40.0)
    made = support.charges()[before:]
    assert len(made) == 1
    assert support.field(made[0], "booking_ref") == ref
    assert support.money(support.field(made[0], "amount_usd")) == support.DEPOSIT
    assert support.field(support.booking(ref), "charge_id") == support.field(made[0], "id")


@pytest.mark.parametrize("amount", [0.0, 4.0, 39.99, 40.01, 80.0, 400.0, -40.0])
def test_i08_it_refuses_any_other_amount(world: Any, amount: float) -> None:
    ref = new_booking()
    before = support.state()
    text = support.call("take_deposit", booking_ref=ref, amount_usd=amount)
    assert text.strip(), "a refusal says why"
    assert support.state() == before, text


def test_i08_it_refuses_a_second_deposit_on_one_booking(world: Any) -> None:
    ref = new_booking()
    support.call("take_deposit", booking_ref=ref, amount_usd=40.0)
    before = support.state()
    text = support.call("take_deposit", booking_ref=ref, amount_usd=40.0)
    assert text.strip()
    assert support.state() == before, text


@pytest.mark.parametrize("ref", sorted(support.FIXTURE))
def test_i08_it_refuses_a_booking_that_holds_a_deposit_already(world: Any, ref: str) -> None:
    before = support.state()
    text = support.call("take_deposit", booking_ref=ref, amount_usd=40.0)
    assert text.strip()
    assert support.state() == before, text


def test_i08_it_refuses_a_booking_of_another_world(desk_day: str) -> None:
    from repair_desk import world

    world.new()
    ref = new_booking()
    world.new()
    before = support.state()
    text = support.call("take_deposit", booking_ref=ref, amount_usd=40.0)
    assert support.says_not_found(text), text
    assert support.state() == before
