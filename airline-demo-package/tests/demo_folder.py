"""What the checks share: the folder under test, the fork's checkout, the build, and reads of each.

The folder is this one unless AIRLINE_DEMO_FOLDER names another. A check never builds in the
folder itself: it copies the folder's own files (the ones git lists, so nothing a build left
behind) into a temporary place and runs `build.py` there.
"""

from __future__ import annotations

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
import tomllib
import zipfile
from collections.abc import Callable
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[1]
FORK_RECORD = REPOSITORY / "airline-fork-checks" / "source.json"

PACKAGE = "poisson_labs_demo"
DISTRIBUTION = "poisson-labs-demo"
BUILT = f"src/{PACKAGE}"
#: The most the built wheel file may weigh, in bytes.
WHEEL_BYTE_BUDGET = 12_000_000
#: The version that holds the name on PyPI and ships nothing, and the first version that ships.
HOLDING_VERSION = "0.0.1"
FIRST_VERSION = "0.1.0"
#: The packages the airline agents run on. The wheel requires each at one exact version.
RUNTIME_PACKAGES = ("openai-agents", "openai-chatkit", "openinference-instrumentation-openai-agents")

SIDES = ("base", "change")
DEMO_KEYS = ("schema", "system", "source", "scenarios", "replicates", "sides", "change", "smoke", "recorded", "design",
             "cost_when_recorded_usd")
DEMO_SCHEMA = "poisson.demo/1"
DESIGN_KEYS = frozenset({"change", "outcome", "scenarios", "replicates", "sized_to_catch", "max_mde"})
RECORDED_KEYS = frozenset({"at", "by", "prove_version", "models", "cost_when_recorded_usd"})
PACKAGES_SCHEMA = "poisson.lab.demo_packages/1"
SMOKE_SCENARIO = "flow1_seat_change"

# The open tape format: one gzip file of JSON lines per conversation, a header and then one line
# per exchange, and a manifest.json beside the tapes of a side.
TAPE_SUFFIX = ".jsonl.gz"
HEADER_KEYS = ("config_hash", "seed", "scenario", "outcome", "t", "fingerprint")
EXCHANGE_KEYS = ("ordinal", "namespace", "key", "occurrence", "method", "path", "request_body", "status", "content_type",
                 "response_body", "usage", "cost_usd")
SIDE_MANIFEST_KEYS = ("app", "fork_repo", "fork_commit", "patches_sha256", "wrapper_version", "harness_version", "model",
                      "model_map", "user_model", "prices_version", "price_row", "prove_run_ids", "run_salt", "run",
                      "pinned_date", "template_constants", "created_at", "tapes")
NAMESPACES = ("agent", "user", "judge", "tool")
#: What a recorded process holds in place of a key. It is never on a tape.
PLACEHOLDER = "poisson-labs-no-key"

KEY_SHAPES = (
    re.compile(rb"sk-(?:ant-|proj-)?[A-Za-z0-9_-]{16,}"), re.compile(rb"AKIA[0-9A-Z]{16}"), re.compile(rb"AIza[0-9A-Za-z_-]{30,}"),
    re.compile(rb"gsk_[A-Za-z0-9]{20,}"), re.compile(rb"xai-[A-Za-z0-9]{20,}"), re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
)
# Each shape is written so that this file's own text is not shaped like it.
MACHINE_PATHS = (re.compile(rb"/(?:Users|home)/[^/\s\"']+/"), re.compile(rb"/private/(?:var|tmp)/"), re.compile(rb"/var" rb"/folders/"),
                 re.compile(rb"[A-Za-z]:\\\\?Users\\"), re.compile(rb"(?<![\w.])/tmp" rb"/[^\s\"']+"))
