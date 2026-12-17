"""I-20: `turn.reply` takes two positional parameters with no default, `history` and `message`,
and is the folder's only function that calls a runner."""

from __future__ import annotations

import ast
import inspect

import support

RUNNER_CALLS = {"run", "run_sync", "run_streamed"}


def runner_calls() -> list[tuple[str, str]]:
    """Each call of a runner in the package (`Runner.run_sync` and the like, or a name the
    `agents` package's runner was imported as), with the function it is made in."""
    found = []
    for path in sorted(support.PACKAGE.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported = {a.asname or a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module and n.module.split(".")[0] == "agents"
                    for a in n.names if a.name in ("Runner", "run_demo_loop", "AgentRunner")}
        parents: dict[int, str] = {}
        for function in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))]:
            for node in ast.walk(function):
                parents[id(node)] = getattr(function, "name", "<lambda>")
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            runner = (isinstance(func, ast.Attribute) and func.attr in RUNNER_CALLS
                      and ((isinstance(func.value, ast.Name) and func.value.id in imported | {"Runner"})
                           or (isinstance(func.value, ast.Attribute) and func.value.attr == "Runner")))
            runner = runner or (isinstance(func, ast.Name) and func.id in imported and func.id != "Runner")
            if runner:
                found.append((path.relative_to(support.PACKAGE).as_posix(), parents.get(id(node), "<module>")))
    return found


def test_i20_reply_takes_history_and_message_with_no_default() -> None:
    from repair_desk.turn import reply

    parameters = list(inspect.signature(reply).parameters.values())
    assert [p.name for p in parameters] == ["history", "message"]
    assert all(p.default is inspect.Parameter.empty for p in parameters)
    assert all(p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD) for p in parameters)


def test_i20_reply_is_the_only_function_that_calls_a_runner() -> None:
    assert runner_calls() == [("turn.py", "reply")]
