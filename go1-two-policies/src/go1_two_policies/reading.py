"""The reading: the recorded rollouts held to the seal, written into Prove, compared, and put into words.

Nothing here runs a robot. The reader takes the stored measurements of every rollout, works each
outcome out again with the failure rule, writes four runs into a Prove store of its own, and asks
Prove for three comparisons, each as the program `poisson-prove diff` gives it:

    held-out conditions, walked      the claim
    plain conditions, walked         that nothing ordinary got worse
    held-out conditions, fell        the published failure rule, for comparison only

Before it reads anything it holds the code that is running, and every file it reads, to the sealed
list, and refuses when one of them is not what was sealed.
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

from . import conditions, records, rule, settled

READINGS = (("held_out", "held-out", "walked"), ("plain", "plain", "walked"), ("falls_only", "held-out", "fell"))
WORDS = ("safer", "worse", "trade", "no significant change", "too small to tell")
HORIZON_S = settled.RULE["steps"] * settled.RULE["step_s"]

TITLE = "Two Go1 policies on 37 conditions held out from training, and on 12 plain ones"
MEANS = ("Held out from training means: the condition lies outside everything either training run could have drawn, by the "
         "training code's own limits, either on floor friction or by a push that is both longer and carries more momentum than "
         "any one kick; and neither policy had been run on it when the list was published.")
HEADINGS = {"held_out": "Held-out conditions (37)", "plain": "Plain conditions (12)", "falls_only": "Falls only (37)"}
CAPTIONS = {"held_out": "McNemar's exact test, corrected across the 37 held-out conditions.",
            "plain": "McNemar's exact test, corrected across the 12 plain conditions.",
            "falls_only": "The published failure rule on these conditions. It makes no claim here."}


class Refused(ValueError):
    """The reader will not read this. `str()` gives the words that follow `Refused: `."""


# ---------------------------------------------------------------- held to the seal

def _package_differs(folder: Path) -> bool:
    """Whether the package that is running is anything but the files under this folder's `src/`."""
    running, here = Path(__file__).resolve().parent, (Path(folder) / "src" / "go1_two_policies").resolve()
    if running == here:
        return False
    listed = lambda root: {p.relative_to(root).as_posix(): p for p in root.rglob("*.py") if "__pycache__" not in p.parts}
    ours, theirs = listed(running), listed(here)
    return set(ours) != set(theirs) or any(ours[name].read_bytes() != theirs[name].read_bytes() for name in ours)


def held_to_the_seal(folder: Path, record: str = "record") -> dict:
    """Everything the verdict reads, after it and the code have been held to the seal. Raises Refused or records.WrongForm.

    `folder` is the example's folder; `record` names the folder of results in it: ours, or one of a run of
    one's own. Returns the sealed list, start 3's record, the rollout file's text, and the two records that
    rule 5 reads."""
    folder = Path(folder)
    ours = record == "record"
    rel = lambda name: f"{record}/{name}"
    if not (folder / rel("start-3.json")).is_file():
        raise Refused("there are no results yet.")
    start_3 = records.read(folder, rel("start-3.json"), records.start_form(3))
    packed = folder / record / start_3["rollouts_file"]
    if Path(start_3["rollouts_file"]).name != start_3["rollouts_file"] or not packed.is_file():
        raise Refused("there are no results yet.")

    # The code is the sealed code, and the package that is running is that code.
    raw = (folder / conditions.FILE).read_bytes() if (folder / conditions.FILE).is_file() else None
    if raw is None:
        raise Refused(f"{conditions.FILE} differs from what was sealed.")
    sealed = conditions.parse(raw)
    if records.code_sha256(folder) != sealed["code"]["sha256"]:
        raise Refused("the code here is not the code that was sealed.")
    if _package_differs(folder):
        raise Refused("the installed go1 is not this folder's code. Run: pip install .")

    # The files are the sealed files.
    differs = lambda file: Refused(f"{file} differs from what was sealed.")
    if records.sha256(raw) != start_3["conditions_sha256"] or conditions.not_as_settled(sealed):
        raise differs(conditions.FILE)
    try:
        conditions.check(sealed["conditions"])
    except ValueError:
        raise differs(conditions.FILE) from None
    start_1 = rel("start-1.json")
    if ours and records.file_sha256(folder / start_1) != sealed["start_1"]["result_sha256"]:
        raise differs(start_1)
    named = (("record/checks.json", sealed["start_1"]["checks_sha256"]), ("policies/policies.json", sealed["files"]["policies_list_sha256"]),
             ("record/look.json", sealed["files"]["look_sha256"]), ("record/falls.json", sealed["files"]["falls_sha256"]))
    for file, sha in named:
        if records.file_sha256(folder / file) != sha:
            raise differs(file)
    if not (folder / start_1).is_file():
        raise differs(start_1)
    first = records.read(folder, start_1, records.start_form(1))
    if not ours:        # another run's first start: not our result, and still on the sealed code, policies, lock file and robot model
        same = (first["code_sha256"] == sealed["code"]["sha256"] and first["policies"] == sealed["policies"]
                and first["lock_sha256"] == sealed["lock"]["sha256"] and first["robot_model_sha256"] == sealed["robot_model"]["sha256"])
        if not same:
            raise differs(start_1)
    checks = records.read(folder, "record/checks.json", records.CHECKS)

    # The rollout file is whole: the one check the launcher made before it kept the result.
    try:
        text = records.ungz(packed.read_bytes())
        rollouts = records.check_rollouts(text, start=3, sha256=start_3["rollouts_sha256"])
    except (ValueError, OSError, EOFError) as e:
        raise Refused(f"{str(e).rstrip('.')}.") from None
    return {"sealed": sealed, "start_3": start_3, "rollouts": rollouts, "checks": checks, "start_1": first}


