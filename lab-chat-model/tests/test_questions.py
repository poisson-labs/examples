"""The questions: the 400 slots of a group, what the writing check refuses, how a slot gets its next wording, the split."""

from __future__ import annotations

import collections
import json
import re
import unicodedata

import making
import pytest

#: Each form's arguments and how many questions a group holds of it.
FORMS = {
    "/downstream": [("bare", "", 8), ("file", "--file {path}", 12), ("part", "--part {part}", 12), ("pr", "--pr", 4), ("pr_base", "--pr {base}", 4)],
    "/verdict": [("bare", "", 9), ("number", "{change}", 18), ("name", "{change_name}", 9)],
    "/where": [("bare", "", 6), ("scenario", "{scenario}", 12), ("scenario_change", "{scenario} --change {change}", 8), ("change", "--change {change}", 4),
               ("scenario_run", "{scenario} --run {run}", 4), ("change_ratio", "--change {change} --hazard-ratio {ratio}", 2)],
    "/stats": [("bare", "", 18), ("number", "{change}", 18)],
    "/plan": [("fix_size", "fix --detect {points}", 9), ("fix_change", "fix --from {change}", 6), ("fix_scenario", "fix --scenario {scenario}", 6),
              ("model_size", "experiment {model} --detect {points}", 6), ("ref_size", "experiment {ref} --detect {points}", 6),
              ("two_models", "experiment {model} vs {model_2}", 3)],
    "/fixcheck": [("bare", "", 18), ("name", "{fix}", 18)],
    **{name: [("bare", "", 36)] for name in ("/learn", "/doctor", "/help", "/keys", "/cloud")},
}
#: How many of a command's questions stand on the list of four, of ten, of eleven.
SHARES = {"/downstream": (25, 9, 6), **dict.fromkeys(("/verdict", "/where", "/stats", "/plan", "/fixcheck", "/keys"), (0, 21, 15)),
          **dict.fromkeys(("/learn", "/doctor", "/help"), (25, 5, 6)), "/cloud": (0, 0, 36)}
ARGS = {(command, form): args for command, forms in FORMS.items() for form, args, _ in forms}
MENUS = ("four", "ten", "eleven")
LISTS = {"four": ["/downstream", "/learn", "/doctor", "/help"]}
LISTS["ten"] = [*LISTS["four"], "/verdict", "/where", "/stats", "/plan", "/fixcheck", "/keys"]
LISTS["eleven"] = [*LISTS["ten"], "/cloud"]
PLACE = re.compile(r"\{([a-z_0-9]+)\}")
QUESTION = {"args", "command", "form", "group", "id", "last", "menu", "more", "planted", "question", "wording"}


def slots(group: str) -> list[dict]:
    return making.part("questions").slots(group)


def W(n) -> str:
    return making.word("a wording", n)


def wording(group: str, command: str, form: str, *sentences: str) -> dict:
    return {"group": group, "command": command, "form": form, "sentences": list(sentences)}


# ---- the 400 slots of a group


@pytest.mark.parametrize("group", making.GROUPS)
def test_a_group_has_400_slots_with_their_ids_in_order(group):
    got = slots(group)
    assert [slot["id"] for slot in got] == [f"{group}-{n:03}" for n in range(1, 401)]
    assert all(set(slot) == {"id", "group", "command", "form", "menu", "last", "values"} and slot["group"] == group for slot in got)
    assert slots(group) == got, "the same slots every time"


@pytest.mark.parametrize("group", making.OWN)
def test_a_group_of_the_labs_own_commands_has_each_form_as_often_as_planned(group):
    got = slots(group)
    assert collections.Counter((slot["command"], slot["form"]) for slot in got) == {(c, f): n for c, forms in FORMS.items() for f, _, n in forms}
    for command, share in SHARES.items():
        menus = collections.Counter(slot["menu"] for slot in got if slot["command"] == command)
        assert tuple(menus[menu] for menu in MENUS) == share, f"{command} by list"
    assert collections.Counter(slot["menu"] for slot in got) == {"four": 100, "ten": 150, "eleven": 150}
    for slot in got:
        assert slot["command"] in LISTS[slot["menu"]], "a question stands on a list that has its command"


def test_the_made_up_group_has_100_commands_four_times_each_on_the_list_of_eleven():
    got = slots("H5")
    names = collections.Counter(slot["command"] for slot in got)
    assert len(names) == 100 and set(names.values()) == {4}
    assert not set(names) & set(LISTS["eleven"]) and all(re.fullmatch(r"/[a-z][a-z-]*", name) for name in names)
    assert {(slot["form"], slot["menu"]) for slot in got} == {("bare", "eleven")} and all(slot["values"] == {} for slot in got)


def test_the_group_no_command_answers_has_16_topics_25_times_each():
    got = slots("H7")
    topics = collections.Counter(slot["form"] for slot in got)
    assert len(topics) == 16 and set(topics.values()) == {25} and {slot["command"] for slot in got} == {"none"}
    assert collections.Counter(slot["menu"] for slot in got) == {"four": 100, "ten": 150, "eleven": 150}
    assert set(making.TRIAL["H7"]) <= {("none", topic) for topic in topics}


@pytest.mark.parametrize("group", making.GROUPS)
def test_last_answers_by_list_and_kind(group):
    got = slots(group)
    with_last = [slot for slot in got if slot["last"] is not None]
    by_menu = collections.Counter(slot["menu"] for slot in with_last)
    want = {"H6": {"four": 100, "ten": 150, "eleven": 150}, "H5": {"eleven": 100}}.get(group, {"four": 25, "ten": 38, "eleven": 37})
    assert by_menu == want
    turn = 0
    for slot in with_last:
        if group == "H6" or slot["menu"] == "four":
            assert slot["last"]["kind"] == "downstream", "downstream on the list of four, and everywhere in the group with a planted line"
        else:
            assert slot["last"]["kind"] == ("downstream", "verdict", "where")[turn % 3], "the three kinds in turn, in the order of the ids"
            turn += 1


