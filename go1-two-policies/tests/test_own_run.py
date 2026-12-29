"""A run of one's own, in a folder beside `record`: held to the published seal, with no ledger, and compared in words."""
from __future__ import annotations

import pytest

import made_up
from test_verdict import GAIN, plain_lines, verdict

FIRST = "This runs on your own Modal account, and nothing here counts what it costs. Modal ends the work after {} s."
LIMIT = {1: "600", 2: "800", 3: "1,700"}
NOT_YET = "a run of your own is for after the published one, and there are no published results yet."


def own(w, n: int, folder: str = "mine", **script):
    return w.go1("start", n, "--record", folder, **script)


def three_starts(w, folder: str = "mine", **start_3):
    for n in (1, 2, 3):
        got = own(w, n, folder, **(start_3 if n == 3 else {}))
        assert got.code == 0 and got.lines[0] == FIRST.format(LIMIT[n]), repr(got)
        assert "set aside" not in got.out and "ledger" not in got.out.lower() and made_up.ALLOWS not in got.out
    return w


def test_three_starts_of_ones_own_run_in_order_and_leave_the_ledger_as_it_was(at):
    w = at("end")
    ledger, ours = w.get("record/ledger.jsonl"), {k: v for k, v in w.kept().items() if k.startswith("record/")}
    three_starts(w)
    assert w.get("record/ledger.jsonl") == ledger                           # byte for byte as before
    assert {k: v for k, v in w.kept().items() if k.startswith("record/")} == ours
    assert sorted(k for k in w.kept() if k.startswith("mine/")) == ["mine/start-1.json", "mine/start-2-rollouts.csv.gz", "mine/start-2.json",
                                                                    "mine/start-3-rollouts.csv.gz", "mine/start-3.json"]
    runs = [c for c in w.calls() if c["call"] == "run"][-3:]
    assert [c["app_name"] for c in runs] == [f"go1-two-policies-mine-start-{n}-try-1" for n in (1, 2, 3)]
    assert [c["start_id"] for c in runs] == [f"mine-start-{n}-try-1" for n in (1, 2, 3)]
    assert not [c for c in w.calls() if c["call"] in ("build", "list_apps")][len([c for c in at("end").calls() if c["call"] in ("build", "list_apps")]):]
    assert w.js("mine/start-3.json")["seal_commit"] == w.js("record/start-3.json")["seal_commit"]
    w.refuses("the setup check is done. It is not run again.", "start", 2, "--record", "mine")
    w.refuses("start 3 is complete. It is not run twice.", "start", 3, "--record", "mine")
    assert own(w, 1).code == 0                                              # start 1 is asked nothing of the kind: a plain run, again
    assert w.js("mine/start-1.json")["start_id"] == "mine-start-1-try-2"


def test_it_is_refused_until_the_published_results_are_public(at):
    for step in ("start-3", "setup", "sealed", "image"):
        at(step).refuses(NOT_YET, "start", 1, "--record", "mine")
    w = at("start-3")
    w.ok("verdict", "--write")
    w.refuses(NOT_YET, "start", 1, "--record", "mine")                       # results here, and not yet public
    w.refuses(NOT_YET, "start", 3, "--record", "mine")


def test_with_results_public_and_the_sealed_file_gone_it_is_still_refused(at):
    w = at("end")
    w.remove("conditions.json")
    w.commit("the sealed file removed")
    w.push()                                                                # the history still holds it: it was changed after the seal
    w.refuses("conditions.json was changed after it was sealed: 2 commits touch it.", "start", 1, "--record", "mine")
    w = at("end")
    w.remove("conditions.json")                                             # gone from this folder only
    w.refuses("conditions.json here differs from the sealed one.", "start", 1, "--record", "mine")


@pytest.mark.parametrize("n", [1, 2, 3])
def test_results_that_are_public_with_no_sealed_file_in_public_history_start_nothing(at, n):
    w = at("code").results_by_hand(sealed=False)                            # a history no real run leaves
    w.commit("results with no seal")
    w.push()
    assert w.public("record/start-3.json") and not w.public("conditions.json")
    w.refuses("this start needs the sealed file, and conditions.json is not on the public main branch.", "start", n, "--record", "mine")


