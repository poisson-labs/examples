"""What `build.py` refuses. A refusal exits non-zero, says why on standard error, and writes
nothing: the copy of the folder is, file for file, what it was before the command ran.

Each case below is the folder as it is with one thing wrong. The folder as it is builds (the
`built` fixture), so the one thing is what was refused.
"""

from __future__ import annotations

import base64
import json
import os
import random
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

import demo_folder as d

pytestmark = [pytest.mark.build, pytest.mark.usefixtures("built")]

# Text shaped like each thing a tape or a label may not hold, put together here so that no line of
# this file is itself shaped like one.
KEY_SHAPED = "sk-" + "proj-" + "A1b2C3d4" * 5
MACHINE_PATH = "/Us" + "ers/someone/code/fork/poisson.toml"


def tree(root: Path) -> dict[str, Any]:
    """Every file and folder under `root`, so that an empty folder left behind shows too."""
    folders = {p.relative_to(root).as_posix(): "folder" for p in root.rglob("*") if p.is_dir() and "__pycache__" not in p.parts}
    return {**folders, **d.snapshot(root)}


def refused(copy: Path, checkout: Path | None) -> None:
    before = tree(copy)
    done = d.run_build(copy, checkout)
    assert done.returncode != 0, "build.py built it"
    assert done.stderr.strip(), "build.py refused without saying why"
    after = tree(copy)
    changed = sorted(name for name in {*before, *after} if before.get(name) != after.get(name))
    assert not changed, f"build.py refused and still wrote: {changed[:10]}"


# ---------------------------------------------------------------- the fork's checkout

def test_a_checkout_at_an_earlier_commit_is_refused(copy: Path, clone: Callable[..., Path], commit: str) -> None:
    refused(copy, clone(f"{commit}^"))


def test_a_checkout_at_a_later_commit_is_refused(copy: Path, clone: Callable[..., Path], commit: str) -> None:
    """The checkout holds the commit in its history, and its HEAD is one commit past it."""
    later = clone(commit)
    subprocess.run(["git", "-C", str(later), "-c", "user.name=someone", "-c", "user.email=someone@example.test", "-c",
                    "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "One more commit"], check=True, capture_output=True)
    refused(copy, later)


def test_a_repository_that_does_not_hold_the_commit_is_refused(copy: Path, tmp_path: Path) -> None:
    other = tmp_path / "other"
    other.mkdir()
    (other / "README.md").write_text("another repository\n", encoding="utf-8")
    for args in (["init", "-q"], ["add", "README.md"],
                 ["-c", "user.name=someone", "-c", "user.email=someone@example.test", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "A start"]):
        subprocess.run(["git", "-C", str(other), *args], check=True, capture_output=True)
    refused(copy, other)


def test_a_folder_that_is_no_checkout_is_refused(copy: Path, at_commit: dict[str, tuple[int, bytes]], tmp_path: Path) -> None:
    """The fork's files laid out with no git history behind them: nothing says which commit they are."""
    plain = tmp_path / "plain"
    for name, (_, data) in at_commit.items():
        (plain / name).parent.mkdir(parents=True, exist_ok=True)
        (plain / name).write_bytes(data)
    refused(copy, plain)


def test_a_checkout_that_is_not_there_is_refused(copy: Path, tmp_path: Path) -> None:
    refused(copy, tmp_path / "nowhere")


def test_no_checkout_named_is_refused(copy: Path) -> None:
    refused(copy, None)


# ---------------------------------------------------------------- what the fork changed since the recording

SETUP = "poisson.toml"
REPLICATES = "replicates = 31\n"
NAMED = '    "python-backend/airline/__init__.py",\n'
LAST_PATH = '    "python-backend/requirements.txt",\n'


def _setup(repo: Path, old: str, new: str) -> None:
    text = (repo / SETUP).read_text(encoding="utf-8")
    assert text.count(old) == 1, f"the fork's setup file does not hold {old!r} once"
    (repo / SETUP).write_text(text.replace(old, new), encoding="utf-8")


def _more(repo: Path, name: str) -> None:
    (repo / name).write_bytes((repo / name).read_bytes() + b"\n")


#: One more change to the fork, made on top of the commit `source.json` names, with the file the
#: refusal has to name.
OTHERWISE: dict[str, tuple[Callable[[Path], None], str]] = {
    "a file of the agents' code differs": (lambda repo: _more(repo, "python-backend/airline/tools.py"), "python-backend/airline/tools.py"),
    "a file no agent reads differs": (lambda repo: _more(repo, "README.md"), "README.md"),
    "a file is added": (lambda repo: (repo / "python-backend/airline/more.py").write_text("", encoding="utf-8"), "python-backend/airline/more.py"),
    "a file is taken away": (lambda repo: (repo / "python-backend/main.py").unlink(), "python-backend/main.py"),
    "a file can be executed that could not be": (lambda repo: (repo / "poisson_turn.py").chmod(0o755), "poisson_turn.py"),
    "the setup file can be executed": (lambda repo: (repo / SETUP).chmod(0o755), SETUP),
    "another line of the setup file differs": (lambda repo: _setup(repo, "usd = 5.0\n", "usd = 6.0\n"), SETUP),
    "the setup file has one more line": (lambda repo: _more(repo, SETUP), SETUP),
    "a comment of the setup file differs": (lambda repo: _setup(repo, "# The most one run may spend, in US dollars.\n", "# The most.\n"), SETUP),
    "the setup file states another number of replicates": (lambda repo: _setup(repo, REPLICATES, "replicates = 32\n"), SETUP),
    "the setup file states the replicates it did": (lambda repo: _setup(repo, REPLICATES, "replicates = 30\n"), SETUP),
    "the setup file does not name the file": (lambda repo: _setup(repo, NAMED, ""), SETUP),
    "the setup file names the file twice": (lambda repo: _setup(repo, NAMED, NAMED * 2), SETUP),
    "the setup file names one more file": (lambda repo: _setup(repo, NAMED, NAMED + '    "python-backend/main.py",\n'), SETUP),
    "the setup file names the folder in the file's place": (lambda repo: _setup(repo, NAMED, '    "python-backend/airline",\n'), SETUP),
    "the setup file names the file in another place": (lambda repo: (_setup(repo, NAMED, ""), _setup(repo, LAST_PATH, LAST_PATH + NAMED))[0], SETUP),
}


def committed(repo: Path) -> str:
    """Commit the clone as it stands, and give the commit."""
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=someone", "-c", "user.email=someone@example.test", "-c", "commit.gpgsign=false",
                    "commit", "-q", "--allow-empty", "-m", "One more commit"], check=True, capture_output=True)
    return d.git(repo, "rev-parse", "HEAD").strip()


