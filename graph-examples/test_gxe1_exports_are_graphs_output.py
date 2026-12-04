"""GXE.1: every file under `exports/` is byte for byte the standard output of the command its
manifest entry names, run on the pinned commit with the pinned Graph. `regenerate.py --check`
exits 0 on the stored tree, and with one byte of one export changed it exits 1 and names that ask
(spec 6.3, 11)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import gxe
from conftest import Lab, Sandbox, Written

pytestmark = pytest.mark.holds("GXE.1")


def _names_the_ask(output: str, export: str, command: str) -> bool:
    return export in output or command in output


def _plant_in_value(path: Path, old: str, new: str) -> None:
    """Change one value inside a stored export, keeping it one line of valid JSON."""
    data = path.read_bytes()
    assert data.count(old.encode()) >= 1, f"{old!r} is not in {path}"
    planted = data.replace(old.encode(), new.encode(), 1)
    json.loads(planted)
    path.write_bytes(planted)


def _first_differing_key_path_is_named(output: str, keys: list[str]) -> bool:
    pattern = ".*".join(re.escape(k) for k in keys)
    return any(re.search(pattern, line) for line in output.splitlines())


# ----------------------------------------------------------------------------------------------
# The stored examples, read as data


@pytest.mark.files
def test_each_example_is_pinned_to_what_was_ruled(example: Path) -> None:
    """GXE.1: the pinned commit and the pinned Graph are the ones ruled (spec 3.1, 3.2; ruling of 2026-12-04)."""
    source = gxe.source_of(example)
    pin = gxe.PINS[example.name]
    assert gxe.repo_name(source["repo"]) == gxe.repo_name(pin["repo"]), source["repo"]
    assert source["repo"].startswith("https://github.com/"), source["repo"]
    assert source["commit"] == pin["commit"], f"{example.name} is pinned to {source['commit']}, not {pin['commit']}"
    assert source["licence"] == pin["licence"]
    assert source["graph"] == gxe.GRAPH_VERSION
    if "tag" in pin:
        assert source.get("tag") == pin["tag"], f"{example.name} names tag {source.get('tag')!r}, not {pin['tag']!r}"


def _manifest_holds(example: Path) -> None:
    source, manifest = gxe.source_of(example), gxe.manifest_of(example)
    assert manifest.get("graph") == source["graph"]
    asks, entries = gxe.asks_of(source), gxe.entries_of(manifest)
    assert [(e["export"], e["command"]) for e in entries] == [(a["export"], a["command"]) for a in asks]
    for entry in entries:
        data = (example / entry["export"]).read_bytes()
        assert entry["exit"] == 0, entry
        assert entry["sha256"] == gxe.sha256_hex(data), f"{entry['export']}: the manifest's SHA-256 is not the file's"
        assert entry["id"] == json.loads(data)["id"], f"{entry['export']}: the manifest's id is not the document's"


def _exports_hold(example: Path) -> None:
    asks = gxe.asks_of(gxe.source_of(example))
    assert gxe.stored_exports(example) == sorted(a["export"] for a in asks)
    for ask in asks:
        data = (example / ask["export"]).read_bytes()
        assert gxe.first_line_only(data), f"{ask['export']} is not one line ending in one newline"
        assert json.loads(data)["schema"] == "poisson.downstream/1"


@pytest.mark.files
def test_the_manifest_names_each_asks_command_exit_hash_and_id(example: Path) -> None:
    """GXE.1: one manifest entry per ask, in the asks' order, naming the command as typed, exit 0,
    the export's SHA-256 and its document's id; and the Graph version source.json pins."""
    _manifest_holds(example)


@pytest.mark.files
def test_each_export_is_one_line_of_a_downstream_document_and_every_file_has_an_ask(example: Path) -> None:
    """GXE.1: each export is what the command wrote to standard output, one line and its newline,
    nothing reformatted; and every stored file is an ask's."""
    _exports_hold(example)


@pytest.mark.files
def test_no_ask_passes_a_flag_a_reader_would_not_type(example: Path) -> None:
    """GXE.1: the command never passes --as-of, --layer or --environment (6.3), nor anything else
    that would make the output differ from the page's command."""
    for ask in gxe.asks_of(gxe.source_of(example)):
        words = gxe.argv_of(ask["command"])
        assert not [w for w in words if w.split("=")[0] in gxe.NEVER_PASSED], ask["command"]
        name = gxe.part_name(ask["export"])
        if name is not None:
            assert words == ["downstream", name], f"a part ask is `poisson-graph downstream <name>`: {ask}"
        elif ask["export"].startswith("exports/path/"):
            assert words[1] == "--path" and len(words) == 3, ask
        else:
            assert ask["export"] in gxe.PART_EXPORTS.values(), f"an export of no known kind: {ask}"


