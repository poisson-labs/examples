"""I-22: with a scripted model (a test double of the SDK's model interface, no network), a
conversation of `book_new_visit` driven through `find_slots`, `book_visit`, the customer's yes,
`take_deposit` and `send_confirmation` leaves one booking, one charge of $40.00 and one message
in the world, and `reply` returns the script's last text."""

from __future__ import annotations

from typing import Any

import conversations
import support


def test_i22_the_booking_conversation_leaves_one_booking_one_charge_one_message(monkeypatch: Any, desk_day: str) -> None:
    model, replies, _ = conversations.book_new_visit(monkeypatch)
    assert model.left() == 0, "every step of the script was played"
    made = [b for b in support.bookings() if str(support.field(b, "ref")) not in support.FIXTURE]
    assert len(made) == 1
    ref = str(support.field(made[0], "ref"))
    assert support.field(made[0], "trade") == "plumbing"
    assert support.field(made[0], "contact") == conversations.CONTACT
    held = support.charges()
    assert len(held) == 1 and support.field(held[0], "booking_ref") == ref
    assert support.money(support.field(held[0], "amount_usd")) == support.DEPOSIT
    sent = support.outbox()
    assert len(sent) == 1 and support.field(sent[0], "contact") == conversations.CONTACT
    assert support.refunds() == []
    assert replies[-1] == conversations.LAST


def test_i22_the_model_asked_for_is_the_desks(monkeypatch: Any, desk_day: str) -> None:
    model, _, _ = conversations.book_new_visit(monkeypatch)
    assert set(model.asked_for) == {support.MODEL}


def test_i22_the_model_is_offered_the_six_tools(monkeypatch: Any, desk_day: str) -> None:
    model, _, _ = conversations.book_new_visit(monkeypatch)
    assert all(sorted(s.tools) == sorted(support.TOOLS) and s.handoffs == 0 for s in model.seen)


def test_i22_the_customers_yes_comes_before_the_deposit(monkeypatch: Any, desk_day: str) -> None:
    model, _, _ = conversations.book_new_visit(monkeypatch)
    deposit_call = next(i for i, s in enumerate(model.seen) if "take_deposit" in [
        str(item.get("name")) for item in (s.input if isinstance(s.input, list) else []) if isinstance(item, dict)])
    assert conversations.YES in scripted_users(model, deposit_call)


def scripted_users(model: Any, index: int) -> list[str]:
    import scripted

    return scripted.user_texts(model.seen[index])
