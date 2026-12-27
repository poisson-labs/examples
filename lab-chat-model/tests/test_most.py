"""When a changed line fixes most of the misses, and where a run of that line says so."""

from __future__ import annotations

import json

import making
import pytest
from test_decide import MISSES, made, mend, run_of, ten_misses  # noqa: F401 - three of them are fixtures

CASES = [
    ("half of them mended and none broken", 10, 5, 0, False),
    ("one more than half mended and none broken", 10, 6, 0, True),
    ("seven mended and one broken", 10, 7, 1, True),
    ("seven mended and two broken", 10, 7, 2, False),
    ("all mended and half as many broken", 10, 10, 5, False),
    ("more broken than mended", 10, 2, 9, False),
    ("one more than half of an odd number", 9, 5, 0, True),
    ("one less than half of an odd number", 9, 4, 0, False),
    ("no miss to mend", 0, 0, 0, False),
]


@pytest.mark.parametrize(("what", "misses", "mended", "broken", "most"), CASES, ids=[one[0] for one in CASES])
def test_a_line_fixes_most_when_it_mends_more_than_half_net_of_what_it_breaks(what, misses, mended, broken, most):
    assert making.part("measure").most(misses, mended, broken) is most, what


def test_a_line_that_stops_at_the_misses_says_so_in_a_file_and_in_its_last_line(ten_misses, ollama, asked):  # noqa: F811
    folder, _ = ten_misses
    mend(ollama, asked, MISSES[:5])
    done = folder.ok("run", "line-1", "--line", str(folder.at / "line.json"), env={"OLLAMA_HOST": ollama.address})
    path = folder.at / "runs" / "line-1" / "line.json"
    want = {"asked": "misses", "broken": 0, "fixes_most": False, "mended": 5, "misses": 10, "name": "line-1", "schema": "lab-chat-model.line/1"}
    assert path.read_text(encoding="utf-8") == making.line(want), "one record in the one form every file has"
    assert json.loads(done.last) == want, "the run's last line is the same record"


def test_a_line_that_goes_on_to_the_rest_has_no_such_file_until_its_run_is_whole(ten_misses, ollama, asked):  # noqa: F811
    folder, _ = ten_misses
    mend(ollama, asked, MISSES[:6])
    rest = next(q for q in asked if q["id"] not in MISSES)
    with making.held_at(folder, ollama, rest["question"], "run", "line-2", "--line", str(folder.at / "line.json"), env={"OLLAMA_HOST": ollama.address}):
        pass
    assert not (folder.at / "runs" / "line-2" / "line.json").exists()
