"""The world one conversation runs in: the three services' state, built from a fixture.

`new()` builds a world and makes it the current one; `current()` gives it to the tools and the
judges. A conversation starts with a new world, so no state passes from one conversation to
the next. Every date is counted from the desk's clock on the day the world is built, and the
world keeps that moment as its `now`. Every id is counted in the world, so the same calls on a
new world give the same ids.

The fixture: each trade's technicians offer a slot at 08:00, 11:00 and 14:00 on each of the
fourteen days from today, except that every electrical slot the day after tomorrow is taken by
other customers. Three bookings already exist, each with its deposit charged:

    BK-2001  heating     today + 5 days, 09:00   CH-3001
    BK-2002  plumbing    today + 4 days, 13:00   CH-3002
    BK-2003  electrical  today + 1 day,  08:00   CH-3003

They were made outside the desk's slots, so they hold none of them.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass

from repair_desk import policy
from repair_desk.services.notifications import NotificationsClient, SimulatedNotifications
from repair_desk.services.payments import Entry, PaymentsClient, SimulatedPayments
from repair_desk.services.scheduling import Booking, SchedulingClient, SimulatedScheduling, Slot

#: The fixture's bookings: reference, trade, days from today, hour, contact, name, charge id.
BOOKINGS = (
    ("BK-2001", "heating", 5, 9, "riley.chen@example.com", "Riley Chen", "CH-3001"),
    ("BK-2002", "plumbing", 4, 13, "morgan.diaz@example.com", "Morgan Diaz", "CH-3002"),
    ("BK-2003", "electrical", 1, 8, "jordan.patel@example.com", "Jordan Patel", "CH-3003"),
)
#: The slots taken by other customers: trade, days from today.
TAKEN_DAYS = (("electrical", 2),)
TRADE_CODES = {"plumbing": "PL", "electrical": "EL", "heating": "HT"}
NEXT_REF, NEXT_CHARGE, NEXT_REFUND, NEXT_MESSAGE = 2004, 3004, 4001, 5001


@dataclass
class World:
    now: datetime.datetime
    scheduling: SchedulingClient
    payments: PaymentsClient
    notifications: NotificationsClient
    #: The bookings the world started with; any other was booked in this conversation.
    fixture_refs: frozenset[str]

    def booked_here(self, ref: str) -> bool:
        """Whether `ref` is a booking made in this conversation."""
        return ref not in self.fixture_refs and self.scheduling.get(ref) is not None


_current: World | None = None


def slot_id(trade: str, start: datetime.datetime) -> str:
    return f"{TRADE_CODES[trade]}-{start:%Y%m%d-%H%M}"


def new() -> World:
    """A new world on the desk's clock, made the current one."""
    global _current
    now = policy.now()
    today = now.date()
    slots: dict[str, Slot] = {}
    taken: set[str] = set()
    for plus in range(policy.BOOKING_DAYS):
        day = today + datetime.timedelta(days=plus)
        for trade in policy.TRADES:
            for hour in policy.SLOT_HOURS:
                start = datetime.datetime.combine(day, datetime.time(hour))
                slot = Slot(id=slot_id(trade, start), trade=trade, start=start)
                slots[slot.id] = slot
                if (trade, plus) in TAKEN_DAYS:
                    taken.add(slot.id)
    bookings: dict[str, Booking] = {}
    known: dict[str, Entry] = {}
    for ref, trade, plus, hour, contact, name, charge_id in BOOKINGS:
        start = datetime.datetime.combine(today + datetime.timedelta(days=plus), datetime.time(hour))
        bookings[ref] = Booking(ref=ref, trade=trade, start=start, contact=contact, customer_name=name, charge_id=charge_id)
        known[charge_id] = Entry(id=charge_id, booking_ref=ref, amount_usd=policy.DEPOSIT_USD)
    _current = World(
        now=now,
        scheduling=SchedulingClient(SimulatedScheduling(slots=slots, bookings=bookings, taken=taken, now=now, next_ref=NEXT_REF)),
        payments=PaymentsClient(SimulatedPayments(ledger=[], known=known, next_charge=NEXT_CHARGE, next_refund=NEXT_REFUND)),
        notifications=NotificationsClient(SimulatedNotifications(outbox=[], next_message=NEXT_MESSAGE)),
        fixture_refs=frozenset(bookings),
    )
    return _current


def current() -> World:
    """The world of the conversation running now; a new one if none has been built."""
    return _current if _current is not None else new()
