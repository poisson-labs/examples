"""I-32: every `paths` entry of every `[depends]` table names a file of the folder, and every
file under `src/repair_desk/` but the two `__init__.py` files is in exactly one table's
`paths`."""

from __future__ import annotations

import tomllib
from collections import Counter
from typing import Any

import support

PARTS = {"repair-desk": ("agent", None), "scheduling": ("service", ["find_slots", "book_visit", "get_booking", "cancel_or_move"]),
         "payments": ("service", ["take_deposit", "cancel_or_move"]), "notifications": ("service", ["send_confirmation"])}


def depends() -> dict[str, Any]:
    return tomllib.loads((support.FOLDER / "poisson.toml").read_text(encoding="utf-8"))["depends"]


def test_i32_the_four_parts_with_their_kinds_and_tools() -> None:
    held = depends()
    assert sorted(held) == sorted(PARTS)
    for name, (kind, tools) in PARTS.items():
        assert held[name]["kind"] == kind and held[name]["version_from"] == "git", name
        if tools is not None:
            assert held[name]["tools"] == tools, name


def test_i32_every_path_names_a_file_of_the_folder() -> None:
    for name, table in depends().items():
        for path in table.get("paths", []):
            target = (support.FOLDER / path).resolve()
            assert target.is_file() and support.FOLDER.resolve() in target.parents, f"{name}: {path}"


def test_i32_every_package_file_is_in_exactly_one_part() -> None:
    counted = Counter(p for table in depends().values() for p in table.get("paths", []))
    files = sorted(p.relative_to(support.FOLDER).as_posix() for p in support.PACKAGE.rglob("*")
                   if p.is_file() and "__pycache__" not in p.parts and p.name != "__init__.py" and p.suffix != ".pyc")
    assert {f: counted[f] for f in files if counted[f] != 1} == {}
    inits = sorted(p.relative_to(support.FOLDER).as_posix() for p in support.PACKAGE.rglob("__init__.py"))
    assert inits == ["src/repair_desk/__init__.py", "src/repair_desk/services/__init__.py"]