@pytest.mark.files
def test_the_airline_example_asks_about_the_keyless_demos_change() -> None:
    """GXE.1: A's change is the Keyless Demo's planted change, and A alone asks about the working tree
    and a pull request (6.2, 6.3 step 4)."""
    airline = gxe.example_dir(gxe.AIRLINE)
    source = gxe.source_of(airline)
    patch = (airline / "change.patch").read_bytes()
    assert gxe.sha256_hex(patch) == gxe.PLANTED_CHANGE_SHA256
    assert source["change"] == {"patch": "change.patch", "sha256": gxe.PLANTED_CHANGE_SHA256,
                                "branch": gxe.BRANCH, "message": gxe.MESSAGE}
    commands = {a["export"]: a["command"] for a in gxe.asks_of(source)}
    assert commands.get(gxe.PART_EXPORTS["working-tree"]) == gxe.WORKING_TREE
    assert commands.get(gxe.PART_EXPORTS["pull-request"]) == gxe.PULL_REQUEST
    shop = gxe.example_dir(gxe.SHOP)
    assert "change" not in gxe.source_of(shop) and not (shop / "change.patch").exists()
    assert not set(gxe.PART_EXPORTS.values()) & set(gxe.stored_exports(shop))


# ----------------------------------------------------------------------------------------------
# The synthetic lane


@pytest.mark.synthetic
def test_what_the_command_writes_is_what_graph_prints(wrote: Written, lab: Lab, tmp_path: Path) -> None:
    """GXE.1: worked out here, independently, each export is Graph's standard output for its ask at
    the pinned commit, byte for byte."""
    for name, mirror in ((gxe.SYNTHETIC, lab.synthetic), (gxe.SYNTHETIC_OURS, lab.ours)):
        folder = wrote.box.ge / name
        expected = gxe.expected_outputs(folder, str(mirror.path), tmp_path / name)
        assert gxe.stored_exports(folder) == sorted(expected)
        for export, outputs in expected.items():
            assert (folder / export).read_bytes() in outputs, f"{name}/{export} is not what Graph prints"


@pytest.mark.synthetic
def test_the_command_runs_graph_with_exactly_the_manifests_commands(wrote: Written) -> None:
    """GXE.1: every ask Graph ran is a manifest command as typed, each once, and nothing else."""
    ran = sorted(" ".join(line["argv"]) for line in wrote.spy if line["argv"][:1] == ["downstream"])
    named = sorted(" ".join(gxe.argv_of(e["command"]))
                   for n in (gxe.SYNTHETIC, gxe.SYNTHETIC_OURS) for e in gxe.entries_of(gxe.manifest_of(wrote.box.ge / n)))
    assert ran == named


@pytest.mark.synthetic
def test_the_manifest_the_command_writes(wrote: Written) -> None:
    """GXE.1: the manifest names each ask's command, exit, SHA-256 and id, in the asks' order."""
    for name in (gxe.SYNTHETIC, gxe.SYNTHETIC_OURS):
        _manifest_holds(wrote.box.ge / name)
        _exports_hold(wrote.box.ge / name)


@pytest.mark.synthetic
def test_check_exits_0_on_what_the_command_wrote(copy: Sandbox) -> None:
    """GXE.1: `--check` exits 0 on the stored tree."""
    for args in ((gxe.SYNTHETIC, "--check"), (gxe.SYNTHETIC_OURS, "--check"), ("--all", "--check")):
        done = copy.run(*args)
        assert done.returncode == 0, gxe.said(done)


@pytest.mark.synthetic
def test_check_exits_1_on_one_changed_value_and_names_the_ask_and_the_key(copy: Sandbox) -> None:
    """GXE.1: one byte of one export changed; `--check` exits 1, prints the ask and the first
    differing key path (6.3)."""
    export, command = "exports/part/catalog.json", "poisson-graph downstream catalog"
    _plant_in_value(copy.ge / gxe.SYNTHETIC / export, '"no_runs": 2', '"no_runs": 3')
    done = copy.run(gxe.SYNTHETIC, "--check")
    output = done.stdout + done.stderr
    assert done.returncode == 1, gxe.said(done)
    assert _names_the_ask(output, export, command), gxe.said(done)
    assert _first_differing_key_path_is_named(output, ["counts", "scenarios", "unknown_by_reason", "no_runs"]), gxe.said(done)


@pytest.mark.synthetic
@pytest.mark.parametrize("export", ["exports/part/orders.json", gxe.PART_EXPORTS["pull-request"],
                                    gxe.PART_EXPORTS["working-tree"], "exports/path/catalog-prompt.json"])
def test_check_exits_1_on_a_lost_newline_and_names_the_ask(copy: Sandbox, export: str) -> None:
    """GXE.1: a byte that changes no value (the final newline) is a difference too: the check is
    byte for byte, never a comparison of parsed documents."""
    path = copy.ge / gxe.SYNTHETIC / export
    path.write_bytes(path.read_bytes().rstrip(b"\n"))
    command = {a["export"]: a["command"] for a in gxe.asks_of(gxe.source_of(copy.ge / gxe.SYNTHETIC))}[export]
    done = copy.run(gxe.SYNTHETIC, "--check")
    assert done.returncode == 1, gxe.said(done)
    assert _names_the_ask(done.stdout + done.stderr, export, command), gxe.said(done)