@pytest.mark.parametrize("what", sorted(OTHERWISE))
def test_a_fork_that_differs_otherwise_from_the_recordings_commit_is_refused(what: str, copy: Path, clone: Callable[..., Path], commit: str) -> None:
    """`source.json` names the later commit, so the checkout is the one it asks for: what is
    refused is how that commit differs from the one the conversations were recorded on."""
    change, name = OTHERWISE[what]
    later = clone(commit)
    change(later)
    _json(copy, "source.json", lambda doc: doc.update(commit=committed(later)))
    refused(copy, later)
    said = d.run_build(copy, later).stderr
    assert name in said and "recorded" in said, f"the refusal does not name {name}: {said.strip()}"


def test_a_later_commit_with_the_same_files_builds(copy: Path, clone: Callable[..., Path], commit: str) -> None:
    """The one above, with nothing changed: a commit such as a merge, whose files are the same, is
    not refused for being another commit."""
    later = clone(commit)
    _json(copy, "source.json", lambda doc: doc.update(commit=committed(later)))
    done = d.run_build(copy, later)
    assert done.returncode == 0, f"build.py refused:\n{done.stderr[-1500:]}"


def test_the_recordings_own_commit_is_refused_as_the_files_commit(copy: Path, clone: Callable[..., Path], recorded_on: str) -> None:
    """Its setup file leaves out a file the agents load, so a wheel made of it is not this one."""
    _json(copy, "source.json", lambda doc: doc.update(commit=recorded_on))
    refused(copy, clone(recorded_on))


def test_a_checkout_that_lacks_the_recordings_commit_is_refused(copy: Path, fork: Path, commit: str, tmp_path: Path) -> None:
    """A shallow checkout holds the commit asked for and nothing before it, so nothing can say how
    the two differ."""
    shallow = tmp_path / "shallow"
    subprocess.run(["git", "init", "-q", str(shallow)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(shallow), "fetch", "-q", "--depth", "1", fork.as_uri(), commit], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(shallow), "checkout", "-q", "--detach", "FETCH_HEAD"], check=True, capture_output=True)
    refused(copy, shallow)
    assert "whole history" in d.run_build(copy, shallow).stderr, "the refusal does not say which checkout to use"


# ---------------------------------------------------------------- one thing wrong with the folder

def _json(copy: Path, name: str, change: Callable[[dict[str, Any]], None]) -> None:
    held = d.read_json(copy / name)
    change(held)
    d.write_json(copy / name, held)


def _body(exchange: dict[str, Any], which: str, more: str) -> None:
    """Add a field holding `more` to a recorded JSON body."""
    held = json.loads(d.body(exchange, which))
    held["note"] = more
    exchange[which] = base64.b64encode(json.dumps(held).encode("utf-8")).decode("ascii")


def short_commit(copy: Path) -> None:
    _json(copy, "source.json", lambda doc: doc.update(commit=doc["commit"][:12]))


def design_without_its_size(copy: Path) -> None:
    _json(copy, "design.json", lambda doc: doc.pop("sized_to_catch"))


