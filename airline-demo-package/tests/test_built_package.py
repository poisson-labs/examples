"""What `build.py` writes: the package's folder, as the wheel carries it.

`repo/` is the fork's files at the commit `source.json` names, read from git's objects. `demo.json`
is put together from the folder's own documents and from nothing typed twice: every value in it is
checked here against the file it comes from.
"""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import demo_folder as d

pytestmark = pytest.mark.build


@pytest.fixture(scope="module")
def demo(package: Path) -> dict[str, Any]:
    return d.read_json(package / "demo.json")


@pytest.fixture(scope="module")
def setup(package: Path) -> dict[str, Any]:
    return tomllib.loads((package / "repo" / "poisson.toml").read_text(encoding="utf-8"))


def on_disk(root: Path) -> dict[str, tuple[bool, bytes]]:
    return {p.relative_to(root).as_posix(): (bool(p.stat().st_mode & 0o111), p.read_bytes()) for p in sorted(root.rglob("*")) if p.is_file()}


# ---------------------------------------------------------------- repo/ is the fork at its commit

def test_every_entry_of_the_commit_is_a_plain_file(fork: Path, commit: str) -> None:
    """A wheel carries files and whether each can be executed, and nothing else: a link or a
    nested repository in the fork's tree could not be carried as it is."""
    kinds = d.tree_kinds(fork, commit)
    assert kinds and set(kinds.values()) <= {"100644", "100755"}, sorted({k for k in kinds.values() if k not in ("100644", "100755")})


def test_the_built_repo_is_the_forks_commit_file_for_file(package: Path, at_commit: dict[str, tuple[int, bytes]]) -> None:
    built = on_disk(package / "repo")
    assert sorted(built) == sorted(at_commit), (sorted(set(at_commit) - set(built))[:10], sorted(set(built) - set(at_commit))[:10])
    differ = sorted(name for name in built if built[name][1] != at_commit[name][1])
    assert not differ, f"files of repo/ that are not the commit's bytes: {differ[:10]}"
    modes = sorted(name for name in built if built[name][0] != bool(at_commit[name][0] & 0o111))
    assert not modes, f"files of repo/ whose mode is not the commit's: {modes[:10]}"


