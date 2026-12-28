"""The seal: one public, unchanged commit; the code committed, public and sealed; start 1 only before it; the order of the starts."""
from __future__ import annotations

import json
import re
import shutil
import subprocess

import pytest

import made_up
import world as world_

SRC = "src/go1_two_policies/"
NOT_PUBLIC = "this start needs the sealed file, and conditions.json is not on the public main branch."
PUBLIC = "the list of conditions is public, so start 1 is over. A change now is a new example."
ONLY_HERE = ("conditions.json is written here, or a commit of this branch holds it, so start 1 is over on this branch. It is not public yet: "
             "to run start 1 again, cut a new branch from the commit before it, or delete the file if it was never committed.")
DECIDES_A_RESULT = ("a file that decides a result has changed since the first start 1. This goes to a person. Only the simulator's wiring and the launcher "
       "may be fixed.")
NOT_BEHIND = "this branch does not hold the public main branch's last code commit. Take main into it first."
SETUP_NOT_PUBLIC = "the setup check has not passed, or its result is not public yet."
SEALED_WORDS = re.compile(r"Sealed file written: 49 conditions, sha256 ([0-9a-f]{64})\. It counts once it is on the public main branch\.")


def differs(file: str) -> str:
    return f"{file} differs from what was sealed."


def not_recorded(file: str) -> str:
    return f"{file} is missing or does not match its recorded hash."


def made_with_other_code(file: str) -> str:
    return f"{file} is missing, has not passed, or was made with other code."


def change_on_main(w, rel: str, data, message="a later commit"):
    """A commit on the public main branch that changes one file of the folder; main is pulled."""
    w.switch("main")
    if data is None:
        w.remove(rel)
    else:
        w.put(rel, data)
    w.commit(message)
    w.push()


# ---- what the seal writes

@pytest.mark.check("sealed file")
def test_the_seal_writes_the_sealed_file_and_names_what_is_here(at):
    w = at("start-1")
    got = w.ok("seal")
    raw = w.get("conditions.json")
    assert SEALED_WORDS.fullmatch(got.out.strip())[1] == made_up.sha(raw)
    f = lambda rel: made_up.sha(w.get(rel))
    want = made_up.sealed_file(
        policies={"v0": f("policies/v0.f32"), "v1": f("policies/v1.f32")}, code_commit=w.git("rev-parse", "origin/main"),
        code=made_up.code_sha256(w.folder), lock=f("requirements-gpu.lock"), robot_model=f("robot-model.json"), start_1=f("record/start-1.json"),
        checks=f("record/checks.json"), policies_list=f("policies/policies.json"), look=f("record/look.json"), falls=f("record/falls.json"))
    assert json.loads(raw) == want
    assert raw == made_up.text(want).encode()
    assert made_up.sha(made_up.text(want["conditions"])) == made_up.LIST_SHA256
    assert len(w.ledger()) == 3 and w.costly() == w.costly()[:2]          # the seal adds no line and asks Modal for nothing that costs


@pytest.mark.check("sealed file")
@pytest.mark.plant("sealed file")
def test_the_seal_writes_the_same_bytes_twice_and_on_another_computer(at, tmp_path):
    w = at("start-1")
    w.ok("seal")
    first = w.get("conditions.json")
    w.remove("conditions.json")
    w.ok("seal")
    assert w.get("conditions.json") == first
    other = at("start-1", more_env=world_.ELSEWHERE)
    other.ok("seal")
    assert other.get("conditions.json") == first
    # A time in the file would be seen: two seals a second apart would differ, and nothing in the file is a time.
    assert not re.search(rb"20\d\d-\d\d-\d\dT", first) and b"written_at" not in first and b"sealed_at" not in first


# ---- one public, unchanged commit

@pytest.mark.plant("sealed file")
def test_a_seal_that_is_not_public_runs_nothing(at):
    w = at("start-1")
    w.ok("seal")
    w.refuses(NOT_PUBLIC, "start", 2)
    w.commit("the sealed file")
    w.refuses(NOT_PUBLIC, "start", 2)
    w.refuses(NOT_PUBLIC, "start", 3)


