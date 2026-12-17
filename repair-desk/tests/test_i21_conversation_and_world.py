"""I-21: `reply` with an empty history starts a new world and a new conversation; a later call
with a history continues the same ones."""

from __future__ import annotations

from typing import Any

import scripted
import support
from scripted import Call, Say


def test_i21_an_empty_history_starts_a_new_world_and_a_later_call_keeps_it(monkeypatch: Any, desk_day: str) -> None:
    from repair_desk import turn, world

    scripted.use(monkeypatch, [
        Call("cancel_or_move", {"booking_ref": "BK-2002", "action": "cancel"}),
        Say("Cancelled."),
        Call("get_booking", {"booking_ref": "BK-2002"}),
        Say("It is cancelled."),
        Call("get_booking", {"booking_ref": "BK-2002"}),
        Say("It is booked."),
    ])
    stale = world.new()
    turn.reply([], "Please cancel BK-2002.")
    first = world.current()
    assert first is not stale
    assert str(support.field(support.booking("BK-2002"), "state")) == "cancelled"
    turn.reply([{"role": "user", "content": "Please cancel BK-2002."}, {"role": "assistant", "content": "Cancelled."}],
               "Is it cancelled?")
    assert world.current() is first
    turn.reply([], "Is BK-2002 still on?")
    assert world.current() is not first
    assert str(support.field(support.booking("BK-2002"), "state")) != "cancelled"


def test_i21_a_later_call_shows_the_model_the_conversation_so_far(monkeypatch: Any, desk_day: str) -> None:
    from repair_desk import turn

    model = scripted.use(monkeypatch, [Say("Hello."), Say("Still here."), Say("New start.")])
    turn.reply([], "first line")
    turn.reply([{"role": "user", "content": "first line"}, {"role": "assistant", "content": "Hello."}], "second line")
    assert scripted.user_texts(model.seen[1]) == ["first line", "second line"]
    turn.reply([], "third line")
    assert scripted.user_texts(model.seen[2]) == ["third line"]
