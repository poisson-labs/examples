"""The folder's own files, read as data: what it holds, what it must never hold, and its text.

The folder keeps the patch, the tapes and four small documents. It keeps no file of the fork:
`repo/` is written by the build from a checkout, so there is no second copy here to drift.
"""

from __future__ import annotations

import datetime
import re
import subprocess
from pathlib import Path

import pytest

import demo_folder as d
import demo_words as words

pytestmark = pytest.mark.files

DOCUMENTS = ("README.md", "pyproject.toml", "build.py", "source.json", "packages.json", "design.json", "recorded.json",
             "change/LABEL", "tapes/base/manifest.json", "tapes/change/manifest.json", f"{d.BUILT}/__init__.py")
#: Files of the folder another program wrote, or that hold the fork's own words. Their text is not
#: this folder's to word; they are still read for keys and machine paths.
NOT_WORDED_HERE = re.compile(r"(^|/)(packages\.json|manifest\.json|words_not_used\.json|[^/]+\.patch)$")
#: Names every repository has at its top. A file of the folder with one of these names is its own.
COMMON_NAMES = frozenset({"README.md", "LICENSE", "NOTICE", ".gitignore"})


def text_files(folder: Path) -> list[str]:
    return [name for name in d.own_files(folder) if not name.endswith(d.TAPE_SUFFIX)]


# ---------------------------------------------------------------- what the folder holds

def test_the_folder_holds_its_documents_and_one_patch(folder: Path) -> None:
    own = d.tracked(folder)
    missing = [name for name in DOCUMENTS if name not in own]
    assert not missing, f"the folder does not hold, in git: {missing}"
    assert len([name for name in own if re.fullmatch(r"change/[^/]+\.patch", name)]) == 1
    assert sorted(name for name in own if name.startswith("change/") and not name.endswith(".patch")) == ["change/LABEL"]
    for side in d.SIDES:
        named = {tape["file"] for tape in d.read_json(folder / "tapes" / side / "manifest.json")["tapes"]}
        held = {name.rsplit("/", 1)[1] for name in own if name.startswith(f"tapes/{side}/") and name.endswith(d.TAPE_SUFFIX)}
        assert held == named and held, f"{side}: git holds the tapes the side's manifest names, and no other"
        there = sorted(name for name in d.own_files(folder) if name.startswith(f"tapes/{side}/") and name not in own)
        assert not there, f"{side}: files beside the tapes that are not in git: {there[:10]}"
    assert not [name for name in d.own_files(folder) if name.startswith("tapes/") and name.split("/")[1] not in d.SIDES]


def test_the_folder_holds_the_recordings_manifest_and_its_left_out_lines(folder: Path) -> None:
    """The recording's own demo.json and the lines of its log that name each side's sweep and any
    conversation left out, both copied from the recording as they are and kept in git."""
    own = d.tracked(folder)
    assert d.JOB_DEMO in own and d.LEFT_OUT_LINES in own, f"the folder does not hold, in git: {[n for n in (d.JOB_DEMO, d.LEFT_OUT_LINES) if n not in own]}"
    assert tuple(d.read_json(folder / d.JOB_DEMO)) == d.DEMO_KEYS
    started = [d.read_json_line(text) for text in (folder / d.LEFT_OUT_LINES).read_text(encoding="utf-8").splitlines()]
    assert [one["line"] for one in started if d.SIDE_STARTED.fullmatch(one["line"])] == \
        ["Prove's sweep of the base side started.", "Prove's sweep of the change side started."]
    d.left_out_lines(folder)


def test_source_json_names_the_fork_and_one_full_commit(folder: Path) -> None:
    source = d.source(folder)
    assert set(source) == {"repo", "commit"}, sorted(source)
    assert re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", source["repo"]), source["repo"]
    assert re.fullmatch(r"[0-9a-f]{40}", source["commit"]), source["commit"]


def test_the_source_commit_is_the_one_the_forks_checks_name(folder: Path) -> None:
    """The fork's commit is written down in two places in this repository. They agree."""
    record = d.read_json(d.FORK_RECORD)
    assert d.source(folder) == {"repo": record["repo"], "commit": record["commit"]}


@pytest.mark.git
def test_the_folder_keeps_no_copy_of_the_forks_files(folder: Path, at_commit: dict[str, tuple[int, bytes]]) -> None:
    """No `repo/` folder, no file at a path the fork has, no file that is byte for byte a file of
    the fork, and no file under one of the fork's own top-level names."""
    nested = {path for path in at_commit if "/" in path}
    top = {path for path in at_commit if "/" not in path} - COMMON_NAMES
    digests = {d.sha256(data) for _, data in at_commit.values() if data}
    copies = []
    for name in d.own_files(folder):
        parts = name.split("/")
        if "repo" in parts[:-1]:
            copies.append(f"{name}: under a repo/ folder")
        elif any(name == path or name.endswith("/" + path) for path in nested):
            copies.append(f"{name}: a path of the fork")
        elif parts[-1] in top:
            copies.append(f"{name}: a file name of the fork")
        elif d.sha256(folder / name) in digests:
            copies.append(f"{name}: the bytes of a file of the fork")
    assert not copies, copies[:10]