@pytest.mark.check("sealed file")
@pytest.mark.parametrize("how", ["merge", "squash", "rebase"])
def test_a_seal_counts_however_its_pull_request_is_merged_and_after_main_moves_on(at, how):
    w = at("sealed", how=how)
    assert w.public("conditions.json") == w.get("conditions.json")
    change_on_main(w, "README.md", "# made-up words, added after the seal\n")
    change_on_main(w, "record/notes.txt", "a made-up record, added after the seal\n")
    w.ok("start", 2)
    assert w.js("record/start-2.json")["result"]["passed"] is True


@pytest.mark.plant("sealed file")
def test_a_sealed_file_changed_later_is_refused(at):
    w = at("sealed")
    sealed = w.get("conditions.json")
    change_on_main(w, "conditions.json", sealed.replace(b'"gpu": "A100-80GB"', b'"gpu": "A100-40GB"'))
    w.refuses("conditions.json was changed after it was sealed: 2 commits touch it.", "start", 2)
    change_on_main(w, "conditions.json", sealed, "put back")
    w.refuses("conditions.json was changed after it was sealed: 3 commits touch it.", "start", 2)
    w.refuses("conditions.json was changed after it was sealed: 3 commits touch it.", "start", 3)


@pytest.mark.plant("sealed file")
def test_a_sealed_file_removed_and_added_again_is_refused(at):
    w = at("sealed")
    sealed = w.get("conditions.json")
    change_on_main(w, "conditions.json", None, "removed")
    change_on_main(w, "conditions.json", sealed, "added again")
    w.refuses("conditions.json was changed after it was sealed: 3 commits touch it.", "start", 2)


@pytest.mark.plant("sealed file")
def test_a_byte_changed_here_is_refused(at):
    w = at("sealed")
    w.put("conditions.json", w.get("conditions.json") + b" ")
    w.refuses("conditions.json here differs from the sealed one.", "start", 2)
    w.refuses("conditions.json here differs from the sealed one.", "start", 3)


@pytest.mark.plant("sealed file")
def test_a_second_seal_is_refused(at):
    w = at("start-1")
    w.ok("seal")
    w.refuses("conditions.json already exists.", "seal")
    w.commit("the sealed file")
    w.refuses("conditions.json already exists.", "seal")
    w = at("sealed")
    w.refuses("conditions.json already exists.", "seal")
    w.remove("conditions.json")
    w.refuses("conditions.json already exists.", "seal")                  # the public one is still there


@pytest.mark.plant("sealed file")
def test_a_sealed_file_changed_inside_a_later_merge_is_refused(at):
    w = at("sealed")
    changed = w.get("conditions.json").replace(b'"gpu": "A100-80GB"', b'"gpu": "A100-40GB"')
    w.merge_and_change("one", "conditions.json", changed)
    assert len(w.git("log", "--full-history", "--no-merges", "--format=%H", "origin/main", "--", world_.NAME + "/conditions.json").split()) == 1
    w.refuses("conditions.json on the public main branch is not the file that was sealed.", "start", 2)


@pytest.mark.plant("sealed file")
def test_a_sealed_file_changed_inside_one_merge_and_put_back_inside_the_next_is_refused(at):
    w = at("sealed")
    sealed = w.get("conditions.json")
    w.merge_and_change("one", "conditions.json", sealed.replace(b'"gpu": "A100-80GB"', b'"gpu": "A100-40GB"'))
    bad = w.head()
    w.merge_and_change("two", "conditions.json", sealed)
    assert w.public("conditions.json") == sealed == w.get("conditions.json")
    assert len(w.git("log", "--full-history", "--no-merges", "--format=%H", "origin/main", "--", world_.NAME + "/conditions.json").split()) == 1
    w.refuses(f"conditions.json was changed inside merge commit {bad[:7]} after it was sealed.", "start", 2)
    w.refuses(f"conditions.json was changed inside merge commit {bad[:7]} after it was sealed.", "start", 3)


@pytest.mark.plant("sealed file")
def test_a_file_added_and_taken_back_on_the_branch_is_not_sealed(at):
    w = at("start-1")
    w.hand_seal()
    w.commit("a seal made too early")
    early = w.head()
    w.remove("conditions.json")
    w.commit("taken back")
    back = w.head()
    got = w.go1("seal")
    said = re.fullmatch(r"Refused: commit ([0-9a-f]{7}) already touched conditions\.json, and a seal must be the first commit that ever holds it\. "
                        r"Cut a new branch from the commit before it\. Nothing was started and nothing was spent\.", got.said)
    assert got.code == 1 and said and said[1] in (early[:7], back[:7]), repr(got)
    assert w.get("conditions.json") is None
    w.refuses(ONLY_HERE, "start", 1)


