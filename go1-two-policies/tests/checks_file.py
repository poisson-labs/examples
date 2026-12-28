"""`--checks=<file>`: one whole run of these tests writes which of the 13 checks passed, and whose plant failed.

The file is given with `=`. Written as a word of its own, a file that is already there is taken by pytest for a
place to look for tests in, before it has read this option, and the run stops as a wrong command line.

A test says which check it belongs to with `@pytest.mark.check("<name>")`, when it shows the right thing
passing, or `@pytest.mark.plant("<name>")`, when it feeds the code a planted mistake and sees it refused.

The file is removed when the run begins. It is written at the end only if pytest was given no path, `-k`,
`-m` or `--deselect`, and every test but those marked `mac_only` ran and passed.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

NAMES = ["held-out list", "plain list", "sealed file", "plain arrays", "seeds", "failure rule", "breakdowns", "identical policies",
         "fails less", "standing still", "nothing worse", "counted conditions", "the cap"]
CODE = ("src", "pyproject.toml", "requirements-gpu.in", "august-packages.txt")


def code_sha256(folder: Path) -> str:
    paths = []
    for root in CODE:
        at = folder / root
        if at.is_file():
            paths.append(root)
        elif at.is_dir():
            paths += [p.relative_to(folder).as_posix() for p in at.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    paths.sort(key=lambda p: p.encode())
    lines = "".join(f"{hashlib.sha256((folder / p).read_bytes()).hexdigest()}  {p}\n" for p in paths)
    return hashlib.sha256(lines.encode()).hexdigest()


def pytest_addoption(parser):
    parser.addoption("--checks", metavar="FILE", default=None,
                     help="write the 13 checks' stored passes to FILE; only a whole run of tests/ writes it")


def pytest_configure(config):
    config.addinivalue_line("markers", "simulator: needs jax or modal; runs in the simulator-packages job")
    config.addinivalue_line("markers", "mac_only: needs files that are not public; no stored pass depends on it")
    config.addinivalue_line("markers", "check(name): shows that this check passes on the right thing")
    config.addinivalue_line("markers", "plant(name): feeds this check a planted mistake and sees it refused")
    if config.getoption("--checks"):
        config.pluginmanager.register(Checks(config), "go1-checks-file")


class Checks:
    def __init__(self, config):
        self.file = Path(config.getoption("--checks"))
        self.folder = Path(str(config.invocation_params.dir))
        if not self.file.is_absolute():
            self.file = self.folder / self.file
        self.file.unlink(missing_ok=True)
        opt = config.option
        self.narrowed = bool(opt.file_or_dir or opt.keyword or opt.markexpr or opt.deselect)
        self.items, self.outcome, self.left_out = {}, {}, 0

    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(self, items):
        for item in items:
            self.items[item.nodeid] = item

    def pytest_deselected(self, items):
        self.left_out += len(items)

    def pytest_collectreport(self, report):
        if report.failed:
            self.left_out += 1

    def pytest_runtest_logreport(self, report):
        was = self.outcome.get(report.nodeid)
        if report.when == "call" and report.passed and was is None:
            self.outcome[report.nodeid] = "passed"
        elif not report.passed:                      # failed or skipped, in setup, call or teardown
            self.outcome[report.nodeid] = report.outcome

    def pytest_terminal_summary(self, terminalreporter):
        counted = [i for i in self.items.values() if i.get_closest_marker("mac_only") is None]
        bad = sum(self.outcome.get(i.nodeid) != "passed" for i in counted) + self.left_out
        if self.narrowed or bad or not counted:
            terminalreporter.write_line(f"checks.json was not written: {bad} tests did not run or did not pass.")
            return
        checks = []
        for name in NAMES:
            def stood(kind):
                mine = [i for i in counted if any(m.args and m.args[0] == name for m in i.iter_markers(kind))]
                return bool(mine) and all(self.outcome.get(i.nodeid) == "passed" for i in mine)
            checks.append({"name": name, "passed": stood("check"), "plant_failed": stood("plant")})
        doc = {"format": "go1-two-policies.checks/1", "code_sha256": code_sha256(self.folder), "checks": checks}
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps(doc, sort_keys=True, indent=2, ensure_ascii=True, allow_nan=False) + "\n")