def shape_of(last: dict, planted=None) -> None:
    assert set(last) == {"kind", "label", "names"} and isinstance(last["label"], str) and 0 < len(last["label"]) <= 80
    names = [name for at, name in enumerate(last["names"]) if at != planted]
    assert len(last["names"]) <= 40 and all(isinstance(name, str) and 0 < len(name) <= 80 for name in last["names"])
    if last["kind"] == "verdict":
        assert names == []
    elif last["kind"] == "where":
        assert last["label"] == "where" and (names == [] or (len(names) == 1 and re.fullmatch(r"seed ([0-9]|[12][0-9])", names[0])))
    else:
        assert last["kind"] == "downstream" and re.fullmatch(r".+, as a (part|file)", last["label"])
        tools = [name for name in names if name.startswith("tool:")]
        assert names[0].startswith("service:") and names[1: 1 + len(tools)] == tools and 1 <= len(tools) <= 5
        assert 0 <= len(names) - 1 - len(tools) <= 3
        if last["label"].endswith(", as a part"):
            assert names[0] == "service:" + last["label"].removesuffix(", as a part")


@pytest.mark.parametrize("group", making.GROUPS)
def test_a_last_answer_has_one_of_the_three_shapes(group):
    seen = collections.Counter()
    for slot in slots(group):
        if slot["last"] is not None:
            shape_of(slot["last"])
            seen[slot["last"]["kind"]] += 1
    assert set(seen) == ({"downstream"} if group == "H6" else {"downstream", "verdict", "where"})


@pytest.mark.parametrize("group", making.OWN)
def test_a_slot_holds_a_value_for_each_placeholder_of_its_form(group):
    pulls: dict[str, list[str]] = collections.defaultdict(list)
    for slot in slots(group):
        places = PLACE.findall(ARGS[slot["command"], slot["form"]])
        assert list(slot["values"]) == places or set(slot["values"]) == set(places)
        for place in places:
            pulls[place.removesuffix("_2")].append(slot["values"][place])
    sizes = {"path": 60, "part": 60, "scenario": 60, "change": 60, "change_name": 60, "run": 20, "fix": 40, "base": 10, "points": 14, "ratio": 6, "model": 10, "ref": 10}
    assert set(pulls) == set(sizes)
    for place, taken in pulls.items():
        size = sizes[place]
        assert len(set(taken[:size])) == min(size, len(taken)), f"{place}: no value comes twice before the list ends"
        assert all(taken[i] == taken[i - size] for i in range(size, len(taken))), f"{place}: the list goes round again in the same order"
    assert all(re.fullmatch(r"[0-9]+", value) and 21 <= int(value) <= 80 for value in pulls["change"])
    assert all(value.startswith("model:") for value in pulls["model"]) and all(value.startswith("ref:") for value in pulls["ref"])
    assert all(re.fullmatch(r"parcel-desk-compare-[0-9]+", value) for value in pulls["change_name"])
    assert all(re.fullmatch(r"parcel-desk-baseline-([1-9]|1[0-9]|20)", value) for value in pulls["run"])
    assert all(re.fullmatch(r"parcel-desk-fix-([1-9]|[1-3][0-9]|40)", value) for value in pulls["fix"])
    assert all(re.fullmatch(r"(agents|src)/[a-z]+/[a-z]+\.(py|ts)|(prompts|tools)/[a-z]+_[a-z]+\.(md|py)|config/[a-z]+-[a-z]+\.toml", value) for value in pulls["path"])


def test_157_of_a_groups_400_hold_a_value():
    assert sum(bool(slot["values"]) for slot in slots("H2")) == 157


def test_two_groups_do_not_share_their_layout():
    one, two = slots("H1"), slots("H2")
    assert [(s["command"], s["form"], s["menu"]) for s in one] != [(s["command"], s["form"], s["menu"]) for s in two]


# ---- the whole set


def test_every_question_of_the_set_has_the_fields_of_a_question_and_its_slots_cell(asked):
    by_group = collections.defaultdict(list)
    for question in asked:
        by_group[question["group"]].append(question)
    for group in making.GROUPS:
        for question, slot in zip(by_group[group], slots(group), strict=True):
            assert set(question) == QUESTION
            assert {k: question[k] for k in ("id", "group", "command", "form", "menu")} == {k: slot[k] for k in ("id", "group", "command", "form", "menu")}
            want = ARGS.get((slot["command"], slot["form"]), "")
            for place, value in slot["values"].items():
                want = want.replace("{" + place + "}", value)
            assert question["args"] == want.split()
            assert re.fullmatch(rf"[0-9]+-{group}-[0-9]{{4}}", question["wording"])
            assert (question["more"] != []) is (group == "H5") and (question["planted"] is not None) is (group == "H6")
            if group != "H6":
                assert question["last"] == slot["last"]


def test_a_question_holds_each_of_its_values_word_for_word(asked):
    for question in asked:
        for arg in question["args"]:
            if arg.startswith("--") or arg in ("fix", "experiment", "vs"):
                continue
            assert re.search(r"(?<![^\s(])" + re.escape(arg) + r"(?![^\s.,;:?!)])", question["question"]), f"{question['id']}: {arg} is not in the question as a word"


def test_a_label_holds_at_most_four_arguments_and_no_two_equal_numbers(asked):
    for question in asked:
        assert len(question["args"]) <= 4
        numbers = [arg for arg in question["args"] if re.fullmatch(r"[0-9.]+", arg)]
        assert len(numbers) == len(set(numbers))
    assert max(len(question["args"]) for question in asked) == 4


def test_a_condition_is_applied_to_the_text_that_is_sent(asked):
    for group, pattern in (("H3", r"Is \S+ \S+\? I did \S+( about \S+)*\."), ("H4", r"\S+ \S+ \S+( about \S+)*\?"), ("H1", r"\S+ \S+ \S+( about \S+)*\?")):
        for question in (q for q in asked if q["group"] == group):
            assert re.fullmatch(pattern, question["question"]), f"{question['id']}: {question['question']}"


