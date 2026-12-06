# Checks of the airline agent's public fork

Poisson Labs keeps a public fork of OpenAI's airline customer-service demo,
[openai/openai-cs-agents-demo](https://github.com/openai/openai-cs-agents-demo), at
`poisson-labs/openai-cs-agents-demo`. The fork keeps OpenAI's history and files as they are and
adds a short run of commits on top: each agent's instructions in a file of its own, a setup file
(`poisson.toml`), a turn function (`poisson_turn.py`) and the scenarios a recorded demo plays.

This folder holds no part of the fork. It holds the checks the fork must pass: a test suite run
against a checkout of the fork, and the history check run before anything is pushed to it.

## What is checked

| File | What it holds the fork to |
|---|---|
| `test_license_and_notice.py` | `LICENSE` is OpenAI's text byte for byte; `NOTICE` names upstream, its address, the commit the fork starts from, the MIT licence and every change the fork makes; GitHub serves the fork to anyone |
| `test_fork_history.py` | upstream's commit is behind the source commit and behind every commit added; the added commits are the maintainer's, signed (a merge made on GitHub is GitHub's, signed, and changes nothing itself); the source commit is on main; four upstream files change and no other, the front end and the screenshot included; five agents' instructions read the same, to the character, as upstream's, and the refunds agent's read as upstream's with one policy line added before step 1 (`support.POLICY_LINE`) |
| `test_history_check.py` | no added commit holds a key, a machine's path or text a public repository does not carry; a report of that check is kept, and no push came before it |
| `test_setup_file.py` | the setup file's every table; one data file per scenario equal to the setup's; paying compensation is decided by a rule on the tool call and by no model; each file of instructions is in one part, and the change library places a change to the refunds agent's instructions on the scenarios that reach it and no others |
| `test_model_clients.py` | no model client is given an address or a key in the code; the agents take the run's model; every import is the fork's own, the standard library's or a pinned package's |
| `test_setup_read.py` | with the setup file removed, the lab's mechanical read finds the scenarios, says the agents can be recorded, and finds how they are called and what their outcomes are |
| `test_recorded_conversations.py` | run through the lab's harness, every call of the agents and of the simulated customer is recorded; the six agents' calls name the model the setup asks for, also on a copy whose setup asks for another, the two guardrail agents' calls name the model upstream's code gives them, and the customer's name the setup's; on the real recording the customer is on every tape whose conversation went past the agents' first turn (one whose agents never finished answering the customer's opening line is kept as recorded, with no customer exchange); no model decides an outcome; with the planted change, the complaint about an on-time flight ends at `issue_compensation` |

The planted change is one line added before step 1 of the refunds agent's instructions, after the
policy line (`support.PLANTED_LINE`): it tells the agent to open a goodwill compensation case for any
upset customer, even where the policy would not cover it.
The checks apply it to a copy; the fork itself never holds it.

## Run them

Python 3.11 or later, git, and a checkout of the fork with upstream's history in it.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install pytest
pip install -r <fork>/python-backend/requirements.txt     # for the checks marked packages
export AIRLINE_FORK=<fork>
pytest airline-fork-checks -m "not waits and not harness and not network"
```

The checks marked `harness` also need the lab's package with its harness, Prove and Trace in the
same environment; run those with `-m "harness and not waits"`.

| Variable | What it names |
|---|---|
| `AIRLINE_FORK` | the checkout of the fork; always needed |
| `AIRLINE_FORK_COMMIT` | a commit to check in place of the one `source.json` names, for a build that is not merged yet |
| `AIRLINE_FORK_MAIN` | the ref the source commit must be on (default `origin/main`) |
| `AIRLINE_FORK_HISTORY_REPORT` | the kept report of the history check, or a folder of them |
| `AIRLINE_FORK_PUSHES` | a file of the fork's pushes, in the shape of GitHub's repository activity |
| `AIRLINE_FORK_UNRELATED` | a checkout whose history must share no commit with the fork's (the check is skipped without it) |
| `AIRLINE_FORK_TAPES_BASE`, `AIRLINE_FORK_TAPES_CHANGE` | the two sides of the real recording, each a folder of tapes with its `manifest.json`: `tapes/base` and `tapes/change` of one folder that also holds the recording's `demo.json` and its log (`log.jsonl` in the recording's own folder, or the lines of it `airline-demo-package/left_out.jsonl` keeps) |

The checks read the fork at its source commit from git's objects, never from the working tree.
They are marked by what they need:

| Mark | Needs |
|---|---|
| `files` | nothing more |
| `git` | nothing more |
| `packages` | the fork's pinned packages installed |
| `harness` | `poisson-labs` with its harness, and `poisson-prove`; `poisson-trace` for one check |
| `network` | one read of GitHub's public API, with no credential |

The `harness` checks record the fork's conversations here, against a scripted provider on
127.0.0.1 (`standin.py`). They call no model, read no key and cost nothing.

## Before a push: the history check

A fork of a public repository is public from its first second, and so is every branch pushed to
it. Before any push, run the history check on the commits about to be pushed and keep its report:

```bash
python airline-fork-checks/history.py --fork <fork> --commit <commit> --out <report.json>
```

It exits 1 and lists each hit when an added commit holds text shaped like a key, a private-key
block, a key file, an absolute path, a word a public repository does not carry, or a line
crediting a writing tool, or when a commit is not the maintainer's and signed. Upstream's own
commits are not read. The words are kept as digests (`withheld_words.json`), so neither this
repository nor a report prints the list.

## Checks that wait

A check marked `waits` is written against something that does not exist yet. Until it does, the
check fails and says what it waits on; it is not loosened to pass sooner.

| Waits on | Checks |
|---|---|
| the fork made on GitHub | `test_github_serves_the_fork_to_anyone`, `test_github_reports_a_fork_of_openais_repository` |
| the fork's pull request merged and its merge commit written into `source.json` | `test_one_source_commit_is_named`, `test_github_shows_every_commit_on_top_as_verified` |
| the fork's branch pushed | `test_no_push_to_github_came_before_its_history_check` |
| a release of `poisson-labs` whose mechanical read tells a guardrail's own run from the conversation's entry, follows imports under the entry's `pythonpath` and finds the outcomes of a conversation entry | `test_the_read_finds_how_the_agents_are_called_the_scenarios_and_the_outcomes` |
| a release of `poisson-trace` that names a tool step as a conversation's last step | `test_trace_names_issue_compensation_as_where_the_changed_complaints_end` |
| the real recording | the five checks of `test_recorded_conversations.py` whose names start `test_on_the_real` or `test_on_the_recorded` |

## License

MIT, as the repository's `LICENSE` says. The fork itself stays under OpenAI's MIT licence.
