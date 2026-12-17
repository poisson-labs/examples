# Repair desk

A home-repair booking desk built on the OpenAI Agents SDK. A customer writes in; the desk finds
a technician's free slot, books the visit, takes a $40.00 deposit once the customer agrees to
it, moves or cancels a visit, refunds the deposit when the cancellation policy allows, and
sends a confirmation of each change. Its scheduling, payments and notifications services are
simulated in the process, so nothing here calls a real provider.

This is part 1 of a series that builds the agent step by step with Poisson Labs: the smallest
desk worth measuring, read by the lab from its first commit. Every name, number and contact in
it is made up.

This folder holds its tests first. The desk itself follows in a later change and is built to
pass them.

## Install

Python 3.11 or later.

```bash
git clone https://github.com/poisson-labs/examples
cd examples/repair-desk
python3 -m venv .venv && source .venv/bin/activate
pip install . pytest
```

## The tests

No key and no network: every model call in them goes to a scripted stand-in for the SDK's
model, and every test runs with the network turned off.

```bash
pytest
```

The tests marked `lab` read the folder with Poisson Labs (`pip install "poisson-labs>=0.1.2"`
in the same environment) and are skipped, saying why, without it.

MIT licensed; see `LICENSE` at the top of the repository.
