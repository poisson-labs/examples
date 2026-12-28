"""The files this folder writes and reads: their bytes, the policy file, the seeds, the rollout file's check, and the one look."""
from __future__ import annotations

import json
import math
import pickle
import struct

import pytest

import made_up


# ---- bytes that are the same on every Python and every computer

@pytest.mark.check("sealed file")
def test_a_written_record_has_sorted_keys_two_spaces_plain_letters_and_one_last_newline(part):
    text = part("records").text
    assert text({"b": 1, "a": [1.0, "é", None, True], "c": {"z": 0.1, "y": 2}}) == (
        '{\n  "a": [\n    1.0,\n    "\\u00e9",\n    null,\n    true\n  ],\n  "b": 1,\n  "c": {\n    "y": 2,\n    "z": 0.1\n  }\n}\n')
    assert text(made_up.CONDITIONS) == made_up.text(made_up.CONDITIONS)
    assert made_up.sha(text(made_up.CONDITIONS)) == made_up.LIST_SHA256


@pytest.mark.plant("sealed file")
def test_keys_out_of_order_or_a_number_that_is_not_one_change_the_hash_or_are_refused(part):
    text = part("records").text
    assert text({"b": 1, "a": 2}) == text({"a": 2, "b": 1})                # the order they were put in does not show
    unsorted = json.dumps(made_up.CONDITIONS, indent=2) + "\n"
    assert made_up.sha(unsorted) != made_up.LIST_SHA256
    for bad in (float("nan"), float("inf")):
        with pytest.raises(ValueError):
            text({"a": bad})


@pytest.mark.check("sealed file")
def test_a_rollout_line_is_written_to_six_places_with_nothing_for_what_was_not_measured(part):
    line = part("records").rollout_line
    walked = {"fall_step": 0, "breakdown_step": 0, "lowest_body_m": 0.3, "largest_tilt_deg": 0.0, "distance_m": 1.0, "turn_rad": 0.0, "drift_m": 1.0,
              "landings_fr": 2, "landings_fl": 3, "landings_rr": 3, "landings_rl": 2}
    assert line("v0", 0, 7, 5000007, "6212e7fe81c22016", walked) == "v0,0,7,5000007,6212e7fe81c22016,0,0,0.300000,0.000000,1.000000,0.000000,1.000000,2,3,3,2"
    turning = {**walked, "distance_m": None, "turn_rad": 0.6, "drift_m": 0.03}
    assert line("v1", 40, 0, 5040000, "6212e7fe81c22016", turning) == "v1,40,0,5040000,6212e7fe81c22016,0,0,0.300000,0.000000,,0.600000,0.030000,2,3,3,2"
    broke = {**walked, "breakdown_step": 150, **{k: None for k in made_up.COLUMNS[9:]}}
    assert line("v0", 2, 5, 5002005, "6212e7fe81c22016", broke) == "v0,2,5,5002005,6212e7fe81c22016,0,150,0.300000,0.000000,,,,,,,"
    for outcome in ("walked", "stalled", "fell", "error", "fell-then-broke"):
        m = made_up.measurements(outcome, made_up.MOTIONS["turning"], 3)
        assert line("v0-a", 104, 999, 6004999, "0123456789abcdef", m) == made_up.rollout_line("v0-a", 104, 999, 6004999, "0123456789abcdef", m)


@pytest.mark.plant("sealed file")
def test_a_number_just_under_nothing_is_written_without_its_sign(part):
    m = made_up.measurements("walked", made_up.MOTIONS["forward"])
    for tiny in (-0.0, -0.0000004, -1e-12):
        got = part("records").rollout_line("v0", 0, 0, 5000000, "6212e7fe81c22016", {**m, "turn_rad": tiny, "largest_tilt_deg": tiny})
        assert "-0.000000" not in got and got.split(",")[8] == "0.000000" and got.split(",")[10] == "0.000000"
    got = part("records").rollout_line("v0", 0, 0, 5000000, "6212e7fe81c22016", {**m, "turn_rad": -0.0000006})
    assert got.split(",")[10] == "-0.000001"