@pytest.mark.git
def test_git_ignores_what_the_build_writes_and_keeps_the_module(folder: Path) -> None:
    def ignored(name: str) -> bool:
        return subprocess.run(["git", "-C", str(folder), "check-ignore", "-q", "--no-index", name], capture_output=True).returncode == 0
    written = [f"{d.BUILT}/repo/poisson.toml", f"{d.BUILT}/tapes/base/manifest.json", f"{d.BUILT}/change/LABEL", f"{d.BUILT}/demo.json",
               f"{d.BUILT}/LICENSE", f"{d.BUILT}/NOTICE", "dist/poisson_labs_demo-0.0.0-py3-none-any.whl"]
    assert not [name for name in written if not ignored(name)], [name for name in written if not ignored(name)]
    assert not ignored(f"{d.BUILT}/__init__.py")


# ---------------------------------------------------------------- the project file

def test_the_project_is_the_demo_package_built_with_hatchling_and_declares_no_command(folder: Path) -> None:
    doc = d.project(folder)
    assert doc["build-system"]["build-backend"] == "hatchling.build" and any(r.startswith("hatchling") for r in doc["build-system"]["requires"])
    project = doc["project"]
    assert project["name"] == d.DISTRIBUTION
    assert project.get("license") == "MIT"
    for table in ("scripts", "gui-scripts", "entry-points", "optional-dependencies"):
        assert table not in project, f"the project declares {table}"
    assert not {"dependencies", "version"} & set(project.get("dynamic", [])), "the version and the requirements are written in the file"


def test_the_version_is_a_release_and_never_the_one_that_holds_the_name(folder: Path) -> None:
    version = d.project(folder)["project"]["version"]
    assert re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version), f"a plain release version: {version!r}"
    assert d.version_key(version) >= d.version_key(d.FIRST_VERSION), f"{version} is below the first version that ships, {d.FIRST_VERSION}"


def test_the_project_requires_the_agents_packages_each_at_one_exact_version(folder: Path) -> None:
    """No range, no marker, no extra: `name==version`, three times."""
    lines = d.project(folder)["project"]["dependencies"]
    held = d.pinned(lines)
    assert sorted(held) == sorted(d.RUNTIME_PACKAGES) and len(lines) == len(d.RUNTIME_PACKAGES), lines


@pytest.mark.git
def test_the_project_pins_the_versions_the_fork_pins_at_its_commit(folder: Path, at_commit: dict[str, tuple[int, bytes]]) -> None:
    lines = [line for line in at_commit["python-backend/requirements.txt"][1].decode("utf-8").splitlines() if line.strip() and not line.startswith("#")]
    forks = d.pinned(lines)
    assert d.pinned(d.project(folder)["project"]["dependencies"]) == {name: forks[name] for name in d.RUNTIME_PACKAGES}


def test_packages_json_lists_what_ran_and_the_project_pins_what_it_lists(folder: Path) -> None:
    """`packages.json` is the list of installed packages the recording's own interpreter wrote
    down. The three the wheel requires are on it, at the versions the project pins."""
    held = d.read_json(folder / "packages.json")
    assert set(held) == {"schema", "python", "packages"} and held["schema"] == d.PACKAGES_SCHEMA, sorted(held)
    ran = {name.lower().replace("_", "-"): version for name, version in held["packages"].items()}
    assert d.pinned(d.project(folder)["project"]["dependencies"]) == {name: ran.get(name) for name in d.RUNTIME_PACKAGES}


# ---------------------------------------------------------------- the design came first

@pytest.mark.git
@pytest.mark.waits("the recording: its tapes in the folder, with design.json committed before the first of them was made")
def test_the_design_was_committed_before_the_first_conversation_was_recorded(folder: Path) -> None:
    """Every commit that wrote `design.json` is earlier than the earliest time a side of the
    recording says it was made, and the file is committed as it stands."""
    assert not d.stands_in(folder), "the folder's tapes cost nothing: they stand in for the recording"
    assert "design.json" in d.tracked(folder), "design.json is not in git"
    assert subprocess.run(["git", "-C", str(folder), "diff", "--quiet", "HEAD", "--", "design.json"]).returncode == 0, \
        "design.json differs from its last commit"
    stamps = d.git(folder, "log", "--format=%cI", "--", "design.json").split()
    assert stamps, "no commit wrote design.json"
    written = max(datetime.datetime.fromisoformat(stamp) for stamp in stamps)
    made = min(datetime.datetime.fromisoformat(d.read_json(folder / "tapes" / side / "manifest.json")["created_at"].replace("Z", "+00:00"))
               for side in d.SIDES)
    assert written < made, f"design.json was last committed {written.isoformat()}, and the recording was made {made.isoformat()}"


