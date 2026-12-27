# Checks of the folder the wheel is built from

The wheel `poisson-labs-demo` carries a recorded comparison of the airline agents: the agents'
files, one small change to them, and the recorded conversations of both sides, so that the
comparison replays on a machine that holds no key. This folder's parent is what that wheel is
built from. These are the checks it must pass.

The parent folder keeps the change as a patch, the recorded conversations (tapes), and a few
small documents. It keeps no file of the agents: `build.py` writes those from a checkout of the
public fork, at the one commit `source.json` names.

## What is checked

| File | What it holds the folder to |
|---|---|
| `test_source_folder.py` | the folder holds its documents, one patch, the tapes its manifests name, and the recording's own `demo.json` and the lines of its log that name what it left out; it holds no copy of any file of the fork; git ignores what the build writes; the project is built with hatchling, declares no command and requires three packages, each at one exact version, the ones the fork pins; `source.json` names the commit the fork's own checks name; both READMEs say what they must; no text file carries a word this repository does not use, a key or a machine's path; the design was committed before the recording was made |
| `test_build_refusals.py` | `build.py` refuses a checkout at any commit but the named one (earlier, later, absent, or no checkout at all), a named commit that differs from the one the conversations were recorded on in anything but two lines of the setup file, and a folder with any one thing wrong with it, listed in the file; a refusal exits non-zero, says why, and writes nothing; a conversation that ended inside the agents' first turn builds with no exchange of the simulated customer on its tape |
| `test_built_package.py` | what the build writes: `repo/` is the fork's commit file for file, read from git and never from the working tree, and differs from the commit the conversations were recorded on in two lines of the setup file; `demo.json` holds eleven keys, each equal to the document it comes from, and no result; each side holds at least one and at most the design's replicates of every scenario, each on a replicate's own seed and the change side on the baseline's, every one missing named with its reason, with no judge, and with the simulated customer on every tape whose conversation went past the agents' first turn; the patch applies and adds one line to one file; the licence and the notice are there; importing the package starts nothing |
| `test_left_out.py` | a recording that left conversations out builds: `demo.json` keeps its eleven keys and each side's true count, and `left_out.json` names every conversation left out by side, scenario, replicate and seed, with the reason the recording's log gives, whether the log's line gives the reason alone or names its conversation in brackets after it; with nothing left out it says so in one line; the conversation the one-conversation run replays is the recording's own, and the baseline holds its tape |
| `test_wheel.py` | two builds give the same wheel bytes; the wheel carries the built package and no more, with the fork's file modes; it declares no command; its requirements are the three packages at the fork's pins; it is within the size budget |
| `test_pypi_name.py` | the name is held on PyPI by a release that carries no demo; nothing was uploaded between that release and the first one that carries a demo |

The size budget is one constant, `WHEEL_BYTE_BUDGET` in `demo_folder.py`. The commit, the models,
the change and what the recording cost are written in no check: each is read from `source.json`,
`design.json`, `recorded.json`, the patch, the tapes or the fork.

## Run them

Python 3.11 or later, git, and a checkout of the fork.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install pytest build hatchling
export AIRLINE_FORK=<fork>
pytest airline-demo-package/tests -m "not waits and not network"
```

| Variable | What it names |
|---|---|
| `AIRLINE_FORK` | a checkout of the fork with its HEAD at the commit `source.json` names; needed by the `git`, `build` and `wheel` checks |
| `AIRLINE_DEMO_WHEEL` | the built wheel meant for PyPI; it is held to being, byte for byte, what the folder builds |
| `AIRLINE_DEMO_FOLDER` | a folder to check in place of this one, for a trial build |

A check never builds in the folder itself. It copies the folder's own files to a temporary place
and runs `python build.py --fork <fork>` and `python -P -m build --wheel` there. `-P` keeps the
folder off Python's import path, where `build.py` would be found in place of the wheel builder.

| Mark | Needs |
|---|---|
| `files` | nothing more |
| `git` | the checkout of the fork, or the folder's own history |
| `build` | the checkout of the fork |
| `wheel` | the packages `build` and `hatchling` |
| `network` | one read of PyPI's public record, with no credential |

The checks call no model, read no key and cost nothing.

## Checks that wait

A check marked `waits` is written against something that does not exist yet. It fails, saying
what it waits on, until that exists, and it is never loosened to pass sooner. Run them with
`-m waits`.

| Check | Waits on |
|---|---|
| `test_the_design_was_committed_before_the_first_conversation_was_recorded` | the recording's tapes in the folder |
| `test_the_wheel_requires_the_versions_the_recording_ran_with` | the recording, and its `packages.json` in the folder |
| `test_the_wheel_built_from_the_recording_is_within_the_size_budget` | the wheel built from the recording, named by `AIRLINE_DEMO_WHEEL` |
| `test_pypi_serves_the_first_version_as_one_wheel_and_nothing_else` | the first upload of the wheel that carries the demo |
| `test_the_wheel_pypi_serves_is_the_named_wheel` | that upload, and that wheel named by `AIRLINE_DEMO_WHEEL` |

Tapes that cost nothing are stand-ins, not a recording: the first three checks say so and stay
red on them.

## Words

`words_not_used.json` and `../../airline-fork-checks/withheld_words.json` list words and phrases
as SHA-256 digests, so that the lists do not spell them out. To add one, add the
digest of its lower-case text, its words joined by single spaces.
