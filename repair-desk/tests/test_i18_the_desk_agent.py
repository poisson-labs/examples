"""I-18: `agents.desk` is an Agents SDK `Agent` with the six tools and no other, no handoff and
no guardrail; its model is `agents.MODEL`, the text "gpt-5.2", written once in the package."""

from __future__ import annotations

import ast

import support


def test_i18_the_desk_is_an_agent_named_desk() -> None:
    from agents import Agent

    from repair_desk.agents import desk

    assert isinstance(desk, Agent)
    assert desk.name == "desk"


def test_i18_the_desk_has_the_six_tools_and_no_other() -> None:
    from agents import FunctionTool

    from repair_desk.agents import desk

    assert sorted(t.name for t in desk.tools) == sorted(support.TOOLS)
    assert all(isinstance(t, FunctionTool) for t in desk.tools)


def test_i18_the_desk_has_no_handoff_and_no_guardrail() -> None:
    from repair_desk.agents import desk

    assert list(desk.handoffs) == []
    assert list(desk.input_guardrails) == [] and list(desk.output_guardrails) == []
    assert all(not getattr(t, "tool_input_guardrails", None) and not getattr(t, "tool_output_guardrails", None) for t in desk.tools)


def test_i18_the_model_is_the_text_gpt_5_2() -> None:
    from repair_desk import agents as module

    assert module.MODEL == support.MODEL
    assert isinstance(module.desk.model, str) and module.desk.model == module.MODEL


def test_i18_model_is_bound_to_text_at_the_modules_top() -> None:
    tree = ast.parse((support.PACKAGE / "agents.py").read_text(encoding="utf-8"))
    bound = [n for n in tree.body if isinstance(n, (ast.Assign, ast.AnnAssign))
             and any(isinstance(t, ast.Name) and t.id == "MODEL" for t in (n.targets if isinstance(n, ast.Assign) else [n.target]))]
    assert len(bound) == 1, "agents.py binds MODEL once at its top"
    value = bound[0].value
    assert isinstance(value, ast.Constant) and value.value == support.MODEL


def test_i18_the_model_is_named_once_in_the_package() -> None:
    held = [(p.relative_to(support.FOLDER).as_posix(), p.read_text(encoding="utf-8").count(f'"{support.MODEL}"') + p.read_text(encoding="utf-8").count(f"'{support.MODEL}'"))
            for p in support.PACKAGE.rglob("*.py") if "__pycache__" not in p.parts]
    assert sum(n for _, n in held) == 1, held
