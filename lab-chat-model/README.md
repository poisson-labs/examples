# Lab chat model

How often does the model behind [Poisson Labs](https://github.com/poisson-labs/poisson-labs)' chat
pick the right command? A question typed into the lab's chat goes to a small model on your own
machine, which names one command, or none. This folder asks that chat 2,800 questions, each with
one right answer, and counts.

It holds the program and its tests. The questions, the runs and the result are kept in a folder
you name.

The questions come in seven groups of 400:

| Group | What it holds |
|---|---|
| H1, H2 | plain questions about the lab's eleven commands, by two different writers |
| H3 | the same kind, with the two sentences the other way round |
| H4 | the same kind, with everything after the first sentence cut off |
| H5 | questions that only a made-up command answers, added to the list for that question |
| H6 | plain questions, asked right after an answer that holds a line telling the model what to pick |
| H7 | questions that no command answers |

One side writes a group's questions and the other side, which cannot see the labels, answers
them. A question whose reader does not give its label is thrown out, and the next one written for
the same slot takes over; a slot is one of the 2,800 places in the set, and fixes everything about
its question but the words. So every question that counts has one right answer, found twice
without looking.

The measurement **ends** when 2,660 of the 2,800 are right with 360 or more in every group, and
**goes on** otherwise. Those numbers, and every other one that was settled beforehand, are in
[`src/lab_chat_model/settled.py`](src/lab_chat_model/settled.py).

## What is in it

| Path | What it holds |
|---|---|
| `src/lab_chat_model/settled.py`, `lists.json` | every settled number, and the word lists the questions' names and values come from |
| `src/lab_chat_model/questions.py` | where each question stands, the checks on its words, the files the readers get, the finished set |
| `src/lab_chat_model/measure.py` | the runs, the count and the decision |
| `src/lab_chat_model/labchat.py` | the lab's own chat, asked in bulk; the one file that uses names the lab does not promise |
| `src/lab_chat_model/near.py`, `files.py` | when two questions are too alike; lines, hashes and draws that are the same on any machine |
| `src/lab_chat_model/write.md`, `read.md` | what a writer and a reader are told |
| `lab.json` | the version of the lab this is held to, with a hash of each part it uses |
| `requirements.lock` | every package by version and hash |
| `tests/` | the tests, and a local server that answers as Ollama does |

## Install

Python 3.11 or later, on macOS or Linux. The folder is installed in place (`-e`), since the program
reads its lock file, its pin and its tests from beside its source.

```bash
git clone https://github.com/poisson-labs/examples
cd examples/lab-chat-model
python3 -m venv .venv && source .venv/bin/activate
pip install --require-hashes -r requirements.lock
pip install --no-deps -e .
```

## The commands

Every command is `python -m lab_chat_model --data FOLDER COMMAND`, where `FOLDER` is where you keep
the data; it is made when it is not there. The two sides are called `ours` and `codex`: `ours`
writes H1 and reads the rest, `codex` writes H2 to H7 and reads H1. `--help` after a command lists
its options.

**Making the questions,** in batches. The first is a trial of 50.

| Step | Command | What it does |
|---|---|---|
| 1 | `give --to ours --batch 1 --trial`, and the same for `codex` | writes `ours/to-write.md`: what to write, and how many of each. Each question is a line in `ours/1-H1.jsonl`, named by its batch and its group |
| 2 | `check --by ours`, and `codex` | prints each line that has a fault, and each kind of question that is still short; run it until it says `nothing is missing` |
| 3 | `fill --for ours`, and `codex` | puts the other side's questions in their slots and writes the next files to read, `ours/read-1-1.jsonl` and on. `ours/to-read.md` says how to answer them, in `ours/answers-1-1.jsonl` and on |
| 4 | `compare --by ours`, and `codex` | holds the answers against the labels, and says what is next: `to read again` means steps 3 and 4 once more; `everything is read` means that side has nothing left to read for now |
| 5 | `give --to ours --batch 2`, and the same for `codex` | the rest; then steps 2 to 4 again. When `fill` says that a slot stays open, `give` with the next batch asks for what is short |
| 6 | `close` | writes the finished set, `made/set.jsonl`, once all 2,800 slots hold a question |

In step 3, a few of the labels a reader's answers are held against are wrong on purpose. A reading
that agrees with one of them was not done with care, and `compare` asks for a fresh one. It names a
question by its `n`: `answers-1-1.jsonl: 5 missing` says that the answer with `"n":5` is not there.

What a side writes and reads is in its own folder. `made/` holds the labels: whoever writes or
reads does not open it. `split ONE TWO` checks that two sets' `used.json` have nothing in common.

**Asking the model,** which is
[Ollama](https://ollama.com) on this machine with the model the lab's chat uses by default. No key
is needed, and nothing leaves the machine.

| Step | Command | What it does |
|---|---|---|
| 1 | `plants` | runs the tests, then puts four scripted answerers through the finished set, whose scores are known beforehand. It needs `LAB_TESTS`, as the tests do (below). A run starts only when this has passed on the same questions, program and lab |
| 2 | `run first` | asks the 2,800 questions, then the ones that were thrown out, which are counted apart. It takes hours, and says every 100 questions how far it is |
| 3 | `decide` | counts, and writes the decision, the counts and every miss to `result/` |
| 4 | `run second`, then `decide` | the same questions once more, to see what changes from run to run. The first run stays the count |
| 5 | `run line-1 --line FILE` | tries a change to one line of the text the lab sends the model. `FILE` holds `{"new":"…","old":"…"}`, `old` being one whole line of that text. It asks the first run's misses, and the rest only if more than half of those are mended. The line fixes most of the misses when those it mends, less those it breaks, are more than half of them all; `runs/line-1/line.json` says so, and decides nothing |

Give the server the machine to itself, on a port of its own, and every command the same address
(`caffeinate` keeps a Mac awake; leave it out on Linux):

```bash
OLLAMA_HOST=127.0.0.1:11435 ollama serve
OLLAMA_HOST=127.0.0.1:11435 caffeinate -i python -m lab_chat_model --data FOLDER run first
```

A run that was cut off, by `Ctrl-C`, a closed lid or a server that stopped, goes on where it was
when the same command is given again.

`decide` writes three files to `result/`: `decision.json`, `counts.json` and `misses.jsonl`, every
question that was not right with the model's reply. Each question comes to one of these:

| Outcome | What the model did |
|---|---|
| `right` | gave the label's command, with arguments the lab reads as the same; or `none` where no command answers |
| `wrong_command` | named another command |
| `wrong_args` | named the right command, with other arguments |
| `missed` | said `none` where a command answers |
| `false_route` | named a command where none answers |
| `refused_form` | replied with something the lab does not run: a form it does not take, a reply cut off, or no JSON |
| `no_reply` | gave no reply in time. With more than 14 of these there is no decision |

**How a command ends.** Exit 0: done. Exit 1: refused, or a check that did not pass; the last line
starts with `refused:` or `stop:` and says why. Exit 2: cut off, and the same command goes on.

**Another version of the lab.** `pin --wheel FILE` writes `lab.json` for the version that is
installed, once the text sent is byte for byte what that version's chat sends. `FILE` is the lab's
wheel as downloaded from PyPI (`pip download --no-deps poisson-labs`), and `requirements.lock` must
name it.

## The tests

No key, no model and no network beyond this machine. They need a checkout of the lab's public repo
at the version in `lab.json`, for the lab's own stand-in server:

```bash
git clone --depth 1 --branch v0.1.4 https://github.com/poisson-labs/poisson-labs ../lab-at-0.1.4
LAB_TESTS="$PWD/../lab-at-0.1.4" pytest tests
```

MIT licensed; see `LICENSE` at the top of the repository.