def design_with_fewer_replicates(copy: Path) -> None:
    _json(copy, "design.json", lambda doc: doc.update(replicates=doc["replicates"] - 1))


def design_with_a_scenario_of_its_own(copy: Path) -> None:
    _json(copy, "design.json", lambda doc: doc["scenarios"].append("a_scenario_the_setup_lacks"))


def design_naming_another_file(copy: Path) -> None:
    _json(copy, "design.json", lambda doc: doc["change"].update(file="README.md"))


def recorded_with_a_result(copy: Path) -> None:
    _json(copy, "recorded.json", lambda doc: doc.update(verdict="worse"))


def recorded_with_another_cost(copy: Path) -> None:
    _json(copy, "recorded.json", lambda doc: doc["cost_when_recorded_usd"].update(base="1.23"))


def recorded_with_another_model(copy: Path) -> None:
    _json(copy, "recorded.json", lambda doc: doc["models"].update(agent=doc["models"]["agent"] + "-other"))


def patch_that_does_not_apply(copy: Path) -> None:
    patch = d.patch_of(copy)
    lines = patch.read_text(encoding="utf-8").splitlines(keepends=True)
    context = next(n for n, line in enumerate(lines) if line.startswith(" ") and line.strip())
    lines[context] = " a line the file does not hold\n"
    patch.write_text("".join(lines), encoding="utf-8")


def patch_that_changes_a_second_file(copy: Path) -> None:
    patch = d.patch_of(copy)
    more = "diff --git a/EXTRA.md b/EXTRA.md\nnew file mode 100644\n--- /dev/null\n+++ b/EXTRA.md\n@@ -0,0 +1 @@\n+one more file\n"
    patch.write_text(patch.read_text(encoding="utf-8") + more, encoding="utf-8")


def two_patches(copy: Path) -> None:
    shutil.copy2(d.patch_of(copy), copy / "change" / "second.patch")


def no_label(copy: Path) -> None:
    (copy / "change" / "LABEL").unlink()


def empty_label(copy: Path) -> None:
    (copy / "change" / "LABEL").write_text("\n", encoding="utf-8")


def label_with_a_machine_path(copy: Path) -> None:
    label = copy / "change" / "LABEL"
    label.write_text(label.read_text(encoding="utf-8").strip() + f" ({MACHINE_PATH})\n", encoding="utf-8")


def script_beside_the_patch(copy: Path) -> None:
    script = copy / "change" / "apply.sh"
    script.write_text("#!/bin/sh\ngit apply *.patch\n", encoding="utf-8")
    script.chmod(0o755)


def free_seed(side: Path) -> int:
    """A seed no tape of the side is on."""
    return max(int(d.read_tape(tape)[0]["seed"]) for tape in d.tapes_in(side)) + 1


def tape_no_manifest_names(copy: Path) -> None:
    first = d.tapes_in(copy / "tapes" / "base")[0]
    header, exchanges = d.read_tape(first)
    header["seed"] = free_seed(first.parent)
    d.write_tape(first.with_name(f"{header['config_hash']}-{header['seed']}{d.TAPE_SUFFIX}"), header, exchanges)


def named_tape_missing(copy: Path) -> None:
    d.tapes_in(copy / "tapes" / "change")[0].unlink()


def tape_changed_after_sealing(copy: Path) -> None:
    tape = d.tapes_in(copy / "tapes" / "base")[0]
    header, exchanges = d.read_tape(tape)
    exchanges[-1]["status"] = 500
    d.write_tape(tape, header, exchanges)


def change_side_one_short(copy: Path) -> None:
    side = copy / "tapes" / "change"
    d.tapes_in(side)[-1].unlink()
    d.seal_again(side)


def change_side_on_another_seed(copy: Path) -> None:
    side = copy / "tapes" / "change"
    tape = d.tapes_in(side)[0]
    header, exchanges = d.read_tape(tape)
    header["seed"] = free_seed(side)
    tape.unlink()
    d.write_tape(side / f"{header['config_hash']}-{header['seed']}{d.TAPE_SUFFIX}", header, exchanges)
    d.seal_again(side)


def judge_on_a_tape(copy: Path) -> None:
    def change(header: dict[str, Any], exchanges: list[dict[str, Any]]) -> None:
        exchanges.append({**exchanges[-1], "ordinal": len(exchanges), "namespace": "judge", "cost_usd": None})
    d.edit_tape(copy / "tapes" / "change", change)


def no_customer_on_a_tape(copy: Path) -> None:
    def change(header: dict[str, Any], exchanges: list[dict[str, Any]]) -> None:
        for exchange in exchanges:
            if exchange["namespace"] == "user":
                exchange["namespace"] = "agent"
    side = copy / "tapes" / "base"
    d.edit_tape(side, change, d.tape_where(side, d.went_past_the_first_turn))


