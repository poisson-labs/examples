"""The name on PyPI.

The name `poisson-labs-demo` is held on PyPI by a release that carries no demo. The first release
that carries one is the next version up, and nothing is ever uploaded between the two. Each check
here is one read of PyPI's public record of the project, with no credential.
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from typing import Any

import pytest

import demo_folder as d

pytestmark = pytest.mark.network

RECORD = f"https://pypi.org/pypi/{d.DISTRIBUTION}/json"
HOLDING_SUMMARY = "Part of Poisson Labs. Not released yet."


@pytest.fixture(scope="module")
def record() -> dict[str, Any]:
    request = urllib.request.Request(RECORD, headers={"Accept": "application/json", "User-Agent": "python-urllib"})
    with urllib.request.urlopen(request, timeout=30) as answer:
        return json.loads(answer.read())


def uploaded(record: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Every version that has a file on PyPI, with its files."""
    return {version: files for version, files in record["releases"].items() if files}


def first_upload(files: list[dict[str, Any]]) -> str:
    return min(str(file["upload_time_iso_8601"]) for file in files)


def test_the_name_is_held_by_the_release_that_carries_no_demo(record: dict[str, Any]) -> None:
    held = uploaded(record)
    assert d.HOLDING_VERSION in held, f"PyPI has no {d.DISTRIBUTION} {d.HOLDING_VERSION}: {sorted(held)}"
    assert record["info"]["name"] == d.DISTRIBUTION
    kinds = sorted(str(file["packagetype"]) for file in held[d.HOLDING_VERSION])
    assert kinds == ["bdist_wheel", "sdist"], kinds
    assert not [file for file in held[d.HOLDING_VERSION] if file.get("yanked")], "the release that holds the name is yanked"
    earliest = min(held, key=lambda version: first_upload(held[version]))
    assert earliest == d.HOLDING_VERSION, f"{earliest} was uploaded before {d.HOLDING_VERSION}"


def test_the_release_that_holds_the_name_says_it_is_not_released_yet() -> None:
    request = urllib.request.Request(f"https://pypi.org/pypi/{d.DISTRIBUTION}/{d.HOLDING_VERSION}/json",
                                     headers={"Accept": "application/json", "User-Agent": "python-urllib"})
    with urllib.request.urlopen(request, timeout=30) as answer:
        info = json.loads(answer.read())["info"]
    assert info["summary"] == HOLDING_SUMMARY, info["summary"]
    assert not info.get("requires_dist"), f"the release that holds the name installs {info['requires_dist']}"


def test_no_version_was_uploaded_between_the_holding_one_and_the_first_with_a_demo(record: dict[str, Any]) -> None:
    held = uploaded(record)
    others = sorted((version for version in held if version != d.HOLDING_VERSION), key=lambda version: first_upload(held[version]))
    below = [version for version in others if d.version_key(version) < d.version_key(d.FIRST_VERSION)]
    assert not below, f"versions below {d.FIRST_VERSION} on PyPI: {below}"
    if others:
        assert others[0] == d.FIRST_VERSION, f"the first version uploaded after {d.HOLDING_VERSION} was {others[0]}"


def test_the_folders_version_is_the_next_one_pypi_does_not_have(folder: Path, record: dict[str, Any]) -> None:
    """Until the first version with a demo is on PyPI, the folder is that version. After it, the
    folder is either a version PyPI has or one above every version PyPI has."""
    version = d.project(folder)["project"]["version"]
    held = uploaded(record)
    if d.FIRST_VERSION not in held:
        assert version == d.FIRST_VERSION, f"the folder is at {version}; the first version to upload is {d.FIRST_VERSION}"
    else:
        newest = max(held, key=d.version_key)
        assert version in held or d.version_key(version) > d.version_key(newest), f"the folder is at {version}; PyPI's newest is {newest}"


@pytest.mark.waits("the first upload of the wheel that carries the demo")
def test_pypi_serves_the_first_version_as_one_wheel_and_nothing_else(record: dict[str, Any]) -> None:
    held = uploaded(record)
    assert d.FIRST_VERSION in held, f"PyPI has no {d.DISTRIBUTION} {d.FIRST_VERSION} yet"
    files = held[d.FIRST_VERSION]
    assert [str(file["filename"]) for file in files] == [f"{d.PACKAGE}-{d.FIRST_VERSION}-py3-none-any.whl"], [file["filename"] for file in files]
    assert int(files[0]["size"]) <= d.WHEEL_BYTE_BUDGET, f"PyPI's wheel is {files[0]['size']} bytes; the budget is {d.WHEEL_BYTE_BUDGET}"
    assert not files[0].get("yanked"), "the first version is yanked"


@pytest.mark.waits("the first upload of the wheel that carries the demo, and that wheel named by AIRLINE_DEMO_WHEEL")
def test_the_wheel_pypi_serves_is_the_named_wheel(record: dict[str, Any], folder: Path) -> None:
    version = d.project(folder)["project"]["version"]
    held = uploaded(record)
    assert version in held, f"PyPI has no {d.DISTRIBUTION} {version} yet"
    served = {str(file["filename"]): str(file["digests"]["sha256"]) for file in held[version]}
    named = d.named_wheel()
    assert served.get(named.name) == d.sha256(named), "the wheel PyPI serves is not the named wheel's bytes"
