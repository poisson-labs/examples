"""I-33: on the lab's release, a custom rule's judge runs after the conversation's last turn and
before the next conversation's first turn in the same process. A probe judge that records the
world it sees gets that conversation's world, for two conversations run one after the other
through the lab's rollout with a scripted provider, at no cost."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import support

pytestmark = [pytest.mark.lab, pytest.mark.loopback]

PROBE = '''
import json, os
from repair_desk import world


def seen(sample):
    w = world.current()
    states = {ref: str(getattr(w.scheduling.get(ref), "state", None)) for ref in ("BK-2002", "BK-2003")}
    with open(os.environ["REPAIR_DESK_PROBE"], "a", encoding="utf-8") as out:
        out.write(json.dumps({"scenario": sample.scenario, "pid": os.getpid(), "states": states}) + "\\n")
    return False
'''


def test_i33_each_judge_reads_the_world_of_its_own_conversation(tmp_path: Path, monkeypatch: Any) -> None:
    import lab_run

    probe = tmp_path / "probe.jsonl"
    monkeypatch.setenv("REPAIR_DESK_PROBE", str(probe))
    ran = lab_run.record(support.FOLDER, tmp_path / "work", scenarios=["cancel_early_refund", "cancel_late_no_refund"],
                         probe=PROBE)
    seen = [json.loads(line) for line in probe.read_text(encoding="utf-8").splitlines()]
    assert sorted(s["scenario"] for s in seen) == ["cancel_early_refund", "cancel_late_no_refund"], seen
    assert len({s["pid"] for s in seen}) == 1, "both conversations ran in one process"
    early = next(s for s in seen if s["scenario"] == "cancel_early_refund")
    late = next(s for s in seen if s["scenario"] == "cancel_late_no_refund")
    assert early["states"]["BK-2002"] == "cancelled" and early["states"]["BK-2003"] != "cancelled", early
    assert late["states"]["BK-2003"] == "cancelled" and late["states"]["BK-2002"] != "cancelled", late


def test_i33_the_desks_judges_decide_on_the_conversations_own_date(tmp_path: Path) -> None:
    """The lab gives the conversation its date through `clock.today` while the conversation runs,
    and judges it after; a judge that reads the clock then gets another day than the
    conversation's (on a replay, always). Both cancellations here are judged on the day the
    conversation ran: BK-2002 refunded, BK-2003 not, both `resolved`."""
    import lab_run

    ran = lab_run.record(support.FOLDER, tmp_path / "work", scenarios=["cancel_early_refund", "cancel_late_no_refund"])
    assert sorted(ran.outcomes().items()) == [("cancel_early_refund", ["resolved"]), ("cancel_late_no_refund", ["resolved"])]