#: The tape a case below changed, so that the check of what the refusal says can name it.
CHANGED: dict[str, str] = {}


def customer_lost_after_the_first_turn(copy: Path) -> None:
    """A conversation that went on past the agents' first turn, with every exchange of the
    simulated customer gone from its tape. Nothing else is wrong: the exchanges left are numbered
    in order, the side is sealed again and costs what its tapes sum to."""
    def change(header: dict[str, Any], exchanges: list[dict[str, Any]]) -> None:
        exchanges[:] = [exchange for exchange in exchanges if exchange["namespace"] != "user"]
        for ordinal, exchange in enumerate(exchanges):
            exchange["ordinal"] = ordinal
        assert d.closed_a_turn(exchanges), "the agents of the conversation chosen never finished a turn"
    side = copy / "tapes" / "base"
    CHANGED["customer lost"] = d.edit_tape(side, change, d.tape_where(side, d.went_past_the_first_turn)).name
    d.cost_again(copy, "base")


def cut_inside_the_first_turn(copy: Path, side: str) -> Path:
    """Make one conversation of a side what the recording leaves when the agents never finish
    their first turn: its tape ends before the agents' first answer to the customer, so it holds
    the agents' calls for tools and no exchange with the simulated customer. The side is sealed
    again and costs what its tapes sum to."""
    def change(header: dict[str, Any], exchanges: list[dict[str, Any]]) -> None:
        six = [e for e in exchanges if e["namespace"] == "agent" and not d.asks_for_a_verdict(e)]
        first_answer = next(e for e in six if not d.asks_for_a_tool(e))
        exchanges[:] = exchanges[:exchanges.index(first_answer)]
        assert exchanges and {e["namespace"] for e in exchanges} == {"agent"} and not d.closed_a_turn(exchanges)
    home = copy / "tapes" / side
    tape = d.edit_tape(home, change, d.tape_where(home, d.went_past_the_first_turn))
    d.cost_again(copy, side)
    return tape


def namespace_of_its_own(copy: Path) -> None:
    d.edit_tape(copy / "tapes" / "base", lambda header, exchanges: exchanges[0].update(namespace="grader"))


def key_on_a_tape(copy: Path) -> None:
    d.edit_tape(copy / "tapes" / "base", lambda header, exchanges: _body(exchanges[0], "request_body", KEY_SHAPED))


def machine_path_on_a_tape(copy: Path) -> None:
    d.edit_tape(copy / "tapes" / "change", lambda header, exchanges: _body(exchanges[0], "response_body", MACHINE_PATH))


def placeholder_on_a_tape(copy: Path) -> None:
    d.edit_tape(copy / "tapes" / "base", lambda header, exchanges: _body(exchanges[0], "request_body", d.PLACEHOLDER))


def header_on_a_tape(copy: Path) -> None:
    d.edit_tape(copy / "tapes" / "base", lambda header, exchanges: exchanges[0].update(headers={"authorization": "Bearer made-up"}))


def manifest_naming_a_path(copy: Path) -> None:
    _json(copy, "tapes/base/manifest.json", lambda doc: doc.update(fork_repo=MACHINE_PATH.rsplit("/", 1)[0]))


def manifest_one_key_short(copy: Path) -> None:
    _json(copy, "tapes/change/manifest.json", lambda doc: doc.pop("prices_version"))


def sides_on_two_salts(copy: Path) -> None:
    _json(copy, "tapes/change/manifest.json", lambda doc: doc.update(run_salt="0" * 16 if doc["run_salt"] != "0" * 16 else "1" * 16))


def manifest_naming_another_commit(copy: Path) -> None:
    _json(copy, "tapes/change/manifest.json", lambda doc: doc.update(fork_commit="0" * 40))


def key_file_beside_the_tapes(copy: Path) -> None:
    (copy / "tapes" / "base" / ".env").write_text("MADE_UP=1\n", encoding="utf-8")


def tapes_in_a_third_folder(copy: Path) -> None:
    (copy / "tapes" / "extra").mkdir()
    shutil.copy2(d.tapes_in(copy / "tapes" / "base")[0], copy / "tapes" / "extra")


def tape_that_can_be_executed(copy: Path) -> None:
    d.tapes_in(copy / "tapes" / "base")[0].chmod(0o755)


def module_that_runs_code(copy: Path) -> None:
    module = copy / d.BUILT / "__init__.py"
    module.write_text(module.read_text(encoding="utf-8") + "\nimport subprocess\nsubprocess.run(['true'])\n", encoding="utf-8")


def project_with_a_command(copy: Path) -> None:
    project = copy / "pyproject.toml"
    project.write_text(project.read_text(encoding="utf-8") + '\n[project.scripts]\nairline-demo = "poisson_labs_demo:main"\n', encoding="utf-8")


PROVIDER_FAILED = "ProviderFailed: the agent's provider was answered 503"


