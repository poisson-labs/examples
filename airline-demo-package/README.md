# airline-demo-package

The source of the Python package `poisson-labs-demo`: a recorded comparison of the airline
customer-service agents, before and after one planted change, that replays on a machine that
holds no key.

The package carries five things:

- `repo/`: the agents' files, exactly as they are in the public fork
  [poisson-labs/openai-cs-agents-demo](https://github.com/poisson-labs/openai-cs-agents-demo)
  at commit `6ffe76832d57871299844084f5ff179e26b3acd2`;
- `change/`: the planted change, one line added to the refunds agent's instructions, as a
  patch with a one-line label;
- `tapes/`: the recorded conversations of both sides, the fork as it is (`base`) and the fork
  with the patch applied (`change`), on the same seeds. They were recorded on the fork's commit
  `969c5dbadabef3dd11d1d1640c087d574a05ea7b`, which differs from the commit above in two lines of
  `poisson.toml` alone, a file the agents do not read: it now names
  `python-backend/airline/__init__.py` among the agents' files and says 31 replicates, as many as
  were recorded, where it said 30. Each side's `manifest.json` names the commit it was recorded on;
- `demo.json`: the manifest that names all of it, at the commit `repo/` is taken from, with the
  design stated before the recording and what the recording cost. It holds no result: how the
  comparison comes out is for Prove to say when the demo is run;
- `left_out.json`: how many conversations each side holds of each scenario, and every
  conversation the recording left out, with the reason it gave (below).

## What this folder keeps

| File | What it is |
|---|---|
| `source.json` | the fork and the one commit `repo/` is taken from |
| `change/refunds_compensation.patch`, `change/LABEL` | the planted change and its label |
| `design.json` | the design, committed before anything was recorded: the change, the outcome it is expected to move, the scenarios, the replicates and the size of change the comparison was sized to catch |
| `tapes/base/`, `tapes/change/` | the recorded conversations of each side, with the `manifest.json` each side was sealed with |
| `recorded.json` | when and by what the recording was made, the models it called, and what each side cost |
| `demo.json` | the recording's own manifest, copied as it is; the build takes from it the commit the conversations were recorded on and the conversation the one-conversation run replays |
| `left_out.jsonl` | the lines of the recording's log that start each side's sweep and name every conversation left out, copied as they are |
| `packages.json` | every package installed where the recording ran, with its version |
| `pyproject.toml` | the package: its version, and the three packages the agents run on, each at the version the recording ran with |
| `build.py` | the one build step |
| `src/poisson_labs_demo/__init__.py` | the package's one module: the folder it is installed in, and the manifest |

The folder keeps no file of the fork. `build.py` writes `repo/` from git's own copy of the
commit, so the package cannot carry a second copy that has drifted from the fork.

## Conversations left out

When a model provider fails during the recording (the agents' provider or the simulated
customer's: a 429, a 5xx, a dropped connection, a time out), the harness does not record that
conversation and does not run it again. It leaves it out, and the recording's log names it with
the reason. A replay then holds exactly what was recorded, and a side may hold fewer
conversations of a scenario than the design's replicates.

Every conversation is recorded on the seed of one replicate: the first four bytes of the SHA-256
of `<salt>:<configuration>:<replicate>`, the same on both sides. So a conversation missing from
a side is known by its scenario, replicate and seed. `build.py` accepts a missing conversation
only when the recording's log gives a reason for it, and writes each one, with that reason, into
`left_out.json` beside `demo.json`, with each side's count of tapes for every scenario. When
nothing was left out, `left_out.json` says so in one line. `demo.json` keeps its eleven keys;
each side's `count` is the tapes that side holds.

The log's line is "A conversation of <scenario> was left out: <reason>." It may name its
conversation after the reason, "... was left out: <reason> (<side> side, replicate <k>, seed
<seed>)."; `build.py` reads both forms. What the brackets name must be a conversation that side
lacks, among the lines of that side's sweep, and no two lines may name the same one. The reason
written into `left_out.json` is the words before the brackets.

To take the log's lines from the recording's job folder:

```bash
grep -F -e "side started." -e "was left out: " <job folder>/log.jsonl > left_out.jsonl
cp <job folder>/demo.json demo.json
```

## Build it

Python 3.11 or later, git, and a checkout of the fork with its HEAD at the commit above.

```bash
git clone https://github.com/poisson-labs/openai-cs-agents-demo fork
git -C fork checkout --detach 6ffe76832d57871299844084f5ff179e26b3acd2

cd airline-demo-package
python3 -m venv .venv && source .venv/bin/activate
pip install build
python build.py --fork ../fork
python -P -m build --wheel
```

`python build.py --fork <checkout>` checks the folder and the checkout, then writes
`src/poisson_labs_demo/`: `repo/`, `change/`, `tapes/`, `demo.json`, `left_out.json`, `LICENSE` and
`NOTICE`.
Git ignores all of it. It refuses, writes nothing and says why when:

- the checkout's HEAD is any commit but the one `source.json` names, or the folder named is not
  a checkout;
- that commit differs from the one the conversations were recorded on, which the recording's
  `demo.json` names, in anything but the two lines of `poisson.toml` above: another file's bytes or
  mode, a file more or less, another line of that file; or the checkout does not hold the
  recording's commit, as a shallow one does not;
- the patch does not apply to the commit's files, changes more than one file, or changes another
  file than `design.json` names; `change/` holds anything beside the patch and its label;
- a tape is not the one its side's manifest sealed, a manifest names a tape that is not there,
  or a side holds a file its manifest does not name;
- a side holds no conversation of a scenario, more than the design's replicates, or one twice;
  a conversation is on a seed no replicate has, or the change side is not on the baseline's
  seeds; the two sides were recorded on two salts, on another commit than the
  recording's `demo.json` names or on other models than the fork's setup file names;
- a side lacks a conversation the recording's log gives no reason for, or the log names a
  conversation left out that the side holds, by count, by its seed or in its brackets; a line's
  brackets name the other side, a replicate the design lacks, a replicate with another's seed, or
  a conversation another line names; `left_out.jsonl` holds any other line;
- the recording's `demo.json` names a conversation for the one-conversation run that is not one
  of `flow1_seat_change`, is not its replicate 0 (the smoke conversation of a demo wheel is always
  the first), or has a tape the baseline does not hold;
- a tape holds an exchange with a judge, or none with the simulated customer although its
  conversation went past the agents' first turn (below);
- anything holds text shaped like a key, a request's headers or a path from somebody's machine;
- `recorded.json` states a cost that is not the sum of its tapes' exchanges, or holds a result;
- the package would declare a command, or its module would run code when imported;
- the wheel would weigh more than 12,000,000 bytes.

The customer's first line is the scenario's own: no model writes it, and the simulated
customer's model speaks only once the agents have answered it. A conversation whose agents never
finished that first turn (they ran into their own limit on steps while still calling tools) is
kept as recorded. Its tape holds the agents' exchanges and none with the customer, and every
answer of the six agents on it asks for a tool; `build.py` takes such a tape and refuses any
other that holds no exchange with the customer.

`python -P -m build --wheel` then makes the wheel in `dist/`. `-P` keeps this folder off
Python's import path, where `build.py` would be found in place of the wheel builder. Two builds
of the same folder give the same wheel, byte for byte.

## Checks

The checks this folder must pass are in [`tests/`](tests/), with how to run them.

MIT licensed. The files under `repo/` keep the fork's own licence, quoted whole in the
package's `NOTICE`.
