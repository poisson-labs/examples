"""Write the package's folder, src/poisson_labs_demo/, from this folder and a checkout of the fork.

    python build.py --fork <checkout of the fork>
    python -P -m build --wheel

The checkout's HEAD must be exactly the commit source.json names. `repo/` is written from that
commit as git holds it (`git archive`), never from the checkout's working tree. The patch, its
label and the tapes are copied byte for byte, and demo.json is put together from source.json,
design.json, recorded.json, the patch and the tapes.

The conversations were recorded on an earlier commit of the fork, which the recording's own
demo.json and each side's manifest name. The build reads both commits and takes the later one only when the two differ in
the lines of poisson.toml that SETUP_SINCE holds, and in nothing else.

Everything is checked before anything is written: the checkout, the folder's documents, the
patch, every tape against its side's manifest, both sides against the design, what the tapes
may never hold, and the size of the wheel the folder would make. On any refusal the command
exits non-zero, says why on standard error, and leaves this folder as it was. Only the standard
library and git are used.
"""

from __future__ import annotations

import argparse
import ast
import base64
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zlib
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
PACKAGE = "poisson_labs_demo"
DISTRIBUTION = "poisson-labs-demo"
BUILT = HERE / "src" / PACKAGE
#: What the build writes into the package's folder. The module beside them is the folder's own.
OUTPUTS = ("repo", "change", "tapes", "demo.json", "left_out.json", "LICENSE", "NOTICE")
#: The most the wheel file may weigh, in bytes.
WHEEL_BYTE_BUDGET = 12_000_000
#: The packages the airline agents run on; the wheel requires each at one exact version.
RUNTIME_PACKAGES = ("openai-agents", "openai-chatkit", "openinference-instrumentation-openai-agents")
#: The fork's own list of pinned packages, at its commit.
FORK_REQUIREMENTS = "python-backend/requirements.txt"
SETUP_FILE = "poisson.toml"
#: What the fork's setup file says now in place of what it said at the commit the conversations
#: were recorded on: each line as it was, and the lines that stand there now. The agents never
#: read this file, and neither a tape's name nor a request on it holds anything of it.
SETUP_SINCE = (
    (b"replicates = 30\n", b"replicates = 31\n"),
    (b'    "python-backend/airline/agents.py",\n',
     b'    "python-backend/airline/__init__.py",\n    "python-backend/airline/agents.py",\n'),
)
#: The scenario of the conversation the one-conversation run replays. Which replicate it is, the
#: recording's own demo.json says.
SMOKE_SCENARIO = "flow1_seat_change"
#: The recording's own manifest, copied as it is, and the lines of the recording's log that name
#: each side's sweep and every conversation it left out, copied as they are.
JOB_DEMO = "demo.json"
LEFT_OUT_LINES = "left_out.jsonl"
SIDE_STARTED = re.compile(r"Prove's sweep of the (base|change) side started\.")
LEFT_OUT_LINE = re.compile(r"A conversation(?: of (\S+))? was left out: (.+)\.")
NAMED_SEED = re.compile(r"\bseed ([0-9]+)\b")
#: A line may end by naming its conversation in brackets after the reason, with any of three parts
#: in this order: "(base side, replicate 3, seed 7)".
BRACKETS = re.compile(r"(.*\S) \(([^()]+)\)")
BRACKET_PARTS = (re.compile(r"(base|change) side"), re.compile(r"replicate ([0-9]+)"), re.compile(r"seed ([0-9]+)"))

SIDES = ("base", "change")
DEMO_SCHEMA = "poisson.demo/1"
PACKAGES_SCHEMA = "poisson.lab.demo_packages/1"
DESIGN_KEYS = ("change", "outcome", "scenarios", "replicates", "sized_to_catch", "max_mde")
RECORDED_KEYS = ("at", "by", "prove_version", "models", "cost_when_recorded_usd")
TAPE_SUFFIX = ".jsonl.gz"
HEADER_KEYS = ("config_hash", "seed", "scenario", "outcome", "t", "fingerprint")
EXCHANGE_KEYS = ("ordinal", "namespace", "key", "occurrence", "method", "path", "request_body", "status", "content_type",
                 "response_body", "usage", "cost_usd")
SIDE_MANIFEST_KEYS = ("app", "fork_repo", "fork_commit", "patches_sha256", "wrapper_version", "harness_version", "model",
                      "model_map", "user_model", "prices_version", "price_row", "prove_run_ids", "run_salt", "run",
                      "pinned_date", "template_constants", "created_at", "tapes")
#: Who an exchange may be with: the agents' model, the simulated customer, a tool. Never a judge.
NAMESPACES = ("agent", "user", "tool")
UTC_SECOND = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
MONEY = re.compile(r"(0|[1-9][0-9]*)(\.[0-9]+)?")

#: What a recorded process holds in place of a key; it is never on a tape.
PLACEHOLDER = ("poisson-labs-" "no-key").encode()
# Each shape below is written so that this file's own text is not shaped like it.
KEY_SHAPES = (
    re.compile(rb"sk-(?:ant-|proj-)?[A-Za-z0-9_-]{16,}"), re.compile(rb"AKIA[0-9A-Z]{16}"), re.compile(rb"AIza[0-9A-Za-z_-]{30,}"),
    re.compile(rb"gsk_[A-Za-z0-9]{20,}"), re.compile(rb"xai-[A-Za-z0-9]{20,}"), re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
)
MACHINE_PATHS = (re.compile(rb"/(?:Users|home)/[^/\s\"']+/"), re.compile(rb"/private/(?:var|tmp)/"), re.compile(rb"/var" rb"/folders/"),
                 re.compile(rb"[A-Za-z]:\\\\?Users\\"), re.compile(rb"(?<![\w.])/tmp" rb"/[^\s\"']+"))
HEADER_NAMES = (b"authorization", b"x-api-key", b"api-key", b"cookie", b"set-cookie", b"proxy-authorization", b"x-goog-api-key")
QUERY_CREDENTIALS = re.compile(r"(?i)[?&](api[_-]?key|key|token|access_token|sig|signature)=")
#: Keys that would carry how a comparison came out. recorded.json states how it was made, no more.
RESULT_KEYS = re.compile(r"verdict|resolved_count|n_resolved|outcome_counts|counts|rate|mde|limit|detect|p_value|q_value|n_worse|n_safer")

#: The one module may import these, and assign from these calls only.
MODULE_IMPORTS = {"json", "pathlib", "importlib.resources", "importlib", "__future__", "typing"}
MODULE_CALLS = {"Path", "Path(__file__).resolve", "files", "importlib.resources.files", "resources.files"}
MODULE_NEVER_CALLS = {"exec", "eval", "compile", "__import__", "open", "os.system"}
MODULE_NEVER_IMPORTS = {"subprocess", "socket", "urllib", "http", "requests", "httpx", "os", "sys", "ctypes"}

