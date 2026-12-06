"""Conversations the recording left out.

When a model provider fails during a recording (the agents' provider, or the simulated
customer's), the harness does not record that conversation and does not run it again: it leaves
it out, and the recording job's log names it with the reason. A replay then holds exactly what
was recorded. The folder keeps the lines of that log that say so (`left_out.jsonl`) and the
recording's own `demo.json`, and the build writes `left_out.json` beside the package's
`demo.json`: each side's true count of tapes for every scenario, and every conversation left
out, by side, scenario, replicate and seed, with its reason. `demo.json` keeps its eleven keys,
each side's count the tapes it holds.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import demo_folder as d

pytestmark = pytest.mark.build

#: Reasons in the shapes the harness writes them; the agents' provider's names the conversation's seed.
AGENTS_FAILED = "the agent's model host openai answered HTTP 503"
CUSTOMER_FAILED = "the simulated customer's call was answered 529"


def built_copy(copy: Path, fork: Path) -> Path:
    done = d.run_build(copy, fork)
    assert done.returncode == 0, f"build.py refused:\n{done.stderr[-1500:]}"
    return copy / d.BUILT


#: Who is left out by the cases below, and why: a base conversation the agents' provider failed,
#: and a change conversation the simulated customer's failed, the first replicate of the smoke
#: scenario where the change side still holds it (the baseline keeps its own).
LEAVE = {"base": ("flow2_cancel", AGENTS_FAILED), "change": (d.SMOKE_SCENARIO, CUSTOMER_FAILED)}


#: The two forms of the log's line: the reason alone, and the reason followed by brackets that
#: name the conversation, "(base side, replicate 3, seed 7)".
FORMS = {"the line gives the reason alone": False, "the line names its conversation in brackets": True}


@pytest.fixture(params=sorted(FORMS))
def two_left_out(request: pytest.FixtureRequest, copy: Path, fork: Path,
                 package: Path) -> tuple[Path, dict[str, Any], dict[str, tuple[int, int, str]]]:
    """The folder as it is, with one more base conversation and one more change conversation left
    out, each with its reason, in each form of the log's line. Gives what the build wrote, the
    folder's own left_out.json as it was before, and `{side: (replicate, seed, reason)}` of the
    two: the reason is the same in both forms, the words before the brackets."""
    before = d.read_json(package / d.LEFT_OUT)
    chosen = {}
    for side, (scenario, reason) in LEAVE.items():
        held = d.held_replicates(copy, side, scenario)
        replicate = 0 if side == "change" and 0 in held else held[-1]
        seed = d.planned(copy)[scenario][replicate]
        if side == "base":
            reason = f"{reason} in airline-support seed {seed}"
        chosen[side] = (replicate, d.leave_out(copy, side, scenario, replicate, reason, named=FORMS[request.param]), reason)
    return built_copy(copy, fork), before, chosen


@pytest.mark.parametrize("brackets", ("replicate {replicate}, seed {seed}", "base side, seed {seed}", "base side, replicate {replicate}",
                                      "seed {seed}", "replicate {replicate}", "base side"))
def test_a_line_that_names_its_conversation_in_part_builds(brackets: str, copy: Path, fork: Path) -> None:
    """The log leaves out of the brackets a part it does not hold. Whatever is named must be the
    conversation the side lacks; the reason written is the words before the brackets."""
    scenario = "flow2_cancel"
    replicate = d.held_replicates(copy, "base", scenario)[-1]
    seed = d.planned(copy)[scenario][replicate]
    d.leave_out(copy, "base", scenario, replicate, AGENTS_FAILED, named=brackets.format(replicate=replicate, seed=seed))
    (group,) = [one for one in d.read_json(built_copy(copy, fork) / d.LEFT_OUT)["left_out"] if (one["side"], one["scenario"]) == ("base", scenario)]
    assert {"replicate": replicate, "seed": seed} in group["conversations"] and AGENTS_FAILED in group["reasons"], group


def test_brackets_that_do_not_name_a_conversation_stay_in_the_reason(copy: Path, fork: Path) -> None:
    """Brackets at the end of a reason that are not a side, a replicate and a seed are the
    reason's own words."""
    scenario, reason = "flow2_cancel", f"{CUSTOMER_FAILED} (after 3 tries)"
    d.leave_out(copy, "change", scenario, d.held_replicates(copy, "change", scenario)[-1], reason)
    (group,) = [one for one in d.read_json(built_copy(copy, fork) / d.LEFT_OUT)["left_out"] if (one["side"], one["scenario"]) == ("change", scenario)]
    assert reason in group["reasons"], group


def test_a_recording_with_conversations_left_out_builds_with_its_true_counts(two_left_out: tuple[Path, dict[str, Any], dict[str, Any]],
                                                                             package: Path) -> None:
    built, before, _ = two_left_out
    demo, was = d.read_json(built / "demo.json"), d.read_json(package / "demo.json")
    assert tuple(demo) == d.DEMO_KEYS, list(demo)
    held = d.read_json(built / d.LEFT_OUT)
    for side, (scenario, _) in LEAVE.items():
        there = d.tapes_in(built / "tapes" / side)
        assert demo["sides"][side]["count"] == len(demo["sides"][side]["tapes"]) == len(there) == was["sides"][side]["count"] - 1, side
        assert held["taped"][side][scenario] == before["taped"][side][scenario] - 1, side
        assert sum(held["taped"][side].values()) == demo["sides"][side]["count"], side
        assert list(held["taped"][side]) == demo["scenarios"], side


