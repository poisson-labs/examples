"""The ledger: what is set aside, what the sum is, the $5 cap, one try of each start, and Modal's own figure."""
from __future__ import annotations

import json
import re

import pytest

import made_up

ASIDE = {0: "0.0900", 1: "1.0910", 2: "1.2629", 3: "2.0360"}
LIMITS = {0: (400, 914), 1: (600, 1270), 2: (800, 1470), 3: (1700, 2370)}
AGAIN = made_up.SECOND_TRY + ', with Modal\'s own figure: go1 usage <dollars> "<what happened, and what changed>" --again {n}'
STANDS = "Modal's figure, ${x}, now stands for everything before this line. The ledger stands at ${x} of $5.0000."


def already(n: int, k: int = 1) -> str:
    return f"start {n} was already started (start-{n}-try-{k}). " + AGAIN.format(n=n)


def write_ledger(w, lines: list):
    w.put("record/ledger.jsonl", "".join((x if isinstance(x, str) else made_up.ledger_line(x)) + "\n" for x in lines))


def raw_lines(w) -> list[str]:
    return w.get("record/ledger.jsonl").decode().splitlines()


# ---- what a line holds, and the sum

@pytest.mark.check("the cap")
def test_every_start_once_comes_to_4_4799_and_each_line_holds_what_was_there(at):
    w = at("start-3")
    lines = w.ledger()
    assert [(x["kind"], x.get("start_id")) for x in lines] == [
        ("set-aside", "image-try-1"), ("built", "image-try-1"), ("set-aside", "start-1-try-1"), ("set-aside", "start-2-try-1"),
        ("set-aside", "start-3-try-1")]
    assert w.sum() == 44799
    running = 0
    for x in lines:
        assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", x["written_at"])
        if x["kind"] == "built":
            assert set(x) == {"kind", "start_id", "written_at"}
            continue
        n = x["start"]
        running += made_up.cents(ASIDE[n])
        assert set(x) == {"kind", "written_at", "start_id", "usd", "sum_after_usd", "start", "app_name", "limit_s", "set_aside_s", "code_sha256",
                          "frozen_sha256", "lock_sha256", "image_sha256", "robot_model_sha256", "policies_sha256", "cap_usd"}
        assert (x["usd"], x["sum_after_usd"], x["cap_usd"]) == (ASIDE[n], made_up.usd(running), "5.0000")
        assert (x["limit_s"], x["set_aside_s"]) == LIMITS[n]
        assert x["app_name"] == "go1-two-policies-" + x["start_id"]
        f = w.folder
        assert x["lock_sha256"] == made_up.sha(w.get("requirements-gpu.lock"))
        assert x["image_sha256"] == made_up.sha(w.get(made_up.IMAGE_FILE))
        rest = (x["code_sha256"], x["frozen_sha256"], x["robot_model_sha256"], x["policies_sha256"])
        if n == 0:
            assert rest == (None, None, None, None)
        else:
            assert rest == (made_up.code_sha256(f), made_up.listed_sha256(f, made_up.FROZEN), made_up.sha(w.get("robot-model.json")),
                            made_up.listed_sha256(f, made_up.POLICY_FILES))
    # Each line is one line of JSON with its keys in order and no blanks, and the file ends with a line end.
    for raw in raw_lines(w):
        assert raw == made_up.ledger_line(json.loads(raw))
    assert w.get("record/ledger.jsonl").endswith(b"\n")


def test_set_aside_seconds_and_dollars_are_the_sums_of_the_limits():
    import math
    for n, (limit, seconds) in LIMITS.items():
        if n:
            assert seconds == limit + 30 + 2 * (300 + 5) + 30
            assert made_up.usd(math.ceil(round(seconds * 0.000747 * 1.15 * 10000, 6))) == ASIDE[n]
    assert sum(made_up.cents(ASIDE[n]) for n in (0, 1, 2, 3)) == 44799


@pytest.mark.check("the cap")
def test_a_sum_of_exactly_5_dollars_is_allowed(at):
    w = at("image")
    w.ok("usage", "3.9090", "a made-up figure")
    got = w.ok("start", 1)
    assert "Start 1 sets aside $1.0910. The ledger stands at $5.0000 of $5.0000." in got.out
    assert w.sum() == 50000 and got.lines[-1] == "The ledger stands at $5.0000 of $5.0000."


