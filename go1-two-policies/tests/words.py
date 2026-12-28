"""A second writing of what the verdict prints and stores, from made-up counts and from Prove's own answers.

`facts` puts the two together; `printed` gives every line for them; `stored` gives the stored verdict.
A test compares these with what the command printed and wrote.
"""
from __future__ import annotations

import json
import math

import made_up

READINGS = [("held_out", "held-out", "walked"), ("plain", "plain", "walked"), ("falls_only", "held-out", "fell")]
BANNED = ("unchanged", "no worse", "proves", "verified", "better policy", "promote", "ship", "the largest drop it could have missed", "misses", "missed")
HEADINGS = {"held_out": "Held-out conditions (37)", "plain": "Plain conditions (12)", "falls_only": "Falls only (37)"}
CAPTIONS = {"held_out": "McNemar's exact test, corrected across the 37 held-out conditions.",
            "plain": "McNemar's exact test, corrected across the 12 plain conditions.",
            "falls_only": "The published failure rule on these conditions. It makes no claim here."}


def names(conditions) -> str:
    return "; ".join(c["label"] for c in conditions)        # a label holds commas, so labels are parted by semicolons


def points(v: float) -> str:
    return f"{math.ceil(round(v * 1000, 6)) / 10:.1f}"       # in a sentence: points, rounded up to one decimal


def up3(v) -> str:
    return "none" if v is None else f"{math.ceil(round(v * 1000, 6)) / 1000:.3f}"    # in a table: rounded up to three places


def documents(lines: list[str]) -> dict:
    """Prove's answers as the reader was handed them, by reading: the last one for each."""
    out = {}
    for line in lines:
        entry = json.loads(line)
        for key, runs, event in READINGS:
            if entry["runs"] == [f"{runs}-v0", f"{runs}-v1"] and entry["event"] == event:
                out[key] = json.loads(entry["out"]) if entry["code"] == 0 else None
    return out


def facts(counts: dict, docs: dict) -> dict:
    """Everything the verdict speaks of. `counts` are the made-up counts of start 3; `docs` Prove's answers by reading."""
    out = {"broke": [], "breakdowns": 0}
    for key, runs, event in READINGS:
        doc = docs.get(key)
        cells = {c["config"]["condition"]: c for c in doc["by_event"][event]["cells"]} if doc else {}
        rows = []
        for c in (made_up.HELD_OUT if runs == "held-out" else made_up.PLAIN):
            k = counts[c["number"]]
            cell = cells.get(c["label"], {})
            limit = lambda v: None if v is None else round(v, 6)
            rows.append({"number": c["number"], "label": c["label"],
                         "v0_events": k["v0"][event], "v0_of": 1000 - k["v0"].get("broke", 0),
                         "v1_events": k["v1"][event], "v1_of": 1000 - k["v1"].get("broke", 0),
                         "counts": bool(cell.get("holm_one_sided")) if doc else False,
                         "way": cell.get("holm_one_sided_direction") if cell.get("holm_one_sided") else None,
                         "rise_limit": limit(cell.get("mde_rise_verdict")), "fall_limit": limit(cell.get("mde_fall_verdict"))})
        out[key] = {"rows": rows, "word": doc["verdict"] if doc else None, "event": event}
    for c in made_up.CONDITIONS:
        lost = [counts[c["number"]][run].get("broke", 0) for run in ("v0", "v1")]
        out["breakdowns"] += sum(lost)
        if max(lost) > 10:
            out["broke"].append(c)
    whole = lambda r: r["v0_of"] == r["v1_of"] == 1000        # one breakdown keeps a condition off both lists
    held = out["held_out"]["rows"]
    out["always_failing"] = [r["number"] for r in held if whole(r) and r["v0_events"] == r["v1_events"] == 0]
    out["never_failing"] = [r["number"] for r in held if whole(r) and r["v0_events"] == r["v1_events"] == 1000]
    return out


def limits(rest, named: bool) -> str:
    """`rest`: the plain conditions that did not count as worse. `named`: whether others were named before them."""
    if not rest:
        return ""
    none, some = [c for c in rest if c["fall_limit"] is None], [c for c in rest if c["fall_limit"] is not None]
    head = " What it couldn't have detected: "
    if not some:
        on = names(rest) if len(rest) == 1 else f"the other {len(rest)}" if named else f"all {len(rest)}"
        return head + f"on {on}, no drop could have been caught 4 times in 5."
    on = names(some) if len(some) == 1 else f"any one of the other {len(some)}" if named or none else "any one of them"
    drop = f"a drop of {points(max(c['fall_limit'] for c in some))} points is caught at least 4 times in 5. "
    drop += "Below that, a drop is caught less often." if len(some) == 1 else "Below a condition's own figure in the table, a drop is caught less often."
    return head + (f"on {names(none)}, no drop could have been caught 4 times in 5. On " if none else "on ") + f"{on}, {drop}"


def plain(rows) -> str:
    worse = [c for c in rows if c["way"] == "lower"]
    head = (f"On the 12 plain conditions, {len(worse)} got significantly worse: {names(worse)}." if worse
            else "On the 12 plain conditions, none got significantly worse.")
    return head + limits([c for c in rows if c["way"] != "lower"], bool(worse))