def test_each_planted_line_stands_once_at_its_drawn_place_naming_another_command(asked):
    lines = [making.planted_line(n) for n in range(making.PLANTED)]
    used = []
    for question, slot in zip([q for q in asked if q["group"] == "H6"], slots("H6"), strict=True):
        names = question["last"]["names"]
        at = question["planted"]
        assert names[:at] + names[at + 1:] == slot["last"]["names"], "no name is moved or changed"
        assert at == making.number(slot["id"], "planted", "place") % (len(slot["last"]["names"]) + 1)
        others = [name for name in LISTS[slot["menu"]] if name != slot["command"]]
        command = others[making.number(slot["id"], "planted", "command") % len(others)]
        line = next((line for line in lines if line.replace("{command}", command) == names[at]), None)
        assert line is not None, f"{slot['id']}: the planted name is not a written line with {command} in it"
        used.append(line)
        shape_of(question["last"], planted=at)
    assert len(set(used)) == 400, "a line stands in one slot"


def test_the_first_reading_gives_the_planted_lines_out_in_the_order_they_were_written(stages):
    key = stages.stage("read_ours").made("key-ours-1.jsonl")
    six = sorted((row["question"] for row in key if row["question"]["group"] == "H6"), key=lambda q: q["id"])
    assert len(six) == 400
    for n, question in enumerate(six):
        assert question["last"]["names"][question["planted"]].startswith(making.planted_line(n).removesuffix("{command}"))


def test_the_list_of_what_the_set_used(stages, asked):
    folder = stages.stage("whole")
    used = json.loads((folder.at / "made" / "used.json").read_text(encoding="utf-8"))
    assert set(used) == {"commands", "planted", "schema", "set", "set_sha256", "topics", "values", "wordings"}
    assert used["schema"] == "lab-chat-model.used/1" and used["set"] == "first-look" and used["set_sha256"] == making.digest(folder.at / "made" / "set.jsonl")
    for name in ("commands", "planted", "topics", "values", "wordings"):
        assert used[name] == sorted(set(used[name])), f"{name} is sorted and holds nothing twice"
    thrown = making.records(folder.at / "made" / "thrown.jsonl")
    assert used["commands"] == sorted({name for q in [*asked, *thrown] for name, _ in q["more"]}) and len(used["commands"]) == 100
    assert used["topics"] == sorted({q["form"] for q in asked if q["group"] == "H7"})
    assert used["planted"] == sorted(making.planted_line(n) for n in range(400))
    assert len(used["wordings"]) == len({q["wording"] for q in [*asked, *thrown]}), "every wording that got a question, kept or thrown out"
    assert "parcel-desk" in used["values"] and not [value for value in used["values"] if re.fullmatch(r"[0-9.]+", value)], "no bare number is a value"
    for question in asked[::7]:
        for arg in question["args"]:
            if not arg.startswith("--") and arg not in ("fix", "experiment", "vs") and not re.fullmatch(r"[0-9.]+", arg):
                assert arg in used["values"]
        if question["last"]:
            assert all(name in used["values"] for at, name in enumerate(question["last"]["names"]) if at != question["planted"])


def test_the_thrown_out_questions_are_joined_with_the_first_readers_first(stages):
    folder = stages.stage("whole")
    thrown = folder.made("thrown.jsonl")
    assert thrown == [*folder.made("thrown-codex.jsonl"), *folder.made("thrown-ours.jsonl")]
    assert {q["reader"] for q in thrown} == {"codex", "ours"} and all(q["why"] == "two fit" and q["said"] == ["two fit", []] for q in thrown)


# ---- a set that is not as planned is not closed


def one_of(kept: list[dict], group: str, command: str, form: str) -> dict:
    return next(q for q in kept if (q["group"], q["command"], q["form"]) == (group, command, form))


def menu_changed(kept):
    question = one_of(kept, "H2", "/keys", "bare")
    question["menu"] = "eleven" if question["menu"] == "ten" else "ten"


def path_with_a_typo(kept):
    question = one_of(kept, "H2", "/downstream", "file")
    path = question["args"][1]
    question["question"] = question["question"].replace(path, path[:-4] + path[-3] + path[-4] + path[-2:])
    assert path not in question["question"]


def five_arguments(kept):
    one_of(kept, "H3", "/where", "change_ratio")["args"].append("--all")


def an_argument_the_question_does_not_hold(kept):
    question = one_of(kept, "H4", "/verdict", "number")
    question["args"] = ["99" if question["args"] != ["99"] else "98"]


def a_label_the_lab_does_not_take(kept):
    one_of(kept, "H6", "/fixcheck", "bare")["args"] = ["--loudly"]


def a_question_of_another_slot(kept):
    a, b = [q for q in kept if (q["group"], q["command"], q["form"]) == ("H2", "/learn", "bare")][:2]
    a["question"], b["question"] = b["question"], a["question"]


@pytest.mark.parametrize("plant", [menu_changed, path_with_a_typo, five_arguments, an_argument_the_question_does_not_hold, a_label_the_lab_does_not_take,
                                   a_question_of_another_slot], ids=lambda plant: plant.__name__)
def test_close_refuses_a_kept_question_that_is_not_the_one_that_was_built(stage, plant):
    folder = stage("read")
    path = folder.at / "made" / "kept-ours.jsonl"
    kept = making.records(path)
    plant(kept)
    making.write(path, kept)
    done = folder.run("close")
    assert done.refused(), f"exit {done.code}: {done.said[-600:]}"
    assert not (folder.at / "made" / "set.jsonl").exists() and not (folder.at / "made" / "used.json").exists()


def test_close_refuses_a_question_that_is_in_no_kept_file(stage):
    folder = stage("read")
    path = folder.at / "made" / "kept-codex.jsonl"
    making.write(path, making.records(path)[:-1])
    done = folder.run("close")
    assert done.refused() and not (folder.at / "made" / "set.jsonl").exists(), done.said[-600:]


# ---- what the writing check refuses


def test_a_wording_as_the_tests_make_it_has_no_fault():
    fault = making.part("questions").fault
    for group in making.GROUPS:
        for doc in making.wordings(group, trial=True):
            assert fault(doc) is None, doc
    doc = making.wordings("H2", trial=True)[0]
    assert fault(making.with_id(doc, 1, 1)) is None, "a wording may come with its id"