@pytest.mark.plant("the cap")
def test_one_ten_thousandth_over_5_dollars_is_refused(at):
    w = at("image")
    w.ok("usage", "3.9091", "a made-up figure")
    w.refuses("start 1 sets aside $1.0910, and the ledger would stand at $5.0001, over the $5.0000 cap.", "start", 1)


@pytest.mark.plant("the cap")
def test_a_ledger_at_3_dollars_refuses_start_3(at):
    w = at("setup")
    got = w.ok("usage", "3.0000", "a made-up figure")
    assert got.lines == [STANDS.format(x="3.0000")]
    assert w.sum() == 30000
    w.refuses("start 3 sets aside $2.0360, and the ledger would stand at $5.0360, over the $5.0000 cap.", "start", 3)


@pytest.mark.plant("the cap")
def test_the_image_is_refused_when_its_9_cents_do_not_fit(at):
    w = at("records")
    w.ok("usage", "4.9101", "a made-up figure")
    w.refuses("the image sets aside $0.0900, and the ledger would stand at $5.0001, over the $5.0000 cap.", "image")


@pytest.mark.plant("the cap")
@pytest.mark.check("the cap")
def test_the_seal_keeps_room_for_starts_2_and_3_in_full(at):
    w = at("start-1")
    w.ok("usage", "0.4512", "a made-up reason", "--again", 1)
    w.ok("start", 1)
    w.ok("usage", "0.9556", "a made-up reason", "--again", 1)
    w.ok("start", 1)
    assert w.sum() == 20466
    w.commit("three tries of start 1")
    w.refuses("starts 2 and 3 set aside $3.2989, and the ledger would stand at $5.3455, over the $5.0000 cap.", "seal")
    assert w.get("conditions.json") is None
    w.ok("usage", "1.4084", "a made-up figure")
    assert w.sum() == 14084
    w.ok("seal")
    assert w.get("conditions.json") is not None and w.sum() == 14084      # the seal itself sets nothing aside


def test_a_usage_figure_stands_for_every_line_before_it_and_set_asides_after_it_add(at):
    w = at("start-1")
    lines = w.ledger()
    usage = {"again": None, "kind": "usage", "sum_after_usd": "0.3000", "usd": "0.3000", "words": "made-up", "written_at": "2027-01-04T16:00:00Z"}
    write_ledger(w, lines + [usage])
    assert w.sum() == 3000
    got = w.ok("usage", "0.7000", "a made-up reason", "--again", 1)
    assert got.lines == [STANDS.format(x="0.7000"), "Start 1 may be started once more."]
    got = w.ok("start", 1)
    assert "Start 1 sets aside $1.0910. The ledger stands at $1.7910 of $5.0000." in got.out
    last = w.ledger()[-1]
    assert (last["start_id"], last["usd"], last["sum_after_usd"]) == ("start-1-try-2", "1.0910", "1.7910")


# ---- a ledger that is not whole

def broken(lines: list[str], how: str) -> tuple[list[str], int]:
    """A ledger with one thing wrong, and the number of the line that is wrong."""
    js = [json.loads(x) for x in lines]
    if how == "half a line":
        return lines[:2] + [lines[2][:57]] + lines[3:], 3
    if how == "not an object":
        return lines[:1] + ["[]"] + lines[1:], 2
    if how == "an unknown field":
        return lines[:2] + [made_up.ledger_line({**js[2], "note": "made-up"})] + lines[3:], 3
    if how == "a field missing":
        return [made_up.ledger_line({k: v for k, v in js[0].items() if k != "cap_usd"})] + lines[1:], 1
    if how == "an unknown kind":
        return lines + [made_up.ledger_line({"kind": "refund", "written_at": "2027-01-04T16:00:00Z"})], len(lines) + 1
    if how == "one id twice":
        return lines + [lines[2]], len(lines) + 1
    if how == "an id that skips one":
        return lines + [made_up.ledger_line({**js[2], "start_id": "start-1-try-3", "app_name": "go1-two-policies-start-1-try-3"})], len(lines) + 1
    if how == "a built without its set-aside":
        return lines + [made_up.ledger_line({"kind": "built", "start_id": "image-try-2", "written_at": "2027-01-04T16:00:00Z"})], len(lines) + 1
    if how == "a built before its set-aside":
        return [lines[1], lines[0]] + lines[2:], 1
    if how == "a built that names a start":
        return lines + [made_up.ledger_line({"kind": "built", "start_id": "start-1-try-1", "written_at": "2027-01-04T16:00:00Z"})], len(lines) + 1
    if how == "usage with empty words":
        return lines + [made_up.ledger_line({"again": None, "kind": "usage", "sum_after_usd": "0.3000", "usd": "0.3000", "words": "",
                                             "written_at": "2027-01-04T16:00:00Z"})], len(lines) + 1
    raise ValueError(how)