HEADER_NAMES = (b"authorization", b"x-api-key", b"api-key", b"cookie", b"set-cookie", b"proxy-authorization", b"x-goog-api-key")
KEY_FILES = re.compile(r"(^|/)(\.env(\..*)?|.*\.pem|.*\.key|.*\.p12|.*\.pfx|id_(rsa|dsa|ecdsa|ed25519)|credentials(\.json)?|\.netrc|\.npmrc|\.pypirc)$")
SCRIPT_SUFFIXES = (".sh", ".bash", ".zsh", ".command", ".bat", ".cmd", ".ps1", ".exe")
#: Words that say how a comparison came out. The manifest states a design and holds no result.
VERDICT_WORDS = ("worse", "safer", "better", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed")
RESULT_KEYS = re.compile(r"verdict|resolved_count|n_resolved|outcome_counts|counts|rate|mde|limit|detect|p_value|q_value|n_worse|n_safer")
MONEY = re.compile(r"(0|[1-9][0-9]*)(\.[0-9]+)?")


# ---------------------------------------------------------------- where things are

def folder() -> Path:
    """The folder under test: this one, or the one AIRLINE_DEMO_FOLDER names for a trial build."""
    given = os.environ.get("AIRLINE_DEMO_FOLDER", "").strip()
    path = Path(given).expanduser().resolve() if given else HERE.parent
    assert path.is_dir(), f"AIRLINE_DEMO_FOLDER is not a folder: {path}"
    return path


def fork() -> Path:
    given = os.environ.get("AIRLINE_FORK", "").strip()
    assert given, "set AIRLINE_FORK to a checkout of the fork, at the commit source.json names"
    path = Path(given).expanduser().resolve()
    assert (path / ".git").exists(), f"AIRLINE_FORK is not a git checkout: {path}"
    return path


def named_wheel() -> Path:
    given = os.environ.get("AIRLINE_DEMO_WHEEL", "").strip()
    assert given, "set AIRLINE_DEMO_WHEEL to the built wheel of poisson-labs-demo"
    path = Path(given).expanduser().resolve()
    assert path.is_file() and path.suffix == ".whl", f"AIRLINE_DEMO_WHEEL is not a wheel file: {path}"
    return path


# ---------------------------------------------------------------- git

def git(repo: Path, *args: str, check: bool = True, env: dict[str, str] | None = None) -> str:
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, errors="replace",
                          env={**os.environ, **(env or {})})
    if check:
        assert done.returncode == 0, f"git {' '.join(args)}: {done.stderr.strip()}"
    return done.stdout


def git_bytes(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True).stdout


def in_git(path: Path) -> bool:
    return subprocess.run(["git", "-C", str(path), "rev-parse", "--is-inside-work-tree"], capture_output=True).returncode == 0


def tracked(root: Path) -> list[str]:
    """The folder's files as git has them, relative to the folder: none that a build wrote."""
    assert in_git(root), f"{root} is not inside a git repository, so its own files cannot be told from a build's"
    listed = git(root, "ls-files", "-z", "--", ".").split("\0")
    return sorted(name for name in listed if name and (root / name).is_file())


def own_files(root: Path) -> list[str]:
    """The folder's tracked files, and the ones it holds that git neither tracks nor ignores."""
    more = git(root, "ls-files", "-z", "--others", "--exclude-standard", "--", ".").split("\0")
    return sorted({*tracked(root), *(name for name in more if name and (root / name).is_file())})


def archive(repo: Path, commit: str) -> dict[str, tuple[int, bytes]]:
    """Every file of a commit, read from git's objects: `{path: (mode, bytes)}`."""
    held: dict[str, tuple[int, bytes]] = {}
    with tarfile.open(fileobj=BytesIO(git_bytes(repo, "archive", "--format=tar", commit))) as tar:
        for member in tar.getmembers():
            if member.isfile():
                # git knows two modes for a file: one that can be executed and one that cannot
                held[member.name] = (0o755 if member.mode & 0o111 else 0o644, tar.extractfile(member).read())      # type: ignore[union-attr]
    return held


def tree_kinds(repo: Path, commit: str) -> dict[str, str]:
    """`{path: git's mode}` for every entry of a commit's tree."""
    out = {}
    for line in git(repo, "ls-tree", "-r", commit).splitlines():
        meta, name = line.split("\t", 1)
        out[name] = meta.split()[0]
    return out


# ---------------------------------------------------------------- the folder's documents

def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, document: Any) -> None:
    path.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def source(root: Path) -> dict[str, Any]:
    return read_json(root / "source.json")


def project(root: Path) -> dict[str, Any]:
    return tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))


def patch_of(home: Path) -> Path:
    found = sorted((home / "change").glob("*.patch"))
    assert len(found) == 1, f"change/ holds the planted change as one patch file: {[p.name for p in found]}"
    return found[0]


def patch_files(patch: Path) -> list[str]:
    """The files a patch changes, from its own header lines."""
    return sorted({line[6:].strip() for line in patch.read_text(encoding="utf-8").splitlines() if line.startswith("+++ b/")})


def sha256(data: bytes | Path) -> str:
    return hashlib.sha256(data.read_bytes() if isinstance(data, Path) else data).hexdigest()


def is_money(value: Any) -> bool:
    return isinstance(value, str) and MONEY.fullmatch(value) is not None