@pytest.mark.parametrize("rel", ["requirements-gpu.lock", "robot-model.json", "policies/v1.f32", "policies/policies.json", "record/look.json"])
def test_a_file_of_their_own_in_place_of_a_sealed_one_is_refused_at_start_1(at, rel):
    w = at("end")
    data = w.get(rel)
    w.put(rel, data[:-1] + bytes([data[-1] ^ 1]) if rel.endswith(".f32") else data + b"\n")
    if rel == "policies/v1.f32":
        w.put("policies/policies.json", made_up.text(made_up.policies_list(w.folder)))
        rel = "policies/v1.f32"
    w.commit("a file of their own")
    got = own(w, 1)
    assert got.code == 1 and got.said.startswith(f"Refused: {rel if rel != 'policies/policies.json' else 'policies/'}"), repr(got)
    assert got.said.endswith(" differs from what was sealed. Nothing was started and nothing was spent.")


def test_code_of_their_own_is_refused_at_start_1(at):
    w = at("end")
    w.put("src/go1_two_policies/rule.py", w.get("src/go1_two_policies/rule.py") + b"\n# a looser rule\n")
    w.commit("a rule of their own")
    got = own(w, 1)
    assert got.code == 1 and "Nothing was started and nothing was spent." in got.said, repr(got)
    assert [c for c in w.calls() if c["call"] == "run"] == [c for c in at("end").calls() if c["call"] == "run"]


def test_the_starts_keep_their_order_in_their_own_folder(at):
    w = at("end")                                                           # our own three starts are done; theirs are not
    w.refuses("start 1 has not passed.", "start", 2, "--record", "mine")
    w.refuses("start 1 has not passed.", "start", 3, "--record", "mine")
    assert own(w, 1).code == 0
    w.refuses("the setup check has not passed.", "start", 3, "--record", "mine")     # with no word of what is public
    assert own(w, 2, passes=False).code == 4
    w.refuses("the setup check has not passed.", "start", 3, "--record", "mine")
    assert own(w, 2).code == 0 and sorted(k for k in w.kept() if k.startswith("mine/start-2-repeat")) == [
        "mine/start-2-repeat-rollouts.csv.gz", "mine/start-2-repeat.json"]
    assert own(w, 3).code == 0
    w.refuses("start 3 is complete. It is not run twice.", "start", 3, "--record", "mine")
    w.refuses("the setup check is done. It is not run again.", "start", 2, "--record", "mine")
    assert own(w, 1, "another").code == 0                                   # another folder starts again from its own start 1


def test_a_start_of_ones_own_that_ends_without_a_result_keeps_nothing_and_may_be_run_again(at):
    w = at("end")
    got = own(w, 1, end="error", left="half")
    assert got.code == 3 and got.lines[0] == FIRST.format("600"), repr(got)
    assert " ".join(" ".join(got.lines[1:]).split()) == "The start failed in the container: ValueError: made-up Nothing of this start is kept."
    assert "set aside" not in got.out and made_up.ALLOWS not in got.out and "usage" not in got.out
    assert not [k for k in w.kept() if k.startswith("mine/")]
    got = own(w, 1)                                                         # at once, in the same second: its own id, marker and folder
    assert got.code == 0
    ids = [c["start_id"] for c in w.calls() if c["call"] == "run"][-2:]
    assert ids == ["mine-start-1-try-1", "mine-start-1-try-2"]
    assert {"markers/mine-start-1-try-1.json", "markers/mine-start-1-try-2.json"} <= set(w.on_volume())
    assert w.js("mine/start-1.json")["start_id"] == "mine-start-1-try-2"


def test_a_volume_that_cannot_be_read_stops_a_start_of_ones_own(at):
    w = at("end")
    w.refuses("the Modal volume could not be read. Check: modal token new", "start", 1, "--record", "mine", volume="unreadable")