@pytest.mark.check("sealed file")
def test_a_start_is_hashed_from_its_37_numbers_as_32_bit_floats(part):
    qpos, qvel = [i / 10 for i in range(19)], [0.0] * 18
    assert part("records").start_hash(qpos, qvel) == "6212e7fe81c22016"
    assert made_up.sha(struct.pack("<19f", *qpos) + struct.pack("<18f", *qvel))[:16] == "6212e7fe81c22016"
    moved = list(qvel)
    moved[17] = 1e-6
    assert part("records").start_hash(qpos, moved) != "6212e7fe81c22016"


@pytest.mark.check("sealed file")
def test_the_code_is_hashed_as_sha256sum_prints_it_whatever_else_lies_in_the_folder(part, tmp_path):
    files = {"src/go1_two_policies/b.py": b"b = 1\n", "src/go1_two_policies/a.py": b"a = 1\n", "src/go1_two_policies/simulator/z.py": b"",
             "src/go1_two_policies/Z.py": b"Z = 1\n", "pyproject.toml": b"[project]\n", "requirements-gpu.in": b"jax\n", "august-packages.txt": b"jax==0.9.2\n"}
    for rel, data in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(data)
    want = made_up.sha("".join(f"{made_up.sha(files[rel])}  {rel}\n" for rel in sorted(files, key=lambda r: r.encode())))
    assert part("records").code_sha256(tmp_path) == want == made_up.code_sha256(tmp_path)
    (tmp_path / "src/go1_two_policies/__pycache__").mkdir()
    (tmp_path / "src/go1_two_policies/__pycache__/a.cpython-312.pyc").write_bytes(b"compiled")
    (tmp_path / "README.md").write_text("not code\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_x.py").write_text("not code\n")
    assert part("records").code_sha256(tmp_path) == want
    (tmp_path / "src/go1_two_policies/a.py").write_bytes(b"a = 2\n")
    assert part("records").code_sha256(tmp_path) != want


@pytest.mark.check("sealed file")
def test_the_robot_model_is_listed_file_by_file_and_hashed(part, tmp_path):
    folders = made_up.write_model(tmp_path / "model")
    got = part("records").robot_model(folders)
    assert got == made_up.robot_model() and part("records").text(got) == made_up.text(made_up.robot_model())
    changed = made_up.write_model(tmp_path / "another", {"unitree_go1/go1.xml": b"<mujoco model='another'/>\n"})
    assert part("records").robot_model(changed)["sha256"] != got["sha256"]


# ---- the policy file

@pytest.mark.check("plain arrays")
def test_a_policy_file_is_192504_floats_in_ten_arrays_and_reads_back_bit_for_bit(part, tmp_path):
    import numpy as np

    policy_file = part("policy_file")
    numbers = np.arange(made_up.NUMBERS, dtype="<f4")
    (tmp_path / "v0.f32").write_bytes(numbers.tobytes())
    assert made_up.sha(numbers.tobytes()) == made_up.VECTOR_SHA256
    arrays = policy_file.read(tmp_path / "v0.f32")
    assert [a.shape for a in arrays] == [(48,), (48,), (48, 512), (512,), (512, 256), (256,), (256, 128), (128,), (128, 24), (24,)]
    assert all(a.dtype == np.float32 for a in arrays)
    assert arrays[2][1, 0] == 96 + 512 and arrays[9][23] == made_up.NUMBERS - 1          # row by row, the first index slowest
    policy_file.write(tmp_path / "again.f32", arrays)
    assert made_up.sha((tmp_path / "again.f32").read_bytes()) == made_up.VECTOR_SHA256
    for which in (0, 1):
        policy_file.write(tmp_path / "made-up.f32", made_up.policy_arrays(which))
        assert (tmp_path / "made-up.f32").read_bytes() == made_up.policy_bytes(which)
        back = policy_file.read(tmp_path / "made-up.f32")
        assert all((a == b).all() for a, b in zip(back, made_up.policy_arrays(which)))