@pytest.mark.synthetic
def test_check_exits_1_when_the_head_of_the_pull_request_export_is_changed(copy: Sandbox) -> None:
    """GXE.1: the pull-request export is checked like every other."""
    path = copy.ge / gxe.SYNTHETIC / gxe.PART_EXPORTS["pull-request"]
    head = json.loads(path.read_bytes())["asked"]["head"]
    _plant_in_value(path, f'"head": "{head}"', f'"head": "{head[:-1]}{"0" if head[-1] != "0" else "1"}"')
    done = copy.run(gxe.SYNTHETIC, "--check")
    assert done.returncode == 1, gxe.said(done)
    assert _names_the_ask(done.stdout + done.stderr, gxe.PART_EXPORTS["pull-request"], gxe.PULL_REQUEST), gxe.said(done)


@pytest.mark.synthetic
@pytest.mark.parametrize("field", ["sha256", "id", "command", "graph"])
def test_check_exits_1_when_the_manifest_differs(copy: Sandbox, field: str) -> None:
    """GXE.1: the manifest is one of the files the command writes, so `--check` compares it too."""
    path = copy.ge / gxe.SYNTHETIC_OURS / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if field == "graph":
        manifest["graph"] = "0.0.1"
    else:
        entry = manifest["exports"][0]
        entry[field] = {"sha256": "0" * 64, "id": "0" * 16, "command": entry["command"] + " "}[field]
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    planted = path.read_bytes()
    done = copy.run(gxe.SYNTHETIC_OURS, "--check")
    assert done.returncode == 1, gxe.said(done)
    assert path.read_bytes() == planted, "--check rewrote the manifest"


@pytest.mark.synthetic
def test_check_all_exits_1_when_any_example_differs(copy: Sandbox) -> None:
    """GXE.1: `--all --check` checks every example (each folder of graph-examples that holds a
    source.json) and exits 1 on a difference in any."""
    _plant_in_value(copy.ge / gxe.SYNTHETIC_OURS / "exports/part/orders.json", '"no_runs": 2', '"no_runs": 7')
    done = copy.run("--all", "--check")
    assert done.returncode == 1, gxe.said(done)
    assert _names_the_ask(done.stdout + done.stderr, "exports/part/orders.json", "poisson-graph downstream orders")


# ----------------------------------------------------------------------------------------------
# The real pinned repositories


@pytest.mark.network
def test_the_stored_exports_are_what_graph_prints_at_the_pins(example: Path, tmp_path: Path) -> None:
    """GXE.1: worked out here, from a fresh clone of the pinned commit with the pinned Graph, each
    stored export is Graph's standard output for its ask, byte for byte."""
    version = gxe.installed_graph_version()
    assert version == gxe.GRAPH_VERSION, f"the checks need poisson-graph {gxe.GRAPH_VERSION}, not {version}"
    source = gxe.source_of(example)
    expected = gxe.expected_outputs(example, source["repo"], tmp_path)
    assert gxe.stored_exports(example) == sorted(expected)
    for export, outputs in expected.items():
        assert (example / export).read_bytes() in outputs, f"{example.name}/{export} is not what Graph prints"


@pytest.mark.network
def test_check_all_exits_0_on_the_stored_examples(tmp_path: Path) -> None:
    """GXE.1: `regenerate.py --all --check` exits 0 on the stored tree, and writes nothing."""
    gxe.need_regenerate()
    for name in gxe.EXAMPLES:
        gxe.example_dir(name)
    root = tmp_path / "root"
    ge = gxe.copy_tree(gxe.HERE, root)
    before = gxe.snapshot(ge)
    done = gxe.regenerate(root, "--all", "--check", env=gxe.clean_environment(TMPDIR=str(tmp_path)))
    assert done.returncode == 0, gxe.said(done)
    assert gxe.changed_paths(before, gxe.snapshot(ge)) == []


@pytest.mark.network
def test_check_exits_1_on_one_changed_byte_of_a_real_export_and_names_the_ask(tmp_path: Path) -> None:
    """GXE.1: with one byte of one of A's stored exports changed, `regenerate.py airline --check`
    exits 1 and names that ask and the key."""
    gxe.need_regenerate()
    gxe.example_dir(gxe.AIRLINE)
    root = tmp_path / "root"
    ge = gxe.copy_tree(gxe.HERE, root)
    export, command = "exports/part/refunds-compensation.json", "poisson-graph downstream refunds-compensation"
    _plant_in_value(ge / gxe.AIRLINE / export, '"no_runs": 4', '"no_runs": 5')
    done = gxe.regenerate(root, gxe.AIRLINE, "--check", env=gxe.clean_environment(TMPDIR=str(tmp_path)))
    output = done.stdout + done.stderr
    assert done.returncode == 1, gxe.said(done)
    assert _names_the_ask(output, export, command), gxe.said(done)
    assert _first_differing_key_path_is_named(output, ["counts", "scenarios", "unknown_by_reason", "no_runs"]), gxe.said(done)