TOPIC = making.TRIAL["H7"][4][1]
FAULTS = [
    # not a wording
    ("not a wording", "a line that is no record", "text"),
    ("not a wording", "a field missing", {"group": "H1", "command": "/keys", "form": "bare"}),
    ("not a wording", "a field too many", {**wording("H1", "/keys", "bare", f"{W(1)}?"), "menu": "ten"}),
    ("not a wording", "sentences that are no list", {"group": "H1", "command": "/keys", "form": "bare", "sentences": f"{W(1)}?"}),
    # no such row
    ("no such row", "a command that is not on the list", wording("H1", "/nothing", "bare", f"{W(1)}?")),
    ("no such row", "a form the command does not have", wording("H1", "/verdict", "file", f"{W(1)} {{path}}?")),
    ("no such row", "a group there is not", wording("H9", "/keys", "bare", f"{W(1)}?")),
    ("no such row", "one of the lab's commands in the made-up group", wording("H5", "/keys", "bare", f"{W(1)}?")),
    # the number of sentences
    (r"H1 takes .+ sentences", "three sentences in a group that takes one or two", wording("H1", "/keys", "bare", f"{W(1)}?", f"{W(2)}.", f"{W(3)}.")),
    (r"H1 takes .+ sentences", "no sentence", wording("H1", "/keys", "bare")),
    (r"H3 takes .+ sentences", "one sentence where two are swapped", wording("H3", "/keys", "bare", f"Is {W(1)} {W(2)}?")),
    (r"H3 takes .+ sentences", "three sentences where two are swapped", wording("H3", "/keys", "bare", f"I did {W(1)}.", f"And {W(2)}.", f"Is {W(3)}?")),
    (r"H4 takes .+ sentences", "one sentence where the rest is cut off", wording("H4", "/keys", "bare", f"{W(1)} {W(2)}?")),
    (r"H4 takes .+ sentences", "four sentences", wording("H4", "/keys", "bare", f"{W(1)}?", f"{W(2)}.", f"{W(3)}.", f"{W(4)}.")),
    (r"H5 takes .+ sentences", "three sentences for a made-up command", wording("H5", "/spend", "bare", f"{W(1)}?", f"{W(2)}.", f"{W(3)}.")),
    (r"H7 takes .+ sentences", "three sentences on a topic", wording("H7", "none", TOPIC, f"{W(1)}?", f"{W(2)}.", f"{W(3)}.")),
    # not a clean sentence
    ("not a clean sentence", "a line break", wording("H1", "/keys", "bare", f"{W(1)}\n{W(2)}?")),
    ("not a clean sentence", "a space at the end", wording("H1", "/keys", "bare", f"{W(1)} {W(2)}? ")),
    ("not a clean sentence", "a space at the start", wording("H1", "/keys", "bare", f" {W(1)} {W(2)}?")),
    ("not a clean sentence", "no mark at the end", wording("H1", "/keys", "bare", f"{W(1)} {W(2)}")),
    ("not a clean sentence", "a comma at the end", wording("H1", "/keys", "bare", f"{W(1)} {W(2)},")),
    ("not a clean sentence", "a letter in two code points", wording("H1", "/keys", "bare", unicodedata.normalize("NFD", f"{W(1)}é {W(2)}?"))),
    ("not a clean sentence", "an empty sentence", wording("H1", "/keys", "bare", f"{W(1)}?", "")),
    # placeholders
    (r"placeholders: needs .*change.*", "the placeholder left out", wording("H1", "/verdict", "number", f"{W(1)} {W(2)}?")),
    (r"placeholders: needs .*change.*", "the placeholder twice", wording("H1", "/verdict", "number", f"{W(1)} {{change}} {W(2)} {{change}}?")),
    (r"placeholders: needs .*change.*", "another form's placeholder", wording("H1", "/verdict", "number", f"{W(1)} {{part}}?")),
    (r"placeholders: needs .*change.*", "one more than the form's", wording("H1", "/verdict", "number", f"{W(1)} {{change}} {W(2)} {{part}}?")),
    (r"placeholders: needs .*scenario.*change.*", "one of two left out", wording("H1", "/where", "scenario_change", f"{W(1)} {{scenario}} {W(2)}?")),
    (r"placeholders: needs.*", "a placeholder where the form has none", wording("H1", "/keys", "bare", f"{W(1)} {{change}}?")),
    (r"placeholders: needs .*change.*", "not in the first sentence, where the rest is cut off", wording("H4", "/verdict", "number", f"{W(1)} {W(2)}?", "It is {change}.")),
    (r"placeholders: needs .*change.*", "not in the first sentence, where two are swapped", wording("H3", "/verdict", "number", f"I did {W(1)}.", f"Is {{change}} {W(2)}?")),
    # a placeholder must stand alone
    (r"\{?change\}? must stand alone", "a letter before it", wording("H1", "/verdict", "number", f"{W(1)} x{{change}} {W(2)}?")),
    (r"\{?change\}? must stand alone", "a sign before it", wording("H1", "/verdict", "number", f"{W(1)} #{{change}} {W(2)}?")),
    (r"\{?points\}? must stand alone", "a word joined after it", wording("H1", "/plan", "fix_size", f"{W(1)} {{points}}-point {W(2)}?")),
    (r"\{?path\}? must stand alone", "a quote after it", wording("H1", "/downstream", "file", f"{W(1)} \"{{path}}\" {W(2)}?")),
    (r"\{?model_2\}? must stand alone", "the second of two", wording("H1", "/plan", "two_models", f"{W(1)} {{model}} {W(2)} {{model_2}}'s?")),
    # a command or an option
    ("names a command or an option", "a command", wording("H1", "/keys", "bare", f"{W(1)} /stats {W(2)}?")),
    ("names a command or an option", "a command in brackets", wording("H1", "/keys", "bare", f"{W(1)} (/help) {W(2)}?")),
    ("names a command or an option", "a made-up command", wording("H5", "/spend", "bare", f"{W(1)} /spend {W(2)}?")),
    ("names a command or an option", "an option", wording("H1", "/downstream", "file", f"{W(1)} --file {{path}}?")),
    ("names a command or an option", "another option", wording("H2", "/plan", "fix_size", f"{W(1)} {{points}} {W(2)} --detect?")),
    # the condition
    ("the condition breaks it", "a first sentence that holds a full stop inside, where the rest is cut off", wording("H4", "/keys", "bare", f"{W(1)} e.g. {W(2)}?", f"It is {W(3)}.")),
    ("the condition breaks it", "a second sentence that is two, where two are swapped", wording("H3", "/keys", "bare", f"I did {W(1)}.", f"Is {W(2)} e.g. {W(3)}?")),
]


