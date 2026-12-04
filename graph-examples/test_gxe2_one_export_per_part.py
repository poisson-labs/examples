"""GXE.2: there is exactly one part export for every node of the map whose kind is not `scenario`,
and no other. A removed or an added part export is exit 1; and the command refuses a source.json
that names fewer part asks than the map has parts (spec 6.2, 11).

A name two parts share is one ask: `poisson-graph downstream checkout` answers for the checkout
service and its tool alike (README.md, "Checks", the yes/no on shared names)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import gxe
from conftest import Sandbox, Written

pytestmark = pytest.mark.holds("GXE.2")


def _parts_hold(example: Path) -> set[str]:
    """One part export for each name a non-scenario node carries, and no other; each answers for
    every node of that name; every part export is of one map. Returns the names."""
    exports = gxe.stored_exports(example)
    parts = {gxe.part_name(e): e for e in exports if gxe.part_name(e) is not None}
    assert parts, f"{example.name} stores no part export"
    documents = {name: json.loads((example / export).read_bytes()) for name, export in parts.items()}
    maps = {d["map"]["id"] for d in documents.values()}
    assert len(maps) == 1, f"{example.name}'s part exports carry more than one map: {sorted(maps)}"
    names = gxe.non_scenario_names(next(iter(documents.values())))
    assert set(parts) == set(names), (f"{example.name}: missing {sorted(set(names) - set(parts))}, "
                                      f"extra {sorted(set(parts) - set(names))}")
    for name, document in documents.items():
        changed = {c["node"] for c in document["walk"]["changed"]}
        assert changed == names[name], f"{example.name}/{parts[name]} answers for {sorted(changed)}, not {sorted(names[name])}"
    asked = {gxe.part_name(a["export"]) for a in gxe.asks_of(gxe.source_of(example))} - {None}
    assert asked == set(parts)
    return set(parts)


@pytest.mark.files
def test_one_part_export_for_each_part_of_the_map_and_no_other(example: Path) -> None:
    """GXE.2: the stored part exports are exactly the map's parts."""
    _parts_hold(example)


@pytest.mark.files
def test_the_airline_example_has_seventeen_parts() -> None:
    """GXE.2: A's map at the pinned commit has 21 nodes, 4 of them scenarios: 17 part exports (spec 3.1, 0.2)."""
    airline = gxe.example_dir(gxe.AIRLINE)
    assert len(_parts_hold(airline)) == 17
    document = json.loads((airline / "exports/part/airline-support.json").read_bytes())
    assert len(document["map"]["nodes"]) == 21 and document["map"]["id"] == "569803cc7f0a62c0"


@pytest.mark.synthetic
def test_the_command_writes_one_part_export_for_each_part(wrote: Written) -> None:
    """GXE.2: the command writes exactly the synthetic map's parts, a shared name once."""
    for name in (gxe.SYNTHETIC, gxe.SYNTHETIC_OURS):
        assert _parts_hold(wrote.box.ge / name) == set(gxe.synthetic_parts())


@pytest.mark.synthetic
def test_check_exits_1_when_a_part_export_is_removed(copy: Sandbox) -> None:
    """GXE.2: remove one; exit 1, naming it."""
    (copy.ge / gxe.SYNTHETIC / "exports/part/orders.json").unlink()
    done = copy.run(gxe.SYNTHETIC, "--check")
    assert done.returncode == 1, gxe.said(done)
    assert "orders" in done.stdout + done.stderr, gxe.said(done)


@pytest.mark.synthetic
@pytest.mark.parametrize("extra", ["exports/part/browse.json", "exports/part/nothing.json", "exports/stray.json"])
def test_check_exits_1_when_an_export_is_added(copy: Sandbox, extra: str) -> None:
    """GXE.2: add one (a scenario's name, a name on no node, a file of no ask); exit 1, naming it."""
    folder = copy.ge / gxe.SYNTHETIC
    (folder / extra).write_bytes((folder / "exports/part/catalog.json").read_bytes())
    done = copy.run(gxe.SYNTHETIC, "--check")
    assert done.returncode == 1, gxe.said(done)
    assert extra.rsplit("/", 1)[-1].removesuffix(".json") in done.stdout + done.stderr, gxe.said(done)


def _drop_ask(folder: Path, export: str) -> None:
    source = gxe.source_of(folder)
    source["asks"] = [a for a in source["asks"] if a["export"] != export]
    (folder / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf-8")
    (folder / export).unlink()
    manifest = gxe.manifest_of(folder)
    manifest["exports"] = [e for e in manifest["exports"] if e["export"] != export]
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


@pytest.mark.synthetic
@pytest.mark.parametrize("args", [(gxe.SYNTHETIC_OURS,), (gxe.SYNTHETIC_OURS, "--check")])
def test_the_command_refuses_a_source_that_names_fewer_parts_than_the_map(copy: Sandbox, args: tuple[str, ...]) -> None:
    """GXE.2: with one part's ask, export and manifest entry all removed, so that the stored tree
    agrees with itself, the command works the parts out from the map, refuses, and writes nothing."""
    folder = copy.ge / gxe.SYNTHETIC_OURS
    _drop_ask(folder, "exports/part/place_order.json")
    before = gxe.snapshot(*copy.watched())
    done = copy.run(*args)
    assert done.returncode != 0, gxe.said(done)
    assert "place_order" in done.stdout + done.stderr, gxe.said(done)
    assert gxe.changed_paths(before, gxe.snapshot(*copy.watched())) == []


@pytest.mark.synthetic
@pytest.mark.parametrize("name", ["browse", "nothing"])
def test_the_command_refuses_a_part_ask_for_a_name_that_is_no_part(lab, name: str) -> None:  # type: ignore[no-untyped-def]
    """GXE.2: a part ask for a scenario, or for a name on no node, is no part's; the command refuses
    it and writes nothing."""
    box = lab.sandbox()
    folder = box.ge / gxe.SYNTHETIC_OURS
    source = gxe.source_of(folder)
    source["asks"].append({"export": f"exports/part/{name}.json", "command": f"poisson-graph downstream {name}"})
    (folder / "source.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf-8")
    before = gxe.snapshot(*box.watched())
    done = box.run(gxe.SYNTHETIC_OURS)
    assert done.returncode != 0, gxe.said(done)
    assert name in done.stdout + done.stderr, gxe.said(done)
    assert gxe.changed_paths(before, gxe.snapshot(*box.watched())) == []
