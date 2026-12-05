# airline-demo-package

The source of the Python package `poisson-labs-demo`: a recorded comparison of the airline
customer-service agents, before and after one planted change, that replays on a machine that
holds no key.

The package carries four things:

- `repo/`: the agents' files, exactly as they are in the public fork
  [poisson-labs/openai-cs-agents-demo](https://github.com/poisson-labs/openai-cs-agents-demo)
  at commit `969c5dbadabef3dd11d1d1640c087d574a05ea7b`;
- `change/`: the planted change, one line added to the refunds agent's instructions, as a
  patch with a one-line label;
- `tapes/`: the recorded conversations of both sides, the fork as it is (`base`) and the fork
  with the patch applied (`change`), every scenario and replicate on the same seeds;
- `demo.json`: the manifest that names all of it, with the design stated before the recording
  and what the recording cost. It holds no result: how the comparison comes out is for Prove to
  say when the demo is run.

## What this folder keeps

| File | What it is |
|---|---|
| `source.json` | the fork and the one commit `repo/` is taken from |
| `change/refunds_compensation.patch`, `change/LABEL` | the planted change and its label |
| `design.json` | the design, committed before anything was recorded: the change, the outcome it is expected to move, the scenarios, the replicates and the size of change the comparison was sized to catch |
| `tapes/base/`, `tapes/change/` | the recorded conversations of each side, with the `manifest.json` each side was sealed with |
| `recorded.json` | when and by what the recording was made, the models it called, and what each side cost |
| `packages.json` | every package installed where the recording ran, with its version |
| `pyproject.toml` | the package: its version, and the three packages the agents run on, each at the version the recording ran with |
| `build.py` | the one build step |
| `src/poisson_labs_demo/__init__.py` | the package's one module: the folder it is installed in, and the manifest |

The folder keeps no file of the fork. `build.py` writes `repo/` from git's own copy of the
commit, so the package cannot carry a second copy that has drifted from the fork.

## Build it

Python 3.11 or later, git, and a checkout of the fork with its HEAD at the commit above.

```bash
git clone https://github.com/poisson-labs/openai-cs-agents-demo fork
git -C fork checkout --detach 969c5dbadabef3dd11d1d1640c087d574a05ea7b

cd airline-demo-package
python3 -m venv .venv && source .venv/bin/activate
pip install build
python build.py --fork ../fork
python -P -m build --wheel
```

`python build.py --fork <checkout>` checks the folder and the checkout, then writes
`src/poisson_labs_demo/`: `repo/`, `change/`, `tapes/`, `demo.json`, `LICENSE` and `NOTICE`.
Git ignores all of it. It refuses, writes nothing and says why when:

- the checkout's HEAD is any commit but the one `source.json` names, or the folder named is not
  a checkout;
- the patch does not apply to the commit's files, changes more than one file, or changes another
  file than `design.json` names; `change/` holds anything beside the patch and its label;
- a tape is not the one its side's manifest sealed, a manifest names a tape that is not there,
  or a side holds a file its manifest does not name;
- a side lacks a conversation of any scenario and replicate, the change side is not on the
  baseline's seeds, or the two sides were recorded on two salts, on another commit or on other
  models than the fork's setup file names;
- a tape holds an exchange with a judge, or none with the simulated customer;
- anything holds text shaped like a key, a request's headers or a path from somebody's machine;
- `recorded.json` states a cost that is not the sum of its tapes' exchanges, or holds a result;
- the package would declare a command, or its module would run code when imported;
- the wheel would weigh more than 12,000,000 bytes.

`python -P -m build --wheel` then makes the wheel in `dist/`. `-P` keeps this folder off
Python's import path, where `build.py` would be found in place of the wheel builder. Two builds
of the same folder give the same wheel, byte for byte.

## Checks

The checks this folder must pass are in [`tests/`](tests/), with how to run them.

MIT licensed. The files under `repo/` keep the fork's own licence, quoted whole in the
package's `NOTICE`.
