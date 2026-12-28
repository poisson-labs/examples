"""The setup check: whether today's simulator still gives what was published in August, before any new condition runs.

It runs on twelve published conditions and has three parts, all of which must pass:

1. Across the twelve, the falls of each policy lie inside a band around the published totals.
2. On no single condition do today's falls differ from the published ones by more than chance
   allows: Fisher's exact test against the 32 published rollouts, at 0.01 shared over 24 tests.
3. The first policy against itself, on 1,000 fresh seeds a condition, reads as
   `no significant change` in Prove at 1 in 100. Any other word fails, and so does no word.

Parts 1 and 2 count falls by the rule; a rollout in which physics broke down is left out of its
condition's count.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from . import reading, records, rule, settled

FORWARD = settled.MOTIONS["forward"]        # every setup condition asks for a forward walk


def result(rollout_text: str, attempt: str = "first") -> dict:
    """The setup check's result from start 2's rollout file. `attempt` is `first` or `repeat`.

    The file is read as it is given: whether it is whole is the launcher's check, made before this one."""
    if attempt not in settled.SETUP_SALTS:
        raise ValueError(f"not an attempt: {attempt!r}")
    by_run: dict[tuple, list] = {}
    for r in records.read_rollouts(rollout_text):
        by_run.setdefault((r.run, r.condition - settled.SETUP_FIRST_CONDITION), []).append(r)
    places = range(len(settled.SETUP_CONDITIONS))
    outcomes = {key: [rule.outcome(r.m, FORWARD) for r in rows] for key, rows in by_run.items()}
    count = lambda run, s, what: sum(1 for o in outcomes.get((run, s), ()) if o == what)
    breakdowns = sum(1 for listed in outcomes.values() for o in listed if o == "error")

    # Part 1: each policy's falls across the twelve, inside its band.
    falls = {run: sum(count(run, s, "fell") for s in places) for run in ("v0", "v1")}
    inside = lambda total, band: band[0] <= total <= band[1]
    part_1 = {"v0_falls": falls["v0"], "v1_falls": falls["v1"],
              "passed": inside(falls["v0"], settled.SETUP_V0_BAND) and inside(falls["v1"], settled.SETUP_V1_BAND)}

    # Part 2: each condition against its 32 published rollouts.
    from poisson_prove import stats

    level = settled.SETUP_ONE_CONDITION_LEVEL / settled.SETUP_ONE_CONDITION_TESTS
    rows, part_2 = [], True
    for s in places:
        friction, percent, *published = settled.SETUP_CONDITIONS[s]
        row = {"friction": friction, "push_percent": percent}
        for run, was in zip(("v0", "v1"), published):
            now = count(run, s, "fell")
            of = len(outcomes.get((run, s), ())) - count(run, s, "error")
            p = float(stats.fisher_test(now, of, was, settled.PUBLISHED_ROLLOUTS)[1])
            part_2 = part_2 and p >= level                    # judged on the number itself, before it is rounded for the record
            row.update({f"{run}_now": now, f"{run}_of": of, f"{run}_p": round(p, 6)})
        rows.append(row)

    # Part 3: the first policy against itself.
    word = _twin_word(by_run, outcomes, attempt)
    part_3 = {"word": word, "passed": word == "no significant change"}
    return {"attempt": attempt, "part_1": part_1, "part_2": {"conditions": rows, "passed": part_2}, "part_3": part_3,
            "breakdowns": breakdowns, "passed": part_1["passed"] and part_2 and part_3["passed"]}


def _twin_word(by_run: dict, outcomes: dict, attempt: str) -> str | None:
    """Prove's word on the first policy's two runs of the same seeds, or None when nobody walked in either."""
    from poisson_prove.store import Store

    runs = {"setup-a": "v0-a", "setup-b": "v0-b"}
    if not any(o == "walked" for (run, _), listed in outcomes.items() if run in runs.values() for o in listed):
        return None             # an event that happened in neither run is not given to Prove
    labels = [f"{settled.SETUP_FIRST_CONDITION + s} floor {friction:g}, push {percent}% at {settled.PUBLISHED_PUSH_DIRECTION_DEG}"
              for s, (friction, percent, _, _) in enumerate(settled.SETUP_CONDITIONS)]
    with tempfile.TemporaryDirectory(prefix="go1-setup-") as folder:
        store = Path(folder) / "store"
        held = Store(store)
        for run_id, run in runs.items():
            reading.write_run(held, run_id, settled.SETUP_SALTS[attempt], [(label, FORWARD, by_run.get((run, s), [])) for s, label in enumerate(labels)])
        doc = reading.ask(store, "setup-a", "setup-b", "walked", len(labels), level=settled.SETUP_TWIN_LEVEL)
    return doc["verdict"]