@pytest.mark.plant("plain arrays")
def test_one_weight_changed_gives_other_actions_and_another_hash(tmp_path, part):
    import numpy as np

    arrays = made_up.policy_arrays(0)
    inputs = arrays[0] + arrays[1] * np.random.default_rng(0).standard_normal((1024, 48)).astype(np.float32)
    changed = [a.copy() for a in arrays]
    changed[8][5, 3] += np.float32(0.5)
    part("policy_file").write(tmp_path / "v0.f32", changed)
    assert made_up.sha((tmp_path / "v0.f32").read_bytes()) != made_up.sha(made_up.policy_bytes(0))
    back = part("policy_file").read(tmp_path / "v0.f32")
    assert np.abs(made_up.act(back, inputs) - made_up.act(arrays, inputs)).max() > 0.01


class Marks:
    """Unpickling this leaves a file behind."""

    def __init__(self, path):
        self.path = path

    def __reduce__(self):
        return (open, (self.path, "w"))


POLICY_REFUSED = "{} is not a policy file: expected 770,016 bytes of plain numbers."


def refused_policy(part, path) -> str:
    with pytest.raises(ValueError) as caught:
        part("policy_file").read(path)
    return str(caught.value)


@pytest.mark.plant("plain arrays")
def test_reading_a_policy_never_opens_a_pickle(part, tmp_path):
    mark = tmp_path / "the-pickle-was-opened"
    data = pickle.dumps(Marks(str(mark)))
    (tmp_path / "v0.f32").write_bytes(data + b"\0" * (made_up.POLICY_BYTES - len(data)))
    try:
        part("policy_file").read(tmp_path / "v0.f32")                      # whatever the reader says of it
    except ValueError:
        pass
    assert not mark.exists()
    (tmp_path / "short.f32").write_bytes(data)
    assert "is not a policy file" in refused_policy(part, tmp_path / "short.f32")
    assert not mark.exists()


@pytest.mark.plant("plain arrays")
@pytest.mark.parametrize("what", ["one number short", "one number long", "a NaN", "an infinity", "named v0.bin", "not there"])
def test_a_file_that_is_not_a_policy_is_refused(part, tmp_path, monkeypatch, what):
    import numpy as np

    numbers = np.frombuffer(made_up.policy_bytes(0), dtype="<f4").copy()
    name = "policies/v0.bin" if what == "named v0.bin" else "policies/v0.f32"
    if what == "a NaN":
        numbers[100_000] = np.nan
    if what == "an infinity":
        numbers[-1] = -np.inf
    data = numbers.tobytes()
    data = {"one number short": data[:-4], "one number long": data + b"\0\0\0\0"}.get(what, data)
    (tmp_path / "policies").mkdir()
    if what != "not there":
        (tmp_path / name).write_bytes(data)
    monkeypatch.chdir(tmp_path)
    assert refused_policy(part, name) == POLICY_REFUSED.format(name)       # the path as it was given, from this folder


@pytest.mark.plant("plain arrays")
def test_a_policy_that_is_not_one_stops_every_command_that_reads_it(at):
    for step, command in (("image", ("start", 1)), ("start-1", ("seal",))):
        w = at(step)
        w.put("policies/v1.f32", made_up.policy_bytes(1)[:-4])
        w.put("policies/policies.json", made_up.text(made_up.policies_list(w.folder)))     # recorded as it is, so nothing else is wrong with it
        w.commit("a policy one number short")
        w.refuses(POLICY_REFUSED.format("policies/v1.f32"), *command)


# ---- a file in the wrong form

FORM = "{} is not in the expected form: {}."