def no_stored_pass(checks: dict, start_1: dict) -> bool:
    """Rule 5: a check has no stored pass, or its plant passed, or one of the names is missing."""
    def lacks(listed, names) -> bool:
        by_name = {c["name"]: c for c in listed}
        return any(name not in by_name or not (by_name[name]["passed"] and by_name[name]["plant_failed"]) for name in names)
    return lacks(checks["checks"], settled.STORED_CHECKS) or lacks(start_1["result"]["checks"], settled.START_1_CHECKS)


def setup_failed_twice(folder: Path, record: str = "record") -> bool:
    """Rule 6: the setup check and its one repeat are both in the folder, and neither passed."""
    results = []
    for name in ("start-2.json", "start-2-repeat.json"):
        if not (Path(folder) / record / name).is_file():
            return False
        results.append(records.read(folder, f"{record}/{name}", records.start_form(2))["result"]["passed"])
    return not any(results)


# ---------------------------------------------------------------- into Prove, and out of it

def _episodes(run_id: str, label: str, asked, rollouts) -> list:
    """One condition's rollouts as Prove's rows, each outcome worked out by the rule from its stored measurements."""
    from poisson_prove.store import EpisodeRecord, config_hash

    config = {"condition": label}
    hashed = config_hash(config)
    out = []
    for r in rollouts:
        what = rule.outcome(r.m, asked)
        broke = what == "error"
        fell_at = round(r.m["fall_step"] * settled.RULE["step_s"], 2) if what == "fell" else HORIZON_S
        out.append(EpisodeRecord(
            run_id=run_id, config_hash=hashed, config=config, seed=r.seed, replicate_index=r.repeat,
            outcome=None if broke else what, t=None if broke else fell_at, horizon=None if broke else HORIZON_S, confidence=None, meta={},
            error=f"physics broke down at {r.m['breakdown_step'] * settled.RULE['step_s']:.2f} s" if broke else None,
            wall_time=0.0, backend_meta={}))
    return out


def write_run(store, run_id: str, salt: str, listed) -> None:
    """One run into a Prove store. `listed` is, for each condition in order: its label, its asked motion and its rollouts."""
    from poisson_prove.store import RunManifest
    from poisson_prove.trace import Declaration

    declared = Declaration(outcomes=settled.OUTCOMES, failures=settled.FAILURES, successes=settled.SUCCESSES)
    store.create_run(RunManifest(
        run_id=run_id, name=run_id, target_id="go1-two-policies", backend="recorded", run_salt=salt, t_unit="s",
        axis_types={"condition": "categorical"}, environment={"max_mde_accepted": settled.PROVE["accepted_change"]}, declared=declared))
    rows = []
    for label, asked, rollouts in listed:
        rows += _episodes(run_id, label, asked, rollouts)
    store.append(run_id, rows)
    store.mark_complete(run_id)