COMMANDS = {"start": ("start", 1), "image": ("image",), "seal": ("seal",), "usage": ("usage", "2.0000", "a made-up figure")}


@pytest.mark.plant("the cap")
@pytest.mark.parametrize("how, command", [
    ("half a line", "start"), ("half a line", "image"), ("half a line", "seal"), ("half a line", "usage"),
    ("not an object", "usage"), ("an unknown field", "start"), ("a field missing", "usage"), ("an unknown kind", "image"),
    ("one id twice", "start"), ("an id that skips one", "usage"), ("a built without its set-aside", "seal"),
    ("a built before its set-aside", "usage"), ("a built that names a start", "usage"), ("usage with empty words", "start")])
def test_a_ledger_that_is_not_whole_is_refused_by_its_line(at, how, command):
    w = at("start-1")
    lines, n = broken(raw_lines(w), how)
    w.put("record/ledger.jsonl", "\n".join(lines) + "\n")
    got = w.refuses(f"the ledger is not whole: line {n}.", *COMMANDS[command])
    assert "expected form" not in got.said


# ---- the line is on disk before anything that can cost, and the volume is read before the line

@pytest.mark.check("the cap")
def test_the_volume_is_read_before_the_line_and_the_line_is_there_before_the_run(at):
    w = at("image")
    before = len(w.ledger())
    w.ok("start", 1)
    calls = [(c["call"], c["ledger_lines"]) for c in w.calls() if c["call"] in ("read_volume", "run")][-2:]
    assert calls == [("read_volume", before), ("run", before + 1)]


@pytest.mark.plant("the cap")
def test_a_start_that_cannot_be_launched_has_left_its_line(at):
    w = at("image")
    before = w.sum()
    got = w.go1("start", 1, end="no modal")
    assert got.code == 3
    assert got.said.endswith(
        "The start could not be launched: ConnectionError: Modal could not be reached Nothing of this start is kept. Its $1.0910 stays set aside. "
        + made_up.SECOND_TRY + ': go1 usage <dollars> "<what happened, and what changed>" --again 1')
    assert w.sum() == before + 10910 and w.ledger()[-1]["start_id"] == "start-1-try-1"
    assert [c["ledger_lines"] for c in w.calls() if c["call"] == "run"] == [len(w.ledger())]


@pytest.mark.plant("the cap")
@pytest.mark.parametrize("command", ["start", "image", "seal", "usage"])
def test_a_volume_that_cannot_be_read_leaves_no_line(at, command):
    w = at("start-1" if command in ("seal", "usage") else "records" if command == "image" else "image")
    w.refuses("the Modal volume could not be read. Check: modal token new", *COMMANDS[command], volume="unreadable")


@pytest.mark.check("the cap")
def test_the_image_line_is_there_before_the_build_and_the_image_writes_nothing_on_the_volume(at):
    w = at("records")
    got = w.ok("image")
    assert got.lines == ["Image ready."]
    assert [(c["call"], c["ledger_lines"]) for c in w.calls()] == [("read_volume", 0), ("list_apps", 0), ("build", 1)]
    assert [c.get("app_name") for c in w.calls() if c["call"] == "build"] == ["go1-two-policies-image-try-1"]
    assert w.on_volume() == [] and w.sum() == 900


# ---- each start once; a second try with Modal's own figure

@pytest.mark.plant("the cap")
def test_a_second_start_1_without_a_figure_is_refused(at):
    at("start-1").refuses(already(1), "start", 1)


@pytest.mark.plant("the cap")
def test_a_figure_without_again_allows_no_start(at):
    w = at("start-1")
    got = w.ok("usage", "0.4512", "a made-up figure")
    assert got.lines == [STANDS.format(x="0.4512")]
    assert w.ledger()[-1] == {"again": None, "kind": "usage", "sum_after_usd": "0.4512", "usd": "0.4512", "words": "a made-up figure",
                              "written_at": w.ledger()[-1]["written_at"]}
    w.refuses(already(1), "start", 1)


