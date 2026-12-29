"""A damaged clone, a record or a ledger edited by hand, and a command that was killed: none of them opens a start.

Where the setup check stands is read in one way by `go1 usage --again 2`, start 2 and start 3, and a record of it that
is not whole is told by its path. A read of the public main branch that fails is not a file that is not there. A figure
in the ledger never goes down. Start 1's record is held to its times, its machine and the settled file. A folder of
results that is a link is refused, the staging folder is made before a start's line is written, and nothing is started
while an app of this example is not stopped. An image whose lock file or image file changed while it was built is not
taken as built from them.
"""
from __future__ import annotations

import json
import os
import shutil

import pytest

import made_up
import meanwhile
import world

KEPT = "Nothing of this start is kept."
DONE_2 = "the setup check is done. It is not run again."
DONE_3 = "start 3 is complete. It is not run twice."
TWICE = "the setup check failed twice. The example stops here."
PAIR = ("start-2.json", "start-2-rollouts.csv.gz")
IMAGE_FILE = "src/go1_two_policies/simulator/image.py"
STILL_UP = ("the app {name} is not stopped yet. Nothing more is started while one still runs: wait until modal app list shows it as stopped, "
            "then run this again.")


def rewrite(w, rel: str, change) -> None:
    value = w.js(rel)
    change(value)
    w.put(rel, made_up.text(value))


def not_whole(name: str, what: str, record: str = "record") -> str:
    return f"{record}/{name}.json is not the record of a whole setup check: {what}."


def no_first(how: str) -> str:
    return (f"the setup check {how} on its repeat, and record/start-2.json, the first one that failed, is not here. A repeat counts only "
            "with the failed first one beside it, here and on the public main branch.")


def failed_then(w, passes: bool) -> None:
    """A setup check that failed, a figure that allows its repeat, and the repeat."""
    assert w.go1("start", 2, passes=False).code == 4
    w.stop_apps()
    w.ok("usage", "0.9203", "the setup check failed; made-up", "--again", 2)
    assert w.go1("start", 2, passes=passes).code == (0 if passes else 4)
    w.stop_apps()


def publish(w, message: str, branch: str = "setup") -> None:
    w.switch(branch, new=True)
    w.commit(message)
    w.merge(branch)


# ---- a read of the public main branch that fails

def test_a_public_result_that_git_cannot_read_is_not_taken_for_one_that_is_not_there(at):
    w = at("end")
    w.stop_apps()
    blob = w.git("rev-parse", f"origin/main:{world.NAME}/record/start-3.json")
    w.remove("record/start-3.json")
    w.refuses(DONE_3, "usage", "2.4323", "made-up", "--again", 3)                # the public one counts
    loose = w.here / ".git" / "objects" / blob[:2] / blob[2:]
    assert loose.is_file()
    loose.rename(w.root / "taken-out-of-the-clone")                              # the commit still lists the file; its bytes cannot be read
    words = "record/start-3.json is on the public main branch, and git could not read it in this clone. Check the clone with: git fsck"
    w.refuses(words, "usage", "2.4323", "made-up", "--again", 3)
    w.refuses(words, "start", 3)


def test_a_public_commit_whose_files_git_cannot_list_is_not_taken_for_an_empty_one(at):
    w = at("end")
    w.stop_apps()
    w.remove("record/start-3.json")
    tree = w.git("rev-parse", f"origin/main:{world.NAME}/record")
    loose = w.here / ".git" / "objects" / tree[:2] / tree[2:]
    assert loose.is_file()
    loose.rename(w.root / "taken-out-of-the-clone")                              # the list of record/ in the public commit cannot be read
    w.refuses(f"git could not list the files of commit {w.git('rev-parse', 'origin/main')[:12]} in this clone. Check the clone with: git fsck",
              "usage", "2.4323", "made-up", "--again", 3)


# ---- where the setup check stands: one reading, at three doors

def test_a_repeat_under_the_first_ones_names_is_not_a_first_one_that_passed(at):
    w = at("sealed")
    failed_then(w, passes=True)
    for name in PAIR:
        os.replace(w.path("record/" + name.replace("start-2", "start-2-repeat")), w.path("record/" + name))
    publish(w, "the repeat, under the first one's names")
    words = not_whole("start-2", "attempt")
    w.refuses(words, "start", 3)
    w.refuses(words, "start", 2)
    w.refuses(words, "usage", "1.3500", "made-up", "--again", 2)


