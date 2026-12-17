# Repair desk

A home-repair booking desk built on the OpenAI Agents SDK. A customer writes in; the desk finds
a technician's free slot, books the visit, takes a $40.00 deposit once the customer agrees to
it, moves or cancels a visit, refunds the deposit when the cancellation policy allows, and
sends a confirmation of each change. Its scheduling, payments and notifications services are
simulated in the process, so nothing here calls a real provider.

This is part 1 of a series that builds the agent step by step with Poisson Labs: the smallest
desk worth measuring, read by the lab from its first commit. Every name, number and contact in
it is made up.

## What is in it

| Path | What it holds |
|---|---|
| `src/repair_desk/agents.py` | the `desk` agent: its model, its six tools, and an output limit of 1,024 tokens on every call |
| `src/repair_desk/prompts/desk.md` | the desk's instructions, with the policy in seven rules |
| `src/repair_desk/policy.py` | the policy's numbers: the deposit, the 24-hour refund window and the 24-hour move window |
| `src/repair_desk/tools.py` | the six tools: `find_slots`, `book_visit`, `take_deposit`, `get_booking`, `cancel_or_move`, `send_confirmation` |
| `src/repair_desk/services/` | the three simulated services, each behind the one client the tools call |
| `src/repair_desk/world.py` | the world a conversation runs in: fourteen days of slots and three existing bookings, all counted from the desk's clock |
| `src/repair_desk/clock.py` | `today()`, the one place the desk reads the date |
| `src/repair_desk/turn.py` | `reply(history, message)`, one customer turn; an empty history starts a new conversation and a new world |
| `src/repair_desk/judges.py` | five outcome rules that read what the conversation did to the world |
| `scenarios/` | six customers, one file each |
| `poisson.toml` | the setup file the lab reads |

The policy holds where code can hold it: `take_deposit` charges only $40.00, once, for a visit
booked in the same conversation; `cancel_or_move` moves a visit once, up to 24 hours before it
starts, and makes the refund a cancellation is due itself. There is no refund tool. Whether the
customer said yes before the deposit was taken is held by the instructions alone, and is what
the lab's simulated customer shows.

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
in the same environment) and are skipped, saying why, without it. One more is skipped without
`poisson-graph`.

## With the lab

`poisson.toml` is the file `poisson init` proposes for this folder, accepted, with a cap typed
and the `[depends]` tables added by hand. `init` does not yet propose `pythonpath = ["src"]` for
a `src/` layout ([poisson-labs#65](https://github.com/poisson-labs/poisson-labs/issues/65)), so
that line is added by hand too. To check that the folder is ready:

```bash
pip install "poisson-labs>=0.1.2"
poisson doctor --dir .
```

A smoke run (one conversation of each scenario) and a baseline (30 of each, `[sweep]
replicates`) call the desk's model on your OpenAI key and the simulated customer's on your
Anthropic key, so they spend. The lab shows each plan's cost against `[cap] usd` and starts it
only when you approve it (`poisson approve NAME`). Keep the keys in a `.env` file, which
`.gitignore` leaves out.

MIT licensed; see `LICENSE` at the top of the repository.