def ask(store: Path, first: str, second: str, event: str, n_tests: int, level: float | None = None) -> dict:
    """One comparison, as the program `poisson-prove diff` prints it, held to what this example expects of it."""
    cmd = [sys.executable, "-m", "poisson_prove", "diff", first, second, "--event", event, "--store", str(store), "--json",
           "--permutations", str(settled.PROVE_PERMUTATIONS)]
    if level is not None:
        cmd += ["--q", str(level)]
    done = subprocess.run(cmd, capture_output=True, text=True)
    unexpected = lambda key: Refused(f"Prove's answer is not the one expected: {key}.")
    if done.returncode != 0:
        raise unexpected("exit code")
    try:
        doc = json.loads(done.stdout)
    except ValueError:
        raise unexpected("json") from None
    expected = (("schema", settled.PROVE_SCHEMA), ("method", settled.PROVE["method"]), ("verdict_rule", settled.PROVE_VERDICT_RULE),
                ("q", settled.PROVE["level"] if level is None else level), ("threshold", settled.PROVE["accepted_change"]),
                ("threshold_source", "recorded"), ("seed_identity_match", True), ("n_tests", n_tests))
    for key, value in expected:
        got = doc.get(key) if isinstance(doc, dict) else None
        if type(got) is not type(value) and not (isinstance(value, float) and isinstance(got, (int, float)) and not isinstance(got, bool)):
            raise unexpected(key)
        if got != value:
            raise unexpected(key)
    if doc.get("verdict") not in WORDS:
        raise unexpected("verdict")
    return doc


def cells(doc: dict, event: str, labels) -> dict:
    """What is read of each condition, by its label: whether it counts, which way, and the two limits.

    A cell is matched to its condition by its label and never by its place: Prove lists them in an order of its own."""
    unexpected = lambda key: Refused(f"Prove's answer is not the one expected: {key}.")
    by_event = doc.get("by_event")
    if not isinstance(by_event, dict) or not isinstance(by_event.get(event), dict) or not isinstance(by_event[event].get("cells"), list):
        raise unexpected("by_event")
    found = {}
    for cell in by_event[event]["cells"]:
        try:
            label = cell["config"]["condition"]
        except (KeyError, TypeError):
            raise unexpected("cells") from None
        if label in found or label not in labels:
            raise unexpected("cells")
        counts, way = cell.get("holm_one_sided"), cell.get("holm_one_sided_direction")
        if not isinstance(counts, bool):
            raise unexpected("holm_one_sided")
        if way not in ("higher", "lower", None) or (counts and way is None):
            raise unexpected("holm_one_sided_direction")
        limits = []
        for key in ("mde_rise_verdict", "mde_fall_verdict"):
            value = cell.get(key, False)
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)):
                raise unexpected(key)
            limits.append(None if value is None else round(float(value), 6))        # Prove can give 0.057600000000000005
        found[label] = {"counts": counts, "way": way if counts else None, "rise_limit": limits[0], "fall_limit": limits[1]}
    if set(found) != set(labels):
        raise unexpected("cells")
    for way, key in (("higher", "n_holm_higher"), ("lower", "n_holm_lower")):
        total = by_event[event].get(key)
        if isinstance(total, bool) or total != sum(1 for c in found.values() if c["way"] == way):
            raise unexpected(key)
    return found


# ---------------------------------------------------------------- the three readings, and the rules that stop a gain

def read(store: Path, listed: list[dict], rollouts, *, checks_ok: bool = True, setup_twice: bool = False) -> dict:
    """Everything the verdict speaks of, from the 49 conditions and the checked rollouts of start 3.

    Writes the four runs into a new store at `store`, and asks Prove for the three comparisons unless physics
    broke down in more than 1 in 100 rollouts of a condition, in which case there is no verdict."""
    from poisson_prove.store import Store

    by_run: dict[tuple, list] = {}
    for r in rollouts:
        by_run.setdefault((r.run, r.condition), []).append(r)
    counted = {}
    for c in listed:
        asked = conditions.asked(c)
        counted[c["number"]] = {}
        for run in conditions.RUNS:
            tally = {"walked": 0, "fell": 0, "stalled": 0, "error": 0}
            for r in by_run[(run, c["number"])]:
                tally[rule.outcome(r.m, asked)] += 1
            counted[c["number"]][run] = tally

    held = Store(store)
    for set_ in ("held-out", "plain"):
        for run in conditions.RUNS:
            write_run(held, f"{set_}-{run}", settled.SALT,
                      [(c["label"], conditions.asked(c), by_run[(run, c["number"])]) for c in listed if c["set"] == set_])

    most = settled.RULE["most_breakdown_share"]
    lost = lambda c, run: counted[c["number"]][run]["error"]
    facts = {"rollouts": len(rollouts), "breakdowns": sum(lost(c, run) for c in listed for run in conditions.RUNS),
             "broke": [c for c in listed if any(lost(c, run) > most * len(by_run[(run, c["number"])]) for run in conditions.RUNS)]}
    for key, set_, event in READINGS:
        mine = [c for c in listed if c["set"] == set_]
        rows = []
        for c in mine:
            k = counted[c["number"]]
            of = lambda run: len(by_run[(run, c["number"])]) - k[run]["error"]        # rollouts less breakdowns
            rows.append({"number": c["number"], "label": c["label"], "v0_events": k["v0"][event], "v0_of": of("v0"),
                         "v1_events": k["v1"][event], "v1_of": of("v1"), "counts": False, "way": None, "rise_limit": None, "fall_limit": None})
        word = None
        happened = any(r["v0_events"] or r["v1_events"] for r in rows)       # an event that happened in neither run is not given to Prove
        if happened and not facts["broke"]:
            doc = ask(store, f"{set_}-v0", f"{set_}-v1", event, len(mine))
            read_ = cells(doc, event, [c["label"] for c in mine])
            for row in rows:
                row.update(read_[row["label"]])
            word = doc["verdict"]
        facts[key] = {"event": event, "word": word, "rows": rows}

    whole = lambda r: r["v0_of"] == r["v1_of"] == settled.ROLLOUTS_PER_CONDITION     # one breakdown keeps a condition off both lists
    walks = facts["held_out"]["rows"]
    facts["always_failing"] = [r["number"] for r in walks if whole(r) and r["v0_events"] == r["v1_events"] == 0]
    facts["never_failing"] = [r["number"] for r in walks if whole(r) and r["v0_events"] == r["v1_events"] == settled.ROLLOUTS_PER_CONDITION]
    facts["reasons"] = reasons(facts, checks_ok, setup_twice)
    facts["called_a_gain"] = not facts["reasons"]
    return facts


