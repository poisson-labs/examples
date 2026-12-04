"""Regenerate, or check, the stored Graph exports of one example or of every example.

    python3 graph-examples/regenerate.py airline            # write exports/ and manifest.json
    python3 graph-examples/regenerate.py airline --check    # write nothing; exit 1 on any difference
    python3 graph-examples/regenerate.py --all --check      # every folder here that holds a source.json

For one example the command:

1. makes a temporary folder, makes a fresh virtualenv in it and installs `poisson-graph==<graph>`
   from PyPI, then refuses to go on unless `poisson-graph --version` prints exactly
   `poisson-graph <graph>`;
2. clones the example's repository into the temporary folder, checks out the pinned commit and
   points the clone's `origin/main` and `origin/HEAD` at it, so that nothing the remote's main does
   later changes an export; copies the example's own `poisson.toml`, when it has one, to the
   clone's top;
3. runs every part ask and every `--path` ask from the clone's top;
4. for an example with a change: applies the patch and runs the working-tree ask; commits it on its
   branch with a fixed author, committer, date and message and no signature, so the commit's id is
   the same on every machine; returns to the pinned commit and runs the pull-request ask;
5. works out the map's parts from the answers and refuses unless the part asks are exactly one per
   name a part of the map carries;
6. writes each ask's standard output to its export file, and `manifest.json`; or, with `--check`,
   compares them with the stored files byte for byte and writes nothing;
7. removes the temporary folder, whether it succeeded or not.

Every command it runs has HOME inside the temporary folder and no variable whose name holds KEY,
TOKEN or SECRET. It never passes Graph a flag a reader would not type. It opens the network for the
install and the clone only. Two variables let it run with no network at all:

    GRAPH_EXAMPLES_WHEELS    install poisson-graph from this folder of wheels, and from nowhere else
    GRAPH_EXAMPLES_MIRRORS   clone <folder>/<example name> in place of source.json's repo

Exit status: 0 when everything was written or matched; 1 when `--check` found a difference; 2 when
the command refused or a step failed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent

WHEELS_VARIABLE = "GRAPH_EXAMPLES_WHEELS"
MIRRORS_VARIABLE = "GRAPH_EXAMPLES_MIRRORS"

WORKING_TREE = "poisson-graph downstream --working-tree"
IDENTITY = ("Poisson Labs Examples", "examples@poissonlabs.ai")
COMMIT_DATE = "2026-12-04T00:00:00Z"

#: Flags that would make an export differ from what a reader gets typing the page's command.
NEVER_PASSED = ("--as-of", "--layer", "--no-layer", "--environment", "--setup", "--map", "--repo", "--min-runs",
                "--core-changed-at", "--here")

SECRET_WORDS = ("KEY", "TOKEN", "SECRET")
#: Variables of the caller that would change what pip, git or Python do inside the temporary folder.
DROPPED = ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE", "VIRTUAL_ENV", "CONDA_PREFIX", "EMAIL",
           "TZ", "LANGUAGE")

TIMEOUT = 900


class Refused(Exception):
    """The command will not go on: the message says why."""


# ----------------------------------------------------------------------------------------------
# Reading an example


def load_source(folder: Path) -> dict[str, Any]:
    path = folder / "source.json"
    if not path.is_file():
        raise Refused(f"{folder.name}: no source.json")
    try:
        source = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise Refused(f"{folder.name}/source.json is not JSON: {error}") from None
    for key in ("repo", "commit", "graph", "asks"):
        if key not in source:
            raise Refused(f"{folder.name}/source.json names no {key}")
    if not re.fullmatch(r"[0-9a-f]{40}", source["commit"]):
        raise Refused(f"{folder.name}/source.json: commit {source['commit']!r} is not 40 hexadecimal characters")
    asks = source["asks"]
    if not isinstance(asks, list) or not asks:
        raise Refused(f"{folder.name}/source.json names no asks")
    exports = [ask.get("export") for ask in asks]
    if len(set(exports)) != len(exports):
        raise Refused(f"{folder.name}/source.json names one export twice")
    change = source.get("change")
    pull_request = f"poisson-graph downstream --pr --head {change['branch']}" if change else None
    for ask in asks:
        check_ask(folder.name, ask, pull_request)
    commands = {ask["command"] for ask in asks}
    if change:
        for key in ("patch", "sha256", "branch", "message"):
            if key not in change:
                raise Refused(f"{folder.name}/source.json: the change names no {key}")
        patch = folder / change["patch"]
        if not patch.is_file():
            raise Refused(f"{folder.name}: the change's patch {change['patch']} is missing")
        if hashlib.sha256(patch.read_bytes()).hexdigest() != change["sha256"]:
            raise Refused(f"{folder.name}: {change['patch']}'s SHA-256 is not the one source.json names")
        for command in (WORKING_TREE, pull_request):
            if command not in commands:
                raise Refused(f"{folder.name}: an example with a change asks `{command}`")
    return source


def check_ask(name: str, ask: Any, pull_request: str | None) -> None:
    if not isinstance(ask, dict) or not isinstance(ask.get("export"), str) or not isinstance(ask.get("command"), str):
        raise Refused(f"{name}/source.json: an ask is not {{export, command}}: {ask!r}")
    export, command = ask["export"], ask["command"]
    words = shlex.split(command)
    if words[:2] != ["poisson-graph", "downstream"]:
        raise Refused(f"{name}: {export}: not a Graph ask: {command!r}")
    flags = [w for w in words if w.split("=")[0] in NEVER_PASSED]
    if flags:
        raise Refused(f"{name}: {export}: `{command}` passes {', '.join(flags)}, which a reader would not type")
    if ".." in Path(export).parts or Path(export).is_absolute():
        raise Refused(f"{name}: {export} is not a path under exports/")
    part = re.fullmatch(r"exports/part/([^/]+)\.json", export)
    if part:
        if words[2:] != [part.group(1)]:
            raise Refused(f"{name}: {export} is asked as `poisson-graph downstream {part.group(1)}`, not `{command}`")
    elif re.fullmatch(r"exports/path/[^/]+\.json", export):
        if len(words) != 4 or words[2] != "--path":
            raise Refused(f"{name}: {export} is asked as `poisson-graph downstream --path <repo>:<path>`, not `{command}`")
    elif export == "exports/working-tree.json":
        if command != WORKING_TREE:
            raise Refused(f"{name}: {export} is asked as `{WORKING_TREE}`, not `{command}`")
        if pull_request is None:
            raise Refused(f"{name}: {export} asks about a change, and source.json names none")
    elif export == "exports/pull-request.json":
        if pull_request is None:
            raise Refused(f"{name}: {export} asks about a change, and source.json names none")
        if command != pull_request:
            raise Refused(f"{name}: {export} is asked as `{pull_request}`, not `{command}`")
    else:
        raise Refused(f"{name}: {export} is an export of no known kind")


def stored_exports(folder: Path) -> list[str]:
    root = folder / "exports"
    if not root.is_dir():
        return []
    return sorted(p.relative_to(folder).as_posix() for p in root.rglob("*") if p.is_file())


# ----------------------------------------------------------------------------------------------
# Running things inside the temporary folder


def environment(tmp: Path) -> dict[str, str]:
    """The caller's environment with HOME and every cache inside `tmp`, git told to read no
    configuration of the caller's, and no variable that could hold a credential."""
    env = {}
    for key, value in os.environ.items():
        upper = key.upper()
        if any(word in upper for word in SECRET_WORDS) or key in DROPPED:
            continue
        if upper.startswith(("GIT_", "PIP_", "XDG_")):
            continue
        env[key] = value
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    env.update(
        HOME=str(home), XDG_CACHE_HOME=str(home / ".cache"), XDG_CONFIG_HOME=str(home / ".config"),
        XDG_DATA_HOME=str(home / ".local" / "share"), TMPDIR=str(tmp),
        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="",
        PIP_NO_CACHE_DIR="1", PIP_CONFIG_FILE=os.devnull, PIP_DISABLE_PIP_VERSION_CHECK="1", PIP_NO_INPUT="1",
        PYTHONDONTWRITEBYTECODE="1", TZ="UTC")
    return env


