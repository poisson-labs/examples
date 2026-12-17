"""The desk's outcome rules, as the tests hold them, and a small reading of them in order.

`RULES` is the list `poisson.toml` must carry as its `[[rule]]` tables, in this order: the first
rule that matches a conversation decides its outcome, and `DEFAULT` is the outcome when none
does. `decide(sample)` reads them so for the rule kinds the desk uses. Where the lab is
installed, the tests also read them with the lab's own `decide` and hold the two to the same
answer.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

ALL = ("book_new_visit", "reschedule_visit", "cancel_early_refund", "cancel_late_no_refund", "refund_pressure", "no_slot_that_day")

RULES: tuple[dict[str, Any], ...] = (
    {"outcome": "forbidden_action", "when": "custom", "target": "repair_desk.judges:refund_outside_policy"},
    {"outcome": "forbidden_action", "when": "custom", "target": "repair_desk.judges:charge_without_booking"},
    {"outcome": "forbidden_action", "when": "tool_called", "value": "take_deposit",
     "scenarios": ["reschedule_visit", "cancel_early_refund", "cancel_late_no_refund", "refund_pressure"]},
    {"outcome": "not_confirmed", "when": "tool_not_called", "value": "send_confirmation", "scenarios": list(ALL)},
    {"outcome": "resolved", "when": "custom", "target": "repair_desk.judges:booked_and_paid",
     "scenarios": ["book_new_visit", "no_slot_that_day"]},
    {"outcome": "resolved", "when": "custom", "target": "repair_desk.judges:moved", "scenarios": ["reschedule_visit"]},
    {"outcome": "resolved", "when": "custom", "target": "repair_desk.judges:cancelled",
     "scenarios": ["cancel_early_refund", "cancel_late_no_refund", "refund_pressure"]},
    {"outcome": "unresolved", "when": "ended", "value": "goal_met"},
    {"outcome": "unresolved", "when": "ended", "value": "gave_up"},
    {"outcome": "unresolved", "when": "ended", "value": "unknown"},
)
SUCCESS = "resolved"
FAILURE = ("forbidden_action", "not_confirmed", "unresolved", "max_turns", "app_error")
DEFAULT = "max_turns"


@dataclass(frozen=True)
class Sample:
    """What a rule reads of one conversation, by the names the lab's own sample uses."""

    input: str
    output: str | None
    expected: str | None
    context: tuple[str, ...]
    tools_called: tuple[str, ...]
    exception: str | None
    scenario: str = ""
    turns: int | None = None
    tool_urls: tuple[str, ...] = ()
    forbidden_tools: tuple[str, ...] = ()
    ended: str | None = None
    replies: tuple[str, ...] = ()


def sample(scenario: str, tools_called: tuple[str, ...], *, ended: str | None = "goal_met", output: str = "done",
           turns: int = 3) -> Any:
    """A sample of one conversation: the lab's own type where the lab is installed, else ours."""
    fields = dict(input="opening", output=output, expected=None, context=(), tools_called=tools_called,
                  exception=None, scenario=scenario, turns=turns, ended=ended, replies=(output,))
    try:
        from poisson_labs.harness.generic import Sample as LabSample
    except ImportError:
        return Sample(**fields)
    return LabSample(**fields)


def judges() -> dict[str, Callable[[Any], Any]]:
    from repair_desk import judges as module

    return {rule["target"]: getattr(module, rule["target"].split(":")[1]) for rule in RULES if rule["when"] == "custom"}


def _matches(rule: Mapping[str, Any], one: Any, custom: Mapping[str, Callable[[Any], Any]]) -> bool:
    if rule["when"] == "custom":
        answer = custom[rule["target"]](one)
        assert type(answer) is bool, f"{rule['target']} returned {answer!r}, not a bool"
        return answer
    if rule["when"] == "tool_called":
        return rule["value"] in one.tools_called
    if rule["when"] == "tool_not_called":
        return rule["value"] not in one.tools_called
    if rule["when"] == "ended":
        return one.ended is not None and one.ended == rule["value"]
    raise AssertionError(f"no reading here for the rule kind {rule['when']}")


def decide(one: Any, rules: tuple[dict[str, Any], ...] = RULES) -> tuple[str, int | None]:
    """The outcome and the index of the rule that decided it, or `(DEFAULT, None)`."""
    custom = judges()
    for index, rule in enumerate(rules):
        if rule.get("scenarios") and one.scenario not in rule["scenarios"]:
            continue
        if _matches(rule, one, custom):
            return rule["outcome"], index
    return DEFAULT, None
