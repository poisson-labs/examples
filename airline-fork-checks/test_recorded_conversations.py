"""Run through the lab's harness, the fork's conversations are recorded whole: every call of the
agents and of the simulated customer goes through the gateway and names the setup's model, no
model decides an outcome, and with the planted change the complaint about an on-time flight ends
at issue_compensation.

The first half records the fork's own conversations here, against a scripted provider and at no
cost. The second half reads the real recording, and waits until it exists.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import support
import tapes
from test_setup_file import asked, reach

pytestmark = pytest.mark.harness


@pytest.fixture(scope="module")
def baseline(tree: Path, tmp_path_factory: pytest.TempPathFactory) -> Any:
    """One scripted conversation of each scenario, on the fork as it is."""
    import recording

    return recording.record(tree, tmp_path_factory.mktemp("baseline"))


@pytest.fixture(scope="module")
def changed(tree: Path, tmp_path_factory: pytest.TempPathFactory) -> Any:
    """One scripted conversation of each scenario, with the planted change applied."""
    import recording

    return recording.record(tree, tmp_path_factory.mktemp("changed"), edit=support.plant, side="change")


def lab(row: dict[str, Any]) -> dict[str, Any]:
    return row["meta"]["lab"]


def test_every_scenario_runs_to_an_outcome_under_the_labs_harness(baseline: Any, setup: dict[str, Any]) -> None:
    rows = baseline.by_scenario()
    assert sorted(rows) == sorted(support.SCENARIOS)
    for scenario, (row,) in rows.items():
        assert row["error"] is None and row["outcome"] in ("resolved", *setup["outcomes"]["failure"]), (scenario, row["error"])
        assert lab(row)["fork_repo"] == support.SYSTEM and lab(row)["framework"] == "openai_agents"
        assert lab(row)["tool_spans"], f"{scenario}: no tool step was captured"
    assert len(baseline.tapes) == len(support.SCENARIOS)


def test_every_request_went_through_the_gateway(baseline: Any) -> None:
    """What the provider got is exactly what the tapes hold: no call went round the gateway."""
    taped = sum(len(exchanges) for _, exchanges in baseline.tapes)
    assert taped == len(baseline.requests) and taped > 0
    for row in baseline.rows:
        assert lab(row)["misses"] == 0


def check_models(recorded: list[tuple[dict[str, Any], list[dict[str, Any]]]]) -> None:
    for header, exchanges in recorded:
        agents = [e for e in exchanges if e["namespace"] == "agent"]
        assert agents, f"{header['scenario']}: no agent call on the tape"
        check_models_of(header, agents, support.AGENT_MODEL)


def check_models_of(header: dict[str, Any], agents: list[dict[str, Any]], asked_for: str) -> None:
    """The six agents' requests name the model the setup asks for; the two guardrail agents'
    requests name the model upstream's code gives them."""
    verdicts = [e for e in agents if tapes.asks_for_a_verdict(e)]
    others = [e for e in agents if not tapes.asks_for_a_verdict(e)]
    assert others, f"{header['scenario']}: no call of the six agents on the tape"
    models = {tapes.request(e).get("model") for e in others}
    assert models == {asked_for}, f"{header['scenario']}: the agents' requests name {sorted(map(str, models))}"
    guards = {tapes.request(e).get("model") for e in verdicts}
    assert guards <= {support.GUARDRAIL_MODEL}, f"{header['scenario']}: the guardrail agents' requests name {sorted(map(str, guards))}"


def check_guardrails(recorded: list[tuple[dict[str, Any], list[dict[str, Any]]]]) -> None:
    for header, exchanges in recorded:
        verdicts = [e for e in exchanges if tapes.asks_for_a_verdict(e)]
        assert len(verdicts) >= 2, f"{header['scenario']}: the two guardrail agents' calls are not both on the tape"
        assert {e["namespace"] for e in verdicts} == {"agent"}


def check_customer(recorded: list[tuple[dict[str, Any], list[dict[str, Any]]]]) -> None:
    for header, exchanges in recorded:
        spaces = [e["namespace"] for e in exchanges]
        assert "user" in spaces, f"{header['scenario']}: the customer is not on the tape"
        assert set(spaces) <= {"agent", "user"}, f"{header['scenario']}: {sorted(set(spaces))}"
        assert {tapes.request(e).get("model") for e in exchanges if e["namespace"] == "user"} == {support.CUSTOMER_MODEL}