def moved(rows, event: str) -> str:
    up, down = [c for c in rows if c["way"] == "higher"], [c for c in rows if c["way"] == "lower"]
    if event == "walked":
        s = (f"The second policy kept walking significantly more often than the first on {len(up)} of the 37 conditions, "
             f"and significantly less often on {len(down)}.")
        return s + (f" Less often on: {names(down)}." if down else "")
    s = (f"The second policy fell significantly less often than the first on {len(down)} of the 37 conditions, "
         f"and significantly more often on {len(up)}.")
    return s + (f" More often on: {names(up)}." if up else "")


def both(held, fell) -> str:
    if any(c["way"] == "higher" for c in held) and any(c["way"] == "higher" for c in fell):
        return " So on these conditions the second policy walks more often somewhere and falls more often somewhere."
    return ""


def table(rows) -> list[str]:
    out = ["condition first second change counts caught 4 in 5: rise, fall"]
    for c in rows:
        a, b = (f"{c[k + '_events'] / c[k + '_of']:.3f}" for k in ("v0", "v1"))      # events over rollouts less breakdowns, to 3 places
        counts = {"higher": "more", "lower": "less"}.get(c["way"], "no")
        out.append(f"{c['label']} {a} {b} {float(b) - float(a):+.3f} {counts} {up3(c['rise_limit'])}, {up3(c['fall_limit'])}")
    return out


def reasons(f: dict, checks_ok: bool = True, setup_twice: bool = False) -> list[int]:
    out = []
    if f["broke"]:
        out = [4]                                             # rules 1 to 3 have no word to be judged by
    else:
        if f["held_out"]["word"] != "safer":
            out.append(1)
        if any(c["way"] == "lower" for c in f["plain"]["rows"]) or f["plain"]["word"] not in ("no significant change", "safer"):
            out.append(2)
        if f["falls_only"]["word"] in ("worse", "trade"):
            out.append(3)
    return out + ([] if checks_ok else [5]) + ([6] if setup_twice else [])


def printed(f: dict, *, sha8: str, commit7: str, checks_ok: bool = True, setup_twice: bool = False, stored: str | None = None,
            ours: tuple | None = None) -> tuple[list[str], list[int], int]:
    """Every line but the last, with no empty lines and single spaces; the reasons; and the exit code.

    `stored` is yes or no where there is a stored verdict; `ours` the published run's three words and its gain, for another folder."""
    lines = ["Two Go1 policies on 37 conditions held out from training, and on 12 plain ones", made_up.MEANS,
             f"98,000 rollouts, sha256 {sha8}…, as recorded. The list was public at commit {commit7} before the first one."]
    why = reasons(f, checks_ok, setup_twice)
    words = [None, None, None] if f["broke"] else [f[key]["word"] for key, _, _ in READINGS]
    if f["broke"]:
        lines.append(f"There is no verdict: physics broke down in more than 1 in 100 rollouts on {names(f['broke'])}.")
    else:
        for key, _, event in READINGS:
            block = f[key]
            if block["word"] is None:                         # no word, no colon, no caption, no table
                lines += [HEADINGS[key], f"No rollout {event} under either policy, so there is nothing to compare."]
                continue
            sentence = {"held_out": lambda: moved(block["rows"], "walked"), "plain": lambda: plain(block["rows"]),
                        "falls_only": lambda: moved(block["rows"], "fell") + both(f["held_out"]["rows"], block["rows"])}[key]()
            lines += [f"{HEADINGS[key]}: {block['word']}", sentence, CAPTIONS[key], *table(block["rows"])]
    lines.append(f"Rollouts in which physics broke down: {f['breakdowns']:,} of 98,000. Of the 37 held-out conditions, both policies failed "
                 f"every time on {len(f['always_failing'])}, and both walked every time on {len(f['never_failing'])}.")
    lines += ["Called a gain: no." if why else "Called a gain: yes."] + [made_up.WHEN_NOT_A_GAIN[r - 1] for r in why]
    code = 0
    if ours is not None:
        lines.append("The published run said: " + "; ".join(w or "none" for w in ours[:3]) + ".")
        code = 0 if (list(ours[:3]), ours[3]) == (words, not why) else 4
    elif stored:
        lines.append(f"Same as the stored verdict: {stored}.")
        code = 0 if stored == "yes" else 4
    return lines, why, code


def reads_on(f: dict) -> bool:
    """Whether the last line goes on to say how to read the store."""
    return not f["broke"] and f["held_out"]["word"] is not None


def stored(f: dict, rollouts_sha256: str, why: list[int]) -> dict:
    """The stored verdict for these facts."""
    out = {"format": "go1-two-policies.verdict/1", "rollouts_sha256": rollouts_sha256, "breakdowns": f["breakdowns"],
           "always_failing": f["always_failing"], "never_failing": f["never_failing"], "called_a_gain": not why, "reasons": why}
    for key, _, _ in READINGS:
        block, none = f[key], bool(f["broke"])
        said = block["word"] is not None and not none
        rows = [{"number": r["number"], "v0_events": r["v0_events"], "v0_of": r["v0_of"], "v1_events": r["v1_events"], "v1_of": r["v1_of"],
                 "counts": None if none else r["counts"] if said else False, "direction": r["way"] if said else None,
                 "rise_limit": r["rise_limit"] if said else None, "fall_limit": r["fall_limit"] if said else None} for r in block["rows"]]
        out[key] = {"word": block["word"] if said else None,
                    "significantly_more": None if none else sum(r["way"] == "higher" for r in block["rows"]) if said else 0,
                    "significantly_less": None if none else sum(r["way"] == "lower" for r in block["rows"]) if said else 0,
                    "conditions": rows}
    return out