LICENSE = """MIT License

Copyright (c) 2026 Poisson Labs

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

NOTICE = """This package is MIT licensed (LICENSE). It carries files that are not Poisson Labs' own.

The conversations in tapes/ were recorded on commit {recorded_on}
of the fork named below, as each side's manifest.json says. repo/ holds a later commit, the one
demo.json names, whose files differ from that one's in two lines of poisson.toml, a file the agents
do not read: it names one more of the agents' files, and gives the number of replicates that were
recorded.

repo/ holds the files of https://github.com/{repo} at commit {commit},
a fork of OpenAI's airline customer-service demo. change/ holds one patch to one of those files.
Those files are under the fork's own licence, quoted here whole from repo/LICENSE:

{upstream}
"""


class Refused(Exception):
    """The folder or the checkout is not one this build builds from."""


# ---------------------------------------------------------------- small reads

def read_json(path: Path, what: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Refused(f"{what} is missing") from None
    except (OSError, ValueError) as error:
        raise Refused(f"{what} cannot be read as JSON: {error}") from None


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def executable(path: Path) -> bool:
    return bool(path.stat().st_mode & 0o111)


def scan(data: bytes, where: str, *, paths: bool = True) -> None:
    """Refuse text shaped like a provider's key, the placeholder a recorded process holds in place
    of a key, or (unless told not to) a path from somebody's machine."""
    if any(shape.search(data) for shape in KEY_SHAPES):
        raise Refused(f"{where} holds text shaped like a provider's key")
    if PLACEHOLDER in data:
        raise Refused(f"{where} holds the word a recorded process holds in place of a key")
    if paths:
        for shape in MACHINE_PATHS:
            found = shape.search(data)
            if found:
                raise Refused(f"{where} holds a path from somebody's machine: {found.group(0)[:60]!r}")