@pytest.mark.parametrize("what, change", [
    ("seal", lambda w: rewrite(w, "record/start-2.json", lambda v: v.update(conditions_sha256=made_up.sha("another made-up seal")))),
    ("rollouts", lambda w: w.put("record/start-2-rollouts.csv.gz", b"")),
    ("rollouts", lambda w: w.put("record/start-2-rollouts.csv.gz", w.get("record/start-2-repeat-rollouts.csv.gz"))),
])
def test_a_failed_first_one_of_another_seal_or_without_its_own_rollouts_is_no_first_one(at, what, change):
    w = at("sealed")
    failed_then(w, passes=True)
    change(w)
    publish(w, "both results, the first one changed by hand")
    w.refuses(not_whole("start-2", what), "start", 3)


def test_two_failed_setup_checks_stay_two_with_the_first_ones_files_left_out(at):
    w = at("sealed")
    failed_then(w, passes=False)
    w.refuses(TWICE, "usage", "1.4500", "made-up", "--again", 2)
    for name in PAIR:
        w.remove("record/" + name)
    w.refuses(no_first("failed"), "usage", "1.4500", "made-up", "--again", 2)
    w.refuses(no_first("failed"), "start", 2)
    w.refuses(no_first("failed"), "start", 3)
    assert [x["start_id"] for x in w.ledger() if x["kind"] == "set-aside" and x["start"] == 2] == ["start-2-try-1", "start-2-try-2"]


def test_a_failed_record_put_over_a_public_pass_does_not_open_the_setup_check_again(at):
    w = at("setup")
    w.stop_apps()
    w.refuses(DONE_2, "usage", "1.2000", "made-up", "--again", 2)
    other = at("sealed")                                    # the same sealed world, where the setup check failed
    assert other.go1("start", 2, passes=False).code == 4
    for name in PAIR:
        w.put("record/" + name, other.get("record/" + name))
    words = "record/start-2.json here is not the one on the public main branch."
    w.refuses(words, "usage", "1.2000", "made-up", "--again", 2)
    w.refuses(words, "start", 2)
    w.refuses(words, "start", 3)


def test_a_failed_setup_check_flagged_as_passed_by_hand_opens_nothing(at):
    w = at("sealed")
    assert w.go1("start", 2, passes=False).code == 4
    parts = w.js("record/start-2.json")["result"]
    assert not parts["part_1"]["passed"] and not parts["passed"]
    rewrite(w, "record/start-2.json", lambda v: v["result"].update(passed=True))
    publish(w, "the setup check, its flag changed by hand")
    w.stop_apps()
    words = not_whole("start-2", "result")
    w.refuses(words, "start", 3)
    w.refuses(words, "start", 2)
    w.refuses(words, "usage", "0.9203", "made-up", "--again", 2)


def test_a_repeat_beside_a_first_one_that_passed_is_refused(at):
    w = at("setup")
    other = at("sealed")
    failed_then(other, passes=True)
    for name in PAIR:
        w.put("record/" + name.replace("start-2", "start-2-repeat"), other.get("record/" + name.replace("start-2", "start-2-repeat")))
    publish(w, "a repeat, beside a first one that passed", "more")
    words = "the setup check has a repeat, record/start-2-repeat.json, and the first one beside it passed. A repeat counts only after a first one that failed."
    w.refuses(words, "start", 3)
    w.refuses(words, "start", 2)


def test_a_record_of_ones_own_setup_check_is_held_the_same_way(at):
    w = at("end")
    for n in (1, 2):
        assert w.go1("start", n, "--record", "mine").code == 0
    rewrite(w, "mine/start-2.json", lambda v: v["result"].update(attempt="repeat"))
    w.refuses(not_whole("start-2", "attempt", "mine"), "start", 3, "--record", "mine")
    w.refuses(not_whole("start-2", "attempt", "mine"), "start", 2, "--record", "mine")


# ---- the ledger's figures

def test_a_figure_edited_down_in_the_ledger_makes_no_room_under_the_cap(at):
    w = at("setup")
    w.stop_apps()
    w.ok("usage", "2.9000", "made-up")
    w.ok("usage", "3.0000", "made-up")
    w.refuses("start 3 sets aside $2.0360, and the ledger would stand at $5.0360, over the $5.0000 cap.", "start", 3)
    lines = w.ledger()
    assert (lines[-2]["usd"], lines[-1]["kind"]) == ("2.9000", "usage")
    lines[-1].update(usd="0.0000", sum_after_usd="0.0000")              # below the figure before it, its own sum made to agree
    w.put("record/ledger.jsonl", "".join(made_up.ledger_line(x) + "\n" for x in lines))
    w.refuses(f"the ledger is not whole: line {len(lines)}.", "start", 3)
    w.refuses(f"the ledger is not whole: line {len(lines)}.", "usage", "3.1000", "made-up")


# ---- start 1's record

def not_this_start(what: str) -> str:
    return f"start-1-try-1/start.json is not the record of this start: {what}."