@pytest.mark.plant("the cap")
def test_one_figure_allows_one_more_try_and_not_two(at):
    w = at("start-1")
    got = w.ok("usage", "0.4512", "The push check failed: the force was on the wrong body. Made-up.", "--again", 1)
    assert got.lines == [STANDS.format(x="0.4512"), "Start 1 may be started once more."]
    assert w.ledger()[-1]["again"] == 1 and w.ledger()[-1]["words"] == "The push check failed: the force was on the wrong body. Made-up."
    w.ok("start", 1)
    assert w.sum() == 4512 + 10910
    w.refuses(already(1, 2), "start", 1)


@pytest.mark.plant("the cap")
def test_a_figure_that_allows_start_2_does_not_allow_start_1(at):
    w = at("start-1")
    lines = w.ledger()
    two = {**lines[2], "start": 2, "start_id": "start-2-try-1", "app_name": "go1-two-policies-start-2-try-1", "limit_s": 800, "set_aside_s": 1470,
           "usd": "1.2629", "sum_after_usd": "2.4439"}
    usage = {"again": 2, "kind": "usage", "sum_after_usd": "0.9000", "usd": "0.9000", "words": "made-up", "written_at": "2027-01-04T16:00:00Z"}
    write_ledger(w, lines + [two, usage])
    w.refuses(already(1), "start", 1)


@pytest.mark.plant("the cap")
def test_again_for_a_start_that_was_never_started_is_refused(at):
    w = at("start-1")
    w.refuses("start 2 has not been started, so there is no second try to allow.", "usage", "0.4512", "made-up", "--again", 2)
    w.refuses("start 3 has not been started, so there is no second try to allow.", "usage", "0.4512", "made-up", "--again", 3)


@pytest.mark.plant("the cap")
def test_a_figure_below_the_last_one_is_refused(at):
    w = at("start-1")
    w.ok("usage", "0.4512", "a made-up figure")
    w.refuses("Modal's figure cannot be lower than the last one given, $0.4512.", "usage", "0.4511", "made-up")
    w.refuses("Modal's figure cannot be lower than the last one given, $0.4512.", "usage", "0.4511", "made-up", "--again", 1)


@pytest.mark.plant("the cap")
@pytest.mark.parametrize("args", [("usage", "0.4512", ""), ("usage", "0.4512", "   "), ("usage", "0.45123", "made-up"), ("usage", "-1", "made-up"),
                                  ("usage", "half", "made-up"), ("usage", "0.4512", "made-up", "--again", "4"),
                                  ("usage", "0.4512", "made-up", "--again", "0"), ("usage", "0.4512"), ("start", "4"), ("start", "0"), ("start",),
                                  ("start", "one")])
def test_a_wrong_command_line_is_exit_2_and_writes_nothing(at, args):
    w = at("start-1")
    before = (w.kept(), w.calls())
    got = w.go1(*args)
    assert got.code == 2, repr(got)
    assert (w.kept(), w.calls()) == before


def test_dollars_are_stored_with_four_decimals(at):
    w = at("start-1")
    got = w.ok("usage", "2", "a made-up figure")
    assert got.lines == [STANDS.format(x="2.0000")]
    w.ok("usage", "2.5", "a made-up figure")
    assert [x["usd"] for x in w.ledger()[-2:]] == ["2.0000", "2.5000"] and w.sum() == 25000


@pytest.mark.plant("the cap")
def test_a_figure_equal_to_the_last_is_refused_once_a_container_ran_since(at):
    w = at("start-1")
    w.ok("usage", "0.4512", "a made-up reason", "--again", 1)
    w.ok("start", 1)
    assert "markers/start-1-try-2.json" in w.on_volume()
    words = ("a container ran since the last figure, $0.4512, so Modal's figure must be higher than that. "
             "Read it again once the last app shows a cost of its own.")
    w.refuses(words, "usage", "0.4512", "made-up")
    w.refuses(words, "usage", "0.4512", "made-up", "--again", 1)
    w.ok("usage", "0.4513", "a made-up figure")


@pytest.mark.check("the cap")
def test_a_figure_equal_to_the_last_is_taken_when_no_container_ran_since(at):
    w = at("start-1")
    w.ok("usage", "0.4512", "a made-up reason", "--again", 1)
    assert w.go1("start", 1, end="no modal").code == 3
    assert "markers/start-1-try-2.json" not in w.on_volume()
    w.ok("usage", "0.4512", "it could not be launched; made-up", "--again", 1)
    w.ok("usage", "0.4512", "the same figure once more; made-up")