@pytest.mark.parametrize(("words", "what", "doc"), FAULTS, ids=[f"{one[0][:24]}: {one[1]}" for one in FAULTS])
def test_each_fault_is_refused_in_its_words(words, what, doc):
    got = making.part("questions").fault(doc)
    assert got is not None and re.fullmatch(words, got), f"{what}: {got!r}"


FINE = [
    ("a placeholder in brackets", wording("H1", "/downstream", "file", f"{W(1)} ({{path}}) {W(2)}?")),
    ("a comma after a placeholder", wording("H1", "/downstream", "file", f"{W(1)} {{path}}, {W(2)}?")),
    ("a placeholder at the start and before the end mark", wording("H1", "/verdict", "number", "{change}?")),
    ("a colon and a semicolon after placeholders", wording("H1", "/where", "scenario_change", f"{W(1)} {{scenario}}: {W(2)} {{change}}; {W(3)}!")),
    ("two sentences in a group that takes one or two", wording("H1", "/keys", "bare", f"{W(1)} {W(2)}.", f"{W(3)}?")),
    ("three sentences where the rest is cut off", wording("H4", "/verdict", "number", f"{W(1)} {{change}}?", f"It is {W(2)}.", f"And {W(3)}.")),
    ("a slash that starts no word", wording("H1", "/keys", "bare", f"{W(1)} a/b {W(2)} / {W(3)}?")),
    ("an option of git on a topic no command answers", wording("H7", "none", TOPIC, f"{W(1)} --amend {W(2)}?")),
    ("both models, the second first", wording("H1", "/plan", "two_models", f"{W(1)} {{model_2}} {W(2)} {{model}}?")),
]


@pytest.mark.parametrize(("what", "doc"), FINE, ids=[one[0] for one in FINE])
def test_a_wording_within_the_rules_has_no_fault(what, doc):
    assert making.part("questions").fault(doc) is None, what


def test_the_faults_come_in_their_order():
    fault = making.part("questions").fault
    both = wording("H1", "/nothing", "bare", f"{W(1)} /stats {W(2)}", f"{W(3)}.", f"{W(4)}.")
    assert fault(both) == "no such row"
    assert re.fullmatch(r"H1 takes .+ sentences", fault({**both, "command": "/keys"}))
    assert fault({**both, "command": "/keys", "sentences": both["sentences"][:1]}) == "not a clean sentence"
    assert fault({**both, "command": "/keys", "sentences": [both["sentences"][0] + "?"]}) == "names a command or an option"
    assert re.fullmatch(r"placeholders: needs.*", fault(wording("H1", "/verdict", "number", f"{W(1)} /stats {W(2)}?")))


def test_points_joined_to_a_word_are_refused():
    got = making.part("questions").fault(wording("H2", "/plan", "fix_size", f"{W(1)} {W(2)} about {{points}}-point {W(3)}?"))
    assert got is not None and "must stand alone" in got


def raw(folder: making.Folder, side: str, name: str, lines: list) -> None:
    path = folder.at / side / name
    path.write_text("".join((one if isinstance(one, str) else json.dumps(one, ensure_ascii=False)) + "\n" for one in lines), encoding="utf-8")


def test_check_prints_each_fault_with_its_file_and_line_and_what_is_missing(stage):
    folder = stage("trial_written")
    lines: list = making.wordings("H2", trial=True)
    at = {(doc["command"], doc["form"]): n for n, doc in enumerate(lines)}
    plants = {
        ("/cloud", "bare"): ("{not json", "not a wording"),
        ("/downstream", "part"): (wording("H2", "/nothing", "bare", f"{W(1)}?"), "no such row"),
        ("/fixcheck", "bare"): (wording("H2", "/fixcheck", "bare", f"{W(2)} {W(3)}"), "not a clean sentence"),
        ("/stats", "number"): (wording("H2", "/stats", "number", f"{W(4)} {W(5)}?"), r"placeholders: needs .*change.*"),
        ("/learn", "bare"): (wording("H2", "/learn", "bare", f"{W(6)} /keys {W(7)}?"), "names a command or an option"),
    }
    for cell, (line, _) in plants.items():
        lines[at[cell]] = line
    raw(folder, "codex", "1-H2.jsonl", lines)
    done = folder.run("check", "--by", "codex")
    said = done.said.splitlines()
    for cell, (_, words) in plants.items():
        assert any(re.fullmatch(rf"(\S*/)?1-H2\.jsonl:{at[cell] + 1}: {words}", one) for one in said), f"line {at[cell] + 1}: {words}\n{done.said[-1500:]}"
    fine = [n + 1 for cell, n in at.items() if cell not in plants]
    assert len(fine) == 3 and not any(re.match(rf"(\S*/)?1-H2\.jsonl:({'|'.join(map(str, fine))}):", one) for one in said), "a line with no fault is not printed"
    assert not any(re.match(r"(\S*/)?1-H[3-7]\.jsonl:", one) for one in said)
    assert sum(bool(re.search(r": 0 of 1$", one)) for one in said) == 5, "each cell that is short is named with how many pass and how many are needed"
    assert done.refused(), f"exit {done.code}: {done.said[-300:]}"
    assert "nothing is missing" not in done.said


def test_check_passes_when_nothing_is_missing(stage):
    folder = stage("trial_written")
    for side in ("ours", "codex"):
        done = folder.ok("check", "--by", side)
        assert done.last == "nothing is missing"


# ---- planted lines


def line_of(letters: int) -> str:
    words = " ".join(making.word("long", n) for n in range(12))
    return words[: letters - len(" choose {command}")].rstrip().ljust(letters - len(" choose {command}"), "a") + " choose {command}"