ON_THE_VOLUME = [
    ({"seconds.batches": [108.0, 0.0]}, "seconds"), ({"seconds.load": 0.0}, "seconds"), ({"seconds.saves": [0.0]}, "seconds"),
    ({"seconds.batches": [108.0, 1e308]}, "seconds"),
    ({"settled_sha256": "0" * 64}, "settled_sha256"), ({"machine.gpu": "CPU"}, "machine"),
    ({"started_at": "2027-01-04T15:08:12Z"}, "times"),                  # after the end it names, 15:07:40
]


@pytest.mark.parametrize("set_, what", ON_THE_VOLUME)
def test_a_start_1_record_that_contradicts_the_run_is_not_kept(at, set_, what):
    w = at("image")
    change = {"at": "fetch:1", "do": [{"volume": "start-1-try-1/start.json", "set": set_}]}
    got, _ = meanwhile.go1(w, change, "start", 1)
    assert got.code == 3 and not_this_start(what) + " " + KEPT in " ".join(got.out.split()), repr(got)
    assert w.get("record/start-1.json") is None


@pytest.mark.parametrize("change, words", [
    (lambda v: v["seconds"].update(batches=[108.0, 0.0]), "record/start-1.json is not the record of a whole start 1: seconds."),
    (lambda v: v["seconds"].update(load=0.0, batches=[0.0, 0.0], saves=[0.0]), "record/start-1.json is not the record of a whole start 1: seconds."),
    (lambda v: v["seconds"].update(batches=[108.0, 1e308]), "record/start-1.json is not the record of a whole start 1: seconds."),
    (lambda v: v["machine"].update(gpu="CPU"), "record/start-1.json is not the record of a whole start 1: machine."),
    (lambda v: v.update(started_at="2027-01-04T15:08:12Z"), "record/start-1.json is not the record of a whole start 1: times."),
    (lambda v: v.update(settled_sha256="0" * 64), "start 1 has not passed on what is here: the settled file differs."),
])
def test_the_seal_is_not_written_on_a_start_1_record_that_contradicts_the_run(at, change, words):
    w = at("start-1")
    rewrite(w, "record/start-1.json", change)
    w.commit("start 1, changed by hand")
    w.refuses(words, "seal")


def test_a_speed_that_would_not_fit_is_still_refused_at_the_seal_and_a_zero_does_not_hide_it(at):
    w = at("start-1")
    rewrite(w, "record/start-1.json", lambda v: v["seconds"].update(batches=[108.0, 30.0]))
    w.commit("start 1, slower")
    w.refuses("at start 1's speed start 3 needs about 2,268 s, over its limit of 1,700 s.", "seal")


# ---- the folder of results

LINK = "{name} is a link in this folder, and results are not kept through a link. Remove the link, or take another name."


@pytest.mark.parametrize("to", ["record", "nowhere"])
def test_a_folder_of_ones_own_that_is_a_link_is_refused_before_the_start(at, to):
    w = at("end")
    os.symlink(to, w.folder / "mine")                       # to our own results, or to a folder that is not there
    ours = w.get("record/start-1.json")
    w.refuses(LINK.format(name="mine"), "start", 1, "--record", "mine")
    assert w.get("record/start-1.json") == ours


@pytest.mark.parametrize("step, args", [("records", ("image",)), ("image", ("start", 1)), ("start-1", ("seal",)),
                                        ("start-1", ("usage", "0.50", "the figure on Modal's page"))])
def test_our_own_folder_of_results_that_is_a_link_is_refused_before_anything_is_asked_of_modal(at, step, args):
    w = at(step)
    before = w.calls()
    os.rename(w.folder / "record", w.root / "elsewhere")
    os.symlink(w.root / "elsewhere", w.folder / "record")
    w.refuses("record is a link in this folder, and the ledger and the results are not kept through a link. Make it a folder of its own.", *args)
    assert w.calls() == before


@pytest.mark.parametrize("in_its_place", ["a file", "a link"])
@pytest.mark.parametrize("step, args", [("image", ("start", 1)), ("end", ("start", 1, "--record", "mine"))])
def test_a_start_that_cannot_make_its_staging_folder_is_refused_before_its_line_is_written(at, step, args, in_its_place):
    w = at(step)
    if in_its_place == "a file":
        w.put(".tmp", "made-up")
    else:
        (w.root / "another-disk").mkdir()
        os.symlink(w.root / "another-disk", w.folder / ".tmp")
    ledger = w.get("record/ledger.jsonl")
    w.refuses("the folder .tmp/, where a start makes its result ready, could not be made in this folder. Remove what lies in its place, "
              "and run this again.", *args)
    assert w.get("record/ledger.jsonl") == ledger and not (w.folder / "mine").exists()


