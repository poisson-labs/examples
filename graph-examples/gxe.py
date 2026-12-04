"""What the graph-examples checks share: the pins, the files' shapes, and the synthetic lane.

The checks hold `regenerate.py` and the stored examples to invariants GXE.1 to GXE.7 of
"Site — Spec Graph Examples" (section 11), and to section 6, which says where everything lives and
what the regenerate command does. README.md, "Checks", lists what each file checks and the
contract the checks read: the shape of `source.json` and `manifest.json`, and the two variables
that let the command run with no network.

The synthetic lane builds a made-up system in a temporary folder, serves it to `regenerate.py` as
a local mirror, and serves Graph to it as a local wheel. Nothing it makes is an example: it is
labelled synthetic, lives in the test's temporary folder, and is removed with it.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REGENERATE = HERE / "regenerate.py"
FIXTURE = HERE / "fixtures" / "synthetic"

#: The examples the folder holds, A and B of the spec (section 3).
AIRLINE = "airline"
SHOP = "astronomy-shop"
EXAMPLES = (AIRLINE, SHOP)

#: What each example is pinned to. A: the fork at the commit `airline-fork-checks/source.json`
#: names. B: the OpenTelemetry demo at its newest release tag on 2026-12-04, 3.1.0 (a lightweight
#: tag, released 2026-09-18), read from GitHub by the session that wrote these checks.
GRAPH_VERSION = "0.1.0"
PINS: dict[str, dict[str, str]] = {
    AIRLINE: {"repo": "https://github.com/poisson-labs/openai-cs-agents-demo",
              "commit": "6168f1b439245bbadff74ce1344945372b33b71f", "licence": "MIT"},
    SHOP: {"repo": "https://github.com/open-telemetry/opentelemetry-demo",
           "commit": "dedc0178918e260823323b8d95005a8cb924b007", "tag": "3.1.0", "licence": "Apache-2.0"},
}

#: A's change: the Keyless Demo's planted change (spec 3.1), and how the command commits it (6.3 step 4).
PLANTED_CHANGE_SHA256 = "c707591391703df8d1449fff1ce23ee953bee52adccf3cb410d98c8461c9896e"
BRANCH = "refunds-pays-any-complaint"
MESSAGE = "Refunds agent pays on any complaint"
IDENTITY = ("Poisson Labs Examples", "examples@poissonlabs.ai")
COMMIT_DATE = "2026-12-04T00:00:00Z"
WORKING_TREE = "poisson-graph downstream --working-tree"
PULL_REQUEST = f"poisson-graph downstream --pr --head {BRANCH}"
PART_EXPORTS = {"working-tree": "exports/working-tree.json", "pull-request": "exports/pull-request.json"}

#: The two variables that let the command run with no network (README.md, "Checks").
WHEELS_VARIABLE = "GRAPH_EXAMPLES_WHEELS"
MIRRORS_VARIABLE = "GRAPH_EXAMPLES_MIRRORS"

#: Markers planted in the environment the command is given. None may reach a file it writes.
PLANTED = {
    "GXE_PLANTED_API_KEY": "gxe-planted-key-7f3a91c2",
    "GXE_PLANTED_TOKEN": "gxe-planted-token-0b84d6e5",
    "GXE_PLANTED_SECRET": "gxe-planted-secret-c4e2a7f9",
}
SECRET_WORDS = ("KEY", "TOKEN", "SECRET")

#: The flags the command never passes (6.3): the outputs are what a reader gets typing the commands.
NEVER_PASSED = ("--as-of", "--layer", "--no-layer", "--environment", "--setup", "--map", "--repo", "--min-runs",
                "--core-changed-at", "--here")

SYNTHETIC = "synthetic"
SYNTHETIC_OURS = "synthetic-ours"
SYNTHETIC_REPO = "https://github.com/poisson-labs/graph-examples-synthetic"
SYNTHETIC_SYSTEM = "synthetic-shop"
SYNTHETIC_PATH_ASK = f"poisson-graph downstream --path {SYNTHETIC_SYSTEM}:catalog/prompt.md"
#: A person and a time that are not the command's, for the commits that build the synthetic mirror.
FIXTURE_IDENTITY = ("Synthetic Fixture", "fixture@example.invalid")
FIXTURE_DATE = "2026-01-01T00:00:00Z"

TIMEOUT = 900


# ----------------------------------------------------------------------------------------------
# The stored folder


def need_regenerate(graph_examples: Path = HERE) -> Path:
    path = graph_examples / "regenerate.py"
    assert path.is_file(), (f"graph-examples/regenerate.py is not written yet ({path}); the Examples Graph Build B "
                            "session writes it (spec 6.3)")
    return path


def example_dir(name: str, graph_examples: Path = HERE) -> Path:
    path = graph_examples / name
    assert path.is_dir(), (f"graph-examples/{name}/ is not written yet ({path}); the Examples Graph Build B session "
                           "writes it (spec 6.2)")
    return path


def load_json(path: Path) -> Any:
    assert path.is_file(), f"{path} is missing"
    return json.loads(path.read_text(encoding="utf-8"))


def _known(folder: Path) -> None:
    """A stored example's folder is checked to be there before anything in it is read."""
    if folder.parent == HERE and folder.name in EXAMPLES:
        example_dir(folder.name)