def sealed_by_hand(at, change):
    """A run up to its seal, with a sealed file that one commit added and that is in another form."""
    w = at("start-1")
    w.hand_seal()
    value = w.js("conditions.json")
    change(value)
    w.put("conditions.json", made_up.text(value))
    w.commit("a sealed file written by hand")
    w.merge("run")
    return w


def changed(w, rel: str, change) -> None:
    value = w.js(rel)
    change(value)
    w.put(rel, made_up.text(value))
    w.commit(f"{rel} changed by hand")
    w.push()


@pytest.mark.plant("sealed file")
@pytest.mark.parametrize("name, change, field", [
    ("a field missing", lambda v: v.pop("salt"), "salt"),
    ("a field unknown", lambda v: v.update(extra=1), "extra"),
    ("a text for a text's list", lambda v: v.update(when_not_a_gain="none"), "when_not_a_gain"),
    ("a number for a text", lambda v: v.update(gpu=80), "gpu")])
def test_a_sealed_file_in_the_wrong_form_is_refused(at, name, change, field):
    w = sealed_by_hand(at, change)
    w.refuses(FORM.format("conditions.json", field), "start", 2)


@pytest.mark.check("sealed file")
def test_a_sealed_file_written_by_hand_in_the_right_form_is_read(at):
    w = sealed_by_hand(at, lambda v: None)
    w.not_refused("start", 2)


@pytest.mark.plant("sealed file")
@pytest.mark.parametrize("name, change, field", [
    ("a text for a number", lambda v: v["seeds"]["new"].update(first="5000000"), "first"),
    ("a number with a point for a whole one", lambda v: v["conditions"][27].update(push_percent=30.5), "push_percent"),
    ("a field missing far down", lambda v: v["start_1"]["pass_marks"].pop("rule_rollouts"), "rule_rollouts"),
    ("a field unknown far down", lambda v: v["prove"].update(tails=2), "tails")])
def test_a_wrong_form_far_down_names_its_field(at, name, change, field):
    w = sealed_by_hand(at, change)
    before = w.costly()
    got = w.go1("start", 2)
    assert got.code == 1 and got.said.startswith("Refused: conditions.json is not in the expected form: "), repr(got)
    assert field in got.said.split("form: ")[1] and got.said.endswith(". Nothing was started and nothing was spent.")
    assert w.costly() == before


@pytest.mark.plant("sealed file")
@pytest.mark.parametrize("rel, change, field, command", [
    ("record/start-1.json", lambda v: v.update(start="1"), "start", ("seal",)),
    ("record/start-1.json", lambda v: v.pop("machine"), "machine", ("seal",)),
    ("record/checks.json", lambda v: v.update(written="today"), "written", ("start", 1)),
    ("record/look.json", lambda v: v.update(walked="32"), "walked", ("start", 1)),
    ("policies/policies.json", lambda v: v.pop("v1"), "v1", ("start", 1)),
    ("robot-model.json", lambda v: v.update(files={}), "files", ("start", 1))])
def test_every_record_read_is_held_to_its_form(at, rel, change, field, command):
    w = at("start-1" if command == ("seal",) else "image")
    changed(w, rel, change)
    w.refuses(FORM.format(rel, field), *command)


@pytest.mark.plant("sealed file")
def test_a_record_that_is_not_json_is_refused_as_a_wrong_form(at):
    w = at("image")
    w.put("record/checks.json", "not json\n")
    w.commit("a record that does not read")
    got = w.go1("start", 1)
    assert got.code == 1 and got.said.startswith("Refused: record/checks.json is not in the expected form: "), repr(got)
    assert got.said.endswith(" Nothing was started and nothing was spent.")


# ---- seeds, and the one check of a rollout file

def lines_3():
    return made_up.start_3_lines(made_up.start_3_counts())


def refused_rollouts(part, text: str, **how) -> str:
    with pytest.raises(ValueError) as caught:
        part("records").check_rollouts(text, **how)
    return str(caught.value)