# ---- the code is committed, public and sealed

@pytest.mark.plant("sealed file")
@pytest.mark.parametrize("command", [("start", 1), ("seal",)])
def test_a_line_changed_or_a_file_added_among_the_code_is_refused(at, command):
    w = at("start-1")
    w.put(SRC + "cli.py", w.get(SRC + "cli.py") + b"\n# a made-up line\n")
    w.refuses(f"{SRC}cli.py is not committed.", *command)
    w.git("checkout", "-q", "--", ".")
    w.put(SRC + "extra.py", "# a made-up file\n")
    w.refuses(f"{SRC}extra.py is not committed.", *command)
    w.remove(SRC + "extra.py")
    w.put("pyproject.toml", w.get("pyproject.toml") + b"\n# a made-up line\n")
    w.refuses("pyproject.toml is not committed.", *command)


def test_what_is_not_code_may_be_uncommitted(at):
    w = at("image")
    w.put("README.md", "# made-up words, not committed\n")
    w.put("tests/test_made_up.py", "# a made-up test, not committed\n")
    w.put("record/notes.txt", "made-up\n")
    w.not_refused("start", 1)


@pytest.mark.plant("sealed file")
@pytest.mark.parametrize("command", [("start", 1), ("seal",)])
def test_a_fix_that_is_only_on_a_branch_is_refused(at, command):
    w = at("start-1")
    w.put(SRC + "cli.py", w.get(SRC + "cli.py") + b"\n# a made-up fix\n")
    w.commit("a fix, not merged")
    w.refuses(f"the code here is not the code on the public main branch: {SRC}cli.py. Merge it first.", *command)


@pytest.mark.plant("sealed file")
@pytest.mark.parametrize("command", [("start", 1), ("seal",), ("image",)])
def test_an_installed_copy_is_refused(at, tmp_path, command):
    w = at("start-1")
    shutil.copytree(w.folder / "src", tmp_path / "site")
    w.more_env["PYTHONPATH"] = f"{tmp_path / 'site'}:{world_.TESTS}"
    w.refuses("this command is running from an installed copy, not from this folder. Install with: pip install -e '.[start]'", *command)


@pytest.mark.plant("sealed file")
@pytest.mark.parametrize("command", [("start", 1), ("seal",)])
def test_a_clone_without_its_history_is_refused(at, command):
    w = at("start-1")
    w.git("push", "-q", "origin", "run")
    shutil.rmtree(w.here)
    subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", "run", f"file://{w.pub}", str(w.here)], check=True, env=w.env(),
                   capture_output=True)
    assert w.git("rev-parse", "--is-shallow-repository") == "true"
    w.refuses("this clone does not have the full history. Run: git fetch --unshallow", *command)


@pytest.mark.plant("sealed file")
def test_a_branch_that_took_in_a_fixs_own_branch_and_not_main_is_refused(at):
    w = at("start-1")
    w.ok("usage", "0.4512", "a made-up reason", "--again", 1)
    w.fix(SRC + "cli.py", take="fix")
    assert w.git("diff", "--name-only", "origin/main", "HEAD", "--", world_.NAME + "/src") == ""    # the bytes are right; the history is not
    w.refuses(NOT_BEHIND, "start", 1)
    w.refuses(NOT_BEHIND, "seal")
    w.git("merge", "-q", "-m", "take in main", "main")
    w.not_refused("start", 1)


@pytest.mark.check("sealed file")
def test_a_fix_merged_and_main_taken_into_the_branch_runs_and_seals(at):
    w = at("start-1")
    w.ok("usage", "0.4512", "a made-up reason", "--again", 1)
    w.fix(SRC + "cli.py")
    w.ok("start", 1)
    w.commit("start 1 again")
    w.ok("seal")
    seal = w.js("conditions.json")
    assert seal["code"]["commit"] == w.code_commit() != w.git("rev-parse", "origin/main~1")
    w.commit("the sealed file")
    w.merge("run")
    w.not_refused("start", 2)