@pytest.mark.plant("the cap")
def test_a_first_figure_of_0_dollars_is_refused_after_a_start_that_ran(at):
    w = at("start-1")
    w.refuses("a container ran since the last figure, $0.0000, so Modal's figure must be higher than that. "
              "Read it again once the last app shows a cost of its own.", "usage", "0", "made-up")
    w.ok("usage", "0.0001", "a made-up figure")


@pytest.mark.check("the cap")
def test_a_first_figure_of_0_dollars_is_taken_when_only_an_image_was_built(at):
    w = at("image")
    assert w.ok("usage", "0", "a made-up figure").lines == [STANDS.format(x="0.0000")]


@pytest.mark.plant("the cap")
@pytest.mark.check("the cap")
def test_no_figure_is_taken_while_an_app_of_this_example_is_up(at):
    w = at("image")
    assert w.go1("start", 1, end="ctrl-c").code == 130
    assert w.apps()["go1-two-policies-start-1-try-1"] != "stopped"
    words = ("the app go1-two-policies-start-1-try-1 is not stopped yet. Modal's figure counts only once every app of this example has stopped "
             "and shows its cost.")
    w.refuses(words, "usage", "0.4512", "made-up", "--again", 1)
    w.refuses(words, "usage", "0.4512", "made-up")
    # Another app of the same account is no business of this example.
    (w.cloud / "apps.json").write_text(json.dumps({**w.apps(), "another-app": "running", "go1-two-policies": "running"}))
    w.refuses(words, "usage", "0.4512", "made-up")
    w.stop_apps()
    (w.cloud / "apps.json").write_text(json.dumps({**w.apps(), "another-app": "running"}))
    w.ok("usage", "0.4512", "made-up", "--again", 1)
    assert [c["call"] for c in w.calls()].count("list_apps") == 6          # one call each time: the image, the start, and each `go1 usage`


@pytest.mark.check("the cap")
def test_an_app_that_is_no_longer_listed_counts_as_stopped(at):
    w = at("image")
    assert w.go1("start", 1, end="ctrl-c").code == 130
    (w.cloud / "apps.json").write_text("{}")
    w.ok("usage", "0.4512", "made-up", "--again", 1)


@pytest.mark.plant("the cap")
def test_a_list_of_apps_that_cannot_be_read_is_refused(at):
    at("start-1").refuses("Modal's list of apps could not be read. Check: modal token new", "usage", "0.4512", "made-up", apps="unreadable")


@pytest.mark.check("the cap")
def test_a_figure_that_leaves_start_1_no_room_is_written_and_says_so(at):
    w = at("start-1")
    got = w.ok("usage", "4.0000", "a made-up reason", "--again", 1)
    assert got.lines == [STANDS.format(x="4.0000"),
                         "Start 1 does not fit yet: it sets aside $1.0910, and the ledger would stand at $5.0910, over the $5.0000 cap."]
    assert w.ledger()[-1]["again"] == 1 and w.sum() == 40000
    w.refuses("start 1 sets aside $1.0910, and the ledger would stand at $5.0910, over the $5.0000 cap.", "start", 1)


def seconds_between(line: str, limit: str) -> int:
    m = re.fullmatch(r"Started at (\d\d):(\d\d):(\d\d)\. Modal ends the work after " + limit + r" s\. If this command is still running at "
                     r"(\d\d):(\d\d):(\d\d), press Ctrl-C and look at: modal app list", line)
    assert m, line
    a, b = (int(m[i]) * 3600 + int(m[i + 1]) * 60 + int(m[i + 2]) for i in (1, 4))
    return (b - a) % 86400


@pytest.mark.check("the cap")
def test_each_start_prints_what_it_sets_aside_and_the_time_by_which_it_must_have_ended(at):
    w = at("image")
    got = w.ok("start", 1)
    assert got.lines[0] == "Start 1 sets aside $1.0910. The ledger stands at $1.1810 of $5.0000."
    assert seconds_between(got.lines[1], "600") == 1270
    assert got.lines[-1] == "The ledger stands at $1.1810 of $5.0000."
    w = at("sealed")
    got = w.ok("start", 2)
    assert got.lines[0] == "Start 2 sets aside $1.2629. The ledger stands at $2.4439 of $5.0000."
    assert seconds_between(got.lines[1], "800") == 1470
    assert got.lines[-1] == "The ledger stands at $2.4439 of $5.0000."
    w = at("setup")
    got = w.ok("start", 3)
    assert got.lines[0] == "Start 3 sets aside $2.0360. The ledger stands at $4.4799 of $5.0000."
    assert seconds_between(got.lines[1], "1,700") == 2370
    assert got.lines[-2:] == ["98,000 rollouts saved in 62 batches.", "The ledger stands at $4.4799 of $5.0000."]