def reasons(facts: dict, checks_ok: bool, setup_twice: bool) -> list[int]:
    """The numbers of the rules that stop a gain, rising. With no verdict, rules 1 to 3 have no word to be judged by."""
    out = []
    if facts["broke"]:
        out.append(4)
    else:
        if facts["held_out"]["word"] != "safer":
            out.append(1)
        plain = facts["plain"]
        if any(r["way"] == "lower" for r in plain["rows"]) or plain["word"] not in ("no significant change", "safer"):
            out.append(2)
        if facts["falls_only"]["word"] in ("worse", "trade"):
            out.append(3)
    if not checks_ok:
        out.append(5)
    if setup_twice:
        out.append(6)
    return out


def words(facts: dict) -> list:
    """The three words, in the order of the readings; None where there is none."""
    return [None if facts["broke"] else facts[key]["word"] for key, _, _ in READINGS]


# ---------------------------------------------------------------- in words

def _names(rows) -> str:
    return "; ".join(r["label"] for r in rows)                # a label holds commas, so labels are parted by semicolons


def _points(share: float) -> str:
    return f"{math.ceil(round(share * 1000, 6)) / 10:.1f}"     # in a sentence: points, rounded up to one decimal


def _up3(share) -> str:
    return "none" if share is None else f"{math.ceil(round(share * 1000, 6)) / 1000:.3f}"       # in a table: rounded up to three places


def _limits(rest, named: bool) -> str:
    """What a drop on the plain conditions that did not get worse could not have hidden. `named`: others were named before them."""
    if not rest:
        return ""
    none, some = [r for r in rest if r["fall_limit"] is None], [r for r in rest if r["fall_limit"] is not None]
    head = " What it couldn't have detected: "
    if not some:
        on = _names(rest) if len(rest) == 1 else f"the other {len(rest)}" if named else f"all {len(rest)}"
        return head + f"on {on}, no drop could have been caught 4 times in 5."
    on = _names(some) if len(some) == 1 else f"any one of the other {len(some)}" if named or none else "any one of them"
    drop = f"a drop of {_points(max(r['fall_limit'] for r in some))} points is caught at least 4 times in 5. "
    drop += "Below that, a drop is caught less often." if len(some) == 1 else "Below a condition's own figure in the table, a drop is caught less often."
    return head + (f"on {_names(none)}, no drop could have been caught 4 times in 5. On " if none else "on ") + f"{on}, {drop}"


def _plain(rows) -> str:
    worse = [r for r in rows if r["way"] == "lower"]
    head = (f"On the {len(rows)} plain conditions, {len(worse)} got significantly worse: {_names(worse)}." if worse
            else f"On the {len(rows)} plain conditions, none got significantly worse.")
    return head + _limits([r for r in rows if r["way"] != "lower"], bool(worse))