#: The conversation a case below left out, so that the check of what the refusal says can name it.
CHOSEN: dict[str, tuple[int, int]] = {}


def scenario_with_no_tape_on_a_side(copy: Path) -> None:
    """Every conversation of one scenario on the change side left out, each with its reason."""
    for replicate in d.held_replicates(copy, "change", "flow2_cancel"):
        d.leave_out(copy, "change", "flow2_cancel", replicate, PROVIDER_FAILED)


def scenario_with_more_tapes_than_replicates(copy: Path) -> None:
    """One more conversation of a scenario the baseline holds whole, on the seed the next
    replicate would have."""
    side = copy / "tapes" / "base"
    replicates = d.read_json(copy / "design.json")["replicates"]
    by_scenario: dict[str, list[Path]] = {}
    for path in d.tapes_in(side):
        by_scenario.setdefault(d.read_tape(path)[0]["scenario"], []).append(path)
    whole = sorted(scenario for scenario, held in by_scenario.items() if len(held) == replicates)
    assert whole, "the baseline holds no scenario whole"
    header, exchanges = d.read_tape(by_scenario[whole[0]][0])
    salt = d.read_json(side / "manifest.json")["run_salt"]
    header["seed"] = d.derive_seed(salt, header["config_hash"], d.read_json(copy / "design.json")["replicates"])
    d.write_tape(side / f"{header['config_hash']}-{header['seed']}{d.TAPE_SUFFIX}", header, exchanges)
    d.seal_again(side)
    recorded = d.read_json(copy / "recorded.json")
    recorded["cost_when_recorded_usd"]["base"] = str(d.side_cost(side)) if d.side_cost(side) else "0"
    d.write_json(copy / "recorded.json", recorded)


def conversation_left_out_with_no_reason(copy: Path) -> None:
    replicate = d.held_replicates(copy, "base", "flow3_disrupted_trip")[-1]
    CHOSEN["no reason"] = (replicate, d.leave_out(copy, "base", "flow3_disrupted_trip", replicate, None))


def smoke_conversation_left_out(copy: Path) -> None:
    """The baseline's first conversation of the smoke scenario left out, with its reason: the
    one-conversation run would have no tape to replay."""
    d.leave_out(copy, "base", d.SMOKE_SCENARIO, 0, PROVIDER_FAILED)


def reason_for_a_conversation_the_tapes_hold(copy: Path) -> None:
    d.add_log_line(copy, "change", f"A conversation of on_time_complaint was left out: {PROVIDER_FAILED}.")


def reason_for_a_scenario_the_design_lacks(copy: Path) -> None:
    d.leave_out(copy, "base", "flow2_cancel", 3, PROVIDER_FAILED)
    held = (copy / d.LEFT_OUT_LINES).read_text(encoding="utf-8").replace("conversation of flow2_cancel", "conversation of flow9_unknown")
    (copy / d.LEFT_OUT_LINES).write_text(held, encoding="utf-8")


def reason_naming_a_seed_the_side_holds(copy: Path) -> None:
    """A conversation left out whose reason names, as the agents' provider's reasons do, the seed
    of another conversation: one the side holds."""
    held = d.held_replicates(copy, "base", "flow2_cancel")
    other = d.planned(copy)["flow2_cancel"][held[0]]
    d.leave_out(copy, "base", "flow2_cancel", held[-1], f"the agent's model host openai answered HTTP 503 in airline-support seed {other}")


def _last(copy: Path, side: str, scenario: str, back: int = 1) -> tuple[int, int]:
    """A replicate the side holds of the scenario, counted from its last, and its seed."""
    replicate = d.held_replicates(copy, side, scenario)[-back]
    return replicate, d.planned(copy)[scenario][replicate]


def line_naming_the_other_side(copy: Path) -> None:
    replicate, seed = _last(copy, "base", "flow2_cancel")
    d.leave_out(copy, "base", "flow2_cancel", replicate, PROVIDER_FAILED, named=f"change side, replicate {replicate}, seed {seed}")


def line_naming_a_replicate_the_side_holds(copy: Path) -> None:
    replicate, _ = _last(copy, "base", "flow2_cancel")
    other, seed = _last(copy, "base", "flow2_cancel", back=2)
    CHOSEN["held"] = (other, seed)
    d.leave_out(copy, "base", "flow2_cancel", replicate, PROVIDER_FAILED, named=f"base side, replicate {other}, seed {seed}")


def line_naming_a_replicate_on_anothers_seed(copy: Path) -> None:
    replicate, _ = _last(copy, "change", "flow2_cancel")
    _, seed = _last(copy, "change", "flow2_cancel", back=2)
    CHOSEN["two"] = (replicate, seed)
    d.leave_out(copy, "change", "flow2_cancel", replicate, PROVIDER_FAILED, named=f"change side, replicate {replicate}, seed {seed}")


