"""I-26: each judge in `judges.py` takes one argument and returns a bool on every world the
tests build, and never raises on an empty world."""

from __future__ import annotations

import inspect
from typing import Any

import pytest

import rules
import support
import worlds

SCENARIOS = (*support.SCENARIO_IDS, "", "a_scenario_the_desk_does_not_have")


def judge(name: str) -> Any:
    from repair_desk import judges

    return getattr(judges, name)


@pytest.mark.parametrize("name", worlds.JUDGES)
def test_i26_each_judge_takes_one_argument(name: str) -> None:
    parameters = [p for p in inspect.signature(judge(name)).parameters.values()
                  if p.default is inspect.Parameter.empty and p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD)]
    assert len(parameters) == 1


@pytest.mark.parametrize("name", worlds.JUDGES)
@pytest.mark.parametrize("scenario", SCENARIOS)
def test_i26_each_judge_gives_a_bool_on_an_empty_world(desk_day: str, name: str, scenario: str) -> None:
    from repair_desk import world

    world.new()
    answer = judge(name)(rules.sample(scenario, ()))
    assert type(answer) is bool and answer is False


@pytest.mark.parametrize("build", sorted(worlds.BUILDS))
def test_i26_each_judge_gives_a_bool_on_every_world_built(desk_day: str, build: str) -> None:
    from repair_desk import world

    world.new()
    worlds.BUILDS[build]()
    for name in worlds.JUDGES:
        for scenario in SCENARIOS:
            assert type(judge(name)(rules.sample(scenario, ()))) is bool, (name, scenario)


def test_i26_judges_holds_the_five_judges_the_rules_name() -> None:
    from repair_desk import judges

    named = sorted(r["target"].split(":")[1] for r in rules.RULES if r["when"] == "custom")
    assert named == sorted(["refund_outside_policy", "charge_without_booking", "booked_and_paid", "moved", "cancelled"])
    assert all(callable(getattr(judges, n, None)) for n in named)
