# Graph examples

The stored Graph exports behind the Graph example pages on
[poissonlabs.ai/docs/examples](https://poissonlabs.ai/docs/examples/), and the command that
regenerates them. Each export is exactly what `poisson-graph downstream …` printed for one
ask, run on a pinned commit of a public repository with a pinned release of Graph.

| Folder | System | Pinned to |
|---|---|---|
| `airline` | OpenAI's airline customer-service demo, through Poisson Labs' public fork, with the fork's own `poisson.toml` | `poisson-labs/openai-cs-agents-demo` at `6168f1b` |
| `astronomy-shop` | The OpenTelemetry Astronomy Shop demo's assistant, its shop tools and the services behind them, with a `poisson.toml` we wrote | `open-telemetry/opentelemetry-demo` at tag `3.1.0` (`dedc017`) |

Each example's folder holds `source.json` (the repository, the pinned commit, the licence, the Graph
version and the asks in order), `exports/` (one file per ask, exactly what Graph printed),
`manifest.json` (for each export: the command as typed, its exit code, its SHA-256 and its
document's id) and, where it has one, the change it asks about (`airline/change.patch`) or the
`poisson.toml` we wrote for a repository that ships none (`astronomy-shop/poisson.toml`).

| Example | Map | Asks |
|---|---|---|
| `airline` | 21 nodes (1 agent, 6 services, 10 tools, 4 scenarios), 12 edges | one per part (17), your uncommitted work with the change applied, and a pull request carrying it |
| `astronomy-shop` | 29 nodes (1 agent, 14 services, 1 channel, 10 tools, 3 scenarios), 29 edges | one per part name (25: the checkout service and its tool share one), and one file, `src/product-catalog/main.go` |

`airline/change.patch` is the Keyless Demo's planted change: one line added to the refunds agent's
instructions. The OpenTelemetry demo ships no `poisson.toml`; ours is read from its compose files,
`.env` and `src/shared/tools.py` at the pinned commit, cites the line each part is declared from,
and is not part of that project.

## Regenerate

Python 3.11 or later and git 2.24 or later. Typed from the repository's top:

```bash
python3 graph-examples/regenerate.py airline            # write exports/ and manifest.json
python3 graph-examples/regenerate.py airline --check    # write nothing; exit 1 on any difference
python3 graph-examples/regenerate.py --all --check      # every example
```

For one example it makes a temporary folder, installs the pinned `poisson-graph` from PyPI into a
fresh virtualenv there and refuses any other version, clones the pinned commit, runs every ask from
the clone's top, and removes the folder. For `airline` it then applies the change, asks about the
working tree, commits the change on `refunds-pays-any-complaint` as `Poisson Labs Examples
<examples@poissonlabs.ai>` dated 2026-12-04T00:00:00Z with no signature, so the commit's id is the
same on every machine, and asks about that pull request. It refuses a `source.json` whose part asks
are not exactly the map's parts. Every command it runs has HOME inside the temporary folder and no
variable whose name holds KEY, TOKEN or SECRET. It opens the network for the install and the clone
only; Graph opens none.

Run it again, and commit what it writes, when the pinned Graph version or a pinned commit changes.

## Checks

The checks hold this folder to invariants GXE.1 to GXE.7 of the spec "Site — Spec Graph Examples"
(section 11) and to its section 6. Each check names the invariant it holds.

| File | Holds | What it checks |
|---|---|---|
| `test_gxe1_exports_are_graphs_output.py` | GXE.1 | each export is byte for byte Graph's standard output for its manifest's command at the pinned commit with the pinned Graph, worked out by the checks themselves; the manifest names each ask's command, exit, SHA-256 and id; `--check` exits 0 on the stored tree and 1, naming the ask and the first differing key, on one changed byte |
| `test_gxe2_one_export_per_part.py` | GXE.2 | one part export for each name a part of the map carries, and no other; a removed or added export is exit 1; the command refuses a `source.json` naming fewer parts than the map, or a name that is no part |
| `test_gxe3_graph_version.py` | GXE.3 | the command refuses, and writes nothing, when the Graph it installed prints any version but `source.json`'s; it never runs a `poisson-graph` found on the caller's PATH |
| `test_gxe4_pull_request_head.py` | GXE.4 | two runs in two fresh clones, as two different callers, write the same pull-request export; its head is the commit section 6.3 describes; its base is the pinned commit though the remote's main has moved |
| `test_gxe5_nothing_private.py` | GXE.5 | no stored or written file holds an absolute path, a home folder, a user name, the command's temporary folder, a planted KEY, TOKEN or SECRET value, or a URL carrying a credential; Graph runs with HOME in the temporary folder and no such variable |
| `test_gxe6_writes_only_its_folder.py` | GXE.6 | the command writes nothing outside `graph-examples/<name>/` and its temporary folder, and leaves no temporary folder, whether it succeeds, fails a check or stops midway; `--check` writes nothing |
| `test_gxe7_our_setup_files.py` | GXE.7 | a `poisson.toml` we wrote opens with a comment saying Poisson Labs wrote it and it is not part of that project, naming the repo and the pinned commit; `airline` holds none |

`gxe.py` holds what the checks share, `conftest.py` their fixtures. `fixtures/synthetic/` is a
made-up shop the checks build into a local repository: it is labelled synthetic, is never an
example, and nothing made from it is kept.

### Run them

Python 3.11 or later and git.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install pytest poisson-graph==0.1.0
pytest graph-examples -m "not network"     # the stored examples, and the command on a made-up system; no network
pytest graph-examples -m network           # the command, and Graph, against the real pinned repositories
```

| Mark | Needs |
|---|---|
| `files` | nothing more: the stored examples, read as data |
| `synthetic` | `poisson-graph` installed where pytest runs. The checks repack it as a local wheel and serve the made-up system as a local mirror, so the command runs with no network |
| `network` | PyPI, to install `poisson-graph`, and GitHub, to clone the two pinned repositories |

The checks call no model, read no key and cost nothing.

### What the checks read

The command is `python3 graph-examples/regenerate.py <name> [--check]` or `--all --check`, typed
from the repository's top (spec 6.3). The spec leaves the files' shapes open; the checks freeze
these:

**`<name>/source.json`**

```json
{
  "repo": "https://github.com/<owner>/<name>",
  "commit": "<40 hexadecimal characters>",
  "tag": "<the release tag, when the commit is one>",
  "licence": "MIT",
  "graph": "0.1.0",
  "change": {"patch": "change.patch", "sha256": "<of change.patch>", "branch": "refunds-pays-any-complaint",
             "message": "Refunds agent pays on any complaint"},
  "asks": [
    {"export": "exports/part/<name>.json", "command": "poisson-graph downstream <name>"},
    {"export": "exports/path/<id>.json", "command": "poisson-graph downstream --path <repo>:<path>"},
    {"export": "exports/working-tree.json", "command": "poisson-graph downstream --working-tree"},
    {"export": "exports/pull-request.json", "command": "poisson-graph downstream --pr --head refunds-pays-any-complaint"}
  ]
}
```

`tag` only where the pin is a release tag; `change` and the last two asks only for an example with
a change (`airline`). A part ask is named by the part's name: one ask answers for every node that
carries the name.

**`<name>/manifest.json`**: `{"graph": "<version>", "exports": [{"export", "command", "exit", "sha256", "id"}, …]}`,
one entry per ask in the asks' order. `--check` compares it with what it would write, as it does each export.

**`--check`'s output**: for each difference, one line naming the ask (its command as typed or its
export's path) and, where both sides are JSON, the first differing key path, its keys in order.

**Two variables**, for a run with no network, read only when set:

| Variable | What the command does with it |
|---|---|
| `GRAPH_EXAMPLES_WHEELS` | installs `poisson-graph==<version>` from this folder of wheels and from nowhere else (`pip install --no-index --find-links`) |
| `GRAPH_EXAMPLES_MIRRORS` | clones `<folder>/<name>` in place of `source.json`'s `repo`, and checks out the same pinned commit |

**The temporary folder** is made under `TMPDIR` (Python's `tempfile`), and every command the
command runs, pip and git included, has HOME inside it. Before asking about a pull request, the
clone's `origin/main` and `origin/HEAD` are set to the pinned commit, so the export's base does not
move when the remote's main does.