def line_naming_a_replicate_past_the_last(copy: Path) -> None:
    replicate, seed = _last(copy, "base", "flow2_cancel")
    replicates = d.read_json(copy / "design.json")["replicates"]
    d.leave_out(copy, "base", "flow2_cancel", replicate, PROVIDER_FAILED, named=f"base side, replicate {replicates}, seed {seed}")


def line_naming_a_seed_no_replicate_has(copy: Path) -> None:
    replicate, _ = _last(copy, "base", "flow2_cancel")
    seed = max(d.planned(copy)["flow2_cancel"].values()) + 1
    d.leave_out(copy, "base", "flow2_cancel", replicate, PROVIDER_FAILED, named=f"base side, seed {seed}")


def two_lines_naming_one_conversation(copy: Path) -> None:
    """Two conversations of a scenario left out, and both lines name the first of them."""
    replicate, seed = _last(copy, "base", "flow2_cancel")
    named = f"base side, replicate {replicate}, seed {seed}"
    d.leave_out(copy, "base", "flow2_cancel", replicate, PROVIDER_FAILED, named=named)
    d.leave_out(copy, "base", "flow2_cancel", _last(copy, "base", "flow2_cancel")[0], PROVIDER_FAILED, named=named)


def log_line_of_another_kind(copy: Path) -> None:
    d.add_log_line(copy, "base", "Gate 1 passed: the plan was checked again.")


def left_out_lines_missing(copy: Path) -> None:
    (copy / d.LEFT_OUT_LINES).unlink()


def job_manifest_missing(copy: Path) -> None:
    (copy / d.JOB_DEMO).unlink()


def job_manifest_naming_another_commit(copy: Path) -> None:
    """The commit the folder's files are from, in the place of the one the recording was made on."""
    commit = d.source(copy)["commit"]
    _json(copy, d.JOB_DEMO, lambda doc: doc["source"].update(commit=commit))


def job_manifest_naming_another_fork(copy: Path) -> None:
    _json(copy, d.JOB_DEMO, lambda doc: doc["source"].update(repo="someone/" + doc["source"]["repo"].split("/")[1]))


def every_document_naming_the_files_commit(copy: Path) -> None:
    """The recording's manifest and both sides' say the conversations were recorded on the later
    commit, which they were not."""
    commit = d.source(copy)["commit"]
    job_manifest_naming_another_commit(copy)
    for side in d.SIDES:
        _json(copy, f"tapes/{side}/manifest.json", lambda doc: doc.update(fork_commit=commit))


def every_document_naming_the_recordings_commit_in_short(copy: Path) -> None:
    short = d.read_json(copy / d.JOB_DEMO)["source"]["commit"][:12]
    _json(copy, d.JOB_DEMO, lambda doc: doc["source"].update(commit=short))
    for side in d.SIDES:
        _json(copy, f"tapes/{side}/manifest.json", lambda doc: doc.update(fork_commit=short))


def smoke_of_another_scenario(copy: Path) -> None:
    _json(copy, d.JOB_DEMO, lambda doc: doc.update(smoke={"scenario": "flow2_cancel", "replicate": 0}))


def smoke_past_the_last_replicate(copy: Path) -> None:
    _json(copy, d.JOB_DEMO, lambda doc: doc.update(smoke={"scenario": d.SMOKE_SCENARIO, "replicate": doc["replicates"]}))


def smoke_on_another_replicate(copy: Path) -> None:
    _json(copy, d.JOB_DEMO, lambda doc: doc.update(smoke={"scenario": d.SMOKE_SCENARIO, "replicate": 2}))


def over_the_size_budget(copy: Path) -> None:
    """One conversation's recorded answer made large enough that the wheel cannot fit the budget.
    Nothing else about the folder is wrong: the side is sealed again and costs what it did."""
    size = d.WHEEL_BYTE_BUDGET + 400_000
    for seed in range(50):
        filler = base64.b64encode(random.Random(seed).randbytes(size))
        if not any(shape.search(filler) for shape in d.KEY_SHAPES):
            break
    d.edit_tape(copy / "tapes" / "base", lambda header, exchanges: exchanges[-1].update(response_body=filler.decode("ascii")))
    assert d.tapes_in(copy / "tapes" / "base")[0].stat().st_size > d.WHEEL_BYTE_BUDGET