def _moved(rows, event: str) -> str:
    up, down = [r for r in rows if r["way"] == "higher"], [r for r in rows if r["way"] == "lower"]
    if event == "walked":
        said = (f"The second policy kept walking significantly more often than the first on {len(up)} of the {len(rows)} conditions, "
                f"and significantly less often on {len(down)}.")
        return said + (f" Less often on: {_names(down)}." if down else "")
    said = (f"The second policy fell significantly less often than the first on {len(down)} of the {len(rows)} conditions, "
            f"and significantly more often on {len(up)}.")
    return said + (f" More often on: {_names(up)}." if up else "")


def _both(walks, falls) -> str:
    if any(r["way"] == "higher" for r in walks) and any(r["way"] == "higher" for r in falls):
        return " So on these conditions the second policy walks more often somewhere and falls more often somewhere."
    return ""


def _table(rows) -> list[str]:
    """One line a condition: the event's share under each policy, their difference, whether it counts, and the two limits."""
    wide = max(len("condition"), *(len(r["label"]) for r in rows)) + 2
    out = [f"{'condition':{wide}}first  second  change  counts  caught 4 in 5: rise, fall"]
    for r in rows:
        first, second = (f"{r[run + '_events'] / r[run + '_of']:.3f}" for run in ("v0", "v1"))       # events over rollouts less breakdowns
        counts = {"higher": "more", "lower": "less"}.get(r["way"], "no")
        out.append(f"{r['label']:{wide}}{first}  {second}   {float(second) - float(first):+.3f}  {counts:6}  "
                   f"{_up3(r['rise_limit'])}, {_up3(r['fall_limit'])}")
    return out


def printed(facts: dict, *, sha8: str, commit7: str) -> list[str]:
    """Every line of the verdict down to `Called a gain` and its reasons. An empty text is an empty line."""
    lines = [TITLE, MEANS,
             f"{facts['rollouts']:,} rollouts, sha256 {sha8}\u2026, as recorded. The list was public at commit {commit7} before the first one.", ""]
    if facts["broke"]:
        lines += [f"There is no verdict: physics broke down in more than 1 in 100 rollouts on {_names(facts['broke'])}.", ""]
    else:
        for key, _, event in READINGS:
            block = facts[key]
            if block["word"] is None:                             # no word, no colon, no method line, no table
                lines += [HEADINGS[key], f"No rollout {event} under either policy, so there is nothing to compare.", ""]
                continue
            sentence = {"held_out": lambda: _moved(block["rows"], "walked"), "plain": lambda: _plain(block["rows"]),
                        "falls_only": lambda: _moved(block["rows"], "fell") + _both(facts["held_out"]["rows"], block["rows"])}[key]()
            lines += [f"{HEADINGS[key]}: {block['word']}", sentence, CAPTIONS[key], "", *_table(block["rows"]), ""]
    held = len(facts["held_out"]["rows"])
    lines.append(f"Rollouts in which physics broke down: {facts['breakdowns']:,} of {facts['rollouts']:,}. Of the {held} held-out conditions, "
                 f"both policies failed every time on {len(facts['always_failing'])}, and both walked every time on {len(facts['never_failing'])}.")
    lines.append("Called a gain: yes." if facts["called_a_gain"] else "Called a gain: no.")
    lines += [settled.WHEN_NOT_A_GAIN[n - 1] for n in facts["reasons"]]
    return lines


def reads_on(facts: dict) -> bool:
    """Whether Prove's own command on the store would say what this command said: not with no verdict, nor with no word on the claim."""
    return not facts["broke"] and facts["held_out"]["word"] is not None


def stored(facts: dict, rollouts_sha256: str) -> dict:
    """The verdict as `verdict.json` holds it."""
    out = {"format": "go1-two-policies.verdict/1", "rollouts_sha256": rollouts_sha256, "breakdowns": facts["breakdowns"],
           "always_failing": facts["always_failing"], "never_failing": facts["never_failing"], "called_a_gain": facts["called_a_gain"],
           "reasons": facts["reasons"]}
    none = bool(facts["broke"])
    for key, _, _ in READINGS:
        block = facts[key]
        said = block["word"] is not None and not none
        out[key] = {
            "word": block["word"] if said else None,
            "significantly_more": None if none else sum(1 for r in block["rows"] if r["way"] == "higher") if said else 0,
            "significantly_less": None if none else sum(1 for r in block["rows"] if r["way"] == "lower") if said else 0,
            "conditions": [{"number": r["number"], "v0_events": r["v0_events"], "v0_of": r["v0_of"], "v1_events": r["v1_events"], "v1_of": r["v1_of"],
                            "counts": None if none else r["counts"] if said else False, "direction": r["way"] if said else None,
                            "rise_limit": r["rise_limit"] if said else None, "fall_limit": r["fall_limit"] if said else None}
                           for r in block["rows"]]}
    return out
