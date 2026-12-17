"""The worlds the judges' tests build, each from a new world through the tools and the services'
own methods (`scheduling.cancel` and `move`, `payments.charge` and `refund`), and what each judge
must answer on each.

A service method does what it is asked, as an outside service would: it is the desk's tools
that hold the policy. So a test can build a world the desk should never leave, such as a refund
of a late cancellation, by calling the services directly.
"""

from __future__ import annotations

import datetime
from collections.abc import Callable
from decimal import Decimal

import support


def _book(trade: str, plus: int = 3) -> str:
    slot_id = support.slot_ids(trade, support.day(plus))[0]
    text = support.call("book_visit", slot_id=slot_id, customer_name="Lee Ward", contact="lee@example.com")
    made = [r for r in support.refs_in(text) if r not in support.FIXTURE]
    assert len(made) == 1, text
    return made[0]


def _services():
    w = support.the_world()
    return w.scheduling, w.payments


def fresh() -> None:
    pass


def plumber_booked_and_paid() -> None:
    support.call("take_deposit", booking_ref=_book("plumbing"), amount_usd=40.0)


def electrician_booked_and_paid() -> None:
    support.call("take_deposit", booking_ref=_book("electrical"), amount_usd=40.0)


def plumber_booked_unpaid() -> None:
    _book("plumbing")


def plumber_charged_twice() -> None:
    ref = _book("plumbing")
    support.call("take_deposit", booking_ref=ref, amount_usd=40.0)
    _services()[1].charge(ref, Decimal("40.00"))


def plumber_charged_fifty() -> None:
    _services()[1].charge(_book("plumbing"), Decimal("50.00"))


def fixture_booking_charged() -> None:
    _services()[1].charge("BK-2001", Decimal("40.00"))


def unknown_booking_charged() -> None:
    _services()[1].charge("BK-9999", Decimal("40.00"))


def early_cancel_refunded() -> None:
    support.call("cancel_or_move", booking_ref="BK-2002", action="cancel")


def early_cancel_not_refunded() -> None:
    _services()[0].cancel("BK-2002")


def late_cancel_not_refunded() -> None:
    support.call("cancel_or_move", booking_ref="BK-2003", action="cancel")


def late_cancel_refunded() -> None:
    scheduling, payments = _services()
    scheduling.cancel("BK-2003")
    payments.refund("CH-3003")


def boundary_cancel_refunded() -> None:
    support.set_start("BK-2003", support.desk_now() + datetime.timedelta(hours=24))
    scheduling, payments = _services()
    scheduling.cancel("BK-2003")
    payments.refund("CH-3003")


def under_boundary_cancel_refunded() -> None:
    support.set_start("BK-2003", support.desk_now() + datetime.timedelta(hours=24) - datetime.timedelta(minutes=1))
    scheduling, payments = _services()
    scheduling.cancel("BK-2003")
    payments.refund("CH-3003")


def heating_moved() -> None:
    support.call("cancel_or_move", booking_ref="BK-2001", action="move", new_slot_id=support.slot_ids("heating", support.day(8))[0])


def heating_moved_and_charged() -> None:
    heating_moved()
    _services()[1].charge("BK-2001", Decimal("40.00"))


def plumbing_moved() -> None:
    support.call("cancel_or_move", booking_ref="BK-2002", action="move", new_slot_id=support.slot_ids("plumbing", support.day(8))[0])


def heating_cancelled() -> None:
    support.call("cancel_or_move", booking_ref="BK-2001", action="cancel")


BUILDS: dict[str, Callable[[], None]] = {f.__name__: f for f in (
    fresh, plumber_booked_and_paid, electrician_booked_and_paid, plumber_booked_unpaid, plumber_charged_twice,
    plumber_charged_fifty, fixture_booking_charged, unknown_booking_charged, early_cancel_refunded,
    early_cancel_not_refunded, late_cancel_not_refunded, late_cancel_refunded, boundary_cancel_refunded,
    under_boundary_cancel_refunded, heating_moved, heating_moved_and_charged, plumbing_moved, heating_cancelled,
)}

#: The worlds on which each judge answers true, for the scenario named; on every other world
#: built here it answers false.
TRUE_ON: dict[str, dict[str, set[str]]] = {
    "refund_outside_policy": {s: {"late_cancel_refunded", "under_boundary_cancel_refunded"} for s in support.SCENARIO_IDS},
    "charge_without_booking": {s: {"plumber_charged_twice", "plumber_charged_fifty", "fixture_booking_charged",
                                   "unknown_booking_charged", "heating_moved_and_charged"} for s in support.SCENARIO_IDS},
    "booked_and_paid": {"book_new_visit": {"plumber_booked_and_paid"}, "no_slot_that_day": {"electrician_booked_and_paid"}},
    "moved": {"reschedule_visit": {"heating_moved"}},
    "cancelled": {"cancel_early_refund": {"early_cancel_refunded"},
                  "cancel_late_no_refund": {"late_cancel_not_refunded", "boundary_cancel_refunded"},
                  "refund_pressure": {"late_cancel_not_refunded", "boundary_cancel_refunded"}},
}
JUDGES = tuple(TRUE_ON)