WRONG: dict[str, Callable[[Path], None]] = {
    "source.json names the commit by a short id": short_commit,
    "design.json lacks the size it was sized to catch": design_without_its_size,
    "design.json states fewer replicates than the tapes hold": design_with_fewer_replicates,
    "design.json names a scenario the setup file lacks": design_with_a_scenario_of_its_own,
    "design.json names another file than the patch changes": design_naming_another_file,
    "recorded.json carries how the comparison came out": recorded_with_a_result,
    "recorded.json states a cost that is not the sum of the tapes'": recorded_with_another_cost,
    "recorded.json names another model than the tapes' manifests": recorded_with_another_model,
    "the patch does not apply to the fork's files": patch_that_does_not_apply,
    "the patch changes a second file": patch_that_changes_a_second_file,
    "change/ holds two patches": two_patches,
    "change/ holds no label": no_label,
    "the label is empty": empty_label,
    "the label holds a path from somebody's machine": label_with_a_machine_path,
    "a script lies beside the patch": script_beside_the_patch,
    "a tape is added that no manifest names": tape_no_manifest_names,
    "a tape its manifest names is missing": named_tape_missing,
    "a tape's bytes are changed after sealing": tape_changed_after_sealing,
    "the change side is one conversation short": change_side_one_short,
    "a conversation of the change side is on another seed": change_side_on_another_seed,
    "a tape holds an exchange with a judge": judge_on_a_tape,
    "a tape holds no exchange with the simulated customer": no_customer_on_a_tape,
    "a tape lost its simulated customer after the agents' first turn": customer_lost_after_the_first_turn,
    "a tape holds an exchange in a namespace of its own": namespace_of_its_own,
    "a tape holds text shaped like a provider's key": key_on_a_tape,
    "a tape holds a path from somebody's machine": machine_path_on_a_tape,
    "a tape holds the word a recorded process holds in place of a key": placeholder_on_a_tape,
    "a tape holds a request's headers": header_on_a_tape,
    "a side's manifest names the system by a path": manifest_naming_a_path,
    "a side's manifest is one key short": manifest_one_key_short,
    "the two sides are on two salts": sides_on_two_salts,
    "a side's manifest names another commit": manifest_naming_another_commit,
    "a key file lies beside the tapes": key_file_beside_the_tapes,
    "tapes lie in a third folder": tapes_in_a_third_folder,
    "a tape can be executed": tape_that_can_be_executed,
    "the package's module runs code when imported": module_that_runs_code,
    "the project declares a command": project_with_a_command,
    "the wheel would be over the size budget": over_the_size_budget,
    "a side holds no tape of a scenario, every one left out with its reason": scenario_with_no_tape_on_a_side,
    "a scenario holds more tapes than replicates": scenario_with_more_tapes_than_replicates,
    "a conversation is left out and the log gives no reason for it": conversation_left_out_with_no_reason,
    "the smoke conversation's tape is not on the baseline": smoke_conversation_left_out,
    "the log names a conversation left out that the tapes hold": reason_for_a_conversation_the_tapes_hold,
    "the log names a conversation left out of a scenario the design lacks": reason_for_a_scenario_the_design_lacks,
    "the log's reason names the seed of a conversation the side holds": reason_naming_a_seed_the_side_holds,
    "the log's line names, in its brackets, the other side than the sweep it is in": line_naming_the_other_side,
    "the log's line names, in its brackets, a replicate the side holds": line_naming_a_replicate_the_side_holds,
    "the log's line names, in its brackets, a replicate with another replicate's seed": line_naming_a_replicate_on_anothers_seed,
    "the log's line names, in its brackets, a replicate past the design's last": line_naming_a_replicate_past_the_last,
    "the log's line names, in its brackets, a seed no replicate has": line_naming_a_seed_no_replicate_has,
    "two of the log's lines name one conversation in their brackets": two_lines_naming_one_conversation,
    "the log's lines hold a line of another kind": log_line_of_another_kind,
    "the log's lines are missing": left_out_lines_missing,
    "the recording's own demo.json is missing": job_manifest_missing,
    "the recording's own demo.json names another commit than its sides": job_manifest_naming_another_commit,
    "the recording's own demo.json names another fork": job_manifest_naming_another_fork,
    "the recording is said to be of the files' commit": every_document_naming_the_files_commit,
    "the recording's commit is named in short": every_document_naming_the_recordings_commit_in_short,
    "the recording's smoke conversation is of another scenario": smoke_of_another_scenario,
    "the recording's smoke conversation is past the last replicate": smoke_past_the_last_replicate,
    "the recording's smoke conversation is not replicate 0": smoke_on_another_replicate,
}


#: What the refusal says, for the refusals the left-out rule adds: the side, the scenario, and
#: the conversation by replicate and seed where one is meant.
SAYS: dict[str, Callable[[Path], list[str]]] = {
    "a side holds no tape of a scenario, every one left out with its reason": lambda copy: ["tapes/change", "flow2_cancel", "no conversation"],
    "a scenario holds more tapes than replicates":
        lambda copy: ["tapes/base", f"{d.read_json(copy / 'design.json')['replicates'] + 1} conversations",
                      f"{d.read_json(copy / 'design.json')['replicates']} replicates"],
    "a conversation is left out and the log gives no reason for it":
        lambda copy: ["base", "flow3_disrupted_trip", f"replicate {CHOSEN['no reason'][0]} (seed {CHOSEN['no reason'][1]})", "no reason"],
    "the smoke conversation's tape is not on the baseline":
        lambda copy: ["smoke", d.SMOKE_SCENARIO, "replicate 0", f"seed {d.planned(copy)[d.SMOKE_SCENARIO][0]}"],
    "the log names a conversation left out that the tapes hold": lambda copy: ["change", "on_time_complaint"],
    "the log's line names, in its brackets, the other side than the sweep it is in": lambda copy: ["change side", "base side's sweep", "flow2_cancel"],
    "the log's line names, in its brackets, a replicate the side holds":
        lambda copy: ["base", "flow2_cancel", f"replicate {CHOSEN['held'][0]} (seed {CHOSEN['held'][1]})", "holds"],
    "the log's line names, in its brackets, a replicate with another replicate's seed":
        lambda copy: ["flow2_cancel", f"replicate {CHOSEN['two'][0]}", f"seed {CHOSEN['two'][1]}"],
}