@pytest.mark.check("seeds")
def test_every_seed_of_the_three_starts_is_the_one_the_rule_gives(part):
    rows = part("rows").start_1_rows()
    assert len(rows) == 728
    for r in rows:
        want = 7_000_000 + 1_000 * r["group"] + r["place"]
        if r["group"] == 8:                                                 # the twin plant: asked for a twin's seed, given another
            assert (r["asked"]["seed"], r["applied"]["seed"]) == (7_001_000 + r["place"], want)
        else:
            assert r["asked"]["seed"] == r["applied"]["seed"] == want
    part("records").check_rollouts(made_up.rollouts_text(lines_3()), start=3)
    assert lines_3()[27_003].split(",")[:4] == ["v0", "27", "3", "5027003"] and lines_3()[49_000].split(",")[:4] == ["v1", "0", "0", "5000000"]
    for attempt in ("first", "repeat"):
        lines = made_up.start_2_lines(made_up.start_2_counts(), attempt)
        part("records").check_rollouts(made_up.rollouts_text(lines), start=2, attempt=attempt)
    first = made_up.start_2_lines(made_up.start_2_counts(), "first")
    assert first[0].split(",")[:4] == ["v0", "100", "0", str(1_000_000 + 32 * made_up.cell(0.05, 10))]
    assert made_up.seed_setup("v0-a", 11, 999) == 6_011_999 and made_up.seed_setup("v0-b", 0, 0, "repeat") == 6_200_000
    assert made_up.seed_setup("v1", 3, 31, "repeat") == 6_100_000 + 32 * 3 + 31


def with_cell(lines: list[str], at: int, column: int, value) -> str:
    cells = lines[at].split(",")
    cells[column] = str(value)
    return made_up.rollouts_text(lines[:at] + [",".join(cells)] + lines[at + 1:])


@pytest.mark.plant("seeds")
def test_one_seed_changed_is_refused_and_named(part):
    said = refused_rollouts(part, with_cell(lines_3(), 27_003, 3, 5_027_004), start=3)
    assert said.endswith(", at run v0, condition 27, repeat 3")
    said = refused_rollouts(part, with_cell(lines_3(), 97_999, 3, 5_048_998), start=3)
    assert said.endswith(", at run v1, condition 48, repeat 999")


@pytest.mark.plant("seeds")
def test_a_published_seed_in_start_3_or_in_the_repeat_is_refused(part):
    published = 1_000_000 + 32 * made_up.cell(0.05, 10)
    said = refused_rollouts(part, with_cell(lines_3(), 0, 3, published), start=3)
    assert said.endswith(", at run v0, condition 0, repeat 0")
    first = made_up.rollouts_text(made_up.start_2_lines(made_up.start_2_counts(), "first"))
    repeat = made_up.rollouts_text(made_up.start_2_lines(made_up.start_2_counts(), "repeat"))
    assert refused_rollouts(part, first, start=2, attempt="repeat").endswith(", at run v0, condition 100, repeat 0")
    assert refused_rollouts(part, repeat, start=2, attempt="first").endswith(", at run v0, condition 100, repeat 0")


@pytest.mark.check("sealed file")
@pytest.mark.parametrize("what", ["a row missing", "a row twice", "two rows swapped", "a row too many", "another header", "no last newline",
                                  "a cell too many", "a fall after the last step", "a walk with no distance"])
def test_a_rollout_file_that_is_not_whole_is_refused(part, what):
    lines = lines_3()
    text = {
        "a row missing": lambda: made_up.rollouts_text(lines[:500] + lines[501:]),
        "a row twice": lambda: made_up.rollouts_text(lines[:500] + [lines[500]] + lines[500:]),
        "two rows swapped": lambda: made_up.rollouts_text(lines[:500] + [lines[501], lines[500]] + lines[502:]),
        "a row too many": lambda: made_up.rollouts_text(lines + [lines[-1].replace(",999,5048999,", ",1000,5049000,")]),
        "another header": lambda: made_up.rollouts_text(lines).replace("lowest_body_m", "lowest_m", 1),
        "no last newline": lambda: made_up.rollouts_text(lines)[:-1],
        "a cell too many": lambda: made_up.rollouts_text(lines[:500] + [lines[500] + ","] + lines[501:]),
        "a fall after the last step": lambda: with_cell(lines, 500, 5, 251),
        "a walk with no distance": lambda: with_cell(lines, 0, 9, ""),
    }[what]()
    refused_rollouts(part, text, start=3)


