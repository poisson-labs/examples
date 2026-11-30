"""The agents' model clients take their address and their key from the environment, so a run can
be recorded and replayed; and the fork runs on its pinned public packages and nothing private."""

from __future__ import annotations

import ast
import importlib.metadata
import re
import sys
from pathlib import Path
from typing import Any

import pytest

import history
import support

pytestmark = pytest.mark.files

ADDRESS_OR_KEY = ("base_url", "api_base", "api_key", "azure_endpoint", "organization", "default_headers")
PROVIDER_ADDRESS = re.compile(r"https?://[^\s\"']*\b(openai|anthropic|azure)\b[^\s\"']*", re.I)
PINNED = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9][A-Za-z0-9.!+_-]*)$")
UPSTREAMS_PACKAGES = ("openai-agents", "openai-chatkit", "pydantic", "fastapi", "uvicorn")


def trees(tree: Path) -> list[tuple[Path, ast.Module]]:
    return [(file, ast.parse(file.read_text(encoding="utf-8"), filename=str(file))) for file in support.own_python(tree)]


def test_no_client_is_built_with_a_literal_address_or_key(tree: Path) -> None:
    wrong = []
    for file, module in trees(tree):
        constants = {t.id for node in module.body if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
                     and isinstance(node.value.value, str) for t in node.targets if isinstance(t, ast.Name)}
        docstrings = {id(node.body[0].value) for node in ast.walk(module)
                      if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body
                      and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}
        for node in ast.walk(module):
            if isinstance(node, ast.Call):
                for keyword in node.keywords:
                    literal = isinstance(keyword.value, ast.Constant) and isinstance(keyword.value.value, str)
                    named = isinstance(keyword.value, ast.Name) and keyword.value.id in constants
                    if keyword.arg in ADDRESS_OR_KEY and (literal or named):
                        wrong.append(f"{file.relative_to(tree)}:{node.lineno} {keyword.arg}")
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings \
                    and PROVIDER_ADDRESS.search(node.value):
                wrong.append(f"{file.relative_to(tree)}:{node.lineno} a provider's address")
    assert not wrong, wrong


def test_no_agent_is_built_on_a_model_named_in_the_code(tree: Path) -> None:
    """The six agents take the run's model; upstream's own model is only what they fall back to."""
    module = ast.parse((tree / "python-backend/airline/agents.py").read_text(encoding="utf-8"))
    literal = [node.lineno for node in ast.walk(module) if isinstance(node, ast.Call)
               for keyword in node.keywords if keyword.arg == "model" and isinstance(keyword.value, ast.Constant)]
    assert not literal, f"agents.py gives an agent a model as text at lines {literal}"
    source = (tree / "python-backend/airline/agents.py").read_text(encoding="utf-8")
    assert "OPENAI_DEFAULT_MODEL" in source and support.UPSTREAMS_MODEL in source


def imported(tree: Path) -> dict[str, list[str]]:
    """Each top-level module the fork's Python imports, with where."""
    found: dict[str, list[str]] = {}
    for file, module in trees(tree):
        for node in ast.walk(module):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module.split(".")[0]]
            for name in names:
                found.setdefault(name, []).append(f"{file.relative_to(tree)}:{node.lineno}")
    return found


def own_modules(tree: Path) -> set[str]:
    back = tree / "python-backend"
    return {p.stem for p in [*tree.glob("*.py"), *back.glob("*.py")]} | {p.name for p in back.iterdir() if (p / "__init__.py").is_file()}


def test_nothing_imports_a_withheld_package(tree: Path) -> None:
    wrong = {name: where for name, where in imported(tree).items() if history.withheld_in(name)}
    assert not wrong, f"imports of packages a public repository cannot install: {wrong}"


def requirements(tree: Path) -> dict[str, str]:
    lines = [line.split("#")[0].strip() for line in (tree / "python-backend/requirements.txt").read_text(encoding="utf-8").splitlines()]
    pins = {}
    for line in filter(None, lines):
        found = PINNED.match(line)
        assert found, f"requirements.txt does not pin {line!r} at one exact version"
        pins[found.group(1).lower().replace("_", "-")] = found.group(2)
    return pins


def test_every_package_is_pinned_at_one_exact_version(tree: Path, setup: dict[str, Any]) -> None:
    pins = requirements(tree)
    for name in UPSTREAMS_PACKAGES:
        assert name in pins, f"requirements.txt no longer holds upstream's {name}"
    for wanted in setup["capture"]["packages"]:
        name, _, version = wanted.partition("==")
        assert pins.get(name) == version, f"requirements.txt does not pin the capture package {wanted}"


@pytest.mark.packages
def test_every_import_is_the_forks_own_the_standard_librarys_or_a_pinned_packages(tree: Path) -> None:
    pins = requirements(tree)
    provides = importlib.metadata.packages_distributions()
    wrong = {}
    for name, where in imported(tree).items():
        if name in own_modules(tree) or name in sys.stdlib_module_names:
            continue
        owners = {owner.lower().replace("_", "-") for owner in provides.get(name, [])}
        if not owners & set(pins):
            wrong[name] = where[0]
    assert not wrong, f"imports no pinned package provides: {wrong}"


@pytest.mark.packages
def test_the_installed_packages_are_the_pinned_versions(tree: Path) -> None:
    wrong = {name: (version, importlib.metadata.version(name)) for name, version in requirements(tree).items()
             if importlib.metadata.version(name) != version}
    assert not wrong, f"installed versions differ from the pins (pinned, installed): {wrong}"