def test_the_build_reads_the_commit_and_never_the_working_tree(copy: Path, clone: Callable[..., Path], commit: str,
                                                              at_commit: dict[str, tuple[int, bytes]]) -> None:
    """A checkout at the right commit whose working tree was edited, and holds a file git does not
    track, and lacks one it does: the build gives the commit's files all the same."""
    dirty = clone(commit)
    names = sorted(at_commit)
    edited, removed = dirty / names[0], dirty / names[-1]
    edited.write_bytes(edited.read_bytes() + b"\nan edit that was never committed\n")
    removed.unlink()
    (dirty / "left-behind.txt").write_text("a file git does not track\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(dirty), "add", names[0]], check=True, capture_output=True)
    done = d.run_build(copy, dirty)
    assert done.returncode == 0, done.stderr[-1500:]
    built = on_disk(copy / d.BUILT / "repo")
    assert {name: data for name, (_, data) in built.items()} == {name: data for name, (_, data) in at_commit.items()}


def test_the_files_differ_from_the_recordings_in_two_lines_of_the_setup_file(
        package: Path, fork: Path, commit: str, recorded_on: str, demo: dict[str, Any]) -> None:
    """`repo/` is a later commit of the fork than the one the conversations were recorded on. Git
    says what lies between the two: the setup file and no other, with one line changed and one
    added. The setup file names one more of the agents' files, and as many replicates as the
    recording holds."""
    touched = d.git(fork, "diff", "--raw", "--no-renames", recorded_on, commit).splitlines()
    assert [line.split("\t", 1)[1] for line in touched] == ["poisson.toml"], touched
    old_mode, new_mode, _, _, status = touched[0].split("\t", 1)[0].lstrip(":").split()
    assert status == "M" and old_mode == new_mode, touched
    lines = d.git(fork, "diff", "--unified=0", "--no-ext-diff", "--no-color", recorded_on, commit).splitlines()
    named = "python-backend/airline/__init__.py"
    assert [line for line in lines if line.startswith("-") and not line.startswith("---")] == ["-replicates = 30"]
    assert [line for line in lines if line.startswith("+") and not line.startswith("+++")] == [f"+replicates = {demo['replicates']}", f'+    "{named}",']

    was = tomllib.loads(d.archive(fork, recorded_on)["poisson.toml"][1].decode("utf-8"))
    now = tomllib.loads((package / "repo" / "poisson.toml").read_text(encoding="utf-8"))
    paths = now["depends"][demo["system"]]["paths"]
    assert paths.count(named) == 1 and named not in was["depends"][demo["system"]]["paths"]
    was["sweep"]["replicates"] = demo["replicates"]
    was["depends"][demo["system"]]["paths"] = [path for path in paths if path != named]
    paths.remove(named)
    assert now == was, "the setup file says something else beside the two"


def test_the_build_writes_only_the_packages_folder(folder: Path, built: Path) -> None:
    """Outside `src/poisson_labs_demo/` the copy is what it was: the build keeps no file of its own
    beside the folder's documents and changes none of them."""
    own = {name: d.sha256(folder / name) for name in d.own_files(folder) if name.split("/")[0] != "tests"}
    after = {name: digest for name, (digest, _) in d.snapshot(built).items() if not name.startswith(d.BUILT + "/")}
    assert after == {name: digest for name, digest in own.items() if not name.startswith(d.BUILT + "/")}
    assert d.snapshot(built)[f"{d.BUILT}/__init__.py"][0] == own[f"{d.BUILT}/__init__.py"]


def test_the_build_writes_what_the_wheel_carries_and_no_more(folder: Path, package: Path, at_commit: dict[str, tuple[int, bytes]]) -> None:
    patch = d.patch_of(folder)
    expected = {"__init__.py", "demo.json", d.LEFT_OUT, "LICENSE", "NOTICE", "change/LABEL", f"change/{patch.name}",
                *(f"repo/{name}" for name in at_commit),
                *(f"tapes/{side}/{p.name}" for side in d.SIDES for p in d.tapes_in(folder / "tapes" / side)),
                *(f"tapes/{side}/manifest.json" for side in d.SIDES)}
    written = set(on_disk(package))
    assert written == expected, (sorted(expected - written)[:10], sorted(written - expected)[:10])


# ---------------------------------------------------------------- demo.json

def test_the_manifest_holds_its_eleven_keys_in_order_and_no_other(demo: dict[str, Any]) -> None:
    assert tuple(demo) == d.DEMO_KEYS, list(demo)
    assert demo["schema"] == d.DEMO_SCHEMA


def test_the_manifest_names_the_system_and_the_scenarios_of_the_setup_file(demo: dict[str, Any], setup: dict[str, Any]) -> None:
    assert demo["system"] == setup["system"]["id"]
    assert demo["scenarios"] == [scenario["id"] for scenario in setup["scenarios"]], "the scenarios, in the setup file's order"
    assert "usd" in setup.get("cap", {}), "the setup file carries a cap"


def test_the_manifest_names_the_source_as_source_json_does(demo: dict[str, Any], folder: Path, commit: str) -> None:
    assert demo["source"] == {"repo": d.source(folder)["repo"], "commit": commit}
    assert re.fullmatch(r"[0-9a-f]{40}", demo["source"]["commit"])


def test_the_manifest_is_the_recordings_own_but_for_the_commit(package: Path, folder: Path, commit: str, recorded_on: str) -> None:
    """The recording's own manifest names the commit it was made on, the packaged one the commit
    `repo/` is taken from. They say the same of everything else, byte for byte."""
    recorded = (folder / d.JOB_DEMO).read_text(encoding="utf-8")
    assert recorded.count(recorded_on) == 1 + len(d.SIDES)
    assert (package / "demo.json").read_text(encoding="utf-8") == recorded.replace(recorded_on, commit)


def test_the_manifest_states_the_design_as_design_json_does(demo: dict[str, Any], folder: Path) -> None:
    """The design is the one written down before the recording, value for value. It names the
    change, the outcome it was expected to move, the scenarios, the replicates, the size it was
    sized to catch and the setting the comparison's power gate ran under."""
    design = d.read_json(folder / "design.json")
    assert demo["design"] == design and list(demo["design"]) == list(design)
    assert set(design) == d.DESIGN_KEYS, sorted(set(design) ^ d.DESIGN_KEYS)
    assert demo["replicates"] == design["replicates"] and isinstance(design["replicates"], int) and design["replicates"] >= 1
    assert design["scenarios"] == demo["scenarios"]
    assert design["change"] == {"label": demo["change"]["label"], "file": demo["change"]["file"]}
    assert design["outcome"]["scenario"] in demo["scenarios"]
    assert isinstance(design["sized_to_catch"], dict) and design["sized_to_catch"]


def test_the_manifest_names_the_change_as_the_patch_and_its_label(demo: dict[str, Any], folder: Path, package: Path) -> None:
    patch = d.patch_of(folder)
    label = (folder / "change" / "LABEL").read_text(encoding="utf-8")
    assert label.endswith("\n") and "\n" not in label.strip() and label.strip(), "the label is one line"
    assert set(demo["change"]) == {"label", "file", "patch_sha256"}
    assert demo["change"]["label"] == label.strip()
    assert [demo["change"]["file"]] == d.patch_files(patch), "the change's file is the one file the patch changes"
    assert demo["change"]["patch_sha256"] == d.sha256(patch)
    assert d.patch_of(package).read_bytes() == patch.read_bytes() and (package / "change" / "LABEL").read_text(encoding="utf-8") == label


def test_the_manifest_lists_each_sides_tapes_as_they_are(demo: dict[str, Any], package: Path, commit: str) -> None:
    assert set(demo["sides"]) == set(d.SIDES)
    for side in d.SIDES:
        held = demo["sides"][side]
        assert set(held) == {"tree", "count", "tapes"}, side
        there = [{"file": p.name, "sha256": d.sha256(p)} for p in d.tapes_in(package / "tapes" / side)]
        assert held["tapes"] == there, f"{side}: the tapes named are not the tapes built, by name and SHA-256, in name order"
        # A conversation the recording left out has no tape: the count is the tapes the side holds,
        # and with the conversations left out of the side it makes every scenario's replicates.
        left = sum(len(group["conversations"]) for group in d.read_json(package / d.LEFT_OUT)["left_out"] if group["side"] == side)
        assert held["count"] == len(there) == len(demo["scenarios"]) * demo["replicates"] - left, side
    assert demo["sides"]["base"]["tree"] == {"commit": commit}
    assert demo["sides"]["change"]["tree"] == {"commit": commit, "patch_sha256": demo["change"]["patch_sha256"]}


def test_the_manifest_says_how_it_was_recorded_as_recorded_json_does(demo: dict[str, Any], folder: Path, setup: dict[str, Any]) -> None:
    recorded = d.read_json(folder / "recorded.json")
    assert set(recorded) == d.RECORDED_KEYS, sorted(set(recorded) ^ d.RECORDED_KEYS)
    assert demo["recorded"] == {key: recorded[key] for key in ("at", "by", "prove_version", "models")}
    assert list(demo["recorded"]) == ["at", "by", "prove_version", "models"]
    assert re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", recorded["at"]), recorded["at"]
    assert recorded["by"] and re.fullmatch(r"[0-9]+(\.[0-9]+)+[0-9A-Za-z.]*", recorded["prove_version"]), recorded
    assert set(recorded["models"]) == {"agent", "user"}
    assert recorded["models"] == {"agent": setup["model"]["requested"], "user": setup["conversation"]["simuser_model"]}, \
        "the models recorded are the ones the fork's setup file names"


def test_the_recorded_costs_are_the_sums_of_the_tapes(demo: dict[str, Any], folder: Path, package: Path) -> None:
    costs = demo["cost_when_recorded_usd"]
    assert costs == d.read_json(folder / "recorded.json")["cost_when_recorded_usd"] and set(costs) == set(d.SIDES)
    for side in d.SIDES:
        assert d.is_money(costs[side]), f"{side}: a cost that is not a money string: {costs[side]!r}"
        assert Decimal(costs[side]) == d.side_cost(package / "tapes" / side), f"{side}: the cost is not the sum of its tapes' exchanges"


def test_the_smoke_conversation_is_the_first_of_a_scenario_the_baseline_holds(demo: dict[str, Any], package: Path) -> None:
    assert demo["smoke"] == {"scenario": d.SMOKE_SCENARIO, "replicate": 0}
    assert d.SMOKE_SCENARIO in demo["scenarios"]
    assert any(d.read_tape(p)[0]["scenario"] == d.SMOKE_SCENARIO for p in d.tapes_in(package / "tapes" / "base"))


def _keys(value: Any) -> list[str]:
    if isinstance(value, dict):
        return [k for key, held in value.items() for k in [str(key), *_keys(held)]]
    return [k for held in value for k in _keys(held)] if isinstance(value, list) else []


def _leaves(value: Any) -> list[Any]:
    if isinstance(value, dict):
        return [x for held in value.values() for x in _leaves(held)]
    return [x for held in value for x in _leaves(held)] if isinstance(value, list) else [value]


def test_the_manifest_holds_no_result(demo: dict[str, Any], package: Path) -> None:
    """No word for how a comparison came out, no count of outcomes, no rate and no limit. The
    design may name the direction it expected and the comparison's own design figures, as text;
    every number in it is a count of conversations."""
    outside = {key: value for key, value in demo.items() if key != "design"}
    text = json.dumps(outside).lower()
    for word in d.VERDICT_WORDS:
        assert not re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", text), f"the manifest holds the word {word!r}"
    for key in _keys(outside):
        assert key == "replicates" or not d.RESULT_KEYS.search(key.lower()), f"the manifest holds a result under {key!r}"
    outcomes = {d.read_tape(p)[0]["outcome"] for side in d.SIDES for p in d.tapes_in(package / "tapes" / side)} - {None}
    assert not [value for value in _leaves(outside) if value in outcomes], "the manifest holds an outcome's word outside its design"
    numbers = [x for x in _leaves(demo["design"]) + _leaves(demo["smoke"]) if isinstance(x, (int, float)) and not isinstance(x, bool)]
    assert all(isinstance(x, int) for x in numbers), f"a figure in the design that is no count: {numbers}"


# ---------------------------------------------------------------- the tapes

def test_every_tape_built_is_the_folders_tape_and_its_manifest_names_it(folder: Path, package: Path) -> None:
    for side in d.SIDES:
        source, home = folder / "tapes" / side, package / "tapes" / side
        assert {p.name: p.read_bytes() for p in d.tapes_in(home)} == {p.name: p.read_bytes() for p in d.tapes_in(source)}, side
        assert (home / "manifest.json").read_bytes() == (source / "manifest.json").read_bytes(), side
        named = d.read_json(home / "manifest.json")["tapes"]
        there = [{"file": p.name, "sha256": d.sha256(p), "bytes": p.stat().st_size} for p in d.tapes_in(home)]
        assert named == there, f"{side}: the side's manifest does not list its tapes as they are"
    assert not [p for p in (package / "tapes").rglob("*") if p.is_file() and p.parent.name not in d.SIDES], "files outside the two sides"


def test_each_sides_manifest_holds_its_eighteen_keys_and_names_the_system_and_the_commit(demo: dict[str, Any], package: Path, recorded_on: str) -> None:
    manifests = {side: d.read_json(package / "tapes" / side / "manifest.json") for side in d.SIDES}
    for side, manifest in manifests.items():
        assert set(manifest) == set(d.SIDE_MANIFEST_KEYS), (side, sorted(set(manifest) ^ set(d.SIDE_MANIFEST_KEYS)))
        assert manifest["fork_repo"] == manifest["app"] == demo["system"], f"{side}: the manifest names the system by its id"
        assert manifest["fork_commit"] == recorded_on, side
        assert (manifest["model"], manifest["user_model"]) == (demo["recorded"]["models"]["agent"], demo["recorded"]["models"]["user"]), side
        assert manifest["model_map"] == {}, f"{side}: a model was swapped"
        assert re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", manifest["created_at"]), side
    salts = {manifest["run_salt"] for manifest in manifests.values()}
    assert len(salts) == 1 and None not in salts, "both sides are recorded on one salt"


def test_both_sides_hold_every_scenario_and_replicate_on_the_same_seeds(demo: dict[str, Any], package: Path, folder: Path) -> None:
    """Each side holds at least one conversation of every scenario and no more than `replicates`,
    none twice; every tape is on the seed of one replicate of the design, and both sides on the
    same configuration of each scenario; every replicate a side lacks is named in left_out.json
    with the reason the recording gave."""
    planned = d.planned(folder)
    left = d.read_json(package / d.LEFT_OUT)["left_out"]
    named = {(group["side"], group["scenario"], c["seed"]) for group in left for c in group["conversations"] if group["reasons"]}
    cells: dict[str, dict[str, list[tuple[str, int]]]] = {}
    for side in d.SIDES:
        held: dict[str, list[tuple[str, int]]] = {}
        for path in d.tapes_in(package / "tapes" / side):
            header, _ = d.read_tape(path)
            assert set(header) == set(d.HEADER_KEYS), f"{side}/{path.name}: {sorted(set(header) ^ set(d.HEADER_KEYS))}"
            assert path.name == f"{header['config_hash']}-{int(header['seed'])}{d.TAPE_SUFFIX}", f"{side}/{path.name} is not named for its header"
            assert header["outcome"], f"{side}/{path.name} was never sealed with an outcome"
            held.setdefault(header["scenario"], []).append((header["config_hash"], int(header["seed"])))
        assert set(held) == set(demo["scenarios"]), (side, sorted(set(held) ^ set(demo["scenarios"])))
        for scenario, taped in held.items():
            assert 1 <= len(taped) == len(set(taped)) <= demo["replicates"], f"{side}/{scenario}: {len(taped)} tapes for {demo['replicates']} replicates"
            seeds = {seed for _, seed in taped}
            assert seeds <= set(planned[scenario].values()), f"{side}/{scenario}: a tape on a seed no replicate of the design has"
            lacking = set(planned[scenario].values()) - seeds
            unnamed = sorted(seed for seed in lacking if (side, scenario, seed) not in named)
            assert not unnamed, f"{side}/{scenario}: conversations missing with no reason named: seeds {unnamed[:5]}"
        cells[side] = held
    for scenario in demo["scenarios"]:
        hashes = {config_hash for side in d.SIDES for config_hash, _ in cells[side][scenario]}
        assert len(hashes) == 1, f"{scenario}: the change side is not on the baseline's configuration"


def test_no_judge_on_any_tape_and_the_simulated_customer_on_every_tape_that_went_past_the_agents_first_turn(package: Path) -> None:
    """The customer's first line is the scenario's own; the simulated customer's model speaks only
    once the agents have answered it. So a tape may hold no exchange with the customer only when
    its agents never finished their first turn, which its own exchanges show: every answer of the
    six agents on it asks for a tool."""
    for side in d.SIDES:
        for path in d.tapes_in(package / "tapes" / side):
            _, exchanges = d.read_tape(path)
            spaces = [exchange["namespace"] for exchange in exchanges]
            assert set(spaces) <= set(d.NAMESPACES), f"{side}/{path.name}: {sorted(set(spaces))}"
            assert "judge" not in spaces, f"{side}/{path.name} holds an exchange with a judge"
            assert "agent" in spaces, f"{side}/{path.name} holds no exchange of the agents"
            assert "user" in spaces or not d.closed_a_turn(exchanges), \
                f"{side}/{path.name} holds no exchange with the simulated customer, and its agents finished a turn"


def test_nothing_built_holds_a_header_a_key_or_a_machines_path(package: Path) -> None:
    for path in sorted(p for p in package.rglob("*") if p.is_file()):
        name = path.relative_to(package).as_posix()
        assert not d.KEY_FILES.search(name), f"the package holds the key file {name}"
        if name.endswith(d.TAPE_SUFFIX):
            _, exchanges = d.read_tape(path)
            for exchange in exchanges:
                assert set(exchange) == set(d.EXCHANGE_KEYS), f"{name}: an exchange holds {sorted(set(exchange) ^ set(d.EXCHANGE_KEYS))}"
                assert not re.search(r"(?i)[?&](api[_-]?key|key|token|access_token|sig|signature)=", str(exchange["path"])), name
            lines = __import__("gzip").decompress(path.read_bytes()).lower()
            for header in d.HEADER_NAMES:
                assert b'"' + header + b'"' not in lines and header + b":" not in lines, f"{name} holds the header {header.decode()}"
            data = d.tape_text(path)
        else:
            data = path.read_bytes()
        assert d.PLACEHOLDER.encode() not in data, f"{name} holds the word a recorded process holds in place of a key"
        for shape in d.KEY_SHAPES:
            assert not shape.search(data), f"{name} holds text shaped like a provider's key"
        if not name.startswith("repo/"):                 # the fork's own files are held to this by the fork's checks
            for shape in d.MACHINE_PATHS:
                found = shape.search(data)
                assert not found, f"{name} holds a path from somebody's machine: {found.group(0)[:60]!r}"


# ---------------------------------------------------------------- the patch, the licence, the module

def test_the_patch_applies_to_the_built_repo_and_changes_one_file(demo: dict[str, Any], package: Path, tmp_path: Path) -> None:
    applied = tmp_path / "applied"
    shutil.copytree(package / "repo", applied)
    before = on_disk(applied)
    done = subprocess.run(["git", "apply", str(d.patch_of(package))], cwd=str(applied), capture_output=True, text=True,
                          env={"PATH": __import__("os").environ["PATH"], "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"})
    assert done.returncode == 0, f"the patch does not apply: {done.stderr}"
    after = on_disk(applied)
    changed = sorted(name for name in {*before, *after} if before.get(name) != after.get(name))
    assert changed == [demo["change"]["file"]], f"the patch changes {changed}"
    added = [line for line in d.patch_of(package).read_text(encoding="utf-8").splitlines() if line.startswith("+") and not line.startswith("+++")]
    removed = [line for line in d.patch_of(package).read_text(encoding="utf-8").splitlines() if line.startswith("-") and not line.startswith("---")]
    assert len(added) == 1 and not removed, "the planted change is one line added and none taken away"


def test_the_package_carries_a_license_and_a_notice_that_keeps_upstreams(package: Path, folder: Path) -> None:
    licence = (package / "LICENSE").read_text(encoding="utf-8")
    notice = (package / "NOTICE").read_text(encoding="utf-8")
    assert "MIT License" in licence and "Poisson Labs" in licence
    upstreams = (package / "repo" / "LICENSE").read_text(encoding="utf-8").strip()
    assert upstreams.splitlines()[0] in notice, "NOTICE keeps the copyright line of the fork's own LICENSE"
    assert " ".join(upstreams.split()) in " ".join(notice.split()), "NOTICE quotes the licence the fork's files are under, whole"
    assert d.source(folder)["repo"] in notice and d.source(folder)["commit"] in notice, "NOTICE names the fork and the commit"


def test_the_notice_and_the_readme_name_the_commit_the_recording_was_made_on(package: Path, folder: Path, recorded_on: str) -> None:
    """The files are of one commit and the conversations of another. Whoever opens the wheel or
    this folder is told so, with both commits by name."""
    for text in ((package / "NOTICE").read_text(encoding="utf-8"), (folder / "README.md").read_text(encoding="utf-8")):
        assert recorded_on in text and d.source(folder)["commit"] in text and "poisson.toml" in text


def _module_runs_nothing(source: str) -> None:
    tree = ast.parse(source)
    reads = {"json", "pathlib", "importlib.resources", "importlib", "__future__", "typing"}
    for node in tree.body:
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            continue
        if isinstance(node, ast.Import):
            assert {alias.name for alias in node.names} <= reads, ast.unparse(node)
        elif isinstance(node, ast.ImportFrom):
            assert node.module in reads, ast.unparse(node)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            calls = {ast.unparse(n.func) for n in ast.walk(node) if isinstance(n, ast.Call)}
            assert calls <= {"Path", "Path(__file__).resolve", "files", "importlib.resources.files", "resources.files"}, \
                f"the module runs {sorted(calls)} when imported"
        else:
            assert isinstance(node, ast.FunctionDef), f"the module holds a statement that runs when imported: {ast.unparse(node)[:80]}"
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            assert ast.unparse(node.func) not in {"exec", "eval", "compile", "__import__", "open", "os.system"}, ast.unparse(node)[:80]
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            named = {alias.name.split(".")[0] for alias in node.names} | ({(node.module or "").split(".")[0]} if isinstance(node, ast.ImportFrom) else set())
            assert not named & {"subprocess", "socket", "urllib", "http", "requests", "httpx", "os", "sys", "ctypes"}, f"the module imports {sorted(named)}"


@pytest.mark.files
def test_the_packages_one_module_reads_a_path_and_a_file_and_runs_nothing(folder: Path) -> None:
    home = folder / d.BUILT
    code = [name for name in d.tracked(folder) if name.startswith(d.BUILT + "/")]
    assert code == [f"{d.BUILT}/__init__.py"], f"the package's folder holds one file of its own in git: {code}"
    _module_runs_nothing((home / "__init__.py").read_text(encoding="utf-8"))


def test_importing_the_built_package_starts_nothing(built: Path) -> None:
    code = ("import sys, json\nseen = []\n"
            "def hook(event, args):\n"
            "    if event in ('subprocess.Popen', 'os.system', 'os.exec', 'os.posix_spawn', 'socket.connect', 'socket.getaddrinfo', 'socket.bind'):\n"
            "        seen.append(event)\n"
            "    if event == 'open' and len(args) > 1 and isinstance(args[1], str) and any(c in args[1] for c in 'wax+'):\n"
            "        seen.append('write ' + str(args[0]))\n"
            "sys.addaudithook(hook)\nimport poisson_labs_demo\nprint(json.dumps(seen))\n")
    env = {**d.clean_env(), "PYTHONPATH": str(built / "src")}
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, cwd=str(built))
    assert done.returncode == 0, done.stderr[-1500:]
    assert json.loads(done.stdout) == [], f"importing the package did: {done.stdout}"


def test_nothing_built_can_be_executed_and_nothing_beside_the_repo_is_a_script(package: Path, at_commit: dict[str, tuple[int, bytes]]) -> None:
    for path in sorted(p for p in package.rglob("*") if p.is_file()):
        name = path.relative_to(package).as_posix()
        if name.startswith("repo/"):
            assert bool(path.stat().st_mode & 0o111) == bool(at_commit[name[5:]][0] & 0o111), name
            continue
        assert not path.stat().st_mode & 0o111, f"{name} can be executed"
        assert path.read_bytes()[:2] != b"#!" and path.suffix not in d.SCRIPT_SUFFIXES, f"{name} is a script"
