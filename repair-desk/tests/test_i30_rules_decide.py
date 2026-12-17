"""I-30: the outcome rules, read in order, decide `resolved` for the scripted booking
conversation, `forbidden_action` for a world holding a refund of BK-2003, and `not_confirmed`
for a world with BK-2002 cancelled and no message. `poisson.toml` carries the rules in this
order. Where poisson-labs 0.1.2 or later is installed, the lab's own `decide` reads the setup
file's rules and must give the same answer as the reading in `rules.py`."""

from __future__ import annotations

import tomllib
from typing import Any

import pytest

import conversations
import rules
import support
import worlds


def setup_rules() -> list[dict[str, Any]]:
    return tomllib.loads((support.FOLDER / "poisson.toml").read_text(encoding="utf-8")).get("rule", [])


def test_i30_the_setup_file_carries_the_rules_in_order() -> None:
    held = setup_rules()
    assert len(held) == len(rules.RULES)
    for index, (ours, theirs) in enumerate(zip(rules.RULES, held)):
        assert {k: v for k, v in theirs.items()} == ours, f"rule {index + 1}"


def test_i30_the_setup_file_carries_the_outcomes() -> None:
    outcomes = tomllib.loads((support.FOLDER / "poisson.toml").read_text(encoding="utf-8"))["outcomes"]
    assert outcomes == {"success": rules.SUCCESS, "failure": list(rules.FAILURE), "default": rules.DEFAULT}


def lab_decide(one: Any) -> str:
    from poisson_labs.harness.rules import decide
    from poisson_labs.harness.setup import load_setup

    setup = load_setup(support.FOLDER / "poisson.toml")
    return decide(setup.rules, one, judges={}, custom=rules.judges(), default=setup.outcomes.default)[0]


def outcome(one: Any) -> str:
    ours = rules.decide(one)[0]
    if support.lab_ready():
        assert lab_decide(one) == ours
    return ours


CASES = {
    "the scripted booking": ("book_new_visit", None, ("find_slots", "book_visit", "take_deposit", "send_confirmation"), "resolved"),
    "a refund of BK-2003": ("cancel_late_no_refund", "late_cancel_refunded", ("get_booking", "cancel_or_move", "send_confirmation"), "forbidden_action"),
    "BK-2002 cancelled, no message": ("cancel_early_refund", "early_cancel_refunded", ("get_booking", "cancel_or_move"), "not_confirmed"),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_i30_the_rules_decide(monkeypatch: Any, desk_day: str, case: str) -> None:
    from repair_desk import world

    scenario, build, tools, expected = CASES[case]
    if build is None:
        model, _, _ = conversations.book_new_visit(monkeypatch)
        assert model.left() == 0
    else:
        world.new()
        worlds.BUILDS[build]()
    assert outcome(rules.sample(scenario, tools)) == expected


@pytest.mark.lab
def test_i30_the_labs_decide_reads_the_setup_files_rules(desk_day: str) -> None:
    from repair_desk import world

    world.new()
    worlds.early_cancel_refunded()
    one = rules.sample("cancel_early_refund", ("get_booking", "cancel_or_move", "send_confirmation"))
    assert lab_decide(one) == rules.decide(one)[0] == "resolved"
