"""Write the package's folder, src/poisson_labs_demo/, from this folder and a checkout of the fork.

    python build.py --fork <checkout of the fork>
    python -P -m build --wheel

The checkout's HEAD must be exactly the commit source.json names. `repo/` is written from that
commit as git holds it (`git archive`), never from the checkout's working tree. The patch, its
label and the tapes are copied byte for byte, and demo.json is put together from source.json,
design.json, recorded.json, the patch and the tapes.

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
OUTPUTS = ("repo", "change", "tapes", "demo.json", "LICENSE", "NOTICE")
#: The most the wheel file may weigh, in bytes.
WHEEL_BYTE_BUDGET = 12_000_000
#: The packages the airline agents run on; the wheel requires each at one exact version.
RUNTIME_PACKAGES = ("openai-agents", "openai-chatkit", "openinference-instrumentation-openai-agents")
#: The fork's own list of pinned packages, at its commit.
FORK_REQUIREMENTS = "python-backend/requirements.txt"
#: The conversation the one-conversation run replays: the first replicate of this scenario.
SMOKE_SCENARIO = "flow1_seat_change"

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


def read_commit(checkout: str | None, commit: str) -> dict[str, tuple[int, bytes]]:
    """Every file of the commit, read from git's objects: `{path: (mode, bytes)}`. The checkout
    must be a repository of its own whose HEAD is exactly `commit`."""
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
        raise Refused(f"the checkout's HEAD is {head or 'no commit'}; source.json names {commit}, and the build reads that commit only")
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


def check_exchanges(where: str, exchanges: list[dict[str, Any]], raw: bytes) -> Decimal:
    """No judge, the agents and the simulated customer on the tape, no header, key or machine's
    path anywhere in it. Gives what the tape's exchanges cost."""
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
    if "user" not in spaces:
        raise Refused(f"{where} holds no exchange with the simulated customer")
    if "agent" not in spaces:
        raise Refused(f"{where} holds no exchange of the agents")
    lower = raw.lower()
    for name in HEADER_NAMES:
        if b'"' + name + b'"' in lower or name + b":" in lower:
            raise Refused(f"{where} holds a request's {name.decode()} header")
    scan(b"\n".join([raw, *(body(e, which, where) for e in exchanges for which in ("request_body", "response_body"))]), where)
    return cost


def read_side(side: str, source: dict[str, str], setup: dict[str, Any], design: dict[str, Any]) -> dict[str, Any]:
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
    if manifest["fork_commit"] != source["commit"]:
        raise Refused(f"tapes/{side} was recorded on {manifest['fork_commit']}; source.json names {source['commit']}")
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
    for scenario in design["scenarios"]:
        held = cells.get(scenario, [])
        if len(held) != design["replicates"] or len(set(held)) != len(held):
            raise Refused(f"tapes/{side} holds {len(held)} conversations of {scenario}; design.json states {design['replicates']} replicates")
    return {"manifest": manifest, "names": sorted(listed), "cells": cells, "cost": cost}


def read_tapes(source: dict[str, str], setup: dict[str, Any], design: dict[str, Any], recorded: dict[str, Any]) -> dict[str, dict[str, Any]]:
    home = HERE / "tapes"
    if not home.is_dir():
        raise Refused("tapes/ is missing")
    strays = sorted(p.name for p in home.iterdir() if p.name not in SIDES)
    if strays:
        raise Refused(f"tapes/ holds the two sides, base and change, and nothing else: it also holds {strays}")
    sides = {side: read_side(side, source, setup, design) for side in SIDES}
    salts = {sides[side]["manifest"]["run_salt"] for side in SIDES}
    if len(salts) != 1 or None in salts:
        raise Refused("the two sides were not recorded on one salt")
    for scenario in design["scenarios"]:
        if sorted(sides["base"]["cells"][scenario]) != sorted(sides["change"]["cells"][scenario]):
            raise Refused(f"{scenario}: the change side is not on the baseline's seeds")
    for side in SIDES:
        if Decimal(recorded["cost_when_recorded_usd"][side]) != sides[side]["cost"]:
            raise Refused(f"recorded.json says the {side} side cost {recorded['cost_when_recorded_usd'][side]}; its tapes' exchanges sum to {sides[side]['cost']}")
    if not sides["base"]["cells"].get(SMOKE_SCENARIO):
        raise Refused(f"the baseline holds no conversation of {SMOKE_SCENARIO}, which the one-conversation run replays")
    return sides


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
              patch: Path, label: str, sides: dict[str, dict[str, Any]]) -> dict[str, Any]:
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
        "smoke": {"scenario": SMOKE_SCENARIO, "replicate": 0},
        "recorded": {key: recorded[key] for key in ("at", "by", "prove_version", "models")},
        "design": design,
        "cost_when_recorded_usd": dict(recorded["cost_when_recorded_usd"]),
    }


def stage(into: Path, repo: dict[str, tuple[int, bytes]], source: dict[str, str], patch: Path, demo: dict[str, Any]) -> None:
    """Write everything the build writes into `into`, a folder outside this one."""
    lay_out(repo, into / "repo")
    write_file(into / "change" / patch.name, patch.read_bytes())
    write_file(into / "change" / "LABEL", (HERE / "change" / "LABEL").read_bytes())
    for side in SIDES:
        for path in sorted((HERE / "tapes" / side).iterdir()):
            write_file(into / "tapes" / side / path.name, path.read_bytes())
    write_file(into / "demo.json", (json.dumps(demo, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    write_file(into / "LICENSE", LICENSE.encode("utf-8"))
    upstream = repo.get("LICENSE", (0, b""))[1].decode("utf-8").strip()
    if not upstream:
        raise Refused("the commit holds no LICENSE, whose notice the package must keep")
    write_file(into / "NOTICE", NOTICE.format(repo=source["repo"], commit=source["commit"], upstream=upstream).encode("utf-8"))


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
    repo = read_commit(checkout, source["commit"])
    setup = read_setup(repo)
    packages = read_packages()
    read_project(repo, packages)
    design = read_design(setup)
    recorded = read_recorded(setup)
    patch, label = read_change(repo, design)
    sides = read_tapes(source, setup, design, recorded)
    check_module()
    for name in ("source.json", "design.json", "recorded.json", "packages.json"):
        scan((HERE / name).read_bytes(), name)
    demo = demo_json(source, setup, design, recorded, patch, label, sides)
    with tempfile.TemporaryDirectory() as work:
        staged = Path(work) / PACKAGE
        stage(staged, repo, source, patch, demo)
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
    print(f"wrote src/{PACKAGE}/ from {demo['source']['repo']} at {demo['source']['commit']}: "
          f"{demo['sides']['base']['count']} + {demo['sides']['change']['count']} tapes; "
          "next: python -P -m build --wheel")
    return 0


if __name__ == "__main__":
    sys.exit(main())