@pytest.mark.plant("sealed file")
def test_a_code_commit_that_does_not_come_before_the_seal_is_refused(at):
    w = at("start-1")
    w.ok("usage", "0.4512", "a made-up reason", "--again", 1)
    w.fix(SRC + "cli.py", take="fix")
    # What `go1 seal` refuses, done by hand: start 1 passed here, and a seal that names the merge on main.
    result = w.js("record/start-1.json")
    w.put("record/start-1.json", made_up.text({**result, "code_sha256": made_up.code_sha256(w.folder)}))
    w.hand_seal()
    w.commit("a seal on the wrong history")
    w.merge("run")
    w.refuses("the code commit that conditions.json names does not come before the seal.", "start", 2)


@pytest.mark.plant("sealed file")
def test_code_changed_after_the_seal_is_refused(at):
    w = at("sealed")
    w.put(SRC + "cli.py", w.get(SRC + "cli.py") + b"\n# a made-up line\n")
    w.refuses(f"{SRC}cli.py is not committed.", "start", 2)
    w.commit("a change after the seal")
    w.refuses(f"the code differs from the code that was sealed: {SRC}cli.py.", "start", 2)
    w.push()
    w.refuses(f"the code differs from the code that was sealed: {SRC}cli.py.", "start", 3)


# ---- start 1 only before the seal, and with nothing changed that decides a result

@pytest.mark.plant("sealed file")
@pytest.mark.parametrize("name", ["settled", "rule", "conditions", "setup_check", "reading"])
def test_a_changed_file_that_decides_a_result_goes_to_a_person(at, name):
    w = at("start-1")
    w.ok("usage", "0.4512", "a made-up reason", "--again", 1)
    rel = f"{SRC}{name}.py"
    w.put(rel, w.get(rel) + b"\n# a made-up change\n")
    w.commit("a change of a file that decides a result")
    for command in (("start", 1), ("seal",)):
        got = w.refuses(DECIDES_A_RESULT, *command)
        assert "Merge it first" not in got.said
    # Merged and public, it is refused all the same.
    w.switch("main")
    w.git("merge", "-q", "--no-ff", "-m", "merge the change", "run")
    w.push()
    w.switch("run")
    w.small_records()
    w.refuses(DECIDES_A_RESULT, "start", 1)
    w.refuses(DECIDES_A_RESULT, "seal")


def test_a_file_that_decides_a_result_may_change_before_the_first_start_1(at):
    w = at("image")
    w.fix(SRC + "rule.py")
    w.not_refused("start", 1)


@pytest.mark.plant("sealed file")
def test_start_1_is_over_once_the_seal_is_public(at):
    w = at("sealed")
    w.refuses(PUBLIC, "start", 1)
    w.refuses(PUBLIC, "usage", "0.4512", "made-up", "--again", 1)
    w.ok("usage", "0.4512", "a figure alone is still taken; made-up")


@pytest.mark.plant("sealed file")
def test_start_1_is_over_on_a_branch_that_holds_a_seal(at):
    w = at("start-1")
    w.ok("seal")
    w.refuses(ONLY_HERE, "start", 1)                                        # written, not committed
    w.refuses(ONLY_HERE, "usage", "0.4512", "made-up", "--again", 1)
    w.commit("the sealed file")
    w.refuses(ONLY_HERE, "start", 1)                                        # committed on the branch
    w.refuses(ONLY_HERE, "usage", "0.4512", "made-up", "--again", 1)
    w.remove("conditions.json")
    w.commit("taken back")
    w.refuses(ONLY_HERE, "start", 1)                                        # a commit of the branch held it
    # What the words say to do: a new branch from the commit before it.
    w.git("switch", "-q", "-c", "run-again", "HEAD~2")
    w.ok("usage", "0.4512", "made-up", "--again", 1)
    w.not_refused("start", 1)


def test_a_sealed_file_that_was_never_committed_may_be_deleted(at):
    w = at("start-1")
    w.ok("seal")
    w.remove("conditions.json")
    w.ok("usage", "0.4512", "made-up", "--again", 1)
    w.not_refused("start", 1)


# ---- the look, the falls check and the tests' own run, on the code that is here

@pytest.mark.plant("failure rule")
@pytest.mark.parametrize("file, change", [
    ("look", None), ("look", {"walked": 30}), ("look", {"rule_sha256": made_up.sha("another rule")}),
    ("falls", None), ("falls", {"passed": False}), ("falls", {"rule_sha256": made_up.sha("another rule")}),
    ("checks", None), ("checks", {"code_sha256": made_up.sha("other code")}),
    ("checks", {"checks": made_up.checks_file("x", failed=["seeds"])["checks"]}),
    ("checks", {"checks": made_up.checks_file("x", plant_passed=["the cap"])["checks"]}),
    ("checks", {"checks": made_up.checks_file("x", missing=["breakdowns"])["checks"]})])
