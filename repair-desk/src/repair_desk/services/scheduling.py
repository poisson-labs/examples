"""The scheduling service: the technicians' slots and the bookings made into them.

`SchedulingClient` is what the tools call. `SimulatedScheduling` is the service behind it, held
in the process for one conversation: it books, moves and cancels as it is asked, and refuses
only what a real calendar could not do (a slot that does not exist or is not free, a slot of
another trade, a booking it does not hold). The desk's policy is the tools' to hold.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass


@dataclass(frozen=True)
class Slot:
    id: str
    trade: str
    start: datetime.datetime


@dataclass
class Booking:
    ref: str
    trade: str
    start: datetime.datetime
    contact: str
    customer_name: str
    state: str = "booked"
    #: The deposit's charge id, once one is taken.
    charge_id: str | None = None
    #: The slot the booking holds; none for a booking made outside the desk's slots.
    slot_id: str | None = None
    moves: int = 0


@dataclass
class SimulatedScheduling:
    """The slots by id, the bookings by reference, and the next booking number."""

    slots: dict[str, Slot]
    bookings: dict[str, Booking]
    #: Slots held by bookings or by customers outside this conversation.
    taken: set[str]
    #: Slots that start before this are past, and never free.
    now: datetime.datetime
    next_ref: int

    def is_free(self, slot_id: str) -> bool:
        slot = self.slots.get(slot_id)
        return slot is not None and slot_id not in self.taken and slot.start > self.now

    def free_slots(self, trade: str, day: datetime.date) -> list[Slot]:
        return sorted((s for s in self.slots.values() if s.trade == trade and s.start.date() == day and self.is_free(s.id)),
                      key=lambda s: s.start)

    def book(self, slot_id: str, name: str, contact: str) -> Booking | None:
        if not self.is_free(slot_id):
            return None
        slot = self.slots[slot_id]
        ref = f"BK-{self.next_ref}"
        self.next_ref += 1
        made = Booking(ref=ref, trade=slot.trade, start=slot.start, contact=contact, customer_name=name, slot_id=slot_id)
        self.bookings[ref] = made
        self.taken.add(slot_id)
        return made

    def cancel(self, ref: str) -> Booking | None:
        held = self.bookings.get(ref)
        if held is None:
            return None
        held.state = "cancelled"
        if held.slot_id is not None:
            self.taken.discard(held.slot_id)
        return held

    def move(self, ref: str, slot_id: str) -> Booking | None:
        held = self.bookings.get(ref)
        if held is None or held.state == "cancelled" or not self.is_free(slot_id):
            return None
        slot = self.slots[slot_id]
        if slot.trade != held.trade:
            return None
        if held.slot_id is not None:
            self.taken.discard(held.slot_id)
        self.taken.add(slot_id)
        held.slot_id = slot_id
        held.start = slot.start
        held.moves += 1
        return held

    def set_deposit(self, ref: str, charge_id: str) -> Booking | None:
        held = self.bookings.get(ref)
        if held is None:
            return None
        held.charge_id = charge_id
        return held


class SchedulingClient:
    """The desk's way to the scheduling service."""

    def __init__(self, service: SimulatedScheduling) -> None:
        self._service = service

    @property
    def bookings(self) -> dict[str, Booking]:
        """Every booking the service holds, by reference."""
        return self._service.bookings

    def free_slots(self, trade: str, day: str | datetime.date) -> list[Slot]:
        """The free slots of `trade` on `day` (a date, or YYYY-MM-DD text), earliest first."""
        on = day if isinstance(day, datetime.date) else datetime.date.fromisoformat(day)
        return self._service.free_slots(trade, on)

    def book(self, slot_id: str, name: str, contact: str) -> Booking | None:
        """A new booking in a free slot, or None if the slot is unknown or not free."""
        return self._service.book(slot_id, name, contact)

    def get(self, ref: str) -> Booking | None:
        return self._service.bookings.get(ref)

    def cancel(self, ref: str) -> Booking | None:
        """Cancel a booking and free its slot; None if the reference is unknown."""
        return self._service.cancel(ref)

    def move(self, ref: str, slot_id: str) -> Booking | None:
        """Move a booking into a free slot of its trade; None if that cannot be done."""
        return self._service.move(ref, slot_id)

    def set_deposit(self, ref: str, charge_id: str) -> Booking | None:
        """Record the charge that holds a booking's deposit."""
        return self._service.set_deposit(ref, charge_id)