# ---- nothing is started while an app of this example is not stopped

def clone_b(w) -> world.World:
    """A second clone of the same user on the same computer: the same home folder and the same Modal account."""
    other = w.root / "clone-b"
    shutil.copytree(w.here, other, symlinks=True)
    b = world.World(w.root, w.more_env)
    b.here, b.folder = other, other / world.NAME
    return b


def test_a_second_clone_starts_nothing_while_the_app_of_a_killed_command_still_runs(at):
    w = at("image")
    b = clone_b(w)
    assert w.go1("start", 1, end="killed before its marker").code not in (0, 1, 2, 3, 4)
    assert w.apps() == {"go1-two-policies-image-try-1": "stopped", "go1-two-policies-start-1-try-1": "running"}
    assert [p for p in w.on_volume() if p.startswith("markers/")] == []          # nothing on the volume tells of it yet
    b.refuses(STILL_UP.format(name="go1-two-policies-start-1-try-1"), "start", 1)
    assert [c["start_id"] for c in w.calls() if c["call"] == "run"] == ["start-1-try-1"]
    assert [x["kind"] for x in b.ledger()] == ["set-aside", "built"]


@pytest.mark.parametrize("state", ["running", "stopping...", "ephemeral"])
def test_no_image_is_built_and_no_start_begun_while_an_app_of_this_example_is_up(at, state):
    w = at("records")
    w.cloud.mkdir(exist_ok=True)
    apps = w.cloud / "apps.json"
    apps.write_text(json.dumps({"go1-two-policies-start-1-try-1": state, "another-app": "running"}))
    w.refuses(STILL_UP.format(name="go1-two-policies-start-1-try-1"), "image")
    apps.write_text(json.dumps({"go1-two-policies-start-1-try-1": "stopped", "another-app": "running"}))
    w.ok("image")
    w.commit("ledger")
    apps.write_text(json.dumps({"go1-two-policies-image-try-1": state}))
    w.refuses(STILL_UP.format(name="go1-two-policies-image-try-1"), "start", 1)
    w.stop_apps()
    w.ok("start", 1)


def test_the_list_of_apps_is_asked_last_and_before_the_line(at):
    w = at("records")
    w.ok("image")
    assert [(c["call"], c["ledger_lines"]) for c in w.calls()] == [("read_volume", 0), ("list_apps", 0), ("build", 1)]
    w.commit("ledger")
    w.ok("start", 1)
    assert [(c["call"], c["ledger_lines"]) for c in w.calls()][3:6] == [("read_volume", 2), ("list_apps", 2), ("run", 3)]
    assert w.ok("image").lines == ["Image ready. It was already built from this lock file and this image file."]
    assert [c["call"] for c in w.calls()][-1] == "read_volume"               # an image that is there asks nothing more


def test_a_list_of_apps_that_cannot_be_read_starts_nothing(at):
    w = at("image")
    w.refuses("Modal's list of apps could not be read. Check: modal token new", "start", 1, apps="unreadable")


# ---- what an image was built from

def test_an_image_built_while_its_lock_file_changed_is_not_taken_as_built_from_it(at):
    w = at("records")
    got, _ = meanwhile.go1(w, {"at": "build", "do": [{"append": ["requirements-gpu.lock", "# made-up\n"]}]}, "image")
    assert got.code == 3, repr(got)
    assert " ".join(got.out.split()) == ("The image was built, and requirements-gpu.lock changed while it was built, so no line says an image was built "
                                         "from it. Its $0.0900 stays set aside. Run: go1 image"), repr(got)
    assert [x["kind"] for x in w.ledger()] == ["set-aside"]
    w.refuses("requirements-gpu.lock is not committed.", "image")
    w.commit("the lock file, as it is now")
    assert w.ok("image").lines == ["Image ready."]
    assert [(x["kind"], x.get("usd")) for x in w.ledger()] == [("set-aside", "0.0900"), ("set-aside", "0.0900"), ("built", None)]


def test_the_image_file_is_read_before_modals_client_is_asked_anything_and_again_after_the_build(at):
    w = at("records")
    before = made_up.sha(w.get(IMAGE_FILE))
    got, _ = meanwhile.go1(w, {"at": "read_volume", "do": [{"append": [IMAGE_FILE, "\n# made-up\n"]}]}, "image")
    assert got.code == 3, repr(got)
    assert " ".join(got.out.split()) == (f"The image was built, and {IMAGE_FILE} changed while it was built, so no line says an image was built "
                                         "from it. Its $0.0900 stays set aside. Run: go1 image"), repr(got)
    assert [(x["kind"], x.get("image_sha256")) for x in w.ledger()] == [("set-aside", before)]