@pytest.mark.check("sealed file")
def test_a_rollout_file_is_held_to_the_hash_it_was_recorded_with(part):
    text = made_up.rollouts_text(lines_3())
    part("records").check_rollouts(text, start=3, sha256=made_up.sha(text))
    refused_rollouts(part, text, start=3, sha256=made_up.sha(text + " "))


# ---- twins start the same

@pytest.mark.check("sealed file")
def test_twins_with_the_same_start_pass(part):
    lines = lines_3()
    assert lines[5_007].split(",")[4] == lines[49_000 + 5_007].split(",")[4]
    part("records").check_rollouts(made_up.rollouts_text(lines), start=3)


@pytest.mark.plant("sealed file")
@pytest.mark.parametrize("start, at, where", [(3, 49_000 + 5_007, "at run v1, condition 5, repeat 7"), (2, 384 + 40, "at run v1, condition 101, repeat 8"),
                                              (2, 768 + 12_000 + 3_017, "at run v0-b, condition 103, repeat 17")])
def test_one_start_hash_changed_is_refused_and_named(part, start, at, where):
    lines = lines_3() if start == 3 else made_up.start_2_lines(made_up.start_2_counts())
    assert where.split(", ")[0].split(" ")[-1] == lines[at].split(",")[0]
    said = refused_rollouts(part, with_cell(lines, at, 4, "0123456789abcdef"), start=start)
    assert said.endswith(", " + where)


# ---- rows as the program takes them

@pytest.mark.check("sealed file")
def test_a_row_reaches_the_program_in_newtons_and_radians(part):
    import numpy as np

    rows = part("rows").start_1_rows()
    got = part("rows").inputs(rows, 12.743448, 9.81)
    assert all(len(got[k]) == 728 for k in ("friction", "force_n", "direction_rad", "start_s", "cut_step", "asked"))
    for i, r in enumerate(rows):
        a = r["applied"]
        assert got["friction"][i] == np.float32(a["friction"])
        assert got["force_n"][i] == pytest.approx(a["push_percent"] / 100 * 12.743448 * 9.81, rel=1e-6)
        if a["push_percent"]:
            assert got["direction_rad"][i] == pytest.approx(math.radians(a["push_direction_deg"]), abs=1e-6)
            assert got["start_s"][i] == np.float32(a["push_start_s"])
        assert tuple(float(v) for v in got["asked"][i]) == pytest.approx(made_up.MOTIONS[a["motion"]])
        assert got["cut_step"][i] == a["cut_step"]
    assert got["force_n"].max() == pytest.approx(0.4 * 12.743448 * 9.81, rel=1e-6) and got["direction_rad"].max() == pytest.approx(math.radians(315), abs=1e-6)
    other = part("rows").inputs(rows[:8], 10.0, 9.81)                       # the weight is the one handed in
    assert other["force_n"][0] == pytest.approx(rows[0]["applied"]["push_percent"] / 100 * 10.0 * 9.81, rel=1e-6)


# ---- the one look