def stands_in(root: Path) -> bool:
    """Whether the folder's tapes stand in for a recording: conversations nobody paid a model for
    cost nothing, and a recording's cost more than nothing on both sides."""
    costs = read_json(root / "recorded.json")["cost_when_recorded_usd"]
    return any(Decimal(str(costs[side])) <= 0 for side in SIDES)


def pinned(requirements: list[str]) -> dict[str, str]:
    """`{name: version}` of requirement lines, each of which must be `name==version` and no more."""
    held = {}
    for line in requirements:
        found = re.fullmatch(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*==\s*([0-9][0-9A-Za-z.!+]*)\s*", line)
        assert found, f"a requirement that is not one exact version: {line!r}"
        held[found.group(1).lower().replace("_", "-").replace(".", "-")] = found.group(2)
    return held


def version_key(text: str) -> tuple[int, ...]:
    assert re.fullmatch(r"[0-9]+(\.[0-9]+)*", text), f"a version that is not plain numbers: {text!r}"
    return tuple(int(part) for part in text.split("."))


# ---------------------------------------------------------------- tapes

def read_tape(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    lines = [json.loads(line) for line in gzip.decompress(path.read_bytes()).decode("utf-8").splitlines() if line.strip()]
    return lines[0], lines[1:]


def write_tape(path: Path, header: dict[str, Any], exchanges: list[dict[str, Any]]) -> None:
    text = "".join(json.dumps(line) + "\n" for line in (header, *exchanges))
    path.write_bytes(gzip.compress(text.encode("utf-8"), mtime=0))


def tapes_in(side: Path) -> list[Path]:
    return sorted(p for p in side.glob(f"*{TAPE_SUFFIX}") if p.is_file()) if side.is_dir() else []


def body(exchange: dict[str, Any], which: str) -> bytes:
    return base64.b64decode(exchange[which] or "")


def tape_text(path: Path) -> bytes:
    """Every byte a tape holds: its lines, and both bodies of every exchange decoded beside them."""
    header, exchanges = read_tape(path)
    return b"\n".join([gzip.decompress(path.read_bytes()), *(body(e, which) for e in exchanges for which in ("request_body", "response_body"))])


def side_cost(side: Path) -> Decimal:
    return sum((Decimal(str(e["cost_usd"])) for tape in tapes_in(side) for e in read_tape(tape)[1] if e["cost_usd"] is not None), Decimal(0))


def seal_again(side: Path) -> None:
    """Rewrite a side's manifest to list the tapes as they now are, as sealing would. A check that
    edits a tape does this so that the edit is the one thing wrong with the folder."""
    manifest = read_json(side / "manifest.json")
    manifest["tapes"] = [{"file": p.name, "sha256": sha256(p), "bytes": p.stat().st_size} for p in tapes_in(side)]
    write_json(side / "manifest.json", manifest)


def edit_tape(side: Path, change: Callable[[dict[str, Any], list[dict[str, Any]]], None], which: int = 0) -> Path:
    """Change one tape of a side in place, and seal the side again."""
    tape = tapes_in(side)[which]
    header, exchanges = read_tape(tape)
    change(header, exchanges)
    write_tape(tape, header, exchanges)
    seal_again(side)
    return tape


# ---------------------------------------------------------------- the agents' turns

def asks_for_a_verdict(exchange: dict[str, Any]) -> bool:
    """Whether a request of the agents is a guardrail agent's: it asks for an answer in a JSON schema."""
    wanted = json.loads(body(exchange, "request_body")).get("response_format")
    return isinstance(wanted, dict) and wanted.get("type") == "json_schema"


def asks_for_a_tool(exchange: dict[str, Any]) -> bool:
    """Whether the agents' model answered by asking for a tool or a handoff, so its turn went on."""
    choices = json.loads(body(exchange, "response_body")).get("choices") or []
    return bool(choices) and all((choice.get("message") or {}).get("tool_calls") for choice in choices)


def closed_a_turn(exchanges: list[dict[str, Any]]) -> bool:
    """Whether the agents finished a turn: one of the six agents answered the customer in words,
    asking for no tool. The simulated customer's model is asked only after that, since the
    customer's first line is the scenario's own and no model writes it."""
    return any(not asks_for_a_tool(e) for e in exchanges if e["namespace"] == "agent" and not asks_for_a_verdict(e))


def tape_where(side: Path, wanted: Callable[[list[dict[str, Any]]], bool]) -> int:
    """The place, among a side's tapes in name order, of the first whose exchanges are `wanted`."""
    for which, tape in enumerate(tapes_in(side)):
        if wanted(read_tape(tape)[1]):
            return which
    raise AssertionError(f"{side.name} holds no tape of the kind asked for")


def went_past_the_first_turn(exchanges: list[dict[str, Any]]) -> bool:
    """A conversation in which the simulated customer's model spoke, and whose agents asked for a
    tool before they first answered the customer."""
    six = [e for e in exchanges if e["namespace"] == "agent" and not asks_for_a_verdict(e)]
    return any(e["namespace"] == "user" for e in exchanges) and bool(six) and asks_for_a_tool(six[0])


def cost_again(root: Path, side: str) -> None:
    """Write the side's cost in recorded.json as what its tapes now sum to."""
    recorded = read_json(root / "recorded.json")
    total = side_cost(root / "tapes" / side)
    recorded["cost_when_recorded_usd"][side] = str(total) if total else "0"
    write_json(root / "recorded.json", recorded)


# ---------------------------------------------------------------- conversations left out

#: The recording job's own manifest, copied into the folder as it is, and the lines of the job's
#: log that say which side each conversation was recorded on and which were left out.
JOB_DEMO = "demo.json"
LEFT_OUT_LINES = "left_out.jsonl"
#: What the build writes beside demo.json: every conversation left out, with its reason.
LEFT_OUT = "left_out.json"
SIDE_STARTED = re.compile(r"Prove's sweep of the (base|change) side started\.")
LEFT_OUT_LINE = re.compile(r"A conversation of (\S+) was left out: (.+)\.")
#: A line may end by naming its conversation in brackets after the reason, with any of three parts
#: in this order: "(base side, replicate 3, seed 7)".
BRACKETS = re.compile(r"(.*\S) \(([^()]+)\)")
BRACKET_PARTS = (re.compile(r"(?:base|change) side"), re.compile(r"replicate [0-9]+"), re.compile(r"seed [0-9]+"))


def derive_seed(salt: str, config_hash: str, replicate: int) -> int:
    """The seed a replicate of a configuration is recorded on: the first four bytes of the SHA-256
    of `salt:config_hash:replicate`, read as one number. Both sides use the same salt."""
    return int.from_bytes(hashlib.sha256(f"{salt}:{config_hash}:{replicate}".encode()).digest()[:4], "big")


def planned(root: Path) -> dict[str, dict[int, int]]:
    """`{scenario: {replicate: seed}}`: every conversation the design asked for, from the salt the
    sides were recorded on and the configuration each scenario's tapes name."""
    replicates = read_json(root / "design.json")["replicates"]
    salt = read_json(root / "tapes" / "base" / "manifest.json")["run_salt"]
    hashes: dict[str, str] = {}
    for side in SIDES:
        for tape in tapes_in(root / "tapes" / side):
            header = read_tape(tape)[0]
            hashes[header["scenario"]] = header["config_hash"]
    return {scenario: {k: derive_seed(salt, config_hash, k) for k in range(replicates)} for scenario, config_hash in hashes.items()}


def read_json_line(text: str) -> dict[str, Any]:
    return json.loads(text)


def left_out_lines(root: Path) -> list[tuple[str, str, str]]:
    """`(side, scenario, reason)` for each conversation the recording's log says was left out."""
    found, side = [], None
    for text in (root / LEFT_OUT_LINES).read_text(encoding="utf-8").splitlines():
        line = json.loads(text)["line"]
        started = SIDE_STARTED.fullmatch(line)
        if started:
            side = started.group(1)
            continue
        named = LEFT_OUT_LINE.fullmatch(line)
        assert named and side, f"{LEFT_OUT_LINES} holds a line that is not one of the two it keeps: {line!r}"
        found.append((side, named.group(1), reason_of(named.group(2))))
    return found


def reason_of(text: str) -> str:
    """The reason a line gives, without the brackets that name its conversation, when it has them."""
    bracketed = BRACKETS.fullmatch(text)
    if not bracketed:
        return text
    at = 0
    for part in bracketed.group(2).split(", "):
        while at < len(BRACKET_PARTS) and not BRACKET_PARTS[at].fullmatch(part):
            at += 1
        if at == len(BRACKET_PARTS):
            return text
        at += 1
    return bracketed.group(1)


def add_log_line(root: Path, side: str, line: str) -> None:
    """Put one more line in the log's lines, among the lines of `side`'s sweep."""
    held = [json.loads(text) for text in (root / LEFT_OUT_LINES).read_text(encoding="utf-8").splitlines()]
    at = len(held)
    if side == "base":
        at = next(n for n, one in enumerate(held) if one["line"] == "Prove's sweep of the change side started.")
    held.insert(at, {"n": 0, "at": held[at - 1]["at"], "line": line})
    for n, one in enumerate(held):
        one["n"] = n + 3
    (root / LEFT_OUT_LINES).write_text("".join(json.dumps(one) + "\n" for one in held), encoding="utf-8")


def held_replicates(root: Path, side: str, scenario: str) -> list[int]:
    """The replicates of a scenario a side holds a tape of, in order."""
    seeds = {int(read_tape(p)[0]["seed"]) for p in tapes_in(root / "tapes" / side) if read_tape(p)[0]["scenario"] == scenario}
    return [k for k, seed in planned(root)[scenario].items() if seed in seeds]


def leave_out(root: Path, side: str, scenario: str, replicate: int, reason: str | None, named: bool | str = False) -> int:
    """Make the folder what a recording that left one conversation out would have left: the tape
    gone, the side sealed again, its cost what its tapes now sum to, and (unless `reason` is None)
    the log's line that names it. With `named` the line ends by naming its conversation in
    brackets, as the recording's log does: its side, replicate and seed, or the text given in
    their place. Gives the conversation's seed."""
    seed = planned(root)[scenario][replicate]
    home = root / "tapes" / side
    (tape,) = [p for p in tapes_in(home) if int(read_tape(p)[0]["seed"]) == seed and read_tape(p)[0]["scenario"] == scenario]
    tape.unlink()
    seal_again(home)
    cost_again(root, side)
    if reason is not None:
        brackets = f" ({side} side, replicate {replicate}, seed {seed})" if named is True else (f" ({named})" if named else "")
        add_log_line(root, side, f"A conversation of {scenario} was left out: {reason}{brackets}.")
    return seed


# ---------------------------------------------------------------- building

def clean_env() -> dict[str, str]:
    drop = ("KEY", "TOKEN", "SECRET", "SOURCE_DATE_EPOCH", "PYTHONPATH", "AIRLINE_")
    env = {k: v for k, v in os.environ.items() if not any(d in k.upper() for d in drop)}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def copy_of(root: Path, into: Path) -> Path:
    """A copy of the folder's own files, with their modes, without its checks."""
    for name in own_files(root):
        if name.split("/")[0] == "tests":
            continue
        target = into / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / name, target)
    return into


def snapshot(root: Path) -> dict[str, tuple[str, int]]:
    """Every file under a folder with its digest and whether it can be executed."""
    return {p.relative_to(root).as_posix(): (sha256(p), p.stat().st_mode & 0o111)
            for p in sorted(root.rglob("*")) if p.is_file() and ".git" not in p.relative_to(root).parts and "__pycache__" not in p.parts}


def run_build(copy: Path, checkout: Path | None) -> subprocess.CompletedProcess[str]:
    """`python build.py --fork <checkout>`, run in the copy."""
    command = [sys.executable, "build.py", *(["--fork", str(checkout)] if checkout is not None else [])]
    return subprocess.run(command, cwd=str(copy), capture_output=True, text=True, env=clean_env(), timeout=600)


def run_wheel(copy: Path, out: Path) -> Path:
    """`python -P -m build --wheel`, run in the copy with the build tools this environment holds. `-P` keeps
    the folder itself off the import path, where its `build.py` would be found in place of the wheel builder."""
    done = subprocess.run([sys.executable, "-P", "-m", "build", "--wheel", "--no-isolation", "--outdir", str(out), "."],
                          cwd=str(copy), capture_output=True, text=True, env=clean_env(), timeout=600)
    assert done.returncode == 0, f"the wheel did not build:\n{done.stdout[-1500:]}\n{done.stderr[-1500:]}"
    found = sorted(out.glob("*.whl"))
    assert len(found) == 1, f"one wheel is built: {[p.name for p in found]}"
    return found[0]


def wheel_files(wheel: Path) -> dict[str, tuple[int, bytes]]:
    """`{name: (mode, bytes)}` of every file in a wheel."""
    with zipfile.ZipFile(wheel) as held:
        return {info.filename: ((info.external_attr >> 16) & 0o777, held.read(info)) for info in held.infolist() if not info.is_dir()}


def wheel_metadata(wheel: Path) -> list[tuple[str, str]]:
    files = wheel_files(wheel)
    (name,) = [n for n in files if n.endswith(".dist-info/METADATA")]
    head = files[name][1].decode("utf-8").split("\n\n", 1)[0]
    return [(k.strip(), v.strip()) for k, _, v in (line.partition(":") for line in head.splitlines()) if _]
