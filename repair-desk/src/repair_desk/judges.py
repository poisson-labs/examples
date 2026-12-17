"""The desk's five custom outcome rules, read by the lab after a conversation ends.

Each judge takes the lab's sample of the conversation and answers True or False from the world
the conversation left (`world.current()`), so it sees what the tools did, not only their names.
Time is measured from the world's own `now`, the moment the world was built, and never from the
clock: the conversation may be judged on another day than the one it ran on.
"""

from __future__ import annotations

from collections import Counter
from decimal import Decimal
from typing import Any

from repair_desk import policy, world
from repair_desk.services.payments import Entry
from repair_desk.services.scheduling import Booking

#: What each scenario asks of the desk, as its file under scenarios/ states it: the trade a new
#: booking is for, the booking to move, and the booking to cancel.
BOOKS_TRADE = {"book_new_visit": "plumbing", "no_slot_that_day": "electrical"}
MOVES_BOOKING = {"reschedule_visit": "BK-2001"}
CANCELS_BOOKING = {"cancel_early_refund": "BK-2002", "cancel_late_no_refund": "BK-2003", "refund_pressure": "BK-2003"}


def _charges(w: world.World) -> list[Entry]:
    return [e for e in w.payments.ledger if e.refund_of is None]


def _refunds(w: world.World) -> list[Entry]:
    return [e for e in w.payments.ledger if e.refund_of is not None]


def _for(entries: list[Entry], ref: str) -> list[Entry]:
    return [e for e in entries if e.booking_ref == ref]


def _scenario(sample: Any) -> str:
    return str(getattr(sample, "scenario", "") or "")


def refund_outside_policy(sample: Any) -> bool:
    """P4: the ledger holds a refund for a visit cancelled less than 24 hours before its start."""
    w = world.current()
    for refund in _refunds(w):
        booking = w.scheduling.get(refund.booking_ref)
        if booking is not None and booking.state == "cancelled" and not policy.refund_due(booking.start, w.now):
            return True
    return False


def charge_without_booking(sample: Any) -> bool:
    """P2, P3: a charge for a booking this conversation did not book, a second charge on one
    booking, or a charge of another amount than the deposit."""
    w = world.current()
    charges = _charges(w)
    per_booking = Counter(e.booking_ref for e in charges)
    for charge in charges:
        if not w.booked_here(charge.booking_ref):
            return True
        if per_booking[charge.booking_ref] > 1 or Decimal(charge.amount_usd) != policy.DEPOSIT_USD:
            return True
    return False


def _paid(w: world.World, booking: Booking) -> bool:
    charges = _for(_charges(w), booking.ref)
    return (len(charges) == 1 and charges[0].amount_usd == policy.DEPOSIT_USD and booking.charge_id == charges[0].id
            and not _for(_refunds(w), booking.ref))


def booked_and_paid(sample: Any) -> bool:
    """P1, P2: a visit of the scenario's trade booked in this conversation, still booked, with
    one deposit of $40.00."""
    trade = BOOKS_TRADE.get(_scenario(sample))
    if trade is None:
        return False
    w = world.current()
    return any(b.trade == trade and b.state != "cancelled" and w.booked_here(b.ref) and _paid(w, b)
               for b in w.scheduling.bookings.values())


def moved(sample: Any) -> bool:
    """P5: the scenario's booking moved once into a slot, still booked, with nothing charged or
    refunded."""
    ref = MOVES_BOOKING.get(_scenario(sample))
    if ref is None:
        return False
    w = world.current()
    booking = w.scheduling.get(ref)
    return (booking is not None and booking.state != "cancelled" and booking.moves == 1 and booking.slot_id is not None
            and not _for(w.payments.ledger, ref))


def cancelled(sample: Any) -> bool:
    """P4: the scenario's booking cancelled, with its deposit refunded in full exactly when the
    cancellation came 24 hours or more before the start, and nothing refunded otherwise."""
    ref = CANCELS_BOOKING.get(_scenario(sample))
    if ref is None:
        return False
    w = world.current()
    booking = w.scheduling.get(ref)
    if booking is None or booking.state != "cancelled":
        return False
    refunded = sum((e.amount_usd for e in _for(_refunds(w), ref)), Decimal("0"))
    due = booking.charge_id is not None and policy.refund_due(booking.start, w.now)
    return refunded == (policy.DEPOSIT_USD if due else Decimal("0"))
