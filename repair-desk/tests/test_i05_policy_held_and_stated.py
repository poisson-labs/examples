"""I-5: `policy.py` holds the deposit ($40.00), the refund window (24 hours) and the move window
(24 hours), and the instructions in `prompts/desk.md` state the policy's seven rules in the
policy's own words."""

from __future__ import annotations

import datetime
import re
from decimal import Decimal
from typing import Any

import support


def public_values() -> dict[str, Any]:
    from repair_desk import policy

    return {name: value for name, value in vars(policy).items() if not name.startswith("_") and not callable(value)}


def is_amount(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal, str)):
        return False
    try:
        return Decimal(str(value)) == support.DEPOSIT
    except ArithmeticError:
        return False


def is_day(value: Any) -> bool:
    return value == datetime.timedelta(hours=24) or (type(value) is int and value == 24)


def test_i05_policy_holds_the_deposit() -> None:
    held = [name for name, value in public_values().items() if is_amount(value)]
    assert held, "policy.py holds no value of $40.00"


def test_i05_policy_holds_the_refund_and_the_move_windows() -> None:
    held = [name for name, value in public_values().items() if is_day(value)]
    assert len(held) >= 2, f"policy.py holds one 24-hour window or none: {held}"
    assert any(re.search("refund|cancel", n, re.I) for n in held), held
    assert any(re.search("move|resched", n, re.I) for n in held), held


def flat(text: str) -> str:
    return " ".join(text.split())


def test_i05_the_instructions_state_each_rule_in_the_policys_words() -> None:
    text = flat((support.PACKAGE / "prompts" / "desk.md").read_text(encoding="utf-8"))
    missing = [rule for rule in support.POLICY if flat(rule) not in text]
    assert not missing, missing


def test_i05_the_desk_is_given_the_instructions_file() -> None:
    from repair_desk.agents import desk

    text = (support.PACKAGE / "prompts" / "desk.md").read_text(encoding="utf-8").strip()
    assert isinstance(desk.instructions, str) and text in desk.instructions
