"""The rows of starts 2 and 3: made only from a seal, handed to the program as start 1's rows are, and saved once each."""
from __future__ import annotations

import io
import json
import math
import subprocess
import sys
import types

import pytest

import made_up
import world as world_

MASS, GRAVITY = made_up.MACHINE["mass_kg"], made_up.MACHINE["gravity_m_s2"]

SEALED_ROWS = """
import json, sys
import numpy as np
from go1_two_policies import guards, rows
made = rows.sealed_rows(guards.check_seal(), int(sys.argv[1]))
np.savez(sys.argv[2], **rows.inputs(made, float(sys.argv[4]), float(sys.argv[5])))
json.dump(made, open(sys.argv[3], "w"))
"""


def sealed_rows(w, start: int, tmp_path):
    """The rows the package makes for a sealed start, and what the program is handed for them."""
    import numpy as np

    w.git("fetch", "-q", world_.ADDRESS, "main")
    cmd = [sys.executable, "-c", SEALED_ROWS, str(start), str(tmp_path / "inputs.npz"), str(tmp_path / "rows.json"), str(MASS), str(GRAVITY)]
    done = subprocess.run(cmd, cwd=w.folder, env=w.env(), capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return json.loads((tmp_path / "rows.json").read_text()), dict(np.load(tmp_path / "inputs.npz"))


# ---- rows are made from a seal, and from nothing else

@pytest.mark.check("sealed file")
def test_a_sealed_start_has_its_rows_from_the_seal(at, tmp_path):
    w = at("setup")
    rows, _ = sealed_rows(w, 3, tmp_path)
    conditions = made_up.conditions()
    assert len(rows) == 98_000
    want = [(run, c["number"], j, 5_000_000 + 1000 * c["number"] + j) for run in ("v0", "v1") for c in conditions for j in range(1000)]
    assert [(r["run"], r["group"], r["place"], r["applied"]["seed"]) for r in rows] == want
    assert all(r["acts"] and not r["plant"] for r in rows)
    by_number = {c["number"]: c for c in conditions}
    for r in rows[::1000]:
        c = by_number[r["group"]]
        asked = {"friction": c["friction"], "push_percent": c["push_percent"], "push_direction_deg": c["push_direction_deg"],
                 "motion": c["motion"], "seed": r["applied"]["seed"]}
        assert r["asked"] == asked, r
        assert {k: r["applied"][k] for k in asked} == asked, r                 # what is applied is what is asked: no plant among them


@pytest.mark.plant("sealed file")
@pytest.mark.parametrize("what", ["the file as it was read", "something that only looks like a seal", "nothing", "a path"])
def test_rows_are_not_made_from_what_is_not_a_seal(part, what, tmp_path):
    file = made_up.sealed_file(policies={"v0": "0" * 64, "v1": "1" * 64}, code_commit="2" * 40, code="3" * 64, lock="4" * 64, robot_model="5" * 64,
                               start_1="6" * 64, checks="7" * 64, policies_list="8" * 64, look="9" * 64, falls="a" * 64)
    raw = made_up.text(file).encode()
    (tmp_path / "conditions.json").write_bytes(raw)
    given = {"the file as it was read": file, "nothing": None, "a path": str(tmp_path / "conditions.json"),
             "something that only looks like a seal": types.SimpleNamespace(file=file, commit="b" * 40, raw=raw, conditions=file["conditions"])}[what]
    for start in (2, 3):
        with pytest.raises(TypeError):
            part("rows").sealed_rows(given, start)


def stopped(at, n: int, words: str, **machine):
    """Start n passes the launcher and is stopped by the container itself, before any batch."""
    w = at({2: "sealed", 3: "setup"}[n])
    got = w.go1("start", n, container="own", machine=machine)
    assert got.code == 3, repr(got)
    usd = w.ledger()[-1]["usd"]
    ends = (f" Nothing of this start is kept. Its ${usd} stays set aside. {made_up.SECOND_TRY}: "
            f'go1 usage <dollars> "<what happened, and what changed>" --again {n}')
    assert " ".join(" ".join(got.lines[2:]).split()) == words + ends, repr(got)
    mine = [p for p in w.on_volume() if f"start-{n}-try-1" in p]
    assert mine == [f"markers/start-{n}-try-1.json"]                           # no batch ran
    assert not [k for k in w.kept() if k.startswith(f"record/start-{n}")]
    return w


@pytest.mark.plant("sealed file")
@pytest.mark.parametrize("n", [2, 3])
def test_the_container_stops_on_a_list_that_is_not_the_public_one_byte_for_byte(at, n):
    stopped(at, n, "Stopped in the container: conditions.json differs.", given={"conditions.json": "\n"})


@pytest.mark.plant("sealed file")
@pytest.mark.parametrize("n", [2, 3])
def test_the_container_stops_when_it_cannot_read_the_public_list(at, n):
    stopped(at, n, "Stopped in the container: conditions.json could not be read from the public main branch.", public="unreadable")


# ---- a sealed row reaches the program as start 1's row does

def start_1_row(part, asked: dict) -> dict:
    """One of start 1's own rows, asked for something else: the form in which start 1 hands a row on."""
    row = json.loads(json.dumps(next(r for r in part("rows").start_1_rows() if r["group"] == 1)))
    for side in ("asked", "applied"):
        row[side].update(asked)
    return row


@pytest.mark.check("sealed file")
def test_a_sealed_row_reaches_the_program_as_start_1s_row_does_in_newtons_and_radians(at, part, tmp_path):
    import numpy as np

    w = at("setup")
    rows, got = sealed_rows(w, 3, tmp_path)
    assert all(len(got[k]) == 98_000 for k in ("friction", "force_n", "direction_rad", "start_s", "cut_step", "asked"))
    for i in range(0, 98_000, 1000):                                           # every condition, under each policy
        a = rows[i]["asked"]
        assert got["friction"][i] == np.float32(a["friction"])
        assert got["force_n"][i] == pytest.approx(a["push_percent"] / 100 * MASS * GRAVITY, rel=1e-6)
        if a["push_percent"]:
            assert got["direction_rad"][i] == pytest.approx(math.radians(a["push_direction_deg"]), abs=1e-6)
            assert got["start_s"][i] == np.float32(2.0)
        assert got["cut_step"][i] > 250
        assert tuple(float(v) for v in got["asked"][i]) == pytest.approx(made_up.MOTIONS[a["motion"]])
        same = part("rows").inputs([start_1_row(part, a)], MASS, GRAVITY)
        for key in ("friction", "force_n", "direction_rad", "start_s", "cut_step", "asked"):
            assert np.array_equal(np.asarray(same[key])[0], got[key][i]), (key, a)
    assert float(got["direction_rad"].max()) == pytest.approx(math.radians(315), abs=1e-6)     # and never a number of degrees
    assert float(got["force_n"].max()) < 2 * MASS * GRAVITY


@pytest.mark.check("sealed file")
def test_the_setup_checks_rows_are_the_published_conditions_pushed_from_the_left(at, part, tmp_path):
    import numpy as np

    w = at("sealed")
    rows, got = sealed_rows(w, 2, tmp_path)
    assert len(rows) == 24_768
    assert [r["run"] for r in rows[:768:384]] == ["v0", "v1"] and {r["run"] for r in rows[768:]} == {"v0-a", "v0-b"}
    for i in (0, 383, 384, 767, 768, 12_767, 12_768, 24_767):
        a = rows[i]["asked"]
        assert (a["push_direction_deg"], a["motion"]) == (90, "forward")
        assert got["force_n"][i] == pytest.approx(a["push_percent"] / 100 * MASS * GRAVITY, rel=1e-6)
        assert got["direction_rad"][i] == pytest.approx(math.pi / 2, abs=1e-6)
        assert got["friction"][i] == np.float32(a["friction"])


# ---- every rollout is saved once, in its own place, and a filler row never

@pytest.fixture(scope="module")
def own_setup(worlds, tmp_path_factory):
    """One setup check done by the package's own container on the made-up machine, with what the machine was handed kept."""
    root = tmp_path_factory.mktemp("own-setup")
    w = worlds.at("sealed", root)
    (root / "inputs").mkdir()
    got = w.go1("start", 2, container="own", machine={"keep": str(root / "inputs")}, timeout=3000)
    return w, got, root / "inputs"


@pytest.mark.check("the cap")
def test_the_container_saves_each_rollout_once_in_its_own_batch_and_no_filler_row(own_setup):
    import numpy as np

    w, got, _ = own_setup
    assert got.code in (0, 4), repr(got)                                       # the made-up robot is not August's: the check may fail, and has a result
    record = w.js("record/start-2.json")
    want = [(run, 100 + place, j, made_up.seed_setup(run, place, j)) for run in ("v0", "v1", "v0-a", "v0-b") for place in range(12)
            for j in range(32 if run in ("v0", "v1") else 1000)]
    sizes = [384, 384] + [1600] * 15
    assert [b["rollouts"] for b in record["batches"]] == sizes and [b["number"] for b in record["batches"]] == list(range(17))
    assert [b["runs"] for b in record["batches"][:2]] == [["v0"], ["v1"]]
    seen = []
    for n, size in enumerate(sizes):
        folder = w.volume / "start-2-try-1"
        lines = (folder / f"batch-{n:03d}.csv").read_text().split("\n")
        assert lines[0] == made_up.HEADER and lines[-1] == "" and len(lines) - 2 == size, n
        seen += [tuple(line.split(",")[:4]) for line in lines[1:-1]]
        entry = json.loads((folder / f"batch-{n:03d}.json").read_text())
        assert (entry["number"], entry["rollouts"], entry["start_id"]) == (n, size, "start-2-try-1")
        with np.load(io.BytesIO((folder / f"batch-{n:03d}.npz").read_bytes())) as tracks:
            assert tracks.files, n
            if size != 1600:
                assert all(1600 not in tracks[k].shape for k in tracks.files), n
    # Each rollout once: the two policies' batches first, then the twin runs, 1,600 at a time in the order of the rollout file.
    twins = [r for r in want if r[0] in ("v0-a", "v0-b")]
    in_batches = [r for r in want if r[0] == "v0"] + [r for r in want if r[0] == "v1"] + twins
    assert seen == [(run, str(c), str(j), str(seed)) for run, c, j, seed in in_batches]
    assert len(set(seen)) == 24_768
    text = made_up.ungz(w.get("record/start-2-rollouts.csv.gz"))
    assert [tuple(line.split(",")[:4]) for line in text.split("\n")[1:-1]] == [(run, str(c), str(j), str(seed)) for run, c, j, seed in want]
    assert all(int(seed) >= 1_000_000 for *_, seed in seen)                    # no row on the filler's seed


@pytest.mark.check("the cap")
def test_a_short_batch_is_filled_with_a_held_robot_that_belongs_to_no_condition(own_setup):
    import numpy as np

    _, _, kept = own_setup
    files = sorted(kept.glob("inputs-*.npz"), key=lambda p: int(p.stem.split("-")[1]))
    assert len(files) == 17
    for k, file in enumerate(files):
        given = dict(np.load(file))
        assert all(len(given[name]) == 1600 for name in ("friction", "force_n", "direction_rad", "start_s", "cut_step", "acts", "seeds", "asked")), k
        real = 384 if k < 2 else 1600
        assert np.all(given["seeds"][:real] >= 1_000_000) and np.all(given["acts"][:real] == 1)
        fill = slice(real, 1600)
        assert np.all(given["seeds"][fill] == 0) and np.all(given["acts"][fill] == 0), k                 # held, on seed 0
        assert np.all(given["friction"][fill] == np.float32(0.6)) and np.all(given["force_n"][fill] == 0), k