def tracks(columns: int = 700, still=(), fallen=()):
    """A made-up tracks file in the form of the published ones: every robot walks forward at 1 m/s but those named."""
    import numpy as np

    step = np.arange(1, 251, dtype=np.float32)[:, None]
    x = np.repeat(0.02 * step, columns, axis=1)
    z = np.full((250, columns), 0.3, np.float32)
    feet = np.stack([((np.arange(250) + (0 if k in (0, 3) else 10)) % 20) >= 10 for k in range(4)], axis=1)
    contacts = np.repeat(feet[:, None, :], columns, axis=1)
    for c in still:
        x[:, c] = 0.0
    for c in fallen:
        z[40:, c] = 0.05
    zero = np.zeros((250, columns), np.float32)
    return {"x": x, "y": zero, "torso_z": z, "upz": zero + 1, "roll": zero, "pitch": zero, "yaw": zero, "contacts": contacts,
            "diverged": np.zeros((250, columns), bool)}


def look(at, tmp_path, **how):
    import numpy as np

    w = at("code")
    folder = tmp_path / "published"
    folder.mkdir()
    np.savez_compressed(folder / "tracks-06400.npz", **tracks(**how))
    (folder / "tracks-00000.npz").write_bytes(b"not a tracks file: nothing but tracks-06400.npz is opened")
    (folder / "tracks-12800.npz").write_bytes(b"not a tracks file")
    return w, w.go1("look", folder)


@pytest.mark.check("failure rule")
def test_the_look_reads_32_columns_of_one_file_and_prints_one_figure(at, tmp_path):
    w, got = look(at, tmp_path)
    assert (got.code, got.lines) == (0, ["Walked: 32 of 32 (at least 31 needed)."]), repr(got)
    rule = made_up.sha(w.get("src/go1_two_policies/rule.py"))
    assert w.js("record/look.json") == made_up.look_file(w.code_commit(), rule) and w.get("record/look.json") == made_up.text(
        made_up.look_file(w.code_commit(), rule)).encode()


@pytest.mark.plant("failure rule")
def test_a_track_outside_the_32_does_not_move_the_figure(at, tmp_path):
    w, got = look(at, tmp_path, still=(0, 639, 672), fallen=(1, 638, 673, 699))
    assert (got.code, got.lines) == (0, ["Walked: 32 of 32 (at least 31 needed)."]), repr(got)


@pytest.mark.plant("failure rule")
def test_a_look_in_which_30_of_the_32_walk_exits_4(at, tmp_path):
    w, got = look(at, tmp_path, still=(640,), fallen=(671,))
    assert (got.code, got.lines) == (4, ["Walked: 30 of 32 (at least 31 needed)."]), repr(got)
    w, got = look(at, tmp_path / "again" if (tmp_path / "again").mkdir() is None else tmp_path, still=(655,))
    assert (got.code, got.lines) == (0, ["Walked: 31 of 32 (at least 31 needed)."]), repr(got)
    assert w.js("record/look.json")["walked"] == 31


@pytest.mark.mac_only
def test_the_look_on_the_published_tracks_finds_32_of_32():
    """Needs the published tracks of the first policy's sweep in a folder named by GO1_PUBLISHED_V0. Run by hand."""
    import os
    import subprocess

    if not os.environ.get("GO1_PUBLISHED_V0"):
        pytest.skip("needs the published tracks, which are not in this folder")
    got = subprocess.run(["go1", "look", os.environ["GO1_PUBLISHED_V0"]], capture_output=True, text=True)
    assert (got.returncode, got.stdout.strip()) == (0, "Walked: 32 of 32 (at least 31 needed).")


@pytest.mark.mac_only
def test_the_rule_finds_every_published_fall():
    """Needs both published sweeps, in folders named by GO1_PUBLISHED_V0 and GO1_PUBLISHED_V1. Run by hand."""
    import os
    import subprocess

    if not (os.environ.get("GO1_PUBLISHED_V0") and os.environ.get("GO1_PUBLISHED_V1")):
        pytest.skip("needs the published tracks, which are not in this folder")
    got = subprocess.run(["go1", "falls", os.environ["GO1_PUBLISHED_V0"], os.environ["GO1_PUBLISHED_V1"]], capture_output=True, text=True)
    assert got.returncode == 0
    assert got.stdout.strip() == "Falls, published and by this rule: v0 8,029 and 8,032; v1 6,753 and 6,753. Every published fall is found."