def run(argv: list[str], *, cwd: Path, env: dict[str, str], what: str) -> subprocess.CompletedProcess[bytes]:
    done = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, timeout=TIMEOUT)
    if done.returncode != 0:
        said = (done.stderr or done.stdout).decode(errors="replace").strip()
        raise Refused(f"{what} failed (exit {done.returncode}): {said[-2000:]}")
    return done


def git(clone: Path, *args: str, env: dict[str, str]) -> str:
    return run(["git", *args], cwd=clone, env=env, what=f"git {args[0]}").stdout.decode().strip()


def install_graph(tmp: Path, version: str, env: dict[str, str]) -> Path:
    venv = tmp / "venv"
    run([sys.executable, "-m", "venv", str(venv)], cwd=tmp, env=env, what="making the virtualenv")
    bindir = venv / ("Scripts" if os.name == "nt" else "bin")
    python = bindir / ("python.exe" if os.name == "nt" else "python")
    install = [str(python), "-m", "pip", "install", "--quiet", f"poisson-graph=={version}"]
    wheels = os.environ.get(WHEELS_VARIABLE)
    if wheels:
        install += ["--no-index", "--find-links", wheels]
    run(install, cwd=tmp, env=env, what=f"installing poisson-graph=={version}")
    graph = bindir / ("poisson-graph.exe" if os.name == "nt" else "poisson-graph")
    printed = run([str(graph), "--version"], cwd=tmp, env=env, what="poisson-graph --version").stdout
    wanted = f"poisson-graph {version}\n"
    if printed.decode(errors="replace") != wanted:
        raise Refused(f"the installed poisson-graph --version printed {printed.decode(errors='replace').strip()!r}, "
                      f"not {wanted.strip()!r}: source.json pins poisson-graph {version}")
    return graph


