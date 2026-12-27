"""What the tests share: the marks, `--checks`, and throwaway repositories made once and copied."""
from __future__ import annotations

import importlib
import os

import pytest
from checks_file import pytest_addoption, pytest_configure  # noqa: F401

import world as world_


@pytest.fixture(scope="session")
def worlds(tmp_path_factory):
    """Each step of a run in a throwaway repository, made the first time a test asks for it."""
    given = os.environ.get("GO1_TESTS_READINGS")         # a folder to keep Prove's answers in from one run to the next
    if not given:
        os.environ["GO1_TESTS_READINGS"] = str(tmp_path_factory.mktemp("readings"))
    yield world_.Worlds(tmp_path_factory)                # a reading of the same made-up records is asked of Prove once
    if not given:
        os.environ.pop("GO1_TESTS_READINGS", None)


@pytest.fixture
def at(worlds, tmp_path):
    """`at("start-1")` gives a throwaway repository of its own, at that step of a run."""
    made = []

    def at_(step: str, **more) -> world_.World:
        made.append(1)
        return worlds.at(step, tmp_path / f"copy-{len(made)}", **more)

    return at_


@pytest.fixture
def part():
    """`part("rule")` is the package's module of that name, asked for when the test runs."""
    def part_(name: str):
        return importlib.import_module(f"go1_two_policies.{name}")

    return part_