# ---------------------------------------------------------------- the two READMEs

def test_the_readme_says_what_the_folder_is_built_from_and_how(folder: Path) -> None:
    readme = (folder / "README.md").read_text(encoding="utf-8")
    source = d.source(folder)
    for needed in (d.DISTRIBUTION, f"https://github.com/{source['repo']}", source["commit"], "build.py --fork", "python -P -m build --wheel"):
        assert needed in readme, f"README.md does not hold {needed!r}"


@pytest.mark.git
def test_the_repositorys_readme_lists_the_folder(folder: Path) -> None:
    top = Path(d.git(folder, "rev-parse", "--show-toplevel").strip())
    assert top != folder, "the folder is one folder of a repository, not the repository itself"
    name = folder.relative_to(top).as_posix()
    assert f"[`{name}`]({name}/)" in (top / "README.md").read_text(encoding="utf-8"), f"the repository's README.md has no row for {name}"


# ---------------------------------------------------------------- the folder's text

def test_the_folders_text_carries_no_word_it_does_not_use(folder: Path) -> None:
    """Every text file of the folder, line by line: no word or phrase on either digest list, no
    section sign, no line crediting a writing tool, no numbered code."""
    read = [name for name in text_files(folder) if not NOT_WORDED_HERE.search(name)]
    assert {"README.md", "build.py", "pyproject.toml", "change/LABEL", "design.json"} <= set(read), sorted(read)[:20]
    found = []
    for name in read:
        found += [f"{name}: {what} in its name" for what in words.hits(name)]
        for number, line in enumerate((folder / name).read_text(encoding="utf-8").splitlines(), start=1):
            found += [f"{name}:{number}: {what}" for what in words.hits(line)]
    assert not found, found[:20]


def test_no_file_of_the_folder_holds_a_key_or_a_machines_path(folder: Path) -> None:
    found = []
    for name in d.own_files(folder):
        data = d.tape_text(folder / name) if name.endswith(d.TAPE_SUFFIX) else (folder / name).read_bytes()
        if d.KEY_FILES.search(name):
            found.append(f"{name}: a key file")
        found += [f"{name}: text shaped like a provider's key" for shape in d.KEY_SHAPES if shape.search(data)]
        found += [f"{name}: a path from somebody's machine" for shape in d.MACHINE_PATHS if shape.search(data)]
        if d.PLACEHOLDER.encode() in data and not name.startswith("tests/"):
            found.append(f"{name}: the word a recorded process holds in place of a key")
    assert not found, found[:20]


def test_the_checks_name_no_model_commit_or_price_of_their_own() -> None:
    """The commit, the models, the planted line and what the recording cost are read from the
    folder's documents and the fork. None is written into a check."""
    found = []
    for path in sorted([*d.HERE.glob("*.py"), *d.HERE.glob("*.md")]):
        text = path.read_text(encoding="utf-8")
        for what, shape in (("a model's name", r"(?i)\b(gpt-[0-9]|claude-[a-z]|gemini-[0-9]|o[0-9]-(mini|preview))"),
                            ("a full commit id", r"\b[0-9a-f]{40}\b"), ("a price", r"\$\s?[0-9]")):
            if re.search(shape, text):
                found.append(f"{path.name}: {what}")
    assert not found, found


@pytest.mark.parametrize("line", [
    "Build the package's folder from the fork at the commit source.json names.",
    "requires-python = \">=3.11\"",
    "The refunds agent pays any complaint without checking the flight",
    "https://github.com/poisson-labs/openai-cs-agents-demo",
])
def test_the_word_check_passes_plain_text(line: str) -> None:
    assert words.hits(line) == []


def test_the_word_check_catches_what_it_is_for() -> None:
    """One made-up word is on the fork checks' list and one made-up phrase on this folder's, for
    this check."""
    shared, own = "Sample" "withheld", "sample" "notused"
    assert words.not_used_in(f"sent by {shared} today") == [shared]
    assert words.not_used_in(f"a {own}, phrase here") == [f"{own}, phrase"]
    assert words.not_used_in(f"the {own}er phrase and an un{shared.lower()}") == []
    assert "a section sign" in words.hits("see " + chr(0xA7) + "3.2")
    assert "a line crediting a writing tool" in words.hits("Co-Authored" + "-By: A Writing Tool <tool@example.test>")
    code = "AB" ".4"
    assert words.hits(f"held by {code}") == [f"a numbered code ({code})"]
    assert len(words.SHARED) >= 20 and len(words.OWN) >= 40