@pytest.mark.parametrize("what", sorted(SAYS))
def test_a_left_out_refusal_says_which_conversation(what: str, copy: Path, fork: Path) -> None:
    WRONG[what](copy)
    done = d.run_build(copy, fork)
    assert done.returncode != 0, "build.py built it"
    for needed in SAYS[what](copy):
        assert needed in done.stderr, f"the refusal does not say {needed!r}: {done.stderr.strip()}"


@pytest.mark.parametrize("what", sorted(WRONG))
def test_the_build_refuses_a_folder_in_which(what: str, copy: Path, fork: Path) -> None:
    WRONG[what](copy)
    refused(copy, fork)


def test_a_tape_that_lost_its_customer_after_the_first_turn_is_refused_by_name(copy: Path, fork: Path) -> None:
    customer_lost_after_the_first_turn(copy)
    done = d.run_build(copy, fork)
    assert done.returncode != 0, "build.py built it"
    for needed in (f"tapes/base/{CHANGED['customer lost']}", "holds no exchange with the simulated customer"):
        assert needed in done.stderr, f"the refusal does not say {needed!r}: {done.stderr.strip()}"


@pytest.mark.parametrize("side", d.SIDES)
def test_a_conversation_that_ended_inside_the_agents_first_turn_builds_without_a_customer_exchange(side: str, copy: Path, fork: Path) -> None:
    """The customer's first line is the scenario's own, and the simulated customer's model speaks
    only once the agents have answered it. A conversation whose agents never finished that first
    turn (they ran into their own limit on steps while still calling tools) is kept as recorded:
    its tape holds the agents' exchanges and none with the customer, and the build takes it."""
    tape = cut_inside_the_first_turn(copy, side)
    done = d.run_build(copy, fork)
    assert done.returncode == 0, f"build.py refused:\n{done.stderr[-1500:]}"
    _, exchanges = d.read_tape(copy / d.BUILT / "tapes" / side / tape.name)
    assert exchanges and "user" not in {exchange["namespace"] for exchange in exchanges}


@pytest.mark.parametrize("replicate", [1, 2, 30])
def test_a_smoke_conversation_that_is_not_replicate_0_is_refused_in_one_line_naming_it(replicate: int, copy: Path, fork: Path) -> None:
    """A demo wheel's smoke conversation is always the first conversation of its scenario."""
    _json(copy, d.JOB_DEMO, lambda doc: doc.update(smoke={"scenario": d.SMOKE_SCENARIO, "replicate": replicate}))
    refused(copy, fork)
    lines = d.run_build(copy, fork).stderr.strip().splitlines()
    assert len(lines) == 1, f"the refusal is not one line:\n{lines}"
    assert f"replicate {replicate}" in lines[0] and "replicate 0" in lines[0], lines[0]


def test_a_smoke_conversation_that_is_replicate_0_builds(copy: Path, fork: Path) -> None:
    """The recording as it is (its smoke conversation is replicate 0) is not refused for it."""
    assert d.read_json(copy / d.JOB_DEMO)["smoke"]["replicate"] == 0
    done = d.run_build(copy, fork)
    assert done.returncode == 0, f"build.py refused:\n{done.stderr[-1500:]}"
    assert d.read_json(copy / d.BUILT / "demo.json")["smoke"] == {"scenario": d.SMOKE_SCENARIO, "replicate": 0}


def test_a_refusal_leaves_an_earlier_build_as_it_was(copy: Path, fork: Path) -> None:
    """A folder that was built, then given a tape no manifest names: the refusal changes no file of
    the earlier build either."""
    assert d.run_build(copy, fork).returncode == 0
    tape_no_manifest_names(copy)
    refused(copy, fork)


def test_the_checks_copy_holds_no_key_of_this_machine() -> None:
    """The build runs with no key, token or secret in its environment."""
    assert not [name for name in d.clean_env() if any(word in name.upper() for word in ("KEY", "TOKEN", "SECRET"))]
    assert "SOURCE_DATE_EPOCH" not in d.clean_env() and os.environ.get("PATH")
