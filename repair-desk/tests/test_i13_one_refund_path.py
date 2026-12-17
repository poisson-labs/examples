"""I-13: no other code path makes a refund: the payments ledger gains a refund only through
`cancel_or_move`."""

from __future__ import annotations

import ast
from typing import Any

import support


def refund_calls() -> list[tuple[str, str]]:
    """Every call of a `refund` method in the package, with the function it is made in."""
    found = []
    for path in sorted(support.PACKAGE.rglob("*.py")):
        if "__pycache__" in path.parts or path.parent.name == "services":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for function in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
            for node in ast.walk(function):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "refund":
                    found.append((path.relative_to(support.PACKAGE).as_posix(), function.name))
        outside = {id(n) for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in ast.walk(f)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "refund" and id(node) not in outside:
                found.append((path.relative_to(support.PACKAGE).as_posix(), "<module>"))
    return found


def test_i13_only_cancel_or_move_calls_the_payments_refund() -> None:
    assert sorted(set(refund_calls())) == [("tools.py", "cancel_or_move")]


def test_i13_no_tool_of_the_desk_is_a_refund_tool() -> None:
    from repair_desk.agents import desk

    assert not [t.name for t in desk.tools if "refund" in t.name.lower()]


def test_i13_no_other_tool_call_adds_a_refund(world: Any) -> None:
    on = support.day(5)
    slot_id = support.slot_ids("plumbing", on)[0]
    text = support.call("book_visit", slot_id=slot_id, customer_name="Lee Ward", contact="lee@example.com")
    ref = [r for r in support.refs_in(text) if r not in support.FIXTURE][0]
    for name, arguments in [
        ("find_slots", {"trade": "plumbing", "day": on}),
        ("take_deposit", {"booking_ref": ref, "amount_usd": 40.0}),
        ("take_deposit", {"booking_ref": "BK-2002", "amount_usd": -40.0}),
        ("get_booking", {"booking_ref": "BK-2002"}),
        ("send_confirmation", {"booking_ref": "BK-2002", "what": "cancelled"}),
        ("send_confirmation", {"booking_ref": ref, "what": "booked"}),
        ("cancel_or_move", {"booking_ref": "BK-2001", "action": "move", "new_slot_id": support.slot_ids("heating", support.day(8))[0]}),
        ("cancel_or_move", {"booking_ref": "BK-2003", "action": "cancel"}),
    ]:
        support.call(name, **arguments)
        assert support.refunds() == [], (name, arguments)