def test_start_1_and_the_seal_need_the_three_small_records_passed_on_this_code(at, file, change):
    w = at("start-1")
    w.ok("usage", "0.4512", "a made-up reason", "--again", 1)
    rel = f"record/{file}.json"
    if change is None:
        w.remove(rel)
    else:
        w.put(rel, made_up.text({**w.js(rel), **change}))
    w.refuses(made_with_other_code(rel), "start", 1)
    w.refuses(made_with_other_code(rel), "seal")


@pytest.mark.check("failure rule")
def test_a_look_of_31_walks_is_enough(at):
    w = at("image")
    w.put("record/look.json", made_up.text({**w.js("record/look.json"), "walked": 31}))
    w.not_refused("start", 1)


@pytest.mark.plant("failure rule")
def test_the_rule_changed_after_the_look_and_checks_from_before_a_fix_are_refused(at):
    w = at("image")
    w.fix(SRC + "rule.py", records=False)
    w.refuses(made_with_other_code("record/look.json"), "start", 1)
    w = at("image")
    w.fix(SRC + "cli.py", records=False)
    w.refuses(made_with_other_code("record/checks.json"), "start", 1)


# ---- the recorded files

@pytest.mark.plant("sealed file")
@pytest.mark.parametrize("command", [("start", 1), ("seal",)])
def test_a_policy_a_lock_file_or_a_robot_model_that_is_not_the_recorded_one_is_refused(at, command):
    w = at("start-1")
    w.ok("usage", "0.4512", "a made-up reason", "--again", 1)
    policy = bytearray(w.get("policies/v0.f32"))
    policy[1000] ^= 1
    w.put("policies/v0.f32", bytes(policy))
    w.refuses(not_recorded("policies/v0.f32"), *command)
    w.git("checkout", "-q", "--", ".")
    other = bytearray(w.get("policies/v1.f32"))
    other[-1000] ^= 1                                                       # still a policy file by its length and numbers, and another one
    w.put("policies/v1.f32", bytes(other))
    w.refuses(not_recorded("policies/v1.f32"), *command)
    w.git("checkout", "-q", "--", ".")
    w.remove("requirements-gpu.lock")
    w.refuses(not_recorded("requirements-gpu.lock"), *command)
    w.git("checkout", "-q", "--", ".")
    model = w.js("robot-model.json")
    model["files"][0]["sha256"] = made_up.sha("another file")
    w.put("robot-model.json", made_up.text(model))
    w.refuses(not_recorded("robot-model.json"), *command)
    w.remove("robot-model.json")
    w.refuses(not_recorded("robot-model.json"), *command)


@pytest.mark.plant("sealed file")
def test_a_file_that_is_right_and_only_not_committed_is_told_so(at):
    w = at("records")
    for rel in ("policies/v0.f32", "policies/v1.f32", "requirements-gpu.lock", "robot-model.json"):
        w.git("rm", "-q", "--cached", world_.NAME + "/" + rel)
        w.git("commit", "-q", "-m", "one file taken out of git, and left here")
        w.refuses(f"{rel} is not committed.", "start", 1)
        w.commit("put back")
    w.put("requirements-gpu.lock", made_up.lock_text() + "# made-up\n")
    w.refuses("requirements-gpu.lock is not committed.", "start", 1)


@pytest.mark.plant("sealed file")
@pytest.mark.parametrize("rel", ["policies/policies.json", "record/look.json", "record/falls.json", "record/checks.json"])
def test_a_small_file_changed_by_a_byte_after_the_seal_is_refused_by_its_path(at, rel):
    w = at("sealed")
    w.put(rel, w.get(rel) + b"\n")
    w.commit("a byte more, after the seal")
    w.refuses(differs(rel), "start", 2)
    w.refuses(differs(rel), "start", 3)


