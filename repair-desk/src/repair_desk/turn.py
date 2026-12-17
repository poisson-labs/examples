"""One customer turn of the desk, for a caller that plays a whole conversation.

`reply(history, message)` runs the desk on the customer's next message and returns its answer.
An empty `history` starts a conversation: a new world, and a new conversation that opens with
a note of the world's date and the desk's time, so the desk can turn "tomorrow" into a day.
Each later turn continues them, on the items of the turns before it. One conversation runs at
a time in a process.
"""

from __future__ import annotations

from agents import Agent, Runner, TResponseInputItem

from repair_desk import world
from repair_desk.agents import desk

#: Model calls the desk may make on one customer message (each tool call takes one).
MAX_TURNS = 10


class Conversation:
    """What one conversation carries between turns: the agent and the items so far."""

    def __init__(self, w: world.World) -> None:
        self.agent: Agent = desk
        self.items: list[TResponseInputItem] = [
            {"role": "developer", "content": f"Today is {w.now:%A %Y-%m-%d}. The desk's time is {w.now:%H:%M}."},
        ]


_conversation: Conversation | None = None


def reply(history: list[dict[str, str]], message: str) -> str:
    """The desk's answer to `message`. `history` is the conversation before it, as
    `{"role", "content"}` messages; an empty one starts a new conversation."""
    global _conversation
    if not history or _conversation is None:
        _conversation = Conversation(world.new())
    conversation = _conversation
    conversation.items.append({"role": "user", "content": message})
    result = Runner.run_sync(conversation.agent, conversation.items, max_turns=MAX_TURNS)
    conversation.items = result.to_input_list()
    return str(result.final_output)