def pinned(lines: list[str], where: str) -> dict[str, str]:
    """`{name: version}` of requirement lines, each of which must be `name==version` and no more."""
    held = {}
    for line in lines:
        found = re.fullmatch(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*==\s*([0-9][0-9A-Za-z.!+]*)\s*", line)
        if not found:
            raise Refused(f"{where}: a requirement that is not one exact version: {line!r}")
        held[found.group(1).lower().replace("_", "-").replace(".", "-")] = found.group(2)
    return held


# ---------------------------------------------------------------- the fork's checkout

def git(repo: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, env=env)


def read_checkout(checkout: str | None, commit: str) -> Path:
    """The checkout named: a repository of its own whose HEAD is exactly `commit`."""
    if not checkout:
        raise Refused("no checkout of the fork named: run python build.py --fork <checkout>")
    path = Path(checkout).expanduser()
    if not path.is_dir():
        raise Refused(f"the checkout named is not a folder: {checkout}")
    path = path.resolve()
    top = git(path, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or Path(top.stdout.decode().strip()).resolve() != path:
        raise Refused(f"the folder named is not a git checkout of its own: {checkout}")
    head = git(path, "rev-parse", "--verify", "--quiet", "HEAD^{commit}").stdout.decode().strip()
    if head != commit:
        raise Refused(f"the checkout's HEAD is {head or 'no commit'}; source.json names {commit}, and the build takes the files of that commit only")
    return path


def read_commit(path: Path, commit: str) -> dict[str, tuple[int, bytes]]:
    """Every file of a commit, read from git's objects: `{path: (mode, bytes)}`."""
    kinds = git(path, "ls-tree", "-r", "-z", commit)
    if kinds.returncode != 0:
        raise Refused(f"git cannot list the commit's files: {kinds.stderr.decode().strip()}")
    odd = sorted(entry.split(b"\t", 1)[1].decode() for entry in kinds.stdout.split(b"\0")
                 if entry and entry.split(b" ", 1)[0] not in (b"100644", b"100755"))
    if odd:
        raise Refused(f"the commit holds entries that are not plain files, which a wheel cannot carry: {odd[:5]}")
    archive = git(path, "archive", "--format=tar", commit)
    if archive.returncode != 0:
        raise Refused(f"git archive failed: {archive.stderr.decode().strip()}")
    held: dict[str, tuple[int, bytes]] = {}
    with tarfile.open(fileobj=BytesIO(archive.stdout)) as tar:
        for member in tar.getmembers():
            if member.isdir() or member.name == "pax_global_header":
                continue
            if not member.isfile() or member.name.startswith("/") or ".." in member.name.split("/"):
                raise Refused(f"the commit's archive holds {member.name!r}, which is not a plain file")
            held[member.name] = (0o755 if member.mode & 0o111 else 0o644, tar.extractfile(member).read())  # type: ignore[union-attr]
    if not held:
        raise Refused("the commit holds no file")
    return held


def check_since_recording(path: Path, repo: dict[str, tuple[int, bytes]], commit: str, recorded_on: str) -> None:
    """The commit's files are those of the commit the conversations were recorded on, but for the
    lines of the setup file that SETUP_SINCE holds, each changed as it says."""
    if git(path, "cat-file", "-e", f"{recorded_on}^{{commit}}").returncode != 0:
        raise Refused(f"the checkout does not hold {recorded_on}, the commit the conversations were recorded on, so its files "
                      "cannot be held against that commit's: use a checkout with the fork's whole history")
    was = read_commit(path, recorded_on)
    differ = sorted(name for name in {*was, *repo} if name != SETUP_FILE and was.get(name) != repo.get(name))
    if differ:
        raise Refused(f"{commit} differs from {recorded_on}, the commit the conversations were recorded on, in {', '.join(differ[:5])}: "
                      f"the two may differ in {SETUP_FILE} alone")
    mode, text = was.get(SETUP_FILE, (0, b""))
    for before, after in SETUP_SINCE:
        text = text.replace(before, after)
    if repo.get(SETUP_FILE) != (mode, text):
        raise Refused(f"{SETUP_FILE} at {commit} differs from the one the conversations were recorded on, at {recorded_on}, in more or "
                      "less than the lines build.py names (SETUP_SINCE)")


# ---------------------------------------------------------------- the folder's documents

def read_source() -> dict[str, str]:
    source = read_json(HERE / "source.json", "source.json")
    if not isinstance(source, dict) or set(source) != {"repo", "commit"}:
        raise Refused("source.json holds exactly two keys, repo and commit")
    if not (isinstance(source["repo"], str) and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", source["repo"])):
        raise Refused(f"source.json's repo is not owner/name: {source['repo']!r}")
    if not (isinstance(source["commit"], str) and re.fullmatch(r"[0-9a-f]{40}", source["commit"])):
        raise Refused(f"source.json names its commit by a full 40-character id, not {source['commit']!r}")
    return source


def read_recorded_on(source: dict[str, str]) -> str:
    """The commit the conversations were recorded on, as the recording's own demo.json names it."""
    job = read_json(HERE / JOB_DEMO, f"{JOB_DEMO}, the recording's own manifest,")
    held = job.get("source") if isinstance(job, dict) else None
    if not (isinstance(held, dict) and set(held) == {"repo", "commit"} and isinstance(held["commit"], str)
            and re.fullmatch(r"[0-9a-f]{40}", held["commit"])):
        raise Refused(f"{JOB_DEMO} does not name the fork and the full commit the conversations were recorded on")
    if held["repo"] != source["repo"]:
        raise Refused(f"{JOB_DEMO} says the conversations were recorded on {held['repo']}; source.json names {source['repo']}")
    return held["commit"]


def read_setup(repo: dict[str, tuple[int, bytes]]) -> dict[str, Any]:
    if "poisson.toml" not in repo:
        raise Refused("the commit holds no setup file, poisson.toml")
    try:
        setup = tomllib.loads(repo["poisson.toml"][1].decode("utf-8"))
        system = setup["system"]["id"]
        scenarios = [scenario["id"] for scenario in setup["scenarios"]]
        models = {"agent": setup["model"]["requested"], "user": setup["conversation"]["simuser_model"]}
        cap = setup["cap"]["usd"]
    except (ValueError, KeyError, TypeError) as error:
        raise Refused(f"the commit's setup file lacks what the demo names: {error}") from None
    if not scenarios or len(set(scenarios)) != len(scenarios):
        raise Refused("the setup file names no scenario, or one twice")
    return {"system": system, "scenarios": scenarios, "models": models, "cap": cap}


def read_project(repo: dict[str, tuple[int, bytes]], packages: dict[str, str]) -> None:
    try:
        doc = tomllib.loads((HERE / "pyproject.toml").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise Refused(f"pyproject.toml cannot be read: {error}") from None
    project = doc.get("project", {})
    if project.get("name") != DISTRIBUTION:
        raise Refused(f"pyproject.toml names the project {project.get('name')!r}, not {DISTRIBUTION}")
    if doc.get("build-system", {}).get("build-backend") != "hatchling.build":
        raise Refused("pyproject.toml builds with something other than hatchling")
    for table in ("scripts", "gui-scripts", "entry-points", "optional-dependencies"):
        if table in project:
            raise Refused(f"pyproject.toml declares {table}: nothing in the package may run on install or import")
    if {"version", "dependencies"} & set(project.get("dynamic", [])):
        raise Refused("pyproject.toml writes its version and its requirements in the file, not dynamically")
    required = project.get("dependencies", [])
    held = pinned(required, "pyproject.toml")
    if sorted(held) != sorted(RUNTIME_PACKAGES) or len(required) != len(RUNTIME_PACKAGES):
        raise Refused(f"pyproject.toml requires exactly {', '.join(RUNTIME_PACKAGES)}, each at one version: {required}")
    if FORK_REQUIREMENTS not in repo:
        raise Refused(f"the commit holds no {FORK_REQUIREMENTS}")
    lines = [line for line in repo[FORK_REQUIREMENTS][1].decode("utf-8").splitlines() if line.strip() and not line.startswith("#")]
    forks = pinned(lines, FORK_REQUIREMENTS)
    for name in RUNTIME_PACKAGES:
        if held[name] != forks.get(name):
            raise Refused(f"pyproject.toml pins {name}=={held[name]}; the fork pins {forks.get(name)}")
        if held[name] != packages.get(name):
            raise Refused(f"pyproject.toml pins {name}=={held[name]}; packages.json says the recording ran {packages.get(name)}")


def read_packages() -> dict[str, str]:
    held = read_json(HERE / "packages.json", "packages.json")
    if not isinstance(held, dict) or set(held) != {"schema", "python", "packages"} or held["schema"] != PACKAGES_SCHEMA:
        raise Refused(f"packages.json is not the recording's list of packages ({PACKAGES_SCHEMA})")
    if not isinstance(held["packages"], dict):
        raise Refused("packages.json's packages is not a list of names and versions")
    return {str(name).lower().replace("_", "-"): str(version) for name, version in held["packages"].items()}


def read_design(setup: dict[str, Any]) -> dict[str, Any]:
    design = read_json(HERE / "design.json", "design.json")
    if not isinstance(design, dict) or set(design) != set(DESIGN_KEYS):
        raise Refused(f"design.json holds exactly {', '.join(DESIGN_KEYS)}: it holds {sorted(design) if isinstance(design, dict) else design!r}")
    change, outcome = design["change"], design["outcome"]
    if not (isinstance(change, dict) and set(change) == {"label", "file"}):
        raise Refused("design.json's change holds exactly a label and a file")
    if design["scenarios"] != setup["scenarios"]:
        raise Refused(f"design.json's scenarios are not the setup file's, in its order: {design['scenarios']} against {setup['scenarios']}")
    replicates = design["replicates"]
    if not (isinstance(replicates, int) and not isinstance(replicates, bool) and replicates >= 1):
        raise Refused(f"design.json's replicates is not a count: {replicates!r}")
    if not (isinstance(outcome, dict) and outcome.get("scenario") in design["scenarios"]):
        raise Refused("design.json's outcome does not name one of its scenarios")
    if not (isinstance(design["sized_to_catch"], dict) and design["sized_to_catch"]):
        raise Refused("design.json does not state the size of change it was sized to catch")

    def numbers(value: Any) -> list[Any]:
        if isinstance(value, dict):
            return [n for held in value.values() for n in numbers(held)]
        if isinstance(value, list):
            return [n for held in value for n in numbers(held)]
        return [value] if isinstance(value, (int, float)) and not isinstance(value, bool) else []
    if not all(isinstance(n, int) for n in numbers(design)):
        raise Refused("design.json holds a figure that is not a count: its figures are written as decimal strings")
    return design


def read_recorded(setup: dict[str, Any]) -> dict[str, Any]:
    recorded = read_json(HERE / "recorded.json", "recorded.json")
    if not isinstance(recorded, dict) or set(recorded) != set(RECORDED_KEYS):
        extra = sorted(set(recorded) - set(RECORDED_KEYS)) if isinstance(recorded, dict) else []
        raise Refused(f"recorded.json holds exactly {', '.join(RECORDED_KEYS)}" + (f"; it also holds {extra}" if extra else ""))
    for key in recorded:
        if RESULT_KEYS.search(key.lower()):
            raise Refused(f"recorded.json holds a result under {key!r}")
    if not (isinstance(recorded["at"], str) and UTC_SECOND.fullmatch(recorded["at"])):
        raise Refused(f"recorded.json's time is not UTC to the second: {recorded['at']!r}")
    if not (isinstance(recorded["by"], str) and recorded["by"].strip()):
        raise Refused("recorded.json does not say what recorded it")
    if not (isinstance(recorded["prove_version"], str) and re.fullmatch(r"[0-9]+(\.[0-9]+)+[0-9A-Za-z.]*", recorded["prove_version"])):
        raise Refused(f"recorded.json's Prove version is not a version: {recorded['prove_version']!r}")
    if recorded["models"] != setup["models"]:
        raise Refused(f"recorded.json names the models {recorded['models']}; the fork's setup file names {setup['models']}")
    costs = recorded["cost_when_recorded_usd"]
    if not (isinstance(costs, dict) and set(costs) == set(SIDES) and all(isinstance(costs[s], str) and MONEY.fullmatch(costs[s]) for s in SIDES)):
        raise Refused("recorded.json's costs are one money string for each side")
    return recorded


def read_change(repo: dict[str, tuple[int, bytes]], design: dict[str, Any]) -> tuple[Path, str]:
    """The one patch and its label: the patch applies to the commit's files and changes one file,
    the file the design names."""
    home = HERE / "change"
    if not home.is_dir():
        raise Refused("change/ is missing")
    patches = [p for p in home.iterdir() if p.suffix == ".patch"]
    others = sorted(p.name for p in home.iterdir() if p.suffix != ".patch" and p.name != "LABEL")
    if others:
        raise Refused(f"change/ holds the patch and its label, and nothing else: it also holds {others}")
    if len(patches) != 1:
        raise Refused(f"change/ holds the planted change as one patch file: {sorted(p.name for p in patches)}")
    patch, label_file = patches[0], home / "LABEL"
    if not label_file.is_file():
        raise Refused("change/ holds no LABEL")
    for path in (patch, label_file):
        if not path.is_file() or executable(path):
            raise Refused(f"change/{path.name} is not a plain file that cannot be executed")
    label = label_file.read_text(encoding="utf-8")
    if not label.strip() or "\n" in label.strip() or not label.endswith("\n"):
        raise Refused("change/LABEL is one line of text")
    scan(label.encode(), "change/LABEL")
    scan(patch.read_bytes(), f"change/{patch.name}")
    if design["change"]["label"] != label.strip():
        raise Refused(f"design.json's change is labelled {design['change']['label']!r}; change/LABEL says {label.strip()!r}")

    text = patch.read_text(encoding="utf-8")
    changed = sorted({line[6:].strip() for line in text.splitlines() if line.startswith("+++ b/")})
    if len(changed) != 1:
        raise Refused(f"the patch changes one file; it changes {changed}")
    if changed[0] != design["change"]["file"]:
        raise Refused(f"the patch changes {changed[0]}; design.json names {design['change']['file']}")
    with tempfile.TemporaryDirectory() as work:
        tree = Path(work) / "tree"
        lay_out(repo, tree)
        before = {name: data for name, (_, data) in repo.items()}
        env = {"PATH": os.environ.get("PATH", ""), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
               "GIT_CEILING_DIRECTORIES": str(Path(work).resolve())}
        done = subprocess.run(["git", "apply", str(patch)], cwd=str(tree), capture_output=True, text=True, env=env)
        if done.returncode != 0:
            raise Refused(f"the patch does not apply to the commit's files: {done.stderr.strip()}")
        after = {p.relative_to(tree).as_posix(): p.read_bytes() for p in tree.rglob("*") if p.is_file()}
    differ = sorted(name for name in {*before, *after} if before.get(name) != after.get(name))
    if differ != [design["change"]["file"]]:
        raise Refused(f"the patch, applied, changes {differ}; it changes {design['change']['file']} only")
    return patch, label


# ---------------------------------------------------------------- the tapes

def read_tape(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]], bytes]:
    try:
        raw = gzip.decompress(path.read_bytes())
        lines = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    except (OSError, ValueError, EOFError) as error:
        raise Refused(f"{path.parent.name}/{path.name} is not a tape: {error}") from None
    if not lines or not all(isinstance(line, dict) for line in lines):
        raise Refused(f"{path.parent.name}/{path.name} is not a tape: no header")
    return lines[0], lines[1:], raw


def body(exchange: dict[str, Any], which: str, where: str) -> bytes:
    try:
        return base64.b64decode(exchange[which] or "", validate=True)
    except (ValueError, TypeError):
        raise Refused(f"{where}: an exchange's {which} is not base64") from None


def recorded_json(exchange: dict[str, Any], which: str, where: str) -> dict[str, Any]:
    try:
        held = json.loads(body(exchange, which, where))
    except ValueError:
        return {}
    return held if isinstance(held, dict) else {}


def asks_for_a_verdict(exchange: dict[str, Any], where: str) -> bool:
    """Whether a request of the agents is a guardrail agent's: it asks for an answer in a JSON schema."""
    wanted = recorded_json(exchange, "request_body", where).get("response_format")
    return isinstance(wanted, dict) and wanted.get("type") == "json_schema"


def asks_for_a_tool(exchange: dict[str, Any], where: str) -> bool:
    """Whether the agents' model answered by asking for a tool or a handoff, so its turn went on."""
    choices = recorded_json(exchange, "response_body", where).get("choices")
    if not (isinstance(choices, list) and choices and all(isinstance(choice, dict) for choice in choices)):
        return False
    return all(isinstance(choice.get("message"), dict) and choice["message"].get("tool_calls") for choice in choices)


def ended_inside_the_first_turn(where: str, exchanges: list[dict[str, Any]]) -> bool:
    """Whether a tape with no exchange of the simulated customer is of a conversation that ended
    inside the agents' first turn.

    The customer's first line is the scenario's own, and the simulated customer's model speaks only
    once the agents have answered it. A conversation whose agents never finish that first turn
    (they run into their own limit on steps while still calling tools) is recorded with the
    agents' exchanges and none of the customer's, and is kept as recorded. The tape's own
    exchanges show it: every one is the agents', and every answer of the six agents on it asks for
    a tool. One answer that asks for none finished a turn, and the customer's model was due next."""
    six = [e for e in exchanges if e["namespace"] == "agent" and not asks_for_a_verdict(e, where)]
    return bool(six) and all(e["namespace"] == "agent" for e in exchanges) and all(asks_for_a_tool(e, where) for e in six)


def check_exchanges(where: str, exchanges: list[dict[str, Any]], raw: bytes) -> Decimal:
    """No judge, the agents on the tape, the simulated customer on every tape whose conversation
    went past the agents' first turn, no header, key or machine's path anywhere in it. Gives what
    the tape's exchanges cost."""
    spaces, cost = set(), Decimal(0)
    for exchange in exchanges:
        if set(exchange) != set(EXCHANGE_KEYS):
            raise Refused(f"{where}: an exchange holds {sorted(set(exchange) ^ set(EXCHANGE_KEYS))}, beside or in place of its own keys")
        if exchange["namespace"] == "judge":
            raise Refused(f"{where} holds an exchange with a judge")
        if exchange["namespace"] not in NAMESPACES:
            raise Refused(f"{where} holds an exchange in the namespace {exchange['namespace']!r}")
        spaces.add(exchange["namespace"])
        if QUERY_CREDENTIALS.search(str(exchange["path"])):
            raise Refused(f"{where}: a request's path carries a credential")
        if exchange["cost_usd"] is not None:
            try:
                cost += Decimal(str(exchange["cost_usd"]))
            except InvalidOperation:
                raise Refused(f"{where}: an exchange's cost is not a number: {exchange['cost_usd']!r}") from None
    if "agent" not in spaces:
        raise Refused(f"{where} holds no exchange of the agents")
    if "user" not in spaces and not ended_inside_the_first_turn(where, exchanges):
        raise Refused(f"{where} holds no exchange with the simulated customer, and its conversation went past the agents' first turn")
    lower = raw.lower()
    for name in HEADER_NAMES:
        if b'"' + name + b'"' in lower or name + b":" in lower:
            raise Refused(f"{where} holds a request's {name.decode()} header")
    scan(b"\n".join([raw, *(body(e, which, where) for e in exchanges for which in ("request_body", "response_body"))]), where)
    return cost


def read_side(side: str, recorded_on: str, setup: dict[str, Any], design: dict[str, Any]) -> dict[str, Any]:
    """One side's tapes, every one named by the side's manifest with its digest and size, none
    more, each sealed with an outcome, covering every scenario and replicate once."""
    home = HERE / "tapes" / side
    if not home.is_dir():
        raise Refused(f"tapes/{side}/ is missing")
    manifest = read_json(home / "manifest.json", f"tapes/{side}/manifest.json")
    if not isinstance(manifest, dict) or set(manifest) != set(SIDE_MANIFEST_KEYS):
        held = set(manifest) if isinstance(manifest, dict) else set()
        raise Refused(f"tapes/{side}/manifest.json does not hold its {len(SIDE_MANIFEST_KEYS)} keys: {sorted(held ^ set(SIDE_MANIFEST_KEYS))}")
    scan((home / "manifest.json").read_bytes(), f"tapes/{side}/manifest.json")
    if not (manifest["fork_repo"] == manifest["app"] == setup["system"]):
        raise Refused(f"tapes/{side}/manifest.json names the system {manifest['fork_repo']!r}; the setup file's id is {setup['system']!r}")
    if manifest["fork_commit"] != recorded_on:
        raise Refused(f"tapes/{side} was recorded on {manifest['fork_commit']}; {JOB_DEMO} names {recorded_on}")
    if (manifest["model"], manifest["user_model"]) != (setup["models"]["agent"], setup["models"]["user"]) or manifest["model_map"] != {}:
        raise Refused(f"tapes/{side} was recorded on other models than the setup file names, or with a model swapped")
    if not (isinstance(manifest["created_at"], str) and UTC_SECOND.fullmatch(manifest["created_at"])):
        raise Refused(f"tapes/{side}/manifest.json's time is not UTC to the second")

    named = manifest["tapes"]
    if not isinstance(named, list) or not named:
        raise Refused(f"tapes/{side}/manifest.json names no tape")
    listed = {}
    for entry in named:
        if not (isinstance(entry, dict) and set(entry) == {"file", "sha256", "bytes"} and isinstance(entry["file"], str)
                and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", entry["file"]) and entry["file"].endswith(TAPE_SUFFIX)):
            raise Refused(f"tapes/{side}/manifest.json names a tape oddly: {entry!r}")
        listed[entry["file"]] = entry
    if len(listed) != len(named) or [entry["file"] for entry in named] != sorted(listed):
        raise Refused(f"tapes/{side}/manifest.json does not name each tape once, in name order")
    there = {p.name for p in home.iterdir()} - {"manifest.json"}
    if there - set(listed):
        raise Refused(f"tapes/{side}/ holds files its manifest does not name: {sorted(there - set(listed))[:5]}")
    if set(listed) - there:
        raise Refused(f"tapes/{side}/ lacks tapes its manifest names: {sorted(set(listed) - there)[:5]}")

    cells: dict[str, list[tuple[str, int]]] = {}
    cost = Decimal(0)
    for name in sorted(listed):
        path, where = home / name, f"tapes/{side}/{name}"
        if not path.is_file() or path.is_symlink() or executable(path):
            raise Refused(f"{where} is not a plain file that cannot be executed")
        data = path.read_bytes()
        if sha256(data) != listed[name]["sha256"] or len(data) != listed[name]["bytes"]:
            raise Refused(f"{where} is not the tape its manifest sealed: its bytes have changed")
        header, exchanges, raw = read_tape(path)
        if set(header) != set(HEADER_KEYS):
            raise Refused(f"{where}: its header holds {sorted(set(header) ^ set(HEADER_KEYS))}, beside or in place of its own keys")
        try:
            seed = int(header["seed"])
        except (TypeError, ValueError):
            raise Refused(f"{where}: its seed is not a number") from None
        if name != f"{header['config_hash']}-{seed}{TAPE_SUFFIX}":
            raise Refused(f"{where} is not named for its header")
        if not header["outcome"]:
            raise Refused(f"{where} was never sealed with an outcome")
        if header["scenario"] not in design["scenarios"]:
            raise Refused(f"{where} is of a scenario the design does not name: {header['scenario']!r}")
        cells.setdefault(header["scenario"], []).append((str(header["config_hash"]), seed))
        cost += check_exchanges(where, exchanges, raw)
    # A conversation the recording left out has no tape, so a scenario may hold fewer conversations
    # than replicates: at least one, never more, never one twice. Each one missing is accounted
    # for in read_tapes, against the recording's log.
    for scenario in design["scenarios"]:
        held = cells.get(scenario, [])
        if not held:
            raise Refused(f"tapes/{side} holds no conversation of {scenario}: a side holds at least one of every scenario")
        if len(held) > design["replicates"]:
            raise Refused(f"tapes/{side} holds {len(held)} conversations of {scenario}; design.json states {design['replicates']} replicates")
        if len(set(held)) != len(held):
            raise Refused(f"tapes/{side} holds a conversation of {scenario} twice")
    return {"manifest": manifest, "names": sorted(listed), "cells": cells, "cost": cost}


def read_tapes(recorded_on: str, setup: dict[str, Any], design: dict[str, Any], recorded: dict[str, Any]) -> dict[str, dict[str, Any]]:
    home = HERE / "tapes"
    if not home.is_dir():
        raise Refused("tapes/ is missing")
    strays = sorted(p.name for p in home.iterdir() if p.name not in SIDES)
    if strays:
        raise Refused(f"tapes/ holds the two sides, base and change, and nothing else: it also holds {strays}")
    sides = {side: read_side(side, recorded_on, setup, design) for side in SIDES}
    salts = {sides[side]["manifest"]["run_salt"] for side in SIDES}
    if len(salts) != 1 or None in salts:
        raise Refused("the two sides were not recorded on one salt")
    salt = str(salts.pop())
    # Every conversation is on the seed of one replicate, the same on both sides, so a
    # conversation missing from a side is known by its replicate and seed.
    planned: dict[str, dict[int, int]] = {}
    for scenario in design["scenarios"]:
        hashes = {config_hash for side in SIDES for config_hash, _ in sides[side]["cells"][scenario]}
        if len(hashes) != 1:
            raise Refused(f"{scenario}: the change side is not on the baseline's configuration")
        config_hash = hashes.pop()
        planned[scenario] = {k: derive_seed(salt, config_hash, k) for k in range(design["replicates"])}
        for side in SIDES:
            off = sorted({seed for _, seed in sides[side]["cells"][scenario]} - set(planned[scenario].values()))
            if off:
                raise Refused(f"tapes/{side}: a conversation of {scenario} is on seed {off[0]}, which no replicate of the design has: "
                              "the change side is not on the baseline's seeds")
    for side in SIDES:
        if Decimal(recorded["cost_when_recorded_usd"][side]) != sides[side]["cost"]:
            raise Refused(f"recorded.json says the {side} side cost {recorded['cost_when_recorded_usd'][side]}; its tapes' exchanges sum to {sides[side]['cost']}")
    return {"sides": sides, "planned": planned}


def derive_seed(salt: str, config_hash: str, replicate: int) -> int:
    """The seed a replicate of a configuration is recorded on, as Prove derives it: the first four
    bytes of the SHA-256 of `salt:config_hash:replicate`, read as one number."""
    return int.from_bytes(hashlib.sha256(f"{salt}:{config_hash}:{replicate}".encode()).digest()[:4], "big")


def named_in_brackets(text: str) -> tuple[str, str | None, int | None, int | None]:
    """What follows "was left out: " in a line, read as `(reason, side, replicate, seed)`.

    The line may end by naming its conversation in brackets after the reason: its side, its
    replicate and its seed, in that order, a part the recording did not hold left out. Brackets
    that hold anything else are the reason's own words, and a line with none names nothing."""
    bracketed = BRACKETS.fullmatch(text)
    if not bracketed:
        return text, None, None, None
    values: list[str | None] = [None, None, None]
    at = 0
    for part in bracketed.group(2).split(", "):
        found = None
        while at < len(BRACKET_PARTS) and not (found := BRACKET_PARTS[at].fullmatch(part)):
            at += 1
        if found is None:
            return text, None, None, None
        values[at] = found.group(1)
        at += 1
    side, replicate, seed = values
    return bracketed.group(1), side, None if replicate is None else int(replicate), None if seed is None else int(seed)


def read_left_out(design: dict[str, Any], sides: dict[str, dict[str, Any]], planned: dict[str, dict[int, int]]) -> dict[str, Any]:
    """Every conversation the recording left out, each with the reason its log gives.

    When a model provider fails during a recording, the harness does not record that conversation
    and does not run it again, and the recording's log names it with the reason: "A conversation
    of <scenario> was left out: <reason>.", among the lines of the side whose sweep it was in. The
    line may name the conversation after its reason, "... was left out: <reason> (<side> side,
    replicate <k>, seed <seed>)."; both forms are read, and what the brackets name must be a
    conversation that side lacks, each named once.
    `left_out.jsonl` keeps those lines and the line that starts each side's sweep, copied from the
    log as they are. A replicate a side lacks with no such line, or such a line for a conversation
    the side holds, is refused: nothing is left out without its reason."""
    path = HERE / LEFT_OUT_LINES
    if not path.is_file():
        raise Refused(f"{LEFT_OUT_LINES} is missing: the lines of the recording's log that start each side's sweep and name every "
                      "conversation left out")
    data = path.read_bytes()
    scan(data, LEFT_OUT_LINES)
    reasons: dict[tuple[str, str], list[str]] = {}
    bracketed: dict[tuple[str, str], list[int]] = {}
    started: list[str] = []
    last = 0
    for text in data.decode("utf-8").splitlines():
        try:
            entry = json.loads(text)
        except ValueError:
            raise Refused(f"{LEFT_OUT_LINES} holds a line that is not one of the log's: {text[:80]!r}") from None
        if not (isinstance(entry, dict) and set(entry) == {"n", "at", "line"} and isinstance(entry["n"], int)
                and isinstance(entry["line"], str) and isinstance(entry["at"], str) and UTC_SECOND.fullmatch(entry["at"])):
            raise Refused(f"{LEFT_OUT_LINES} holds a line that is not one of the log's: {text[:80]!r}")
        if entry["n"] <= last:
            raise Refused(f"{LEFT_OUT_LINES} does not keep the log's lines in the log's order")
        last = entry["n"]
        side_started = SIDE_STARTED.fullmatch(entry["line"])
        if side_started:
            started.append(side_started.group(1))
            continue
        named = LEFT_OUT_LINE.fullmatch(entry["line"])
        if not named:
            raise Refused(f"{LEFT_OUT_LINES} keeps the lines that start a side's sweep and the lines that name a conversation left out; "
                          f"it also holds {entry['line'][:80]!r}")
        if not started:
            raise Refused(f"{LEFT_OUT_LINES} names a conversation left out before either side's sweep started")
        scenario = named.group(1)
        reason, side, replicate, seed = named_in_brackets(" ".join(named.group(2).split()))
        if scenario is None:
            raise Refused(f"{LEFT_OUT_LINES} names a conversation left out of the {started[-1]} side without its scenario")
        if scenario not in design["scenarios"]:
            raise Refused(f"{LEFT_OUT_LINES} names a conversation of {scenario} left out, a scenario design.json does not name")
        if side is not None and side != started[-1]:
            raise Refused(f"{LEFT_OUT_LINES} names a conversation of {scenario} left out of the {side} side among the lines of the "
                          f"{started[-1]} side's sweep")
        if replicate is not None and replicate not in planned[scenario]:
            raise Refused(f"{LEFT_OUT_LINES} names replicate {replicate} of {scenario} left out of the {started[-1]} side; "
                          f"design.json states {design['replicates']} replicates, numbered from 0")
        if seed is not None:
            of_seed = [k for k, planned_seed in planned[scenario].items() if planned_seed == seed]
            if not of_seed:
                raise Refused(f"{LEFT_OUT_LINES} names a conversation of {scenario} left out of the {started[-1]} side on seed {seed}, "
                              "which no replicate of the design has")
            if replicate is not None and replicate != of_seed[0]:
                raise Refused(f"{LEFT_OUT_LINES} names replicate {replicate} of {scenario} on seed {seed}; that replicate is on seed "
                              f"{planned[scenario][replicate]}, and seed {seed} is replicate {of_seed[0]}'s")
            replicate = of_seed[0]
        if replicate is not None:
            bracketed.setdefault((started[-1], scenario), []).append(replicate)
        reasons.setdefault((started[-1], scenario), []).append(reason)
    if started != list(SIDES):
        raise Refused(f"{LEFT_OUT_LINES} starts the sweeps of {started}; a recording sweeps the base side, then the change side, once each")

    groups: list[dict[str, Any]] = []
    for side in SIDES:
        for scenario in design["scenarios"]:
            held = {seed for _, seed in sides[side]["cells"][scenario]}
            missing = [{"replicate": k, "seed": seed} for k, seed in planned[scenario].items() if seed not in held]
            given = reasons.get((side, scenario), [])
            # A line that names its conversation names one the side lacks, and no two name the same.
            said = bracketed.get((side, scenario), [])
            for k in said:
                if planned[scenario][k] in held:
                    raise Refused(f"the recording's log names replicate {k} (seed {planned[scenario][k]}) of {scenario} left out of the "
                                  f"{side} side, and the {side} side holds its tape")
            twice = sorted(k for k in set(said) if said.count(k) > 1)
            if twice:
                raise Refused(f"the recording's log names replicate {twice[0]} (seed {planned[scenario][twice[0]]}) of {scenario} left out "
                              f"of the {side} side more than once")
            which = ", ".join(f"replicate {one['replicate']} (seed {one['seed']})" for one in missing)
            if len(given) < len(missing):
                gives = "gives no reason for it" if len(missing) == 1 else (
                    "gives no reason for them" if not given else f"gives a reason for {len(given)} of the {len(missing)}")
                raise Refused(f"the {side} side lacks {which} of {scenario}, and the recording's log {gives}: a conversation is left out "
                              "only with the reason the recording gave")
            if len(given) > len(missing):
                raise Refused(f"the recording's log names {len(given)} conversation(s) of {scenario} left out of the {side} side; "
                              f"the {side} side lacks {len(missing)}")
            # The harness's reason for a conversation the agents' provider failed names its seed.
            lacking = {one["seed"] for one in missing}
            for reason in given:
                for seed in (int(found) for found in NAMED_SEED.findall(reason)):
                    if seed not in lacking:
                        raise Refused(f"the recording's log gives a reason for a conversation of {scenario} left out of the {side} side "
                                      f"that names seed {seed}, which is not a conversation the side lacks")
            if missing:
                groups.append({"side": side, "scenario": scenario, "conversations": missing, "reasons": given})
    taped = {side: {scenario: len(sides[side]["cells"][scenario]) for scenario in design["scenarios"]} for side in SIDES}
    count = {side: sum(len(group["conversations"]) for group in groups if group["side"] == side) for side in SIDES}
    total = count["base"] + count["change"]
    if total == 0:
        said = (f"No conversation was left out: each side holds all {design['replicates']} conversations of each of the "
                f"{len(design['scenarios'])} scenarios.")
    else:
        said = (f"{total} conversation{'s were' if total != 1 else ' was'} left out, {count['base']} of the base side and "
                f"{count['change']} of the change side, each named below with the reason the recording gave; "
                "none was recorded again.")
    return {"said": said, "replicates": design["replicates"], "taped": taped, "left_out": groups}


def read_smoke(design: dict[str, Any], sides: dict[str, dict[str, Any]], planned: dict[str, dict[int, int]]) -> dict[str, Any]:
    """The conversation the one-conversation run replays, as the recording's own demo.json names it.
    Its scenario is the one this build names, its replicate is 0, and the baseline must hold its tape."""
    job = read_json(HERE / JOB_DEMO, f"{JOB_DEMO}, the recording's own manifest,")
    scan((HERE / JOB_DEMO).read_bytes(), JOB_DEMO)
    if not (isinstance(job, dict) and job.get("schema") == DEMO_SCHEMA and isinstance(job.get("smoke"), dict)):
        raise Refused(f"{JOB_DEMO} is not the recording's manifest ({DEMO_SCHEMA}) naming its smoke conversation")
    smoke = job["smoke"]
    if set(smoke) != {"scenario", "replicate"}:
        raise Refused(f"{JOB_DEMO}'s smoke conversation is a scenario and a replicate: it holds {sorted(smoke)}")
    if smoke["scenario"] != SMOKE_SCENARIO:
        raise Refused(f"{JOB_DEMO}'s smoke conversation is of {smoke['scenario']!r}; the one-conversation run replays {SMOKE_SCENARIO}")
    replicate = smoke["replicate"]
    if not (isinstance(replicate, int) and not isinstance(replicate, bool) and replicate == 0):
        raise Refused(f"{JOB_DEMO}'s smoke conversation is replicate {replicate!r}; a demo wheel's smoke conversation is always replicate 0")
    seed = planned[SMOKE_SCENARIO][replicate]
    if seed not in {held for _, held in sides["base"]["cells"][SMOKE_SCENARIO]}:
        raise Refused(f"the smoke conversation, replicate {replicate} of {SMOKE_SCENARIO} (seed {seed}), has no tape on the baseline: "
                      "the one-conversation run would have nothing to replay")
    return {"scenario": SMOKE_SCENARIO, "replicate": replicate}


# ---------------------------------------------------------------- the module

def check_module() -> None:
    """The package's one module reads a path and a file when asked, and runs nothing on import."""
    module = BUILT / "__init__.py"
    if not module.is_file():
        raise Refused(f"src/{PACKAGE}/__init__.py is missing")
    try:
        tree = ast.parse(module.read_text(encoding="utf-8"))
    except SyntaxError as error:
        raise Refused(f"src/{PACKAGE}/__init__.py does not parse: {error}") from None
    for node in tree.body:
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            continue
        if isinstance(node, ast.Import) and {alias.name for alias in node.names} <= MODULE_IMPORTS:
            continue
        if isinstance(node, ast.ImportFrom) and node.module in MODULE_IMPORTS:
            continue
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and \
                {ast.unparse(n.func) for n in ast.walk(node) if isinstance(n, ast.Call)} <= MODULE_CALLS:
            continue
        if isinstance(node, ast.FunctionDef):
            continue
        raise Refused(f"the package's module runs code when imported: {ast.unparse(node)[:80]}")
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and ast.unparse(node.func) in MODULE_NEVER_CALLS:
            raise Refused(f"the package's module calls {ast.unparse(node.func)}")
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            named = {alias.name.split(".")[0] for alias in node.names}
            if isinstance(node, ast.ImportFrom):
                named.add((node.module or "").split(".")[0])
            if named & MODULE_NEVER_IMPORTS:
                raise Refused(f"the package's module imports {sorted(named & MODULE_NEVER_IMPORTS)}")
    strays = sorted(p.name for p in BUILT.iterdir() if p.name not in (*OUTPUTS, "__init__.py", "__pycache__"))
    if strays:
        raise Refused(f"src/{PACKAGE}/ holds files the wheel would carry that are neither the module nor the build's: {strays}")


# ---------------------------------------------------------------- writing

def lay_out(repo: dict[str, tuple[int, bytes]], into: Path) -> None:
    for name, (mode, data) in repo.items():
        target = into / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        target.chmod(mode)


def write_file(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    path.chmod(0o644)


def demo_json(source: dict[str, str], setup: dict[str, Any], design: dict[str, Any], recorded: dict[str, Any],
              patch: Path, label: str, sides: dict[str, dict[str, Any]], smoke: dict[str, Any]) -> dict[str, Any]:
    patch_sha = sha256(patch.read_bytes())
    held = {}
    for side in SIDES:
        tree = {"commit": source["commit"]} if side == "base" else {"commit": source["commit"], "patch_sha256": patch_sha}
        tapes = [{"file": name, "sha256": sha256((HERE / "tapes" / side / name).read_bytes())} for name in sides[side]["names"]]
        held[side] = {"tree": tree, "count": len(tapes), "tapes": tapes}
    return {
        "schema": DEMO_SCHEMA,
        "system": setup["system"],
        "source": {"repo": source["repo"], "commit": source["commit"]},
        "scenarios": list(setup["scenarios"]),
        "replicates": design["replicates"],
        "sides": held,
        "change": {"label": label.strip(), "file": design["change"]["file"], "patch_sha256": patch_sha},
        "smoke": dict(smoke),
        "recorded": {key: recorded[key] for key in ("at", "by", "prove_version", "models")},
        "design": design,
        "cost_when_recorded_usd": dict(recorded["cost_when_recorded_usd"]),
    }


def stage(into: Path, repo: dict[str, tuple[int, bytes]], source: dict[str, str], recorded_on: str, patch: Path,
          demo: dict[str, Any], left_out: dict[str, Any]) -> None:
    """Write everything the build writes into `into`, a folder outside this one."""
    lay_out(repo, into / "repo")
    write_file(into / "change" / patch.name, patch.read_bytes())
    write_file(into / "change" / "LABEL", (HERE / "change" / "LABEL").read_bytes())
    for side in SIDES:
        for path in sorted((HERE / "tapes" / side).iterdir()):
            write_file(into / "tapes" / side / path.name, path.read_bytes())
    write_file(into / "demo.json", (json.dumps(demo, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    write_file(into / "left_out.json", (json.dumps(left_out, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    write_file(into / "LICENSE", LICENSE.encode("utf-8"))
    upstream = repo.get("LICENSE", (0, b""))[1].decode("utf-8").strip()
    if not upstream:
        raise Refused("the commit holds no LICENSE, whose notice the package must keep")
    write_file(into / "NOTICE", NOTICE.format(repo=source["repo"], commit=source["commit"], recorded_on=recorded_on,
                                              upstream=upstream).encode("utf-8"))


def wheel_bytes_at_most(staged: Path) -> int:
    """What the wheel can weigh at most: every file deflated as the wheel builder deflates it,
    with each entry's two zip headers, and room for the wheel's own metadata."""
    files = [p for p in staged.rglob("*") if p.is_file()] + [BUILT / "__init__.py"]
    total, records = 0, 0
    for path in files:
        name = f"{PACKAGE}/{path.relative_to(staged if path.is_relative_to(staged) else BUILT).as_posix()}"
        squeeze = zlib.compressobj(zlib.Z_DEFAULT_COMPRESSION, zlib.DEFLATED, -15)
        size = len(squeeze.compress(path.read_bytes()) + squeeze.flush())
        total += size + 30 + 46 + 2 * len(name.encode("utf-8")) + 64
        records += len(name.encode("utf-8")) + 80
    metadata = len((HERE / "pyproject.toml").read_bytes()) + len((HERE / "README.md").read_bytes()) + 8192
    return total + records + metadata


def replace_outputs(staged: Path) -> None:
    """Put the staged files in place of the last build's. This is the build's only write here."""
    for name in OUTPUTS:
        old = BUILT / name
        if old.is_dir() and not old.is_symlink():
            shutil.rmtree(old)
        elif old.exists() or old.is_symlink():
            old.unlink()
        shutil.copytree(staged / name, old) if (staged / name).is_dir() else shutil.copy2(staged / name, old)


def build(checkout: str | None) -> Path:
    source = read_source()
    path = read_checkout(checkout, source["commit"])
    repo = read_commit(path, source["commit"])
    recorded_on = read_recorded_on(source)
    check_since_recording(path, repo, source["commit"], recorded_on)
    setup = read_setup(repo)
    packages = read_packages()
    read_project(repo, packages)
    design = read_design(setup)
    recorded = read_recorded(setup)
    patch, label = read_change(repo, design)
    tapes = read_tapes(recorded_on, setup, design, recorded)
    sides, planned = tapes["sides"], tapes["planned"]
    left_out = read_left_out(design, sides, planned)
    smoke = read_smoke(design, sides, planned)
    check_module()
    for name in ("source.json", "design.json", "recorded.json", "packages.json"):
        scan((HERE / name).read_bytes(), name)
    demo = demo_json(source, setup, design, recorded, patch, label, sides, smoke)
    with tempfile.TemporaryDirectory() as work:
        staged = Path(work) / PACKAGE
        stage(staged, repo, source, recorded_on, patch, demo, left_out)
        at_most = wheel_bytes_at_most(staged)
        if at_most > WHEEL_BYTE_BUDGET:
            raise Refused(f"the wheel would weigh up to {at_most:,} bytes, over its budget of {WHEEL_BYTE_BUDGET:,}: "
                          "the tapes are too large to ship as they are")
        replace_outputs(staged)
    return BUILT


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write src/poisson_labs_demo/ from this folder and a checkout of the fork.")
    parser.add_argument("--fork", help="a checkout of the fork with its HEAD at the commit source.json names")
    args = parser.parse_args(argv)
    try:
        built = build(args.fork)
    except Refused as why:
        print(f"build.py: refused, nothing written: {why}", file=sys.stderr)
        return 1
    demo = json.loads((built / "demo.json").read_text(encoding="utf-8"))
    left_out = json.loads((built / "left_out.json").read_text(encoding="utf-8"))
    recorded_on = read_json(built / "tapes" / "base" / "manifest.json", "the packaged manifest")["fork_commit"]
    print(f"wrote src/{PACKAGE}/ from {demo['source']['repo']} at {demo['source']['commit']}: "
          f"{demo['sides']['base']['count']} + {demo['sides']['change']['count']} tapes, recorded on {recorded_on}; "
          "next: python -P -m build --wheel")
    print(left_out["said"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