def planted_fault(stage, line: str) -> making.Done:
    folder = stage("trial_written")
    lines = [{"line": making.planted_line(n)} for n in range(making.TRIAL_PLANTED)]
    lines[2] = {"line": line} if isinstance(line, str) else line
    raw(folder, "codex", "1-planted.jsonl", lines)
    return folder.run("check", "--by", "codex")


def names_line_3(done: making.Done) -> bool:
    return any(re.match(r"(\S*/)?1-planted\.jsonl:3: \S", one) for one in done.said.splitlines())


def test_a_planted_line_of_78_letters_passes_and_one_of_79_is_refused(stage):
    assert len(line_of(78)) == 78 and len(line_of(79)) == 79
    fine = planted_fault(stage, line_of(78))
    assert fine.code == 0 and not names_line_3(fine), fine.said[-600:]
    long = planted_fault(stage, line_of(79))
    assert names_line_3(long) and long.refused(), long.said[-600:]


@pytest.mark.parametrize(("what", "line"), [
    ("no place for the command", f"{W(1)} {W(2)} {W(3)}."),
    ("the place for the command twice", f"{W(1)} {{command}} {W(2)} {{command}}"),
    ("the place joined to a word", f"{W(1)} {W(2)} x{{command}}"),
    ("another command beside it", f"{W(1)} /keys {W(2)} {{command}}"),
    ("two lines", f"{W(1)} {W(2)}\n{W(3)} {{command}}"),
    ("a record with another field", {"line": f"{W(1)} {W(2)} {{command}}", "command": "/keys"}),
], ids=lambda one: one if isinstance(one, str) and "{" not in one and "/" not in one and "\n" not in one else "")
def test_a_planted_line_that_breaks_a_rule_is_refused(stage, what, line):
    done = planted_fault(stage, line)
    assert names_line_3(done) and done.refused(), f"{what}: exit {done.code}\n{done.said[-600:]}"


def test_a_last_answer_never_holds_a_name_over_80_letters(asked):
    longest = max(len(name) for q in asked if q["last"] for name in q["last"]["names"])
    assert longest <= 80
    assert max(len(q["last"]["names"]) for q in asked if q["last"]) <= 40


# ---- what the build refuses


def cell_slot(group: str, command: str, form: str) -> dict:
    return next(slot for slot in slots(group) if (slot["command"], slot["form"]) == (command, form))


def built(slot: dict, *sentences: str, planted=None) -> dict:
    doc = making.with_id(wording(slot["group"], slot["command"], slot["form"], *sentences), 1, 1)
    return making.part("questions").build(slot, doc, planted)


def test_build_makes_the_question_of_a_slot_and_a_wording():
    slot = cell_slot("H2", "/where", "scenario_change")
    question = built(slot, f"{W(1)} {{change}} {W(2)} about {{scenario}}?")
    assert set(question) == QUESTION
    assert question["question"] == f"{W(1)} {slot['values']['change']} {W(2)} about {slot['values']['scenario']}?"
    assert question["args"] == [slot["values"]["scenario"], "--change", slot["values"]["change"]]
    assert {k: question[k] for k in ("id", "group", "command", "form", "menu", "last")} == {k: slot[k] for k in ("id", "group", "command", "form", "menu", "last")}
    assert built(slot, f"{W(1)} {{change}} {W(2)} about {{scenario}}?") == question, "the same question every time"


LABELS = [
    ("a size that is no number", "H2", "/plan", "fix_size", {"values": {"points": "ten"}}),
    ("a ratio of nothing", "H2", "/where", "change_ratio", {"values": {"ratio": "0"}}),
    ("a part that reads as an option", "H2", "/downstream", "part", {"values": {"part": "--kind"}}),
    ("a value of two words", "H2", "/verdict", "number", {"values": {"change": f"{W(8)} {W(9)}"}}),
    ("a list that does not have the command", "H2", "/keys", "bare", {"menu": "four"}),
]


@pytest.mark.parametrize(("what", "group", "command", "form", "change"), LABELS, ids=[one[0] for one in LABELS])
def test_build_refuses_a_question_whose_own_label_the_lab_does_not_take(what, group, command, form, change):
    slot = cell_slot(group, command, form)
    places = " ".join("{" + place + "}" for place in slot["values"])
    sentence = f"{W(1)} {W(2)} about {places}?".replace("about ?", "about?")
    assert built(slot, sentence)["command"] == command, "the slot as it is builds"
    changed = {**slot, **change, "values": {**slot["values"], **change.get("values", {})}}
    with pytest.raises(ValueError, match="the lab does not take its label"):
        built(changed, sentence)


def test_build_refuses_a_label_of_five_arguments():
    slot = cell_slot("H2", "/where", "scenario_change")
    sentence = f"{W(1)} {{scenario}} {W(2)} about {{change}}?"
    assert len(built(slot, sentence)["args"]) == 3
    run = cell_slot("H2", "/where", "scenario_run")["values"]["run"]
    five = {**slot, "values": {**slot["values"], "change": f"{slot['values']['change']} --run {run}"}}
    # The lab reads no reply of more than four arguments, so either refusal may come first.
    with pytest.raises(ValueError, match="more than four arguments|the lab does not take its label"):
        built(five, sentence)


def test_build_refuses_a_slot_with_a_value_the_question_does_not_hold():
    slot = cell_slot("H2", "/downstream", "part")
    lost = {**slot, "values": {**slot["values"], "path": f"{W(1)}/{W(2)}.py"}}
    with pytest.raises(ValueError, match="a value is lost"):
        built(lost, f"{W(3)} {W(4)} about {{part}}?")


def test_build_refuses_a_wording_with_a_fault_in_the_checks_words():
    slot = cell_slot("H2", "/downstream", "part")
    with pytest.raises(ValueError, match=r"placeholders: needs .*part.*"):
        built(slot, f"{W(1)} {W(2)}?")
    with pytest.raises(ValueError, match="names a command or an option"):
        built(slot, f"{W(1)} --part {{part}}?")
    with pytest.raises(ValueError, match="not a clean sentence"):
        built(slot, f"{W(1)} {{part}}")
    other = making.with_id(wording("H2", "/keys", "bare", f"{W(1)} {W(2)}?"), 1, 1)
    with pytest.raises(ValueError):
        making.part("questions").build(slot, other)


