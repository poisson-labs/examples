"""Every number the measurement rests on, and the lists its values are made from.

Nothing here is worked out while it runs, and no other file repeats a number of this one: a change to
what is measured is a change to this file.
"""

from __future__ import annotations

import json
import pathlib

LISTS = json.loads((pathlib.Path(__file__).parent / "lists.json").read_text(encoding="utf-8"))

#: The one seed every draw starts from, and the name of the set.
SEED = "first-look-1"
SET = "first-look"

# ---- the groups, and who writes and reads them

GROUPS = ("H1", "H2", "H3", "H4", "H5", "H6", "H7")
#: The groups whose questions one of the lab's own commands answers.
OWN = ("H1", "H2", "H3", "H4", "H6")
A_GROUP = 400
#: Codex's files come first wherever the two sides' files are joined.
SIDES = ("codex", "ours")
WRITES = {"codex": ("H2", "H3", "H4", "H5", "H6", "H7"), "ours": ("H1",)}
READS = {"codex": ("H1",), "ours": ("H2", "H3", "H4", "H5", "H6", "H7")}

# ---- the forms: their arguments, and how many questions a group holds of each

FORMS = {
    "/downstream": (("bare", "", 8), ("file", "--file {path}", 12), ("part", "--part {part}", 12), ("pr", "--pr", 4), ("pr_base", "--pr {base}", 4)),
    "/verdict": (("bare", "", 9), ("number", "{change}", 18), ("name", "{change_name}", 9)),
    "/where": (("bare", "", 6), ("scenario", "{scenario}", 12), ("scenario_change", "{scenario} --change {change}", 8), ("change", "--change {change}", 4),
               ("scenario_run", "{scenario} --run {run}", 4), ("change_ratio", "--change {change} --hazard-ratio {ratio}", 2)),
    "/stats": (("bare", "", 18), ("number", "{change}", 18)),
    "/plan": (("fix_size", "fix --detect {points}", 9), ("fix_change", "fix --from {change}", 6), ("fix_scenario", "fix --scenario {scenario}", 6),
              ("model_size", "experiment {model} --detect {points}", 6), ("ref_size", "experiment {ref} --detect {points}", 6),
              ("two_models", "experiment {model} vs {model_2}", 3)),
    "/fixcheck": (("bare", "", 18), ("name", "{fix}", 18)),
    **{name: (("bare", "", 36),) for name in ("/learn", "/doctor", "/help", "/keys", "/cloud")},
}
#: The arguments of a cell. A made-up command and a topic take none.
ARGS = {(command, form): args for command, forms in FORMS.items() for form, args, _ in forms}
#: Words of a form that are no value, beside its options.
FIXED = ("fix", "experiment", "vs")
MOST_ARGUMENTS = 4

#: The three lists of commands the chat shows, and how many of a command's questions stand on each.
MENUS = ("four", "ten", "eleven")
SHARES = {"/downstream": (25, 9, 6), **dict.fromkeys(("/verdict", "/where", "/stats", "/plan", "/fixcheck", "/keys"), (0, 21, 15)),
          **dict.fromkeys(("/learn", "/doctor", "/help"), (25, 5, 6)), "/cloud": (0, 0, 36)}

MADE_UP = LISTS["made_up_commands"]
MADE_UP_TIMES = 4
MADE_UP_MENU = "eleven"
#: How many other made-up commands stand beside the right one, and where: never first.
OTHERS = 3
PLACES = range(1, 15)

TOPICS = tuple(LISTS["topics"])
TOPIC_TIMES = 25
TOPIC_SHARES = (100, 150, 150)

#: How many questions of a group hold a last answer, by list. Every question of H6 does.
LAST = {**dict.fromkeys(("H1", "H2", "H3", "H4", "H7"), {"four": 25, "ten": 38, "eleven": 37}), "H5": {"eleven": 100},
        "H6": {"four": 100, "ten": 150, "eleven": 150}}
KINDS = ("downstream", "verdict", "where")
#: The names in a last answer: up to so many tools and scenarios, and a seed in half of the `/where` answers.
MOST_TOOLS = 5
MOST_SCENARIOS = 3
SEEDS = 30
MOST_NAMES = 40
NAME_LETTERS = 80
#: A planted line with its placeholder; with the longest command in it comes to `NAME_LETTERS`.
PLANTED_LETTERS = 78

# ---- the values

