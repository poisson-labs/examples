"""I-4: no module of the folder reads a clock or a random source other than `clock.today()`;
ids come from the world."""

from __future__ import annotations

import ast
from pathlib import Path

import support

RANDOM_MODULES = {"random", "secrets", "uuid", "time"}
#: Calls that read the date or the time, on a date or time type.
DATE_READS = {"now", "utcnow", "today"}
DATE_OWNERS = {"datetime", "date", "pendulum", "arrow", "Timestamp", "DateTime"}
#: Calls that read the time, on the `time` module.
TIME_READS = {"time", "time_ns", "monotonic", "monotonic_ns", "perf_counter", "perf_counter_ns", "localtime", "gmtime"}
#: Calls that read a random source, however they were imported.
RANDOM_READS = {"urandom", "getrandbits", "uuid1", "uuid4", "token_hex", "token_bytes", "token_urlsafe", "randint",
                "randrange", "random", "choice", "choices", "shuffle", "sample", "SystemRandom"}


def modules() -> list[Path]:
    return sorted(p for p in support.PACKAGE.rglob("*.py") if "__pycache__" not in p.parts)


def _owner(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def readings(path: Path) -> list[str]:
    """Each import of a random or time module, and each call that reads a clock or a random
    source, as `line: what`. A call of the desk's own `clock.today()` is not one."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [f"{node.lineno}: import {a.name}" for a in node.names if a.name.split(".")[0] in RANDOM_MODULES]
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] in RANDOM_MODULES:
            found.append(f"{node.lineno}: from {node.module} import")
        elif isinstance(node, ast.ImportFrom) and node.module == "os" and any(a.name == "urandom" for a in node.names):
            found.append(f"{node.lineno}: from os import urandom")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            name, owner = node.func.attr, _owner(node.func.value)
            if (name in DATE_READS and owner in DATE_OWNERS) or (name in TIME_READS and owner == "time") or name in RANDOM_READS:
                found.append(f"{node.lineno}: {owner}.{name}()")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in RANDOM_READS:
                found.append(f"{node.lineno}: {node.func.id}()")
    return found


def test_i04_the_package_has_modules() -> None:
    assert (support.PACKAGE / "clock.py").is_file()


def test_i04_no_module_but_the_clock_reads_a_clock_or_a_random_source() -> None:
    held = {str(p.relative_to(support.FOLDER)): r for p in modules() if p.name != "clock.py" for r in [readings(p)] if r}
    assert not held, held


def test_i04_the_clock_reads_the_date_only_inside_today() -> None:
    path = support.PACKAGE / "clock.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    assert [f.name for f in functions] == ["today"], "clock.py holds today() and no other function"
    inside = {getattr(n, "lineno", f.lineno) for f in functions for n in ast.walk(f)}
    outside = [r for r in readings(path) if int(r.split(":")[0]) not in inside and "import" not in r]
    assert not outside, outside


def test_i04_today_gives_iso_date_text() -> None:
    import datetime

    from repair_desk import clock

    text = clock.today()
    assert isinstance(text, str) and datetime.date.fromisoformat(text).isoformat() == text