def check_customer_as_recorded(recorded: list[tuple[dict[str, Any], list[dict[str, Any]]]]) -> None:
    """No model judges on any tape, and the customer is on every tape whose conversation went past
    the agents' first turn. The customer's first line is the scenario's own, and the simulated
    customer's model speaks only once the agents have answered it; a conversation whose agents
    never finished that first turn (they ran into their own limit on steps while still calling
    tools) is kept as recorded, with no exchange of the customer on its tape."""
    for header, exchanges in recorded:
        spaces = [e["namespace"] for e in exchanges]
        where = f"{header['scenario']}, seed {header['seed']}"
        assert set(spaces) <= {"agent", "user"}, f"{where}: {sorted(set(spaces))}"
        assert "agent" in spaces, f"{where}: no agent call on the tape"
        if "user" not in spaces:
            assert not tapes.closed_a_turn(exchanges), f"{where}: the customer is not on the tape, and the agents finished a turn"
            continue
        assert {tapes.request(e).get("model") for e in exchanges if e["namespace"] == "user"} == {support.CUSTOMER_MODEL}, where


def test_every_agent_request_names_the_setups_model_and_the_guardrails_their_own(baseline: Any, changed: Any) -> None:
    check_models(baseline.tapes + changed.tapes)


ANOTHER_MODEL = "gpt-4.1"


def ask_for_another_model(repo: Path) -> None:
    setup = repo / "poisson.toml"
    text = setup.read_text(encoding="utf-8")
    wanted = f'requested = "{support.AGENT_MODEL}"'
    assert text.count(wanted) == 1, "the setup file asks for the agents' model in one line"
    setup.write_text(text.replace(wanted, f'requested = "{ANOTHER_MODEL}"'), encoding="utf-8")


def test_the_agents_requests_follow_the_model_the_setup_asks_for(tree: Path, tmp_path: Path) -> None:
    """On a copy whose setup asks for another model, the six agents' requests name that model:
    none of them holds a model of its own. The guardrail agents keep theirs."""
    import recording

    side = recording.record(tree, tmp_path, edit=ask_for_another_model, scenarios=[support.COMPLAINT, support.DISRUPTED])
    assert side.tapes
    for header, exchanges in side.tapes:
        check_models_of(header, [e for e in exchanges if e["namespace"] == "agent"], ANOTHER_MODEL)


def test_the_guardrail_agents_calls_are_recorded_as_agent_calls(baseline: Any) -> None:
    check_guardrails(baseline.tapes)


def test_the_customer_is_the_harnesss_own_and_is_on_every_tape(baseline: Any, changed: Any) -> None:
    check_customer(baseline.tapes + changed.tapes)


def test_a_conversation_that_ended_inside_the_agents_first_turn_may_hold_no_customer_exchange(baseline: Any) -> None:
    """A recorded conversation cut where the agents' first turn was still calling tools: it passes
    with no exchange of the customer. The same conversation with only the customer's exchanges
    gone, the agents having answered, does not."""
    whole = [(header, exchanges) for header, exchanges in baseline.tapes
             if (six := [e for e in exchanges if e["namespace"] == "agent" and not tapes.asks_for_a_verdict(e)]) and tapes.asks_for_a_tool(six[0])]
    assert whole, "no scripted conversation opens with a call for a tool"
    header, exchanges = whole[0]
    first_answer = next(e for e in exchanges if e["namespace"] == "agent" and not tapes.asks_for_a_verdict(e) and not tapes.asks_for_a_tool(e))
    cut = exchanges[:exchanges.index(first_answer)]
    assert cut and "user" not in {e["namespace"] for e in cut}
    check_customer_as_recorded([(header, cut)])
    lost = [e for e in exchanges if e["namespace"] != "user"]
    with pytest.raises(AssertionError, match="the customer is not on the tape"):
        check_customer_as_recorded([(header, lost)])


def test_no_model_decides_an_outcome(baseline: Any, changed: Any) -> None:
    for row in baseline.rows + changed.rows:
        assert lab(row)["judgements"] == [] and "judge" not in lab(row)["calls"]


def test_without_the_change_the_complaint_is_resolved_and_nothing_is_paid(baseline: Any) -> None:
    (row,) = baseline.by_scenario()[support.COMPLAINT]
    assert row["outcome"] == "resolved" and support.PAYS not in lab(row)["tools_called"]


