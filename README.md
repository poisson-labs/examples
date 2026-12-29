# Poisson Labs examples

This repository holds the code each Poisson Labs example needs, and any mock world it runs in,
one folder per example. Examples that need only the tools (a pip install and the tools' own
commands) keep no code here, and a research post's code stays in that study's own repository.
Every example is written up, with the output of a stored run, on
[poissonlabs.ai/docs/examples](https://poissonlabs.ai/docs/examples/).

| Folder | What it is |
|---|---|
| [`back-office-agent`](back-office-agent/) | An operations agent on Claude in a synthetic payments back office, with Prove and Trace: whether it can move to a cheaper model, and catching a planted regression |
| [`customer-service-agent`](customer-service-agent/) | Prove set up by a coding agent on OpenAI's public airline customer-service demo, pointed at Claude: the two files it wrote, the review, the change, and the coding agent's session; then a second change, planted to pay out when it shouldn't |
| [`airline-fork-checks`](airline-fork-checks/) | The checks Poisson Labs' public fork of OpenAI's airline customer-service demo must pass: its licence and history, its setup file, and its conversations recorded through the lab's harness against a scripted provider |
| [`go1-two-policies`](go1-two-policies/) | Two versions of a walking policy for a simulated Go1 robot, compared on 49 conditions that are sealed in public before either is run on them: the reader `go1 verdict`, the failure rule, and the launcher that holds the run on Modal to $5. The list is written and the wiring checked; there are no results yet |
| [`airline-demo-package`](airline-demo-package/) | The source of the package `poisson-labs-demo`: a recorded comparison of the airline agents, before and after one planted change, that replays with no key; `build.py` writes the package from the public fork at one commit |

## Install

Each folder installs on its own, with Python 3.11 or later. For the back-office agent, which
installs Prove from PyPI with it:

```bash
git clone https://github.com/poisson-labs/examples
cd examples/back-office-agent
python3 -m venv .venv && source .venv/bin/activate
pip install . pytest
```

## Run one

No key and no spend: generate the synthetic world (about six minutes; it is checked against
the digests the repository pins), then run the keyless check of the agent's wiring.

```bash
python -m backoffice_world ensure world
BACKOFFICE_WORLD=world pytest tests
```

The sweeps call a model on your own key, with their cost stated before they spend; see
[`back-office-agent/README.md`](back-office-agent/README.md).

MIT licensed; see `LICENSE`.