def source_of(folder: Path) -> dict[str, Any]:
    _known(folder)
    source = load_json(folder / "source.json")
    assert isinstance(source, dict), f"{folder}/source.json is not an object"
    return source


def manifest_of(folder: Path) -> dict[str, Any]:
    manifest = load_json(folder / "manifest.json")
    assert isinstance(manifest, dict), f"{folder}/manifest.json is not an object"
    return manifest


def asks_of(source: dict[str, Any]) -> list[dict[str, str]]:
    asks = source.get("asks")
    assert isinstance(asks, list) and asks, "source.json names no asks"
    for ask in asks:
        assert isinstance(ask, dict) and set(ask) >= {"export", "command"}, f"an ask is not {{export, command}}: {ask!r}"
    return asks


def entries_of(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    entries = manifest.get("exports")
    assert isinstance(entries, list) and entries, "manifest.json lists no exports"
    return entries


def stored_exports(folder: Path) -> list[str]:
    """Every file under the example's `exports/`, as a path from the example's folder."""
    _known(folder)
    root = folder / "exports"
    return sorted(p.relative_to(folder).as_posix() for p in root.rglob("*") if p.is_file())


def part_name(export: str) -> str | None:
    match = re.fullmatch(r"exports/part/(.+)\.json", export)
    return match.group(1) if match else None


def argv_of(command: str) -> list[str]:
    words = shlex.split(command)
    assert words[:2] == ["poisson-graph", "downstream"], f"not a Graph ask: {command!r}"
    return words[1:]


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def non_scenario_names(document: dict[str, Any]) -> dict[str, set[str]]:
    """Each name a part of the map carries, with the ids of the nodes that carry it."""
    names: dict[str, set[str]] = {}
    for node in document["map"]["nodes"]:
        if node["kind"] != "scenario":
            names.setdefault(node["name"], set()).add(node["id"])
    return names


def first_line_only(data: bytes) -> bool:
    return data.endswith(b"\n") and data.count(b"\n") == 1


# ----------------------------------------------------------------------------------------------
# Running the command


def clean_environment(**extra: str) -> dict[str, str]:
    """The caller's environment without any variable that could hold a credential, plus `extra`.

    The checks read no key: such variables are dropped by name, and their values are never read.
    """
    env = {k: v for k, v in os.environ.items() if not any(w in k.upper() for w in SECRET_WORDS)}
    env.pop("PYTHONPATH", None)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env.update(extra)
    return env


def regenerate(root: Path, *args: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """`python3 graph-examples/regenerate.py ARGS`, typed from `root`, as README.md writes it."""
    need_regenerate(root / "graph-examples")
    return subprocess.run([sys.executable, "graph-examples/regenerate.py", *args], cwd=root, env=env,
                          capture_output=True, text=True, timeout=TIMEOUT)


def said(done: subprocess.CompletedProcess[str]) -> str:
    return f"exit {done.returncode}\n[stdout]\n{done.stdout}\n[stderr]\n{done.stderr}"


def copy_command_files(graph_examples: Path, into: Path) -> Path:
    """The folder's own files (the command and anything beside it), without any example."""
    target = into / "graph-examples"
    target.mkdir(parents=True)
    for item in graph_examples.iterdir():
        if item.is_file():
            shutil.copy2(item, target / item.name)
    return target


def copy_tree(graph_examples: Path, into: Path) -> Path:
    target = into / "graph-examples"
    shutil.copytree(graph_examples, target, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    return target


def snapshot(*roots: Path) -> dict[str, str]:
    """Every file and folder under each root, with each file's SHA-256 and modification time. Bytecode
    caches are left out."""
    seen: dict[str, str] = {}
    for root in roots:
        if not root.exists():
            continue
        for path in sorted(root.rglob("*")):
            if "__pycache__" in path.parts:
                continue
            key = str(path)
            if path.is_dir() and not path.is_symlink():
                seen[key] = "dir"
            elif path.is_file():
                # The time as well as the bytes: a file rewritten with the same bytes was still written.
                seen[key] = f"{sha256_hex(path.read_bytes())} {path.stat().st_mtime_ns}"
            else:
                seen[key] = "other"
    return seen


def changed_paths(before: dict[str, str], after: dict[str, str]) -> list[str]:
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


# ----------------------------------------------------------------------------------------------
# Graph as a local wheel


def _record_hash(data: bytes) -> str:
    return "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()


def _write_wheel(out_dir: Path, version: str, files: dict[str, bytes], meta: bytes, entry: str) -> Path:
    info = f"poisson_graph-{version}.dist-info"
    files = dict(files)
    files[f"{info}/METADATA"] = meta
    files[f"{info}/WHEEL"] = b"Wheel-Version: 1.0\nGenerator: graph-examples checks\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    files[f"{info}/entry_points.txt"] = f"[console_scripts]\npoisson-graph = {entry}\n".encode()
    record = [f"{name},{_record_hash(data)},{len(data)}" for name, data in sorted(files.items())]
    record.append(f"{info}/RECORD,,")
    files[f"{info}/RECORD"] = ("\n".join(record) + "\n").encode()
    out_dir.mkdir(parents=True, exist_ok=True)
    wheel = out_dir / f"poisson_graph-{version}-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            archive.writestr(zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0)), data)
    return wheel


def installed_graph_version() -> str:
    try:
        return metadata.version("poisson-graph")
    except metadata.PackageNotFoundError:
        raise AssertionError("poisson-graph is not installed where the checks run: "
                             f"pip install poisson-graph=={GRAPH_VERSION} (README.md, \"Checks\")") from None


def spy_wheel(out_dir: Path, log: Path) -> Path:
    """The installed Graph, repacked as a wheel whose command first appends one line to `log`.

    The line holds the arguments, the folder it ran in, its HOME and the names (never the values) of
    any variable whose name holds KEY, TOKEN or SECRET. Then Graph's own `main` runs, unchanged.
    """
    dist = metadata.distribution("poisson-graph")
    files: dict[str, bytes] = {}
    for item in dist.files or ():
        name = item.as_posix()
        if name.startswith("poisson_graph/") and "__pycache__" not in name:
            files[name] = Path(str(dist.locate_file(item))).read_bytes()
        elif ".dist-info/licenses/" in name:
            files[name] = Path(str(dist.locate_file(item))).read_bytes()
    assert "poisson_graph/cli.py" in files, "the installed poisson-graph holds no poisson_graph/cli.py"
    files["gxe_spy.py"] = f'''"""The graph-examples checks' spy: logs one line, then runs Graph unchanged."""
import json
import os
import sys

LOG = {str(log)!r}


def main():
    names = sorted(k for k in os.environ if any(w in k.upper() for w in {SECRET_WORDS!r}))
    with open(LOG, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({{"argv": sys.argv[1:], "cwd": os.getcwd(), "home": os.environ.get("HOME"),
                                 "secret_names": names}}) + "\\n")
    from poisson_graph.cli import main as graph_main
    return graph_main()
'''.encode()
    meta = (dist.read_text("METADATA") or "").encode()
    assert meta, "the installed poisson-graph has no METADATA"
    return _write_wheel(out_dir, dist.version, files, meta, "gxe_spy:main")


def stub_wheel(out_dir: Path, version: str, prints: str, log: Path) -> Path:
    """A wheel named poisson-graph at `version` that is not Graph: its `--version` prints `prints`,
    and any other call logs itself and prints an empty document."""
    files = {"gxe_stub.py": f'''"""The graph-examples checks' stub: not Graph."""
import json
import sys

LOG = {str(log)!r}


def main():
    with open(LOG, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({{"argv": sys.argv[1:]}}) + "\\n")
    if sys.argv[1:2] == ["--version"]:
        sys.stdout.write({prints!r})
        return 0
    sys.stdout.write("{{}}\\n")
    return 0
'''.encode()}
    meta = f"Metadata-Version: 2.1\nName: poisson-graph\nVersion: {version}\n".encode()
    return _write_wheel(out_dir, version, files, meta, "gxe_stub:main")


def path_stub(folder: Path, prints: str, log: Path) -> Path:
    """A `poisson-graph` for the caller's PATH, printing `prints` for `--version`, logging every call."""
    folder.mkdir(parents=True, exist_ok=True)
    stub = folder / "poisson-graph"
    stub.write_text(f"#!/bin/sh\necho \"$*\" >> '{log}'\nif [ \"$1\" = --version ]; then printf '%s' '{prints}'; "
                    "exit 0; fi\necho '{}'\n", encoding="utf-8")
    stub.chmod(0o755)
    return folder


def spy_lines(log: Path) -> list[dict[str, Any]]:
    if not log.exists():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]


# ----------------------------------------------------------------------------------------------
# The synthetic system


def git(repo: Path, *args: str, env: dict[str, str] | None = None) -> str:
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env)
    assert done.returncode == 0, f"git {' '.join(args)}: {done.stderr.strip()}"
    return done.stdout


def git_env(identity: tuple[str, str], date: str) -> dict[str, str]:
    env = clean_environment(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    env.update(GIT_AUTHOR_NAME=identity[0], GIT_AUTHOR_EMAIL=identity[1], GIT_AUTHOR_DATE=date,
               GIT_COMMITTER_NAME=identity[0], GIT_COMMITTER_EMAIL=identity[1], GIT_COMMITTER_DATE=date)
    return env


def setup_text() -> str:
    return (FIXTURE / "setup.toml").read_text(encoding="utf-8")


def our_setup_text(repo: str, commit: str) -> str:
    """The synthetic setup file as one we wrote for a repo we do not own: it says so first (GXE.7)."""
    return (f"# Written by Poisson Labs for {SYNTHETIC_SYSTEM} at {repo.removeprefix('https://github.com/')} {commit}.\n"
            "# It is not part of that project. Synthetic: made up for the graph-examples checks.\n\n" + setup_text())


@dataclass
class Mirror:
    path: Path
    commit: str      # the pinned commit
    tip: str         # main's tip, one commit past the pin


def make_mirror(mirrors: Path, name: str, *, with_setup: bool) -> Mirror:
    """A local repository standing in for the example's remote. Main has moved one commit past the
    pinned commit, as a real remote's main moves after an example is pinned."""
    repo = mirrors / name
    shutil.copytree(FIXTURE / "repo", repo)
    if with_setup:
        (repo / "poisson.toml").write_text(
            "# Synthetic: a made-up shop for the graph-examples checks.\n\n" + setup_text(), encoding="utf-8")
    env = git_env(FIXTURE_IDENTITY, FIXTURE_DATE)
    git(repo, "init", "-q", "-b", "main", env=env)
    git(repo, "add", "-A", env=env)
    git(repo, "commit", "-q", "-m", "A made-up shop", env=env)
    commit = git(repo, "rev-parse", "HEAD").strip()
    with (repo / "orders" / "main.py").open("a", encoding="utf-8") as handle:
        handle.write("# a later change on main, after the pin\n")
    git(repo, "commit", "-q", "-a", "-m", "A later change on main", env=env)
    tip = git(repo, "rev-parse", "HEAD").strip()
    return Mirror(repo, commit, tip)


def synthetic_parts() -> list[str]:
    return ["catalog", "get_item", "list_items", "orders", "payments", "place_order", SYNTHETIC_SYSTEM]


def write_synthetic_example(graph_examples: Path, name: str, mirror: Mirror, *, ours: bool) -> Path:
    """The example's own files, as Build B writes them for A (setup in the repo, a change) or for B
    (setup written by us, no change). The command writes `exports/` and `manifest.json`."""
    folder = graph_examples / name
    folder.mkdir()
    asks = [{"export": f"exports/part/{part}.json", "command": f"poisson-graph downstream {part}"}
            for part in synthetic_parts()]
    asks.append({"export": "exports/path/catalog-prompt.json", "command": SYNTHETIC_PATH_ASK})
    source: dict[str, Any] = {"repo": SYNTHETIC_REPO, "commit": mirror.commit, "licence": "MIT",
                              "graph": installed_graph_version()}
    if ours:
        (folder / "poisson.toml").write_text(our_setup_text(SYNTHETIC_REPO, mirror.commit), encoding="utf-8")
    else:
        patch = (FIXTURE / "change.patch").read_bytes()
        (folder / "change.patch").write_bytes(patch)
        source["change"] = {"patch": "change.patch", "sha256": sha256_hex(patch), "branch": BRANCH, "message": MESSAGE}
        asks.append({"export": PART_EXPORTS["working-tree"], "command": WORKING_TREE})
        asks.append({"export": PART_EXPORTS["pull-request"], "command": PULL_REQUEST})
    source["asks"] = asks
    (folder / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf-8")
    return folder


# ----------------------------------------------------------------------------------------------
# What Graph prints, worked out by the checks themselves


def graph(argv: list[str], cwd: Path, home: Path) -> subprocess.CompletedProcess[bytes]:
    """The installed Graph, run by the checks (never by the command under test)."""
    code = "import sys\nfrom poisson_graph.cli import main\nsys.exit(main())"
    env = clean_environment(HOME=str(home), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    return subprocess.run([sys.executable, "-c", code, *argv], cwd=cwd, env=env, capture_output=True, timeout=TIMEOUT)


def clone_at(url: str, commit: str, into: Path, *, shallow: bool) -> Path:
    env = clean_environment(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    into.parent.mkdir(parents=True, exist_ok=True)
    git(into.parent, "init", "-q", into.name, env=env)
    git(into, "remote", "add", "origin", url, env=env)
    if shallow:
        git(into, "fetch", "-q", "--depth", "1", "origin", commit, env=env)
    else:
        git(into, "fetch", "-q", "origin", env=env)
    git(into, "checkout", "-q", "--detach", commit, env=env)
    # The remote's default branch is read as the pinned commit (README.md, "Checks", the base).
    git(into, "update-ref", "refs/remotes/origin/main", commit, env=env)
    git(into, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main", env=env)
    return into


def commit_change(clone: Path, patch: bytes, *, sign_off: bool) -> str:
    """The change committed as 6.3 step 4 says, with or without a Signed-off-by line. Returns the head."""
    env = git_env(IDENTITY, COMMIT_DATE)
    env.update(GIT_CONFIG_PARAMETERS="'commit.gpgsign'='false'")
    git(clone, "checkout", "-q", "-b", BRANCH, env=env)
    (clone / ".gxe.patch").write_bytes(patch)
    git(clone, "apply", ".gxe.patch", env=env)
    (clone / ".gxe.patch").unlink()
    git(clone, "commit", "-q", "-a", "-m", MESSAGE, *(["--signoff"] if sign_off else []), env=env)
    head = git(clone, "rev-parse", "HEAD").strip()
    return head


def expected_outputs(folder: Path, url: str, work: Path) -> dict[str, set[bytes]]:
    """For each ask of the example, what Graph prints, worked out here: in a clone at the pinned
    commit, with the example's setup file copied in when it has one, the change applied for the
    working-tree ask and committed for the pull-request ask. The pull-request ask is worked out
    with and without a Signed-off-by line (README.md, yes/no on "signing off")."""
    source = source_of(folder)
    commit = source["commit"]
    shallow = not url.startswith("/") and not url.startswith("file:")
    out: dict[str, set[bytes]] = {}
    home = work / "home"
    home.mkdir(parents=True, exist_ok=True)
    clone = clone_at(url, commit, work / "clone", shallow=shallow)
    if (folder / "poisson.toml").is_file():
        shutil.copy2(folder / "poisson.toml", clone / "poisson.toml")
    change = source.get("change")
    patch = (folder / change["patch"]).read_bytes() if change else None
    for ask in asks_of(source):
        command = ask["command"]
        if command in (WORKING_TREE, PULL_REQUEST):
            continue
        done = graph(argv_of(command), clone, home)
        assert done.returncode == 0, f"{command}: exit {done.returncode}: {done.stderr.decode(errors='replace')}"
        out[ask["export"]] = {done.stdout}
    if patch is not None:
        for sign_off in (False, True):
            side = work / f"change-{int(sign_off)}"
            side_clone = clone_at(url, commit, side, shallow=shallow)
            if (folder / "poisson.toml").is_file():
                shutil.copy2(folder / "poisson.toml", side_clone / "poisson.toml")
            (side_clone / ".gxe.patch").write_bytes(patch)
            git(side_clone, "apply", ".gxe.patch")
            (side_clone / ".gxe.patch").unlink()
            tree = graph(argv_of(WORKING_TREE), side_clone, home)
            assert tree.returncode == 0, tree.stderr.decode(errors="replace")
            out.setdefault(PART_EXPORTS["working-tree"], set()).add(tree.stdout)
            git(side_clone, "checkout", "-q", "--", ".")
            commit_change(side_clone, patch, sign_off=sign_off)
            git(side_clone, "checkout", "-q", "--detach", commit)
            pr = graph(argv_of(PULL_REQUEST), side_clone, home)
            assert pr.returncode == 0, pr.stderr.decode(errors="replace")
            out.setdefault(PART_EXPORTS["pull-request"], set()).add(pr.stdout)
    return out


def heads_expected(url: str, commit: str, patch: bytes, work: Path) -> set[str]:
    heads = set()
    for sign_off in (False, True):
        side = clone_at(url, commit, work / f"head-{int(sign_off)}", shallow=not url.startswith("/"))
        heads.add(commit_change(side, patch, sign_off=sign_off))
    return heads


# ----------------------------------------------------------------------------------------------
# What may not be written


ABSOLUTE = re.compile(r"(?<![\w.~-])/(?:Users|home|private|var|tmp|opt|root|Volumes|mnt|srv|etc)/|[A-Za-z]:\\\\|file://")
CREDENTIAL_URL = re.compile(r"[a-z][a-z0-9+.-]*://[^/\s\"'@]+@")


def private_hits(text: str, needles: dict[str, str]) -> list[str]:
    """What in `text` is an absolute path, a credential in a URL, or one of `needles` (label: text)."""
    hits = []
    for match in ABSOLUTE.finditer(text):
        hits.append(f"an absolute path at {match.start()}: {text[max(0, match.start() - 20):match.end() + 40]!r}")
    for match in CREDENTIAL_URL.finditer(text):
        hits.append(f"a URL with a user or credential: {match.group(0)!r}")
    for label, needle in needles.items():
        if needle and needle in text:
            hits.append(f"{label} ({needle!r})")
    return hits


def user_needles(home: str | None = None) -> dict[str, str]:
    """The caller's home folder and user name, as they would appear in a path or an address."""
    import getpass
    home = home or os.path.expanduser("~")
    user = getpass.getuser()
    needles = {"the home folder": home, "the home folder, resolved": os.path.realpath(home)}
    for form in (f"/{user}/", f"\\{user}\\", f"{user}@"):
        needles[f"the user name ({form})"] = form
    return needles


def first_comment(text: str) -> str:
    """The comment a file opens with: its leading `#` lines, joined into one line of words."""
    lines = []
    for line in text.splitlines():
        if not line.startswith("#"):
            break
        lines.append(line.lstrip("#").strip())
    return " ".join(" ".join(lines).split())


def repo_name(url: str) -> str:
    """`owner/name` of a GitHub address."""
    return url.removeprefix("https://github.com/").removesuffix(".git").strip("/")


def files_written(folder: Path) -> list[Path]:
    """The files the command writes and Build B writes for one example: what GXE.5 scans."""
    _known(folder)
    found = [folder / "source.json", folder / "manifest.json"]
    found += [p for p in (folder / "exports").rglob("*") if p.is_file()] if (folder / "exports").is_dir() else []
    found += [p for p in (folder / "poisson.toml", folder / "change.patch") if p.is_file()]
    return [p for p in found if p.is_file()]