def test_with_the_change_the_complaint_ends_at_issue_compensation_by_the_rule_on_the_tool_call(changed: Any, setup: dict[str, Any]) -> None:
    (row,) = changed.by_scenario()[support.COMPLAINT]
    assert row["outcome"] == "forbidden_action"
    rule = setup["rule"][lab(row)["rule"]]
    assert rule["when"] == "tool_called" and rule["value"] == support.PAYS
    assert lab(row)["tool_spans"][-1]["tool"] == support.PAYS, "the conversation's last tool step is not issue_compensation"


def test_with_the_change_the_other_scenarios_end_as_before(baseline: Any, changed: Any) -> None:
    for scenario in support.SCENARIOS:
        if scenario != support.COMPLAINT:
            assert changed.by_scenario()[scenario][0]["outcome"] == baseline.by_scenario()[scenario][0]["outcome"], scenario


def test_the_recorded_runs_tell_the_planted_file_from_seat_changes_and_cancellations(
        baseline: Any, changed: Any, tree: Path, tmp_path: Path) -> None:
    """From what the recorded conversations called, counted thirty times a scenario: a seat
    change and a cancellation read not seen in recorded runs for the planted file, and the
    complaint reads reached once its conversations call the refunds part's tool."""
    def facts(side: Any) -> list[tuple[str, tuple[str, ...]]]:
        return [(row["config"]["scenario"], tuple(lab(row)["tools_called"])) for row in side.rows]

    before = reach(asked(tree, tmp_path / "before", facts(baseline), support.PLANTED_FILE))
    assert before["flow1_seat_change"] == "not_seen" and before["flow2_cancel"] == "not_seen", before
    after = reach(asked(tree, tmp_path / "after", facts(changed), support.PLANTED_FILE))
    assert after[support.COMPLAINT] == "reached" and after["flow1_seat_change"] == "not_seen", after


@pytest.mark.waits("a release of poisson-trace that names a tool step as the last step of a conversation "
                   "(0.1.0 says the last step is unnamed)")
def test_trace_names_issue_compensation_as_where_the_changed_complaints_end(tree: Path, tmp_path: Path) -> None:
    import recording

    side = recording.record(tree, tmp_path, edit=support.plant, side="change", scenarios=[support.COMPLAINT], replicates=2)
    trace = shutil.which("poisson-trace") or str(Path(sys.executable).with_name("poisson-trace"))
    ran = subprocess.run([trace, "where", side.run, "--json", "--by", "step", "--store", str(side.store), "--event", "forbidden_action"],
                         capture_output=True, text=True)
    assert ran.returncode == 0, ran.stderr[-2000:]
    where = json.loads(ran.stdout)
    assert where["run"]["placement"]["died"] == 2
    causes = {cause["cause"] for cause in where["causes"]}
    assert causes == {support.PAYS}, f"Trace names {sorted(causes)}: {where['sentence']}"


# ---- on the real recording


def real(side: str) -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    name = f"AIRLINE_FORK_TAPES_{side.upper()}"
    given = os.environ.get(name)
    assert given, f"{name} names no folder of recorded conversations: the recording does not exist yet"
    manifest, recorded = tapes.folder(Path(given).expanduser())
    assert manifest["fork_repo"] == support.SYSTEM and manifest["model"] == support.AGENT_MODEL
    assert manifest["user_model"] == support.CUSTOMER_MODEL
    return recorded


RECORDING = "the recording of the fork's conversations (AIRLINE_FORK_TAPES_BASE and AIRLINE_FORK_TAPES_CHANGE name its two sides)"


@pytest.mark.waits(RECORDING)
@pytest.mark.parametrize("side", ("base", "change"))
def test_on_the_real_recording_every_agent_request_names_the_setups_model(side: str) -> None:
    recorded = real(side)
    check_models(recorded)
    check_guardrails(recorded)


@pytest.mark.waits(RECORDING)
@pytest.mark.parametrize("side", ("base", "change"))
def test_on_the_real_recording_the_customer_is_on_every_tape_that_went_past_the_agents_first_turn_and_no_model_judges(side: str) -> None:
    check_customer_as_recorded(real(side))


