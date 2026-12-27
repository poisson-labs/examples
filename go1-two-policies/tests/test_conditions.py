"""The 49 conditions: built as recorded, held out or plain by the training ranges, and their seeds."""
from __future__ import annotations

import copy

import pytest

import made_up


@pytest.mark.check("held-out list")
@pytest.mark.check("plain list")
def test_the_49_are_37_and_12_numbered_labelled_and_hashed(part):
    built = part("conditions").build()
    assert built == made_up.CONDITIONS
    assert made_up.sha(part("records").text(built)) == made_up.LIST_SHA256 == "9a056c02f239deeea2e3a59b0e67245e2369a031d12b692644af772a4bbfca74"
    assert [c["number"] for c in built] == list(range(49)) and len({c["label"] for c in built}) == 49
    assert [c["set"] for c in built] == ["held-out"] * 37 + ["plain"] * 12
    assert [c["block"] for c in built] == ["A"] * 21 + ["B"] * 8 + ["C"] * 8 + ["plain"] * 12
    assert built[27] == {
        "number": 27, "label": "27 floor 0.08, push 30% at 270", "set": "held-out", "block": "B", "friction": 0.08, "push_percent": 30,
        "push_direction_deg": 270, "push_start_s": 2.0, "push_length_s": 0.5, "push_momentum_m_s": 1.4715, "motion": "forward",
        "asked_forward_m_s": 1.0, "asked_left_m_s": 0.0, "asked_turn_rad_s": 0.0, "outside_v0": ["friction", "push"], "outside_v1": ["friction", "push"]}
    assert built[21]["label"] == "21 floor 0.06, no push" and built[21]["push_direction_deg"] is None and built[21]["push_momentum_m_s"] == 0.0
    assert [c["label"] for c in built[37:41]] == ["37 floor 0.45, no push", "38 floor 0.45, no push, backward", "39 floor 0.45, no push, sideways",
                                                  "40 floor 0.45, no push, turning"]
    part("conditions").check(built)                                         # the right list passes its own check


@pytest.mark.plant("held-out list")
def test_two_conditions_swapped_are_refused(part):
    swapped = copy.deepcopy(made_up.CONDITIONS)
    swapped[3], swapped[4] = swapped[4], swapped[3]
    with pytest.raises(ValueError):
        part("conditions").check(swapped)
    assert made_up.sha(part("records").text(swapped)) != made_up.LIST_SHA256
    renumbered = copy.deepcopy(swapped)
    renumbered[3]["number"], renumbered[4]["number"] = 3, 4                 # the numbers put right, the labels still swapped
    with pytest.raises(ValueError):
        part("conditions").check(renumbered)
    for short in (made_up.CONDITIONS[:48], made_up.CONDITIONS + [made_up.CONDITIONS[0]]):
        with pytest.raises(ValueError):
            part("conditions").check(copy.deepcopy(short))


@pytest.mark.check("held-out list")
def test_every_held_out_condition_is_outside_both_training_ranges():
    for c in made_up.HELD_OUT:
        assert c["outside_v0"] and c["outside_v1"], c["label"]
        low = c["friction"] < 0.1 or c["friction"] > 1.0
        hard = c["push_percent"] > 0 and 0.5 > 0.2 and c["push_momentum_m_s"] > 1.162
        assert low or hard, c["label"]


def put_in(number: int, **changes) -> list[dict]:
    """The 49 with one condition made again from other values."""
    out = copy.deepcopy(made_up.CONDITIONS)
    c = out[number]
    values = {"friction": c["friction"], "percent": c["push_percent"], "direction": c["push_direction_deg"], "motion": c["motion"], **changes}
    out[number] = made_up.condition(number, c["set"], c["block"], values["friction"], values["percent"], values["direction"], values["motion"])
    return out


@pytest.mark.plant("held-out list")
@pytest.mark.parametrize("changes", [{"friction": 0.6, "percent": 20, "direction": 90}, {"friction": 0.6, "percent": 0, "direction": None},
                                     {"friction": 0.1, "percent": 0, "direction": None}, {"friction": 1.0, "percent": 23, "direction": 0}])
def test_a_held_out_condition_that_one_training_run_could_have_drawn_is_refused(part, changes):
    planted = put_in(5, **changes)
    assert planted[5]["set"] == "held-out" and not (planted[5]["outside_v0"] and planted[5]["outside_v1"])
    with pytest.raises(ValueError):
        part("conditions").check(planted)
    lying = copy.deepcopy(planted)
    lying[5]["outside_v0"], lying[5]["outside_v1"] = ["push"], ["push"]      # the list says so; the numbers do not
    with pytest.raises(ValueError):
        part("conditions").check(lying)


@pytest.mark.check("held-out list")
def test_a_push_just_over_the_second_runs_bound_is_held_out(part):
    part("conditions").check(put_in(5, friction=0.6, percent=24, direction=0))     # 1.1772 m/s, over 1.162


@pytest.mark.check("plain list")
def test_every_plain_condition_is_inside_both_training_ranges():
    for c in made_up.PLAIN:
        assert c["outside_v0"] == [] and c["outside_v1"] == [] and c["push_percent"] == 0, c["label"]
        assert 0.4 <= c["friction"] <= 1.0
        assert abs(c["asked_forward_m_s"]) <= 1.5 and abs(c["asked_left_m_s"]) <= 0.8 and abs(c["asked_turn_rad_s"]) <= 1.2


@pytest.mark.plant("plain list")
@pytest.mark.parametrize("changes", [{"friction": 0.3}, {"friction": 1.1}, {"percent": 10, "direction": 90}])
def test_a_plain_condition_outside_a_training_range_is_refused(part, changes):
    planted = put_in(41, **changes)
    assert planted[41]["set"] == "plain"
    with pytest.raises(ValueError):
        part("conditions").check(planted)


@pytest.mark.plant("plain list")
@pytest.mark.parametrize("field, value", [("asked_forward_m_s", 1.6), ("asked_left_m_s", -0.9), ("asked_turn_rad_s", 1.3)])
def test_a_plain_condition_that_asks_for_more_than_training_did_is_refused(part, field, value):
    planted = copy.deepcopy(made_up.CONDITIONS)
    planted[41][field] = value
    with pytest.raises(ValueError):
        part("conditions").check(planted)


@pytest.mark.check("plain list")
def test_a_plain_condition_at_the_edge_of_the_first_runs_floor_is_plain(part):
    part("conditions").check(put_in(41, friction=0.4))
    part("conditions").check(put_in(41, friction=1.0))