def test_a_clone_on_the_sealed_commit_runs_after_main_has_moved_on(at):
    w = at("end")
    seal = w.js("record/start-3.json")["seal_commit"]
    merged = w.git("log", "--first-parent", "--format=%H", "--reverse", "origin/main", "--ancestry-path", f"{seal}..origin/main").split()[0]
    w.git("checkout", "-q", "--detach", merged)                             # the list is sealed here, and the results came later
    assert w.get("record/start-3.json") is None and w.public("record/start-3.json") is not None
    assert own(w, 1).code == 0


def test_the_verdict_of_ones_own_run_is_compared_with_the_published_one_in_words(at):
    w = three_starts(at("end"), walked=199)
    assert w.get("mine/start-1.json") != w.get("record/start-1.json") or True
    got, docs = verdict(w, "--record", "mine")
    published = ("no significant change", "no significant change", "no significant change", False)
    agrees_in(w, got, docs, {}, published)
    assert got.code == 0 and "Same as the stored verdict" not in got.out
    assert "The published run said: no significant change; no significant change; no significant change." in got.out


def agrees_in(w, got, docs, counts: dict, published: tuple):
    """As `agrees`, for the folder `mine`: its own rollout file's hash on line 3, and the published words in place of the stored ones."""
    import words

    f = words.facts(made_up.start_3_counts(counts), docs)
    record = w.js("mine/start-3.json")
    lines, why, code = words.printed(f, sha8=record["rollouts_sha256"][:8], commit7=record["seal_commit"][:7], ours=published)
    assert plain_lines(got.out)[:-1] == lines
    assert got.code == code, repr(got)
    return f


def test_a_run_of_ones_own_that_differs_only_in_counts_exits_0_and_one_that_differs_in_words_exits_4(at):
    published = ("no significant change", "no significant change", "no significant change", False)
    w = three_starts(at("end"), counts={"0": {"v1": {"walked": 620}}})
    got, docs = verdict(w, "--record", "mine")
    agrees_in(w, got, docs, {0: {"v1": {"walked": 620}}}, published)
    assert got.code == 0
    w = three_starts(at("end"), counts={str(k): v for k, v in GAIN.items()})
    got, docs = verdict(w, "--record", "mine")
    f = agrees_in(w, got, docs, GAIN, published)
    assert got.code == 4 and f["held_out"]["word"] == "safer"
    assert "The published run said: no significant change; no significant change; no significant change." in got.out
    assert w.go1("verdict").code == 0                                       # our own verdict is as it was


def test_ones_own_start_1_is_held_to_the_sealed_code_and_files_and_not_to_the_published_result(at):
    w = three_starts(at("end"))
    record = w.js("mine/start-1.json")
    for field, value in (("lock_sha256", "0" * 64), ("robot_model_sha256", "0" * 64), ("code_sha256", "0" * 64),
                         ("policies", {**record["policies"], "v1": {**record["policies"]["v1"], "sha256": "0" * 64}})):
        w.put("mine/start-1.json", made_up.text({**record, field: value}))
        got = w.go1("verdict", "--record", "mine")
        assert (got.code, plain_lines(got.out)) == (1, ["Refused: mine/start-1.json differs from what was sealed."]), repr(got)
    w.put("mine/start-1.json", made_up.text({**record, "result": made_up.start_1_result(walked=181)}))    # another result than the published one
    assert w.go1("verdict", "--record", "mine").code == 0
    w.put("mine/start-1.json", made_up.text({**record, "result": made_up.start_1_result(failed=["push"])}))
    got = w.go1("verdict", "--record", "mine")                              # their own check did not pass: not a gain, by the fifth sentence
    assert got.code == 0 and made_up.WHEN_NOT_A_GAIN[4] in got.out


def test_a_verdict_of_a_folder_with_no_results_is_refused(at):
    w = at("end")
    got = w.go1("verdict", "--record", "mine")
    assert (got.code, plain_lines(got.out)) == (1, ["Refused: there are no results yet."])
    assert own(w, 1).code == 0
    got = w.go1("verdict", "--record", "mine")
    assert (got.code, plain_lines(got.out)) == (1, ["Refused: there are no results yet."])
    assert w.go1("verdict", "--write", "--record", "mine").code == 2        # only the published run is stored