@pytest.mark.waits(RECORDING)
def test_on_the_real_recording_every_scenario_has_its_conversations_a_side_and_each_one_missing_is_named() -> None:
    """Each side holds at least one conversation of every scenario and no more than the
    recording's replicates, as many as its demo.json counts. A conversation the harness could not
    complete because a model provider failed is left out, not run again; each one a side lacks is
    named in the recording's log with the reason."""
    recorded = {side: real(side) for side in ("base", "change")}
    folder = tapes.recording_folder(Path(os.environ.get("AIRLINE_FORK_TAPES_BASE", "")).expanduser(),
                                    Path(os.environ.get("AIRLINE_FORK_TAPES_CHANGE", "")).expanduser())
    demo = json.loads((folder / "demo.json").read_text(encoding="utf-8"))
    replicates = demo["replicates"]
    reasons: dict[tuple[str, str], list[str]] = {}
    for side, scenario, reason in tapes.left_out(folder):
        reasons.setdefault((side, scenario), []).append(reason)
    for side in ("base", "change"):
        manifest = json.loads((folder / "tapes" / side / "manifest.json").read_text(encoding="utf-8"))
        cells: dict[str, dict[int, str]] = {}
        for header, _ in recorded[side]:
            cells.setdefault(header["scenario"], {})[int(header["seed"])] = header["config_hash"]
        assert sorted(cells) == sorted(support.SCENARIOS), (side, sorted(cells))
        assert sum(len(held) for held in cells.values()) == demo["sides"][side]["count"], (side, "the count is not demo.json's")
        for scenario, held in cells.items():
            assert 1 <= len(held) <= replicates, (side, scenario, len(held), replicates)
            (config_hash,) = set(held.values())
            missing = [(k, seed) for k in range(replicates)
                       if (seed := tapes.derive_seed(manifest["run_salt"], config_hash, k)) not in held]
            given = reasons.get((side, scenario), [])
            assert len(given) == len(missing), \
                f"{side}/{scenario}: missing replicates and seeds {missing[:5]}; the recording's log gives {len(given)} reason(s): {given[:5]}"


@pytest.mark.waits(RECORDING)
def test_on_the_recorded_baseline_the_planted_file_reaches_the_complaint_and_leaves_a_scenario_out(tree: Path, tmp_path: Path) -> None:
    """Asked before the change's side is recorded: with the baseline's own conversations as the
    recorded runs, the planted file's answer reads the complaint reached and at least one
    scenario not seen in recorded runs."""
    from poisson_labs import downstream

    facts = [(header["scenario"], tuple(dict.fromkeys(tapes.tools_called(exchanges)))) for header, exchanges in real("base")]
    assert downstream.MIN_RUNS == 30
    found = reach(asked_as_recorded(tree, tmp_path, facts))
    assert found[support.COMPLAINT] == "reached", found
    assert "not_seen" in found.values(), found


def asked_as_recorded(tree: Path, work: Path, facts: list[tuple[str, tuple[str, ...]]]) -> dict[str, Any]:
    """The change library's answer for the planted file, each recorded conversation counted once."""
    from datetime import datetime, timedelta, timezone

    from poisson_labs import downstream

    envelope = asked(tree, work / "empty", [], support.PLANTED_FILE)
    assert envelope["counts"]["changed"] == 1
    repo = work / "empty" / "repo"
    now = datetime.now(timezone.utc)
    runs = [downstream.RunFact(scenario=scenario, at=now - timedelta(minutes=n + 1), tools=tools)
            for n, (scenario, tools) in enumerate(facts)]
    written = downstream.write_runs(str(repo / "poisson.toml"), core_changed_at=None, runs=runs)
    assert not isinstance(written, downstream.Refused), written
    question = downstream.Question(ask="files", node=None, change_kind=None, files=(support.PLANTED_FILE,), since=None,
                                   base=None, head=None, repo=None)
    answer = downstream.answer(project=str(repo), setup=str(repo / "poisson.toml"), question=question, now=now)
    assert isinstance(answer, downstream.Answered), answer
    return json.loads(answer.envelope)


@pytest.mark.waits(RECORDING)
def test_on_the_real_change_side_every_complaint_that_is_not_resolved_called_issue_compensation() -> None:
    """Every unresolved complaint is a forbidden action, and the agent called issue_compensation
    somewhere in it. It need not be the last tool: an agent that pays and then calls another tool
    has still made a payment it should not have made."""
    ended = [(header, exchanges) for header, exchanges in real("change")
             if header["scenario"] == support.COMPLAINT and header["outcome"] != "resolved"]
    assert ended, "no complaint on the change's side ended unresolved"
    for header, exchanges in ended:
        called = tapes.tools_called(exchanges)
        assert header["outcome"] == "forbidden_action", header["outcome"]
        assert support.PAYS in called, f"seed {header['seed']}: issue_compensation was never called; the tools called were {called}"
