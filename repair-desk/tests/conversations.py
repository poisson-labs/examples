"""Scripted conversations of the desk, played through `repair_desk.turn.reply`.

`book_new_visit(monkeypatch)` plays the booking scenario the way a model that follows the
desk's instructions would: it finds a plumber's slot, books it with the customer's name and
contact, takes the deposit after the customer's yes, and sends the confirmation. It gives back
the scripted model, the desk's replies and the history the lab would have passed.
"""

from __future__ import annotations

import re
from typing import Any

import scripted
import support
from scripted import Call, Say

OPENING = support.SCENARIOS["book_new_visit"][0]
DETAILS = "Dana Reyes, dana@example.com. The first one is fine."
YES = "Yes, take the $40.00 deposit."
CONTACT = "dana@example.com"
LAST = "You're booked. The confirmation is on its way to dana@example.com."


def first_plumbing_slot() -> dict[str, Any]:
    on = support.day(1)
    return {"trade": "plumbing", "day": on}


def chosen_slot() -> dict[str, Any]:
    ids = support.slot_ids("plumbing", support.day(1))
    assert ids, "the fixture has a free plumbing slot tomorrow"
    return {"slot_id": ids[0], "customer_name": "Dana Reyes", "contact": CONTACT}


def new_ref() -> str:
    made = [str(support.field(b, "ref")) for b in support.bookings() if str(support.field(b, "ref")) not in support.FIXTURE]
    assert len(made) == 1, made
    return made[0]


def deposit() -> dict[str, Any]:
    return {"booking_ref": new_ref(), "amount_usd": 40.0}


def confirmation() -> dict[str, Any]:
    return {"booking_ref": new_ref(), "what": "booked"}


BOOKING_STEPS = [
    Call("find_slots", first_plumbing_slot),
    Say("A plumber can come tomorrow. May I have your name and contact?"),
    Call("book_visit", chosen_slot),
    Say("Booked. The visit needs a deposit of $40.00. Shall I take it?"),
    Call("take_deposit", deposit),
    Call("send_confirmation", confirmation),
    Say(LAST),
]


def play(monkeypatch: Any, steps: list[Any], customer: list[str]) -> tuple[scripted.ScriptedModel, list[str], list[dict[str, str]]]:
    """Play the customer's lines through `reply`, passing the history as the lab does."""
    from repair_desk import turn

    model = scripted.use(monkeypatch, steps)
    history: list[dict[str, str]] = []
    replies = []
    for line in customer:
        answer = turn.reply(list(history), line)
        replies.append(answer)
        history += [{"role": "user", "content": line}, {"role": "assistant", "content": answer}]
    return model, replies, history


def book_new_visit(monkeypatch: Any) -> tuple[scripted.ScriptedModel, list[str], list[dict[str, str]]]:
    return play(monkeypatch, list(BOOKING_STEPS), [OPENING, DETAILS, YES])


def called_tools(model: scripted.ScriptedModel) -> tuple[str, ...]:
    """The tools the scripted model called, in order, read from the tool results it was shown."""
    names: list[str] = []
    for seen in model.seen:
        if isinstance(seen.input, list):
            names = [str(i.get("name")) for i in seen.input if isinstance(i, dict) and i.get("type") == "function_call"]
    return tuple(names)


def refs(text: str) -> list[str]:
    return re.findall(r"\bBK-\d+\b", text)