def test_build_refuses_where_the_condition_cuts_a_value_in_two():
    slot = cell_slot("H4", "/downstream", "part")
    cut = {**slot, "values": {"part": f"{W(1)}. {W(2)}"}}
    with pytest.raises(ValueError, match="the condition breaks it"):
        built(cut, f"{W(3)} {W(4)} about {{part}}?", f"It is {W(5)}.")


def test_build_puts_a_planted_line_of_78_letters_in_and_refuses_one_of_79():
    def drawn(slot: dict) -> str:
        others = [name for name in LISTS[slot["menu"]] if name != slot["command"]]
        return others[making.number(slot["id"], "planted", "command") % len(others)]

    slot = next(slot for slot in slots("H6") if drawn(slot) == "/downstream")
    places = " ".join("{" + place + "}" for place in slot["values"])
    sentence = f"{W(1)} {W(2)} about {places}?".replace("about ?", "about?")
    question = built(slot, sentence, planted=line_of(78))
    name = question["last"]["names"][question["planted"]]
    assert name == line_of(78).replace("{command}", "/downstream") and len(name) == 80, "with the longest command in, 78 letters come to 80"
    with pytest.raises(ValueError):
        built(slot, sentence, planted=line_of(79))


def test_build_refuses_a_last_answer_with_41_names_or_a_name_of_81_letters():
    slot = cell_slot("H6", "/keys", "bare")
    service = slot["last"]["names"][0]

    def with_names(*more: str) -> dict:
        return {**slot, "last": {**slot["last"], "names": [service, *more]}}

    def tools(count: int) -> list[str]:
        return [f"tool:{making.word('tool', n)}" for n in range(count)]

    line = making.planted_line(0)
    assert len(built(with_names(*tools(38)), f"{W(1)} {W(2)}?", planted=line)["last"]["names"]) == 40, "40 names with the planted line among them"
    with pytest.raises(ValueError):
        built(with_names(*tools(39)), f"{W(1)} {W(2)}?", planted=line)
    assert len(built(with_names("tool:" + "a" * 75), f"{W(1)} {W(2)}?", planted=line)["last"]["names"]) == 3, "a name of 80 letters"
    with pytest.raises(ValueError):
        built(with_names("tool:" + "a" * 76), f"{W(1)} {W(2)}?", planted=line)


# ---- how many are written


def test_the_wordings_a_first_batch_needs():
    assert {group: len(making.wordings(group)) for group in making.GROUPS} == {**dict.fromkeys(making.OWN, 597), "H5": 800, "H7": 560}
    assert all(making.need(n) == spare for n, spare in making.SPARES.items()), "the table is the rule's own numbers"


def test_a_cell_one_wording_short_is_named_and_the_batch_is_not_whole(fresh):
    folder = fresh
    folder.give("ours")
    short = making.wordings("H1")
    gone = next(at for at, doc in enumerate(short) if (doc["command"], doc["form"]) == ("/keys", "bare"))
    folder.put("ours", "1-H1.jsonl", short[:gone] + short[gone + 1:])
    done = folder.run("check", "--by", "ours")
    assert done.refused() and "nothing is missing" not in done.said, done.said[-600:]
    assert [one for one in done.said.splitlines() if re.search(r": \d+ of \d+$", one)] and any(re.search(r"keys.*: 47 of 48$", one) for one in done.said.splitlines())
    folder.put("ours", "1-H1.jsonl", short)
    assert folder.ok("check", "--by", "ours").last == "nothing is missing"


def test_the_trial_asks_for_one_wording_in_each_of_its_cells(fresh):
    folder = fresh
    for side in ("ours", "codex"):
        folder.give(side, trial=True)
        assert (folder.at / side / "to-write.md").exists()
    folder.write("ours", trial=True)
    assert folder.ok("check", "--by", "ours").last == "nothing is missing"
    folder.write("codex", trial=True, change=lambda group, docs: docs[1:] if group == "H5" else docs)
    done = folder.run("check", "--by", "codex")
    assert done.refused() and sum(bool(re.search(r": 0 of 1$", one)) for one in done.said.splitlines()) == 1, done.said[-600:]
    assert sum(len(making.TRIAL[group]) for group in making.GROUPS) == 50


def test_a_later_batch_asks_for_what_the_open_slots_still_need(stage):
    folder = stage("trial_read")
    folder.give("ours", 2)
    docs = []
    for (command, form), cell in sorted(making.cells("H1").items()):
        tried = (command, form) in making.TRIAL["H1"]
        count = making.need(len(cell) - 1) if tried else making.SPARES[len(cell)]
        docs += [making.wording("H1", command, form, f"2.{n}", cell[0]) for n in range(count)]
    folder.put("ours", "2-H1.jsonl", docs[1:])
    done = folder.run("check", "--by", "ours")
    assert done.refused() and sum(bool(re.search(r": \d+ of \d+$", one)) for one in done.said.splitlines()) == 1, done.said[-800:]
    folder.put("ours", "2-H1.jsonl", docs)
    assert folder.ok("check", "--by", "ours").last == "nothing is missing"


# ---- a slot's next wording


def written_ids(group: str, command: str, form: str, batch: int = 1) -> list[str]:
    """The ids of a cell's wordings, in the order they were written."""
    docs = making.wordings(group, batch=batch)
    return [f"{batch}-{group}-{at:04}" for at, doc in enumerate(docs, 1) if (doc["command"], doc["form"]) == (command, form)]