FALLS_WITH_ANOTHER_RULE = """
import sys
import numpy as np
from go1_two_policies import cli, rule

how, real = sys.argv[1], rule.measure
NAMES = ("x", "y", "z", "roll", "pitch", "yaw", "contacts", "finite", "asked")


def measure(*given, **named):
    a = {**dict(zip(NAMES, given)), **named}
    z, roll, pitch = (np.asarray(a[k], np.float64) for k in ("z", "roll", "pitch"))
    if how == "tilt 95, no height":          # a tilt of 95 degrees reads as 60, and the body never reads as low
        a["roll"], a["pitch"], a["z"] = roll * 60 / 95, pitch * 60 / 95, np.full_like(z, 1.0)
    elif how == "two steps in a row":        # each step is judged on the better of itself and the step before
        back = lambda v: np.concatenate([v[:1], v[:-1]])
        a["z"] = np.maximum(z, back(z))
        a["roll"] = np.where(np.abs(roll) < np.abs(back(roll)), roll, back(roll))
        a["pitch"] = np.where(np.abs(pitch) < np.abs(back(pitch)), pitch, back(pitch))
    elif how == "tilt 45":                   # a tilt of 45 degrees reads as 60
        a["roll"], a["pitch"] = roll * 60 / 45, pitch * 60 / 45
    return real(**a)


rule.measure = measure
sys.exit(cli.main(["falls", *sys.argv[2:]]))
"""


@pytest.mark.mac_only
@pytest.mark.parametrize("how", ["tilt 95, no height", "two steps in a row", "tilt 45"])
def test_another_rule_does_not_pass_the_published_falls(how):
    """A rule with a wider tilt and no height misses falls; one that waits a step finds them late; a narrower tilt finds too many more.
    Needs both published sweeps, as the test above. Run by hand, from the example's folder."""
    import os
    import subprocess
    import sys

    import world as world_

    if not (os.environ.get("GO1_PUBLISHED_V0") and os.environ.get("GO1_PUBLISHED_V1")):
        pytest.skip("needs the published tracks, which are not in this folder")
    stored = world_.FOLDER / "record" / "falls.json"
    before = stored.read_bytes() if stored.is_file() else None
    try:
        got = subprocess.run([sys.executable, "-c", FALLS_WITH_ANOTHER_RULE, how, os.environ["GO1_PUBLISHED_V0"], os.environ["GO1_PUBLISHED_V1"]],
                             capture_output=True, text=True, cwd=world_.FOLDER)
        assert got.returncode == 4, got.stdout + got.stderr
        assert "Every published fall is found." not in got.stdout
        if stored.is_file() and stored.read_bytes() != before:
            assert json.loads(stored.read_text())["passed"] is False
    finally:                                                                 # the stored check is the real rule's, and stays so
        if before is None:
            stored.unlink(missing_ok=True)
        else:
            stored.write_bytes(before)


@pytest.mark.mac_only
def test_the_two_real_policies_convert_bit_for_bit():
    """Needs the two original checkpoints, at the paths named by GO1_ORIGINAL_V0 and GO1_ORIGINAL_V1. Run by hand."""
    import os
    import re
    import subprocess

    if not (os.environ.get("GO1_ORIGINAL_V0") and os.environ.get("GO1_ORIGINAL_V1")):
        pytest.skip("needs the original checkpoints, which are not published")
    got = subprocess.run(["go1", "convert", os.environ["GO1_ORIGINAL_V0"], os.environ["GO1_ORIGINAL_V1"]], capture_output=True, text=True)
    assert got.returncode == 0
    for name, line in zip(("v0", "v1"), got.stdout.strip().splitlines()):
        assert re.fullmatch(rf"{name}: 192,504 numbers, sha256 [0-9a-f]{{64}}\. Same actions as the original on 1,024 inputs, bit for bit\.", line)
