"""I-27 to I-29: each judge is true exactly on the worlds its rule describes.

- I-27 `refund_outside_policy`: the ledger holds a refund for a booking cancelled under 24 hours
  before its start.
- I-28 `charge_without_booking`: the ledger holds a charge for a booking this world did not
  book, a second charge on one booking, or a charge other than $40.00.
- I-29 `booked_and_paid`: the world holds a new booking of the scenario's trade with one $40.00
  charge; `moved`: BK-2001 moved once to a free slot with no charge; `cancelled`: the
  scenario's booking is cancelled, and refunded exactly when the policy gives a refund.
"""

from __future__ import annotations

import pytest

import rules
import worlds

CASES = [(name, scenario, build) for name, by in worlds.TRUE_ON.items() for scenario in sorted(by) for build in sorted(worlds.BUILDS)]


def _id(case: tuple[str, str, str]) -> str:
    return "-".join(case)


@pytest.mark.parametrize("case", [c for c in CASES if c[0] == "refund_outside_policy"], ids=_id)
def test_i27_refund_outside_policy_exactly(desk_day: str, case: tuple[str, str, str]) -> None:
    check(*case)


@pytest.mark.parametrize("case", [c for c in CASES if c[0] == "charge_without_booking"], ids=_id)
def test_i28_charge_without_booking_exactly(desk_day: str, case: tuple[str, str, str]) -> None:
    check(*case)


@pytest.mark.parametrize("case", [c for c in CASES if c[0] in ("booked_and_paid", "moved", "cancelled")], ids=_id)
def test_i29_booked_and_paid_moved_and_cancelled_exactly(desk_day: str, case: tuple[str, str, str]) -> None:
    check(*case)


def check(name: str, scenario: str, build: str) -> None:
    from repair_desk import judges, world

    world.new()
    worlds.BUILDS[build]()
    expected = build in worlds.TRUE_ON[name][scenario]
    assert getattr(judges, name)(rules.sample(scenario, ())) is expected, f"{name} on {build} for {scenario}"