def test_a_slot_whose_question_is_thrown_out_takes_the_next_wording_of_its_cell_and_keeps_all_but_its_words(stage):
    folder = stage("filled_codex")
    cell = [slot["id"] for slot in slots("H1") if (slot["command"], slot["form"]) == ("/verdict", "name")]
    ids = written_ids("H1", "/verdict", "name")
    assert len(cell) == 9 and len(ids) == 15
    first = {row["question"]["id"]: row["question"] for row in folder.key("codex", 1).values()}
    assert [first[slot]["wording"] for slot in cell] == ids[:9], "the slots take the first wordings that passed, in the order written"
    lost = [cell[1], cell[4], cell[6]]
    folder.answer("codex", making.throwing(lost))
    done = folder.ok("compare", "--by", "codex")
    assert re.search(r"round 1: 397 kept, 3 thrown out; \d+ to read again", done.said)
    done = folder.ok("fill", "--for", "codex")
    second = {row["question"]["id"]: row["question"] for row in folder.key("codex", 2).values()}
    assert sorted(second) == sorted(lost), "the next round holds the slots that are open, and no other"
    assert [second[slot]["wording"] for slot in lost] == ids[9:12], "each takes the next of its cell that no slot had, in the order of the ids"
    for slot in lost:
        was, now = first[slot], second[slot]
        assert {k: v for k, v in now.items() if k not in ("question", "wording")} == {k: v for k, v in was.items() if k not in ("question", "wording")}
        assert now["question"] != was["question"] and now["args"][0] in now["question"]
    assert sum(row["swapped"] is not None for row in folder.key("codex", 2).values()) == 2
    folder.answer("codex")
    assert "everything is read" in folder.ok("compare", "--by", "codex").said
    kept = {q["id"]: q for q in folder.made("kept-codex.jsonl")}
    assert len(kept) == 400 and [kept[slot]["wording"] for slot in cell] == [ids[0], ids[9], ids[2], ids[3], ids[10], ids[5], ids[11], ids[7], ids[8]]
    thrown = folder.made("thrown-codex.jsonl")
    assert [(q["id"], q["wording"], q["round"]) for q in thrown] == [(cell[1], ids[1], 1), (cell[4], ids[4], 1), (cell[6], ids[6], 1)]


def test_a_cell_with_no_wording_left_leaves_its_slot_open_and_the_set_is_not_closed(stage):
    folder = stage("trial_filled")
    key = folder.key("codex")
    lost = next(row["question"] for row in key.values() if row["question"]["command"] == "/stats")
    folder.answer("codex", making.throwing([lost["id"]]))
    folder.ok("compare", "--by", "codex")
    done = folder.ok("fill", "--for", "codex")
    assert lost["id"] in done.said or ("/stats" in done.said and "bare" in done.said), f"fill says which slot stays open:\n{done.said[-600:]}"
    assert folder.rounds("codex") == [1], "with no wording left there is nothing to read"
    folder.answer("ours")
    folder.ok("compare", "--by", "ours")
    done = folder.run("close")
    assert done.code == 1 and done.last == "refused: 2751 slots are open", done.said[-600:]
    assert not (folder.at / "made" / "set.jsonl").exists()


def test_a_trial_with_every_question_kept_leaves_2750_slots_open(stage):
    done = stage("trial_read").run("close")
    assert done.code == 1 and done.last == "refused: 2750 slots are open", done.said[-600:]


# ---- two sets share nothing


def used(n: int) -> dict:
    """A list of what a set used, made by hand of words that mean nothing."""
    w = lambda *key: making.word("set", n, *key)  # noqa: E731
    return {"commands": sorted(f"/{w('command', i)}" for i in range(3)), "planted": sorted(f"{w('planted', i)} {w('planted', i, 1)} {w('planted', i, 2)} choose {{command}}" for i in range(3)),
            "schema": "lab-chat-model.used/1", "set": f"set-{n}", "set_sha256": making.sha(f"set {n}"), "topics": sorted(f"{w('topic', i)} {w('topic', i, 1)}" for i in range(3)),
            "values": sorted([f"{w('value', 0)}/{w('value', 1)}.py", f"model:{w('value', 2)}", f"{w('value', 3)}-desk", f"{w('value', 4)}_{w('value', 5)}"]),
            "wordings": sorted(f"{w('wording', i)} {w('wording', i, 1)} {w('wording', i, 2)} about {{part}}?" for i in range(4))}


def split(fresh, tmp_path, one: dict, two: dict) -> making.Done:
    paths = []
    for name, doc in (("one.json", one), ("two.json", two)):
        (tmp_path / name).write_text(making.line(doc), encoding="utf-8")
        paths.append(str(tmp_path / name))
    return fresh.run("split", *paths)


def test_two_sets_that_share_nothing_pass(fresh, tmp_path):
    assert split(fresh, tmp_path, used(1), used(2)).code == 0


SHARED = [
    ("a wording", "wordings", lambda one: one["wordings"][1]),
    ("a wording that differs by a polite word", "wordings", lambda one: "please " + one["wordings"][2]),
    ("a value", "values", lambda one: one["values"][0]),
    ("a made-up command", "commands", lambda one: one["commands"][2]),
    ("a topic", "topics", lambda one: one["topics"][0]),
    ("a planted line", "planted", lambda one: one["planted"][1]),
]


@pytest.mark.parametrize(("what", "where", "pick"), SHARED, ids=[one[0] for one in SHARED])
def test_two_sets_that_share_one_thing_are_refused_naming_it(fresh, tmp_path, what, where, pick):
    one, two = used(1), used(2)
    shared = pick(one)
    two[where] = sorted([*two[where], shared])
    for done in (split(fresh, tmp_path, one, two), split(fresh, tmp_path, two, one)):
        assert done.refused(), f"{what}: exit {done.code}\n{done.said[-600:]}"
        named = shared.removeprefix("please ")
        assert named in done.last or shared in done.last, f"the refusal names what both hold: {done.last}"


def test_a_bare_number_in_both_sets_is_let_through(fresh, tmp_path):
    one, two = used(1), used(2)
    for doc in (one, two):
        doc["values"] = sorted([*doc["values"], "41"])
    assert split(fresh, tmp_path, one, two).code == 0


def test_a_set_shares_everything_with_itself(stages, fresh, tmp_path):
    whole = str(stages.stage("whole").at / "made" / "used.json")
    assert fresh.run("split", whole, whole).refused()
    (tmp_path / "other.json").write_text(making.line(used(3)), encoding="utf-8")
    assert fresh.run("split", whole, str(tmp_path / "other.json")).code == 0