# ---- the image

NO_IMAGE = "no image was built from this lock file and this image file. Run: go1 image"


@pytest.mark.plant("the cap")
def test_no_start_without_an_image(at):
    at("records").refuses(NO_IMAGE, "start", 1)


@pytest.mark.plant("the cap")
def test_an_image_of_another_lock_file_is_no_image(at):
    w = at("image")
    w.put("requirements-gpu.lock", made_up.lock_text({**made_up.SIMULATOR_PACKAGES, **made_up.OTHER_PACKAGES, "numpy": "2.3.4"}))
    w.commit("the lock file made again")
    w.refuses(NO_IMAGE, "start", 1)
    assert w.ok("image").lines == ["Image ready."]
    assert w.sum() == 1800 and [x["start_id"] for x in w.ledger()] == ["image-try-1", "image-try-1", "image-try-2", "image-try-2"]
    w.ok("start", 1)


@pytest.mark.plant("the cap")
def test_a_changed_image_file_needs_the_image_again_with_its_own_9_cents(at):
    w = at("image")
    w.fix(made_up.IMAGE_FILE)
    assert w.get("requirements-gpu.lock") == made_up.lock_text().encode()
    w.refuses(NO_IMAGE, "start", 1)
    assert w.ok("image").lines == ["Image ready."]
    assert w.sum() == 1800 and w.ledger()[-2]["image_sha256"] == made_up.sha(w.get(made_up.IMAGE_FILE)) != w.ledger()[0]["image_sha256"]
    w.ok("start", 1)


@pytest.mark.plant("the cap")
def test_a_build_that_failed_keeps_its_9_cents_and_is_no_image(at):
    w = at("records")
    got = w.go1("image", build="fails")
    assert (got.code, got.lines) == (3, ["The image was not built. Its $0.0900 stays set aside."])
    assert [x["kind"] for x in w.ledger()] == ["set-aside"] and w.sum() == 900
    w.refuses(NO_IMAGE, "start", 1)
    assert w.ok("image").lines == ["Image ready."]
    assert [(x["kind"], x["start_id"]) for x in w.ledger()] == [("set-aside", "image-try-1"), ("set-aside", "image-try-2"), ("built", "image-try-2")]
    assert w.sum() == 1800


@pytest.mark.check("the cap")
def test_the_image_run_twice_adds_nothing(at):
    w = at("image")
    before = (w.kept(), w.costly())
    got = w.ok("image")
    assert got.lines == ["Image ready. It was already built from this lock file and this image file."]
    assert (w.kept(), w.costly()) == before


def test_the_image_needs_its_lock_file_committed_and_nothing_else_of_the_records(at):
    w = at("code")
    w.switch("run", new=True)
    w.refuses("requirements-gpu.lock is missing or does not match its recorded hash.", "image")
    w.put("requirements-gpu.lock", made_up.lock_text())
    w.refuses("requirements-gpu.lock is not committed.", "image")
    w.commit("the lock file")
    assert w.ok("image").lines == ["Image ready."]


# ---- the ledger knows every start on the volume

@pytest.mark.plant("the cap")
@pytest.mark.parametrize("command", ["start", "usage", "seal", "image"])
def test_a_ledger_that_lacks_a_start_the_volume_holds_is_refused(at, command):
    w = at("start-1")
    lines = raw_lines(w)
    w.put("record/ledger.jsonl", "\n".join(lines[:-1]) + "\n")          # a clone that never got the last line
    w.refuses("the Modal volume holds a start that is not in this ledger: markers/start-1-try-1.json.", *COMMANDS[command])


@pytest.mark.check("the cap")
def test_an_empty_volume_and_one_with_only_this_ledgers_markers_pass(at):
    w = at("image")
    assert w.on_volume() == []
    w.ok("usage", "0.0100", "a made-up figure")
    w.ok("start", 1)
    assert [p for p in w.on_volume() if p.startswith("markers/")] == ["markers/start-1-try-1.json"]
    w.ok("usage", "0.4512", "a made-up reason", "--again", 1)
    w.ok("start", 1)
    assert [p for p in w.on_volume() if p.startswith("markers/")] == ["markers/start-1-try-1.json", "markers/start-1-try-2.json"]
    assert json.loads((w.volume / "markers/start-1-try-2.json").read_text()).keys() == {"container_started_at", "start_id"}
