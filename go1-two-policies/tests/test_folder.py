"""The folder as it is committed: the workflow and its own seal step, the copied files, the notice, the install, and `--checks`."""
from __future__ import annotations

import ast
import getpass
import hashlib
import json
import re
import shutil
import socket
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

import made_up
import world as world_

FOLDER = world_.FOLDER
WORKFLOW = FOLDER.parent / ".github" / "workflows" / "go1-two-policies.yml"
SIMULATOR = ("jax", "mujoco", "brax", "mujoco_playground", "modal")


# ---- the workflow

def workflow_faults(text: str) -> list[str]:
    """What is loose in a workflow file: an empty list for one that reads only, holds no secret, and pins everything."""
    faults = []
    top = re.search(r"^permissions:\n((?:[ \t]+.*\n)+)", text, re.M)
    if not top or top.group(1).split() != ["contents:", "read"]:
        faults.append("the permission is not read-only")
    if len(re.findall(r"^\s*permissions:", text, re.M)) != 1:
        faults.append("a job sets a permission of its own")
    if re.search(r"secrets\.|GITHUB_TOKEN|\btoken:|MODAL_TOKEN|id-token", text):
        faults.append("a secret is read")
    if "pull_request_target" in text or "workflow_run" in text:
        faults.append("it runs with more than a pull request may have")
    uses = re.findall(r"^\s*-?\s*uses:\s*(\S+)", text, re.M)
    if not uses or any(not re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", u) for u in uses):
        faults.append("an action is not pinned to a commit")
    checkouts = re.findall(r"uses: actions/checkout@.*\n((?:\s+.*\n)*?)(?=\s+- )", text)
    if len(checkouts) != 2 or any("fetch-depth: 0" not in c for c in checkouts):
        faults.append("a checkout does not take the full history")
    if any("persist-credentials: false" not in c for c in checkouts):
        faults.append("a checkout keeps its credentials")
    if re.findall(r"runs-on:\s*(\S+)", text) != ["ubuntu-latest", "ubuntu-latest"]:
        faults.append("a job runs somewhere else")
    return faults


def workflow() -> str:
    return WORKFLOW.read_text()


def test_the_workflow_reads_only_holds_no_secret_takes_the_full_history_and_pins_every_action():
    assert workflow_faults(workflow()) == []


@pytest.mark.parametrize("name, old, new", [
    ("write permission", "permissions:\n  contents: read", "permissions:\n  contents: write"),
    ("a permission in a job", "  keyless:\n", "  keyless:\n    permissions:\n      contents: write\n"),
    ("a secret", "        run: pip install .\n", "        run: pip install .\n        env:\n          KEY: ${{ secrets.MODAL_TOKEN_ID }}\n"),
    ("a short history", "          fetch-depth: 0\n", ""),
    ("an action by its tag", "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1", "actions/checkout@v7"),
    ("credentials kept", "          persist-credentials: false\n", ""),
    ("the base repository's rights", "  pull_request:\n", "  pull_request_target:\n"),
    ("another machine", "runs-on: ubuntu-latest", "runs-on: self-hosted")])
def test_a_loosened_workflow_is_seen(name, old, new):
    text = workflow()
    assert old in text
    assert workflow_faults(text.replace(old, new, 1)) != []


def test_the_workflow_covers_this_folder_and_runs_the_two_jobs():
    text = workflow()
    paths = '    paths:\n      - "go1-two-policies/**"\n      - ".github/workflows/go1-two-policies.yml"\n'
    assert f"  pull_request:\n{paths}" in text and f"  push:\n    branches: [main]\n{paths}" in text
    assert re.findall(r"^  ([\w-]+):\n    runs-on", text, re.M) == ["keyless", "simulator-packages"]
    keyless, packages = text.split("  simulator-packages:\n")
    assert 'python: ["3.11", "3.12", "3.13"]' in keyless and 'python-version: "3.12"' in packages
    assert "run: pip install .\n" in keyless and "pytest" not in keyless.split("run: pip install .\n")[0]
    for name in SIMULATOR:
        assert f'"{name}"' in keyless                                      # each is looked for after the plain install
    assert "0b600a949168f7ba88caf178f01743348f063eba" in keyless
    assert all(f in keyless for f in ("sweep/injected_env.py", "sweep/push_math.py", "configs/world.py"))
    assert "hashFiles('go1-two-policies/record/start-3.json') != ''" in keyless and "run: go1 verdict\n" in keyless
    assert 'python -m pytest -m "not simulator and not mac_only"' in keyless
    assert "pip install '.[start,simulator]' pytest" in packages and "python -m pytest -m simulator" in packages
    order = [keyless.index(x) for x in ("run: pip install .", "The sealed file and the sealed code", "run: go1 verdict", "pip install pytest")]
    assert order == sorted(order)


# ---- the workflow's own step on the sealed file and the sealed code

def seal_step() -> str:
    """The commands of the workflow's step, as GitHub would run them."""
    lines = workflow().split("\n")
    at = next(i for i, line in enumerate(lines) if line.strip() == "- name: The sealed file and the sealed code")
    start = next(i for i in range(at, len(lines)) if lines[i].strip() == "run: |")
    indent = len(lines[start]) - len(lines[start].lstrip()) + 2
    body = []
    for line in lines[start + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) < indent:
            break
        body.append(line[indent:])
    script = "\n".join(body)
    assert "go1" not in script and "pytest" not in script and "import go1_two_policies" not in script     # it runs nothing of the package
    return script


def step(w, ref: str | None = None):
    if ref:
        w.git("checkout", "-q", "--detach", ref)
    return subprocess.run(["bash", "-c", seal_step()], cwd=w.folder, env=w.env(), capture_output=True, text=True)


def test_the_step_passes_before_there_is_a_sealed_file(at):
    got = step(at("start-1"))
    assert (got.returncode, got.stdout.strip()) == (0, "There is no sealed file yet."), got.stdout + got.stderr


@pytest.mark.parametrize("how", ["merge", "squash", "rebase"])
def test_the_step_passes_on_the_seals_own_pull_request(at, how):
    w = at("sealed", how=how)
    got = step(w)
    assert got.returncode == 0 and got.stdout.strip().endswith("The sealed file is the one that was sealed, and the code is the sealed code."), got.stdout + got.stderr
    if how == "merge":
        assert step(w, "run").returncode == 0                              # the branch of the pull request, before it is merged


def test_the_step_passes_on_the_results_pull_request(at):
    w = at("end")
    assert step(w).returncode == 0
    assert step(w, "results").returncode == 0
    w.git("checkout", "-q", "main")
    w.put("README.md", "another word in the README\n")
    w.put("tests/test_more.py", "def test_more():\n    pass\n")
    w.commit("the README and a test, which the seal does not fix")
    assert step(w).returncode == 0


def test_the_step_fails_on_a_code_file_changed_after_the_seal(at):
    w = at("sealed")
    w.put("src/go1_two_policies/reading.py", w.get("src/go1_two_policies/reading.py") + b"\n# one more line\n")
    w.commit("a reader mended after the seal")
    got = step(w)
    assert (got.returncode, got.stdout.strip()) == (1, "the code here is not the code that was sealed."), got.stdout + got.stderr
    for rel in ("pyproject.toml", "requirements-gpu.in", "august-packages.txt", "src/go1_two_policies/simulator/copied/sweep/push_math.py"):
        w = at("sealed")
        w.put(rel, (w.get(rel) or b"") + b"\n")
        w.commit("a code file changed")
        assert step(w).returncode == 1, rel
    w = at("sealed")
    w.put("src/go1_two_policies/more.py", "x = 1\n")
    assert step(w).returncode == 1                                         # a file added, not yet committed


def test_the_step_fails_on_a_code_file_and_the_sealed_file_changed_together(at):
    w = at("end")
    w.put("src/go1_two_policies/rule.py", w.get("src/go1_two_policies/rule.py") + b"\n# a looser rule\n")
    sealed = w.js("conditions.json")
    sealed["code"]["sha256"] = made_up.code_sha256(w.folder)
    w.put("conditions.json", made_up.text(sealed))
    record = w.js("record/start-3.json")
    record.update(conditions_sha256=made_up.sha(w.get("conditions.json")), code_sha256=sealed["code"]["sha256"])
    w.put("record/start-3.json", made_up.text(record))                     # the result made to match
    w.commit("the code, the list and the result changed together")
    w.push()
    got = step(w)
    assert (got.returncode, got.stdout.strip()) == (1, "conditions.json was changed after it was sealed: 2 commits touch it."), got.stdout + got.stderr


def test_the_step_fails_on_a_sealed_file_changed_inside_one_merge_and_put_back_in_the_next(at):
    w = at("sealed")
    sealed = w.get("conditions.json")
    w.merge_and_change("one", "conditions.json", sealed.replace(b'"gpu": "A100-80GB"', b'"gpu": "A100-40GB"'))
    bad = w.head()
    got = step(w)
    assert got.returncode == 1 and "differs from the sealed one" in got.stdout, got.stdout + got.stderr
    w.merge_and_change("two", "conditions.json", sealed)
    assert w.get("conditions.json") == sealed
    got = step(w)
    assert (got.returncode, got.stdout.strip()) == (1, f"conditions.json was changed inside commit {bad[:7]} after it was sealed."), got.stdout + got.stderr


def test_the_step_fails_on_a_sealed_file_that_was_removed_or_sealed_again(at):
    w = at("sealed")
    w.remove("conditions.json")
    w.commit("the sealed file removed")
    assert step(w).returncode == 1
    w = at("sealed")
    w.put("conditions.json", w.get("conditions.json").replace(b'"salt": "go1-two-policies-1"', b'"salt": "go1-two-policies-2"'))
    w.commit("sealed again")
    assert step(w).returncode == 1


# ---- the copied files

COPIED = {"sweep/injected_env.py": "1d381f8bbfafb43c035bd40ffcd8c3c727d2d5e8e7269c4cb140212d377ce298",
          "sweep/push_math.py": "40a41cd0cdc543076a0a483647a59edf753d083952706cc4e21e067fc42fe343",
          "configs/world.py": "24d6841277bb4d93728406c5013ae0dd8c0e02a559ca8cfe0111a1747ee6d57d"}


def copied_faults(folder: Path) -> list[str]:
    root = folder / "src" / "go1_two_policies" / "simulator" / "copied"
    return [rel for rel, want in COPIED.items() if not (root / rel).is_file() or hashlib.sha256((root / rel).read_bytes()).hexdigest() != want]


def test_the_copied_files_are_the_sweeps_own():
    assert copied_faults(FOLDER) == []


@pytest.mark.parametrize("rel", list(COPIED))
def test_one_byte_changed_in_a_copied_file_is_seen(tmp_path, rel):
    shutil.copytree(FOLDER / "src", tmp_path / "src", ignore=shutil.ignore_patterns("__pycache__"))
    at = tmp_path / "src" / "go1_two_policies" / "simulator" / "copied" / rel
    data = bytearray(at.read_bytes())
    data[len(data) // 2] ^= 1
    at.write_bytes(bytes(data))
    assert copied_faults(tmp_path) == [rel]


# ---- the lock file holds the simulator at the versions the first run had

def lock_faults(text: str) -> list[str]:
    """What is wrong with a lock file: each of the five simulator packages must be there at its version, with a hash."""
    held, lines = {}, text.splitlines()
    for i, line in enumerate(lines):
        found = re.match(r"([A-Za-z0-9._-]+)(\[[^\]]*\])?==([^\s\\;]+)", line)
        if not found:
            continue
        hashes = 0
        for later in lines[i + 1:]:
            if not later.startswith((" ", "\t")):
                break
            hashes += bool(re.search(r"--hash=sha256:[0-9a-f]{64}\b", later))
        held[found.group(1).lower().replace("_", "-")] = (found.group(3), hashes)
    faults = []
    for name, version in made_up.SIMULATOR_PACKAGES.items():
        if name not in held:
            faults.append(f"{name} is not in the lock file")
        elif held[name][0] != version:
            faults.append(f"{name} is at {held[name][0]}, not at {version}")
        elif not held[name][1]:
            faults.append(f"{name} has no hash")
    return faults


@pytest.mark.check("sealed file")
def test_a_lock_file_with_the_five_simulator_packages_at_their_versions_and_hashes_passes():
    assert made_up.SIMULATOR_PACKAGES == {"playground": "0.2.0", "brax": "0.14.2", "jax": "0.9.2", "mujoco": "3.11.0", "mujoco-mjx": "3.11.0"}
    assert lock_faults(made_up.lock_text()) == []
    assert lock_faults(made_up.lock_text({"numpy": "2.3.4", "warp-lang": "1.13.0"})) == []        # the others are held by the first run's list


@pytest.mark.plant("sealed file")
def test_a_simulator_package_at_another_version_without_a_hash_or_missing_is_seen():
    assert lock_faults(made_up.lock_text({"jax": "0.9.1"})) == ["jax is at 0.9.1, not at 0.9.2"]
    assert lock_faults(made_up.lock_text({"mujoco-mjx": "3.10.0"})) == ["mujoco-mjx is at 3.10.0, not at 3.11.0"]
    assert len(lock_faults(made_up.lock_text(hashes=False))) == 5
    lines = made_up.lock_text().splitlines()
    at = next(i for i, line in enumerate(lines) if line.startswith("brax=="))
    assert lock_faults("\n".join(lines[:at] + lines[at + 2:]) + "\n") == ["brax is not in the lock file"]


def test_the_lock_file_here_holds_the_five_once_it_is_made():
    at = FOLDER / "requirements-gpu.lock"
    if not at.is_file():
        pytest.skip("the lock file is made at the run, from the first run's own package list")
    assert lock_faults(at.read_text()) == []


# ---- the notice, the licence, and nothing of this computer

NOTICE = ["MuJoCo Playground", "Brax", "JAX", "MuJoCo", "MJX", "Apache", "Unitree", "MuJoCo Menagerie", "BSD 3-Clause", "Copyright",
          "policy-robustness-sweep", "0b600a949168f7ba88caf178f01743348f063eba", "injected_env.py", "push_math.py", "world.py", "MIT"]
# Written in pieces, so that this file does not itself hold what it looks for.
PLACES = ["/" + name + "/" for name in ("Users", "home", "private", "var/folders")]
OUTSIDE = re.compile("|".join(re.escape(p) for p in PLACES) + r"|[A-Z]:\\{1,2}" + "Users")


def notice_faults(text: str) -> list[str]:
    return [name for name in NOTICE if name not in text]


def committed(folder: Path) -> list[Path]:
    """The folder's committed files; every file of it where it is not in a git checkout."""
    got = subprocess.run(["git", "ls-files", "-z"], cwd=folder, capture_output=True)
    if got.returncode == 0 and got.stdout:
        return [folder / p for p in got.stdout.decode().split("\0") if p and (folder / p).is_file()]
    return [p for p in folder.rglob("*") if p.is_file() and not {"__pycache__", ".tmp", ".venv", ".git", ".pytest_cache"} & set(p.parts)]


def outside_faults(files: list[Path], user: str, machine: str) -> list[str]:
    """Files that name a place outside the folder, this computer or its user."""
    words = [w for w in (user, machine.split(".")[0]) if len(w) > 3 and w.lower() not in ("root", "runner", "ubuntu", "user", "localhost")]
    faults = []
    for at in files:
        text = at.read_bytes().decode("utf-8", "replace")
        if OUTSIDE.search(text) or any(w in text for w in words):
            faults.append(at.name)
    return faults


def test_the_notice_and_the_licence_are_there():
    assert notice_faults((FOLDER / "NOTICE").read_text()) == []
    assert (FOLDER / "LICENSE").is_file() or (FOLDER.parent / "LICENSE").is_file()
    assert tomllib.loads((FOLDER / "pyproject.toml").read_text())["project"]["license"] in ("MIT", {"text": "MIT"})


@pytest.mark.parametrize("gone", ["Unitree", "BSD 3-Clause", "MuJoCo Playground", "policy-robustness-sweep", "Apache"])
def test_an_entry_taken_out_of_the_notice_is_seen(gone):
    text = (FOLDER / "NOTICE").read_text()
    assert notice_faults(text.replace(gone, "")) != []


def test_no_committed_file_names_this_computer_its_user_or_a_place_outside_the_folder():
    files = committed(FOLDER)
    assert len(files) > 20
    assert outside_faults(files, getpass.getuser(), socket.gethostname()) == []


@pytest.mark.parametrize("text", ['{"store": "' + PLACES[0] + 'someone/go1/store"}', '{"store": "' + PLACES[1] + 'someone/store"}', "made on a-made-up-machine.local",
                                  '{"by": "a-made-up-user"}', '{"at": "C:\\\\Users\\\\someone"}'])
def test_a_record_that_names_a_place_outside_the_folder_is_seen(tmp_path, text):
    (tmp_path / "start-3.json").write_text(text + "\n")
    assert outside_faults([tmp_path / "start-3.json"], "a-made-up-user", "a-made-up-machine.local") == ["start-3.json"]


def test_made_up_records_of_a_whole_run_name_nothing_outside_their_folder(at):
    w = at("end")
    files = [p for p in w.folder.rglob("*") if p.is_file() and (p.parent.name in ("record", "policies") or p.suffix == ".json") and p.suffix != ".gz"]
    assert len(files) >= 12 and outside_faults(files, getpass.getuser(), socket.gethostname()) == []


# ---- the install

def project() -> dict:
    return tomllib.loads((FOLDER / "pyproject.toml").read_text())["project"]


def install_faults(project_: dict) -> list[str]:
    faults = []
    if project_.get("dependencies") != ["poisson-prove==0.7.5"]:
        faults.append("the plain install is not Prove 0.7.5 alone")
    extras = project_.get("optional-dependencies", {})
    if extras.get("start") != ["modal==1.5.4"]:
        faults.append("the start extra is not modal 1.5.4 alone")
    if sorted(extras.get("simulator", [])) != sorted(["playground==0.2.0", "brax==0.14.2", "jax==0.9.2", "mujoco==3.11.0", "mujoco-mjx[warp]==3.11.0",
                                                      "pydantic==2.13.4"]):
        faults.append("the simulator extra is not the six packages at their versions")
    if project_.get("scripts") != {"go1": "go1_two_policies.cli:main"}:
        faults.append("the command is not go1")
    return faults


def test_a_plain_install_brings_prove_and_nothing_of_the_simulator():
    assert install_faults(project()) == []
    assert set(project()["optional-dependencies"]) == {"start", "simulator"}


@pytest.mark.parametrize("more", ["jax==0.9.2", "modal==1.5.4", "mujoco"])
def test_a_simulator_package_added_to_the_plain_install_is_seen(more):
    changed = {**project(), "dependencies": ["poisson-prove==0.7.5", more]}
    assert install_faults(changed) != []
    assert install_faults({**project(), "dependencies": ["poisson-prove>=0.7.5"]}) != []


def imports_of(path: Path) -> set[str]:
    """Every package a file imports, at any depth of it."""
    found = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            found |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.add(node.module.split(".")[0])
    return found


KEYLESS = ("settled", "conditions", "rule", "records", "reading", "setup_check", "look", "rows", "cli", "policy_file", "wiring", "ledger", "guards", "launch")


@pytest.mark.parametrize("name", KEYLESS)
def test_no_file_outside_the_simulators_folder_imports_the_simulator(name):
    found = imports_of(FOLDER / "src" / "go1_two_policies" / f"{name}.py")
    assert not found & set(SIMULATOR) - ({"modal"} if name == "launch" else set()), found


def test_the_verdict_runs_where_the_simulator_and_modal_cannot_be_imported(at):
    w = at("end")
    got = w.go1("verdict", block=list(SIMULATOR))
    assert got.code == 0 and "Same as the stored verdict: yes." in got.out, repr(got)


IMAGE_PARTS = re.compile(r"modal\.Image|\bImage\.|debian_slim|pip_install|uv_pip_install|apt_install|run_function|run_commands|add_local_|from_registry|micromamba")


def image_holders(src: Path) -> list[str]:
    """The files that define some part of the image."""
    return sorted(p.relative_to(src).as_posix() for p in src.rglob("*.py") if "copied" not in p.parts and IMAGE_PARTS.search(p.read_text()))


def test_only_one_file_defines_a_part_of_the_image():
    src = FOLDER / "src" / "go1_two_policies"
    assert image_holders(src) == ["simulator/image.py"]
    image = " ".join((src / "simulator" / "image.py").read_text().split())
    for piece in ('debian_slim(python_version="3.12")', '.apt_install("git")', '.pip_install("uv==0.14.0")',
                  '.add_local_file("requirements-gpu.lock", "/lock/requirements-gpu.lock", copy=True)',
                  ".run_function(fill_image, cpu=(2.0, 2.0), memory=(32768, 32768), timeout=400)",
                  "uv pip install --system --require-hashes -r /lock/requirements-gpu.lock", "ensure_menagerie_exists", "copy=False"):
        assert piece.replace(" ", "") in image.replace(" ", ""), piece
    assert "uv_pip_install" not in image


@pytest.mark.parametrize("line", ['image = image.pip_install("jax==0.9.2")', "image = modal.Image.debian_slim()", 'image.run_commands("pip install brax")'])
def test_a_package_installed_from_another_file_is_seen(tmp_path, line):
    shutil.copytree(FOLDER / "src" / "go1_two_policies", tmp_path / "pkg", ignore=shutil.ignore_patterns("__pycache__"))
    with open(tmp_path / "pkg" / "simulator" / "app.py", "a") as f:
        f.write(f"\n{line}\n")
    assert image_holders(tmp_path / "pkg") == ["simulator/app.py", "simulator/image.py"]


# ---- the seal is older than every rollout, and the code older than the seal

def order_faults(git, js) -> list[str]:
    """What is out of order in a folder's history and records: the code, then the seal, then every rollout that needs it.

    `git(*args)` runs git in the repository and gives what it printed, or None where it failed; `js(rel)` reads a file of the folder."""
    faults = []
    path = "conditions.json"                                               # git is run in the example's own folder
    sealed_at = (git("log", "--full-history", "--no-merges", "--diff-filter=A", "--format=%H %cI", "HEAD", "--", path) or "").split()
    if len(sealed_at) != 2:
        return ["the sealed file was not added by one commit"]
    seal, when = sealed_at
    code = js("conditions.json")["code"]["commit"]
    if git("merge-base", "--is-ancestor", code, seal) is None or code == seal:
        faults.append("the code commit is not before the seal")
    from datetime import datetime

    sealed_time = datetime.fromisoformat(when)
    for name in ("start-2", "start-2-repeat", "start-3"):
        record = js(f"record/{name}.json")
        if record and datetime.fromisoformat(record["started_at"].replace("Z", "+00:00")) <= sealed_time:
            faults.append(f"{name} started before the seal")
        if record and record["seal_commit"] != seal:
            faults.append(f"{name} names another seal")
    return faults


def in_order(w) -> list[str]:
    def git(*args):
        got = subprocess.run(["git", *args], cwd=w.folder, env=w.env(), capture_output=True, text=True)
        return got.stdout.strip() if got.returncode == 0 else None
    return order_faults(git, w.js)


@pytest.mark.check("sealed file")
def test_the_code_is_older_than_the_seal_and_the_seal_older_than_every_rollout(at):
    assert in_order(at("end")) == []


@pytest.mark.plant("sealed file")
def test_a_start_before_the_seal_and_a_code_commit_after_it_are_seen(at):
    w = at("end")
    record = w.js("record/start-3.json")
    w.put("record/start-3.json", made_up.text({**record, "started_at": "2027-01-04T11:59:59Z"}))
    assert in_order(w) == ["start-3 started before the seal"]
    w = at("start-1")
    w.put("src/go1_two_policies/wiring.py", (w.get("src/go1_two_policies/wiring.py") or b"") + b"\n# a later fix\n")
    w.commit("a fix")
    later = w.head()
    w.switch("seal", new=True)
    w.git("reset", "-q", "--hard", "HEAD~1")
    w.hand_seal(code_commit=later)                                          # a seal that names code which came after it
    w.commit("the sealed file")
    w.git("merge", "-q", "--no-ff", "-m", "the fix, after the seal", "run")
    assert in_order(w) == ["the code commit is not before the seal"]


def test_the_real_records_are_in_order_once_they_exist():
    if not (FOLDER / "conditions.json").is_file() or subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=FOLDER, capture_output=True).returncode:
        return                                                             # nothing is sealed here yet
    def git(*args):
        got = subprocess.run(["git", *args], cwd=FOLDER, capture_output=True, text=True)
        return got.stdout.strip() if got.returncode == 0 else None
    assert order_faults(git, lambda rel: json.loads((FOLDER / rel).read_text()) if (FOLDER / rel).is_file() else None) == []


# ---- `--checks`

TINY = '''
import pytest

@pytest.mark.check("seeds")
def test_seeds():
    pass

@pytest.mark.plant("seeds")
def test_seeds_plant():
    pass

@pytest.mark.check("the cap")
def test_cap():
    pass

@pytest.mark.check("breakdowns")
def test_breakdowns():
    {breakdowns}

@pytest.mark.plant("breakdowns")
def test_breakdowns_plant():
    pass

def test_with_no_mark():
    {unmarked}

@pytest.mark.mac_only
def test_for_the_mac():
    pytest.skip("needs files that are not public")
'''


def tiny(tmp_path: Path, breakdowns: str = "pass", unmarked: str = "pass") -> Path:
    folder = tmp_path / "tiny"
    (folder / "tests").mkdir(parents=True)
    (folder / "src" / "pkg").mkdir(parents=True)
    (folder / "src" / "pkg" / "a.py").write_text("a = 1\n")
    (folder / "pyproject.toml").write_text("[project]\nname = 'tiny'\n")
    shutil.copy(world_.TESTS / "checks_file.py", folder / "tests" / "checks_file.py")
    (folder / "tests" / "conftest.py").write_text("from checks_file import pytest_addoption, pytest_configure  # noqa: F401\n")
    (folder / "tests" / "test_tiny.py").write_text(TINY.format(breakdowns=breakdowns, unmarked=unmarked))
    (folder / "tests" / "test_other.py").write_text("def test_other():\n    pass\n")
    return folder


def run_checks(folder: Path, *more: str):
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--checks=record/checks.json", *more]
    return subprocess.run(cmd, cwd=folder, capture_output=True, text=True)


def whole_run(folder: Path):
    """The whole of the tests, as the one command that writes the file runs them."""
    return run_checks(folder)


def test_a_whole_run_writes_the_13_checks_as_they_came_out_on_this_code(tmp_path):
    folder = tiny(tmp_path)
    got = whole_run(folder)
    assert got.returncode == 0, got.stdout + got.stderr
    written = json.loads((folder / "record" / "checks.json").read_text())
    assert (folder / "record" / "checks.json").read_text() == made_up.text(written)
    assert written["format"] == "go1-two-policies.checks/1" and written["code_sha256"] == made_up.code_sha256(folder)
    assert [c["name"] for c in written["checks"]] == made_up.STORED_CHECKS
    by = {c["name"]: (c["passed"], c["plant_failed"]) for c in written["checks"]}
    assert by["seeds"] == (True, True) and by["breakdowns"] == (True, True)
    assert by["the cap"] == (True, False)                                  # a check with no plant's test
    assert by["held-out list"] == (False, False)                           # a check with no test at all
    (folder / "src" / "pkg" / "a.py").write_text("a = 2\n")
    assert json.loads((folder / "record" / "checks.json").read_text())["code_sha256"] != made_up.code_sha256(folder)     # written for other code


def test_a_check_whose_test_was_skipped_has_no_stored_pass(tmp_path):
    folder = tiny(tmp_path, breakdowns='pytest.skip("not today")')
    (folder / "record").mkdir()
    (folder / "record" / "checks.json").write_text("an older file\n")
    got = whole_run(folder)
    assert not (folder / "record" / "checks.json").exists()               # a skipped test did not run: no file, also where one was
    assert "checks.json was not written: 1 tests did not run or did not pass." in got.stdout


@pytest.mark.parametrize("more", [("-k", "seeds"), ("tests/test_tiny.py",), ("--deselect", "tests/test_other.py::test_other")])
def test_a_run_that_is_not_the_whole_of_the_tests_leaves_no_file(tmp_path, more):
    folder = tiny(tmp_path)
    (folder / "record").mkdir()
    (folder / "record" / "checks.json").write_text("an older file\n")
    got = run_checks(folder, *more)
    assert not (folder / "record" / "checks.json").exists()
    assert "checks.json was not written: " in got.stdout


def test_a_run_narrowed_by_a_mark_leaves_no_file(tmp_path):
    folder = tiny(tmp_path)
    got = run_checks(folder, "-m", "not mac_only")
    assert not (folder / "record" / "checks.json").exists() and "checks.json was not written: " in got.stdout


def test_a_failing_test_with_no_checks_mark_leaves_no_file(tmp_path):
    folder = tiny(tmp_path, unmarked="assert False")
    (folder / "record").mkdir()
    (folder / "record" / "checks.json").write_text("an older file\n")
    got = whole_run(folder)
    assert got.returncode == 1 and not (folder / "record" / "checks.json").exists()
    assert "checks.json was not written: 1 tests did not run or did not pass." in got.stdout


def test_a_plant_that_passed_leaves_no_file(tmp_path):
    folder = tiny(tmp_path)
    text = (folder / "tests" / "test_tiny.py").read_text().replace("def test_seeds_plant():\n    pass", "def test_seeds_plant():\n    assert False, 'the plant passed'")
    (folder / "tests" / "test_tiny.py").write_text(text)
    got = whole_run(folder)
    assert got.returncode == 1 and not (folder / "record" / "checks.json").exists()