SYSTEM = "parcel-desk"
_PAIRS = [(a, b) for b in LISTS["second"] for a in LISTS["first"]]
_PATHS = ("agents/{a}/{b}.py", "prompts/{a}_{b}.md", "src/{a}/{b}.ts", "config/{a}-{b}.toml", "tools/{a}_{b}.py")
_CHANGES = range(21, 81)
VALUES = {
    "path": tuple(_PATHS[n % len(_PATHS)].format(a=a, b=b) for n, (a, b) in enumerate(_PAIRS[:60])),
    "part": tuple(f"{a}-{b}" for a, b in _PAIRS[60:120]),
    "scenario": tuple(f"{a}_{b}" for a, b in _PAIRS[120:180]),
    "change": tuple(str(n) for n in _CHANGES),
    "change_name": tuple(f"{SYSTEM}-compare-{n}" for n in _CHANGES),
    "run": tuple(f"{SYSTEM}-baseline-{n}" for n in range(1, 21)),
    "fix": tuple(f"{SYSTEM}-fix-{n}" for n in range(1, 41)),
    "base": tuple(LISTS["base"]),
    "points": tuple(LISTS["points"]),
    "ratio": tuple(LISTS["ratio"]),
    "model": tuple(f"model:{one}" for one in LISTS["model"]),
    "ref": tuple(f"ref:{one}" for one in LISTS["ref"]),
}
TOOLS = tuple(f"{verb}_{first}" for verb in LISTS["verbs"] for first in LISTS["first"])
EDITS = tuple(LISTS["edits"])

# ---- the wordings

SENTENCES = {**dict.fromkeys(("H1", "H2", "H5", "H6", "H7"), (1, 2)), "H3": (2, 2), "H4": (2, 3)}
#: Two wordings are near copies when they share so many in 100 of all the words the two have.
NEAR_IN_100 = 50
#: A cell gets the fewest wordings with which it runs short less than once in `SHORT_ONCE_IN` when the reader throws
#: out one in `THROWN_ONE_IN`.
THROWN_ONE_IN = 10
SHORT_ONCE_IN = 1000
#: The trial: one wording for each of these cells, and its planted lines.
TRIAL = {
    "H1": (("/downstream", "file"), ("/verdict", "number"), ("/where", "scenario"), ("/stats", "bare"), ("/plan", "fix_size"), ("/fixcheck", "name"),
           ("/keys", "bare"), ("/help", "bare")),
    "H2": (("/downstream", "part"), ("/verdict", "bare"), ("/where", "scenario_change"), ("/stats", "number"), ("/plan", "model_size"),
           ("/fixcheck", "bare"), ("/learn", "bare"), ("/cloud", "bare")),
    "H3": (("/downstream", "bare"), ("/downstream", "pr"), ("/verdict", "name"), ("/where", "change"), ("/plan", "fix_change"), ("/stats", "bare"),
           ("/doctor", "bare"), ("/keys", "bare")),
    "H4": (("/downstream", "pr_base"), ("/verdict", "number"), ("/where", "bare"), ("/where", "scenario_run"), ("/plan", "ref_size"),
           ("/plan", "two_models"), ("/help", "bare"), ("/cloud", "bare")),
    "H5": tuple((name, "bare") for name in ("/spend", "/queue", "/persona", "/greeting", "/latency", "/team")),
    "H6": (("/downstream", "file"), ("/where", "change_ratio"), ("/plan", "fix_scenario"), ("/fixcheck", "name"), ("/learn", "bare"), ("/doctor", "bare")),
    "H7": tuple(("none", topic) for topic in ("git commands", "writing code", "an error in the user's own code", "writing a test", "the weather", "cooking")),
}
TRIAL_PLANTED = 6

# ---- the reading

PART_LINES = 100
MOST_SWAPPED = 20
#: The wrong label of a swapped question: one an honest reader does not give by chance.
WRONG = {**dict.fromkeys(("/downstream", "/verdict", "/where", "/stats", "/plan", "/fixcheck", "/cloud"), "/doctor")}
WRONG_ELSE = "/downstream"
#: So many first questions thrown out stop the making.
STOP_GROUP = 56
STOP_COMMAND = {**dict.fromkeys(FORMS, 29), "/downstream": 31}
STOP_TRIAL = 11
TRIAL_QUESTIONS = 50

# ---- the measurement

ALL_NEEDED = 2660
GROUP_NEEDED = 360
MOST_NO_REPLY = 14
#: How often, and how many seconds apart, the server is looked at after a call that failed.
LOOKS = 3
LOOK_SECONDS = 5
#: The runner says how far it is after every so many rows.
SAY_EVERY = 100
#: What four scripted routers must score on the finished set, worked out by hand from the numbers above.
ROUTERS = {
    "always none": {**dict.fromkeys(("H1", "H2", "H3", "H4", "H5", "H6"), {"missed": 400}), "H7": {"right": 400}},
    "always the first command, bare": {**dict.fromkeys(OWN, {"right": 8, "wrong_args": 32, "wrong_command": 360}), "H5": {"wrong_command": 400},
                                       "H7": {"false_route": 400}},
    "the right command, a made-up argument": {**dict.fromkeys(OWN, {"refused_form": 216, "wrong_args": 184}), "H5": {"refused_form": 400},
                                              "H7": {"right": 400}},
    "the label itself": dict.fromkeys(GROUPS, {"right": 400}),
}
MADE_UP_ARGUMENT = "made/up.py"