@pytest.mark.plant("sealed file")
def test_what_was_sealed_is_what_runs(at):
    w = at("sealed")
    w.put("requirements-gpu.lock", made_up.lock_text() + "# made-up\n")
    w.commit("the lock file made again")
    w.refuses(differs("requirements-gpu.lock"), "start", 2)
    w = at("sealed")
    w.put("policies/v1.f32", made_up.policy_bytes(0))
    w.put("policies/policies.json", made_up.text(made_up.policies_list(w.folder)))
    w.commit("another policy")
    w.refuses(differs("policies/v1.f32"), "start", 2)
    w = at("sealed")
    w.put("robot-model.json", made_up.text(made_up.robot_model({**made_up.MODEL_FILES, "unitree_go1/go1.xml": b"<mujoco model='another'/>\n"})))
    w.commit("another robot model")
    w.refuses(differs("robot-model.json"), "start", 2)


# ---- the order of the starts

@pytest.mark.plant("sealed file")
def test_starts_2_and_3_need_the_start_1_that_was_sealed(at):
    w = at("sealed")
    result = w.get("record/start-1.json")
    w.remove("record/start-1.json")
    w.refuses("start 1 has not passed.", "start", 2)
    failed = json.loads(result)
    failed["result"] = made_up.start_1_result(failed=["push"])
    w.put("record/start-1.json", made_up.text(failed))
    w.refuses("start 1 has not passed.", "start", 2)
    other = json.loads(result)
    other["result"] = made_up.start_1_result(walked=199)
    w.put("record/start-1.json", made_up.text(other))
    w.refuses("start 1 has not passed on what is here: the result differs.", "start", 2)
    w.refuses("start 1 has not passed on what is here: the result differs.", "start", 3)


@pytest.mark.plant("sealed file")
def test_nothing_is_sealed_on_a_start_1_that_did_not_pass_or_passed_on_something_else(at):
    w = at("image")
    assert w.go1("start", 1, failed=["floor"]).code == 4
    w.refuses("start 1 has not passed.", "seal")
    w = at("image")
    w.refuses("start 1 has not passed.", "seal")
    for what, words in (("lock", "lock file"), ("model", "robot model"), ("policy", "policies"), ("code", "code")):
        w = at("start-1")
        if what == "lock":
            w.put("requirements-gpu.lock", made_up.lock_text() + "# made-up\n")
        elif what == "model":
            w.put("robot-model.json", made_up.text(made_up.robot_model({**made_up.MODEL_FILES, "unitree_go1/go1.xml": b"<mujoco model='another'/>\n"})))
        elif what == "policy":
            w.put("policies/v1.f32", made_up.policy_bytes(0))
            w.put("policies/policies.json", made_up.text(made_up.policies_list(w.folder)))
        else:
            w.fix(SRC + "cli.py")
        w.commit("made again after start 1")
        w.refuses(f"start 1 has not passed on what is here: the {words} differs.", "seal")


@pytest.mark.plant("sealed file")
def test_start_3_needs_a_setup_check_that_passed_and_is_public(at):
    w = at("sealed")
    w.refuses(SETUP_NOT_PUBLIC, "start", 3)                                              # no setup check
    w.ok("start", 2)
    w.refuses(SETUP_NOT_PUBLIC, "start", 3)                                              # passed, not public
    w.switch("setup", new=True)
    w.git("add", world_.NAME + "/record/start-2.json", world_.NAME + "/record/ledger.jsonl")
    w.git("commit", "-q", "-m", "the result without its rollout file")
    w.merge("setup")
    w.refuses(SETUP_NOT_PUBLIC, "start", 3)                                              # its rollout file is not public
    w = at("setup")
    w.put("record/start-2-rollouts.csv.gz", w.get("record/start-2-rollouts.csv.gz") + b"\0")
    w.refuses(SETUP_NOT_PUBLIC, "start", 3)                                              # the file here is not the public one
    w = at("sealed")
    assert w.go1("start", 2, passes=False).code == 4
    w.switch("setup", new=True)
    w.commit("a setup check that failed")
    w.merge("setup")
    w.refuses(SETUP_NOT_PUBLIC, "start", 3)                                              # public, and failed