def test_every_conversation_left_out_is_named_with_its_reason(two_left_out: tuple[Path, dict[str, Any], dict[str, Any]]) -> None:
    built, before, chosen = two_left_out
    held = d.read_json(built / d.LEFT_OUT)
    expected = [dict(group, conversations=list(group["conversations"]), reasons=list(group["reasons"])) for group in before["left_out"]]
    for side, (scenario, _) in LEAVE.items():
        replicate, seed, reason = chosen[side]
        group = next((one for one in expected if (one["side"], one["scenario"]) == (side, scenario)), None)
        if group is None:
            group = {"side": side, "scenario": scenario, "conversations": [], "reasons": []}
            expected.append(group)
        group["conversations"] = sorted([*group["conversations"], {"replicate": replicate, "seed": seed}], key=lambda one: one["replicate"])
        group["reasons"].append(reason)
    order = d.read_json(built / "demo.json")["scenarios"]
    expected.sort(key=lambda one: (d.SIDES.index(one["side"]), order.index(one["scenario"])))
    assert held["left_out"] == expected, held["left_out"]
    total = sum(len(group["conversations"]) for group in expected)
    assert held["said"].startswith(f"{total} conversations were left out") and "\n" not in held["said"], held["said"]
    for side, (_, seed, _) in chosen.items():
        assert not [p for p in d.tapes_in(built / "tapes" / side) if int(d.read_tape(p)[0]["seed"]) == seed], \
            f"{side} holds a tape of the conversation named as left out"


def test_left_out_json_holds_no_result(two_left_out: tuple[Path, dict[str, Any], dict[str, Any]]) -> None:
    package, _, _ = two_left_out
    held = d.read_json(package / d.LEFT_OUT)
    assert set(held) == {"said", "replicates", "taped", "left_out"}, sorted(held)
    text = (package / d.LEFT_OUT).read_text(encoding="utf-8").lower()
    for word in d.VERDICT_WORDS:
        assert f" {word} " not in f" {text} ", f"left_out.json holds the word {word!r}"
    outcomes = {d.read_tape(p)[0]["outcome"] for side in d.SIDES for p in d.tapes_in(package / "tapes" / side)}
    assert not [o for o in outcomes if f'"{o}"' in text], "left_out.json holds an outcome"


def test_the_smoke_conversation_is_the_recordings_and_its_tape_is_on_the_baseline(folder: Path, package: Path) -> None:
    demo = d.read_json(package / "demo.json")
    assert demo["smoke"] == d.read_json(folder / d.JOB_DEMO)["smoke"], "the smoke conversation is not the recording's"
    assert demo["smoke"]["scenario"] == d.SMOKE_SCENARIO
    seed = d.planned(folder)[demo["smoke"]["scenario"]][demo["smoke"]["replicate"]]
    assert [p for p in d.tapes_in(package / "tapes" / "base")
            if int(d.read_tape(p)[0]["seed"]) == seed and d.read_tape(p)[0]["scenario"] == demo["smoke"]["scenario"]], \
        "the baseline holds no tape of the smoke conversation"


def test_a_recording_with_nothing_left_out_says_so_in_one_line(folder: Path, package: Path) -> None:
    held = d.read_json(package / d.LEFT_OUT)
    lines = d.left_out_lines(folder)
    if lines:
        pytest.skip("the folder's recording left conversations out; the check above covers that case")
    assert held["left_out"] == [] and "\n" not in held["said"] and held["said"].startswith("No conversation was left out"), held


def test_left_out_json_is_what_the_folders_recording_says(folder: Path, package: Path) -> None:
    """On the folder as it is: every reason in left_out.json is one the log's lines give, for that
    side and scenario, and every replicate a side lacks is named."""
    held = d.read_json(package / d.LEFT_OUT)
    demo = d.read_json(package / "demo.json")
    planned = d.planned(folder)
    named = {(group["side"], group["scenario"], c["replicate"], c["seed"]) for group in held["left_out"] for c in group["conversations"]}
    lacking = set()
    for side in d.SIDES:
        taped = {(d.read_tape(p)[0]["scenario"], int(d.read_tape(p)[0]["seed"])) for p in d.tapes_in(package / "tapes" / side)}
        for scenario in demo["scenarios"]:
            lacking |= {(side, scenario, k, seed) for k, seed in planned[scenario].items() if (scenario, seed) not in taped}
    assert named == lacking, (sorted(named - lacking)[:5], sorted(lacking - named)[:5])
    given = sorted(d.left_out_lines(folder))
    written = sorted((group["side"], group["scenario"], reason) for group in held["left_out"] for reason in group["reasons"])
    assert written == given, (written, given)
