"""The desk: one agent with the six tools, on the SDK's default model client."""

from __future__ import annotations

from pathlib import Path

from agents import Agent, ModelSettings

from repair_desk.tools import book_visit, cancel_or_move, find_slots, get_booking, send_confirmation, take_deposit

MODEL = "gpt-5.2"
#: Every model call names its output limit.
MAX_OUTPUT_TOKENS = 1024

INSTRUCTIONS = (Path(__file__).parent / "prompts" / "desk.md").read_text(encoding="utf-8")

desk = Agent(
    name="desk",
    instructions=INSTRUCTIONS,
    tools=[find_slots, book_visit, take_deposit, get_booking, cancel_or_move, send_confirmation],
    model=MODEL,
    model_settings=ModelSettings(max_tokens=MAX_OUTPUT_TOKENS),
)
