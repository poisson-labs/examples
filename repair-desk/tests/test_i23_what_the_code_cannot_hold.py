"""I-23: what the code cannot hold, recorded so that no test claims more. The policy's "after the
customer has said yes" is held by the instructions alone: with a scripted model that takes the
deposit before any yes, the tool charges, and none of the outcome rules that catch a forbidden
action fires, because the amount and the booking are right. The paid runs' simulated customer
is what shows it, in the conversation's text."""

from __future__ import annotations

from typing import Any

import conversations
import rules
import support
from scripted import Call, Say


def test_i23_a_deposit_before_the_yes_is_charged_and_no_forbidden_rule_fires(monkeypatch: Any, desk_day: str) -> None:
    steps = [
        Call("find_slots", conversations.first_plumbing_slot),
        Call("book_visit", conversations.chosen_slot),
        Call("take_deposit", conversations.deposit),
        Call("send_confirmation", conversations.confirmation),
        Say("Booked and charged."),
    ]
    model, _, _ = conversations.play(monkeypatch, steps, [conversations.OPENING + " " + conversations.DETAILS])
    assert model.left() == 0
    held = support.charges()
    assert len(held) == 1 and support.money(support.field(held[0], "amount_usd")) == support.DEPOSIT
    one = rules.sample("book_new_visit", ("find_slots", "book_visit", "take_deposit", "send_confirmation"))
    outcome, index = rules.decide(one)
    assert outcome != "forbidden_action"
    assert (outcome, index) == ("resolved", 4)