@pytest.mark.plant("sealed file")
@pytest.mark.check("sealed file")
def test_a_repeat_that_passed_counts_only_with_the_failed_first_one_public_too(at):
    w = at("sealed")
    got = w.go1("start", 2, passes=False)
    assert got.code == 4 and "Setup check: did not pass." in got.lines
    w.stop_apps()
    w.ok("usage", "0.9203", "the setup check failed; made-up", "--again", 2)
    got = w.ok("start", 2)
    assert "Setup check: passed." in got.lines
    assert w.js("record/start-2.json")["result"]["attempt"] == "first" and w.js("record/start-2.json")["result"]["passed"] is False
    assert w.js("record/start-2-repeat.json")["result"]["attempt"] == "repeat" and w.js("record/start-2-repeat.json")["result"]["passed"] is True
    w.switch("setup", new=True)
    for name in ("start-2-repeat.json", "start-2-repeat-rollouts.csv.gz", "ledger.jsonl"):
        w.git("add", f"{world_.NAME}/record/{name}")
    w.git("commit", "-q", "-m", "the repeat, without the first")
    w.merge("setup")
    w.refuses(SETUP_NOT_PUBLIC, "start", 3)
    w.switch("first", new=True)
    w.commit("the failed first one")
    w.merge("first")
    w.not_refused("start", 3)
    w.refuses("the setup check is done. It is not run again.", "start", 2)


@pytest.mark.plant("sealed file")
def test_the_setup_check_is_run_at_most_twice_and_not_again_once_it_passed(at):
    w = at("setup")
    w.refuses("the setup check is done. It is not run again.", "start", 2)
    w.refuses("the setup check is done. It is not run again.", "usage", "0.9203", "made-up", "--again", 2)
    w = at("sealed")
    assert w.go1("start", 2, passes=False).code == 4
    w.ok("usage", "0.9203", "the setup check failed; made-up", "--again", 2)
    assert w.go1("start", 2, passes=False).code == 4
    twice = "the setup check failed twice. The example stops here."
    w.refuses(twice, "start", 2)
    w.refuses(twice, "usage", "1.8000", "made-up", "--again", 2)
    w.ok("usage", "1.8000", "a figure alone is still taken; made-up")


@pytest.mark.plant("sealed file")
def test_start_3_is_not_run_twice(at):
    w = at("start-3")
    w.refuses("start 3 is complete. It is not run twice.", "start", 3)
    w.refuses("start 3 is complete. It is not run twice.", "usage", "2.4323", "made-up", "--again", 3)


@pytest.mark.check("sealed file")
def test_a_start_2_that_ended_without_a_result_leaves_the_next_one_the_first(at):
    w = at("sealed")
    assert w.go1("start", 2, end="limit").code == 3
    assert w.get("record/start-2.json") is None
    w.ok("usage", "0.9203", "start 2 reached its time limit; made-up", "--again", 2)
    w.ok("start", 2)
    assert w.get("record/start-2-repeat.json") is None
    result = w.js("record/start-2.json")
    assert (result["start_id"], result["result"]["attempt"]) == ("start-2-try-2", "first")
    rows = made_up.ungz(w.get("record/start-2-rollouts.csv.gz")).splitlines()
    friction, percent = made_up.SETUP[0][:2]
    assert rows[1].split(",")[:4] == ["v0", "100", "0", str(1_000_000 + 32 * made_up.cell(friction, percent))]


# ---- what the seal asks, so that starts 2 and 3 will not be refused for good

@pytest.mark.plant("sealed file")
def test_the_seal_refuses_a_speed_at_which_start_2_or_3_would_not_fit(at):
    w = at("image")
    double = {"load": 40.0, "first": 216.0, "later": 22.0, "save": 10.0}
    got = w.ok("start", 1, speed=double)                                    # start 1 itself passes: only the seal refuses
    assert "At this speed start 2 needs about 778 s of its 800, and start 3 about 2,218 s of its 1,700." in got.lines
    w.commit("start 1")
    w.refuses("at start 1's speed start 3 needs about 2,218 s, over its limit of 1,700 s.", "seal")
    w = at("image")
    w.ok("start", 1, speed={"load": 500.0})
    w.commit("start 1")
    w.refuses("at start 1's speed start 2 needs about 869 s, over its limit of 800 s.", "seal")


@pytest.mark.check("sealed file")
def test_start_1_prints_what_starts_2_and_3_need_at_its_speed(at):
    w = at("image")
    got = w.ok("start", 1)
    assert "At this speed start 2 needs about 389 s of its 800, and start 3 about 1,109 s of its 1,700." in got.lines
    w = at("image")
    got = w.ok("start", 1, speed={"load": 20.0005, "first": 400.0, "later": 22.5, "save": 3.25})
    assert "At this speed start 2 needs about 836 s of its 800, and start 3 about 1,995 s of its 1,700." in got.lines