def clone_pinned(tmp: Path, name: str, source: dict[str, Any], env: dict[str, str]) -> Path:
    mirrors = os.environ.get(MIRRORS_VARIABLE)
    url = str(Path(mirrors) / name) if mirrors else source["repo"]
    commit = source["commit"]
    clone = tmp / "clone"
    run(["git", "init", "-q", str(clone)], cwd=tmp, env=env, what="git init")
    git(clone, "remote", "add", "origin", url, env=env)
    if mirrors:
        git(clone, "fetch", "-q", "origin", env=env)
    else:
        git(clone, "fetch", "-q", "--depth", "1", "origin", commit, env=env)
    git(clone, "checkout", "-q", "--detach", commit, env=env)
    if git(clone, "rev-parse", "HEAD", env=env) != commit:
        raise Refused(f"{name}: the clone is not at {commit}")
    # The remote's default branch is read as the pinned commit, so the pull-request ask's base,
    # which Graph reads from origin/main, stays put when the remote's main moves.
    git(clone, "update-ref", "refs/remotes/origin/main", commit, env=env)
    git(clone, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main", env=env)
    return clone


def ask(graph: Path, command: str, clone: Path, env: dict[str, str]) -> bytes:
    done = subprocess.run([str(graph), *shlex.split(command)[1:]], cwd=clone, env=env, capture_output=True,
                          timeout=TIMEOUT)
    if done.returncode != 0:
        raise Refused(f"`{command}` exited {done.returncode}: {done.stderr.decode(errors='replace').strip()[-2000:]}")
    return done.stdout


def commit_change(clone: Path, change: dict[str, Any], commit: str, env: dict[str, str]) -> None:
    """The change, committed on its branch so its id is the same on every machine: a fixed author,
    committer, both dates and message, no signature and no trailer."""
    name, email = IDENTITY
    fixed = dict(env, GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL=email, GIT_AUTHOR_DATE=COMMIT_DATE,
                 GIT_COMMITTER_NAME=name, GIT_COMMITTER_EMAIL=email, GIT_COMMITTER_DATE=COMMIT_DATE)
    git(clone, "checkout", "-q", "-b", change["branch"], env=fixed)
    git(clone, "-c", "commit.gpgsign=false", "commit", "-q", "-a", "--no-verify", "-m", change["message"], env=fixed)
    git(clone, "checkout", "-q", "--detach", commit, env=fixed)


def answers(folder: Path, source: dict[str, Any]) -> dict[str, bytes]:
    """Every ask's standard output, by export, worked out in a temporary folder that is removed
    before this returns."""
    tmp = Path(tempfile.mkdtemp(prefix="graph-examples-"))
    try:
        env = environment(tmp)
        graph = install_graph(tmp, source["graph"], env)
        clone = clone_pinned(tmp, folder.name, source, env)
        if (folder / "poisson.toml").is_file():
            shutil.copyfile(folder / "poisson.toml", clone / "poisson.toml")
        change = source.get("change")
        pull_request = f"poisson-graph downstream --pr --head {change['branch']}" if change else None
        out: dict[str, bytes] = {}
        for item in source["asks"]:
            if item["command"] not in (WORKING_TREE, pull_request):
                out[item["export"]] = ask(graph, item["command"], clone, env)
        if change:
            patch = tmp / "change.patch"
            shutil.copyfile(folder / change["patch"], patch)
            git(clone, "apply", str(patch), env=env)
            tree = next(i for i in source["asks"] if i["command"] == WORKING_TREE)
            out[tree["export"]] = ask(graph, WORKING_TREE, clone, env)
            commit_change(clone, change, source["commit"], env)
            pr = next(i for i in source["asks"] if i["command"] == pull_request)
            out[pr["export"]] = ask(graph, pull_request, clone, env)
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ----------------------------------------------------------------------------------------------
# Checking what Graph said, and writing or comparing


def parts_hold(name: str, source: dict[str, Any], out: dict[str, bytes]) -> None:
    """The part asks are exactly one per name a part of the map carries."""
    asked = {}
    for item in source["asks"]:
        match = re.fullmatch(r"exports/part/([^/]+)\.json", item["export"])
        if match:
            asked[match.group(1)] = item["export"]
    documents = {}
    for export, data in out.items():
        try:
            documents[export] = json.loads(data)
        except json.JSONDecodeError:
            raise Refused(f"{name}: {export}: Graph printed no JSON document") from None
    if not asked:
        raise Refused(f"{name}: source.json names no part ask")
    first = documents[next(iter(asked.values()))]
    parts = sorted({node["name"] for node in first["map"]["nodes"] if node["kind"] != "scenario"})
    missing = sorted(set(parts) - set(asked))
    extra = sorted(set(asked) - set(parts))
    if missing or extra:
        said = []
        if missing:
            said.append(f"the map's parts {', '.join(missing)} have no part ask")
        if extra:
            said.append(f"the part asks {', '.join(extra)} are for no part of the map")
        raise Refused(f"{name}: source.json's part asks are not the map's parts: {'; '.join(said)}")
    maps = {documents[export].get("map", {}).get("id") for export in asked.values()}
    if len(maps) != 1:
        raise Refused(f"{name}: the part answers carry more than one map: {sorted(map(str, maps))}")


def manifest_bytes(source: dict[str, Any], out: dict[str, bytes]) -> bytes:
    entries = []
    for item in source["asks"]:
        data = out[item["export"]]
        entries.append({"export": item["export"], "command": item["command"], "exit": 0,
                        "sha256": hashlib.sha256(data).hexdigest(), "id": json.loads(data)["id"]})
    return (json.dumps({"graph": source["graph"], "exports": entries}, indent=2) + "\n").encode()


def first_difference(want: Any, have: Any, path: tuple[str, ...] = ()) -> tuple[str, ...] | None:
    """The first key path at which two JSON values differ, keys taken in the expected value's order."""
    if isinstance(want, dict) and isinstance(have, dict):
        for key in list(want) + [k for k in have if k not in want]:
            if key not in want or key not in have:
                return path + (str(key),)
            found = first_difference(want[key], have[key], path + (str(key),))
            if found is not None:
                return found
        return None
    if isinstance(want, list) and isinstance(have, list):
        for index in range(max(len(want), len(have))):
            if index >= len(want) or index >= len(have):
                return path + (str(index),)
            found = first_difference(want[index], have[index], path + (str(index),))
            if found is not None:
                return found
        return None
    return None if want == have and type(want) is type(have) else path


def describe(want: bytes, have: bytes) -> str:
    try:
        wanted, had = json.loads(want), json.loads(have)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return "the stored file is not a JSON document"
    path = first_difference(wanted, had)
    if path is None:
        return "the same JSON, other bytes (spacing or the final newline)"
    return f"first differing key path: {'.'.join(path) if path else '(the whole document)'}"


def write(folder: Path, files: dict[str, bytes]) -> None:
    for export in stored_exports(folder):
        if export not in files:
            (folder / export).unlink()
    for export, data in files.items():
        path = folder / export
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.is_file() or path.read_bytes() != data:
            path.write_bytes(data)
    root = folder / "exports"
    for sub in sorted((p for p in root.rglob("*") if p.is_dir()), reverse=True):
        if not any(sub.iterdir()):
            sub.rmdir()


def compare(folder: Path, source: dict[str, Any], files: dict[str, bytes]) -> list[str]:
    commands = {item["export"]: item["command"] for item in source["asks"]}
    commands["manifest.json"] = "the manifest"
    lines = []
    for export, data in files.items():
        path = folder / export
        if not path.is_file():
            lines.append(f"{folder.name}: {export} ({commands[export]}): no stored file")
        elif path.read_bytes() != data:
            lines.append(f"{folder.name}: {export} ({commands[export]}) differs: {describe(data, path.read_bytes())}")
    for export in stored_exports(folder):
        if export not in files:
            lines.append(f"{folder.name}: {export}: a stored file no ask writes")
    return lines


def one(folder: Path, check: bool) -> int:
    source = load_source(folder)
    out = answers(folder, source)
    parts_hold(folder.name, source, out)
    files = dict(out)
    files["manifest.json"] = manifest_bytes(source, out)
    if check:
        lines = compare(folder, source, files)
        for line in lines:
            print(line)
        if not lines:
            print(f"{folder.name}: {len(out)} exports and the manifest match")
        return 1 if lines else 0
    write(folder, files)
    print(f"{folder.name}: wrote {len(out)} exports and manifest.json")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Regenerate, or check, the stored Graph exports.")
    parser.add_argument("example", nargs="?", help="the example's folder name, such as airline")
    parser.add_argument("--all", action="store_true", help="every folder here that holds a source.json")
    parser.add_argument("--check", action="store_true", help="write nothing; exit 1 on any difference")
    args = parser.parse_args(argv)
    if bool(args.example) == args.all:
        parser.error("name one example, or pass --all")
    if args.all:
        folders = sorted(p.parent for p in HERE.glob("*/source.json"))
        if not folders:
            print("no example here holds a source.json", file=sys.stderr)
            return 2
    else:
        folder = HERE / args.example
        if args.example in (".", "..") or "/" in args.example or not (folder / "source.json").is_file():
            print(f"{args.example}: no example of that name here", file=sys.stderr)
            return 2
        folders = [folder]
    worst = 0
    for folder in folders:
        try:
            status = one(folder, args.check)
        except Refused as error:
            print(f"refused: {error}", file=sys.stderr)
            status = 2
        except subprocess.TimeoutExpired as error:
            print(f"refused: {folder.name}: {' '.join(map(str, error.cmd))[:200]} took longer than {TIMEOUT} s",
                  file=sys.stderr)
            status = 2
        worst = max(worst, status)
    return worst


if __name__ == "__main__":
    sys.exit(main())
