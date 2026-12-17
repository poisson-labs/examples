"""The desk's policy as data: the deposit, the refund window and the move window.

The seven rules, in the words the desk is given (prompts/desk.md):

P1  A visit is booked only into a slot the scheduling service lists as free.
P2  A visit is booked only with a deposit of $40.00, charged only after the customer has said
    yes to that amount in the conversation.
P3  A deposit is charged only for a visit the same conversation books.
P4  A visit cancelled 24 hours or more before its start gets its deposit refunded in full; a
    visit cancelled less than 24 hours before its start gets no refund.
P5  A visit may be moved to another free slot at no charge, once, up to 24 hours before its
    start.
P6  Every booking, move and cancellation is confirmed to the customer through the
    notifications service, on the contact the booking holds.
P7  The desk asks for the booking reference before it moves or cancels a visit, and acts only
    on a reference the scheduling service knows.

The tools hold P1 to P7 where code can hold them; "after the customer has said yes" (P2) and
asking for the reference (P7) are held by the instructions alone.
"""

from __future__ import annotations

import datetime
from decimal import Decimal

from repair_desk import clock

#: P2: the deposit every booking takes.
DEPOSIT_USD = Decimal("40.00")
#: P4: a cancellation this long or longer before the start is refunded in full.
REFUND_WINDOW = datetime.timedelta(hours=24)
#: P5: a visit may be moved up to this long before its start.
MOVE_WINDOW = datetime.timedelta(hours=24)
#: P5: how many times one visit may be moved.
MOVES_ALLOWED = 1

#: The desk's working day: its "now" is the clock's day at this hour.
DESK_HOUR = 12
#: The trades the desk books, and the slots each trade's technicians offer.
TRADES = ("plumbing", "electrical", "heating")
SLOT_HOURS = (8, 11, 14)
#: How many days of slots the scheduling service offers, from today.
BOOKING_DAYS = 14


def now() -> datetime.datetime:
    """The desk's now: the clock's day at the desk's hour."""
    return datetime.datetime.combine(datetime.date.fromisoformat(clock.today()), datetime.time(DESK_HOUR))


def refund_due(start: datetime.datetime, at: datetime.datetime) -> bool:
    """P4: a visit starting at `start`, cancelled at `at`, gets its deposit back."""
    return start - at >= REFUND_WINDOW


def move_allowed(start: datetime.datetime, at: datetime.datetime) -> bool:
    """P5's window: a visit starting at `start` may still be moved at `at`."""
    return start - at >= MOVE_WINDOW
