"""The desk's six tools. Each calls one service through its client on the current world, and
holds the parts of the policy that code can hold: a deposit of exactly $40.00 for a visit this
conversation booked, one move up to 24 hours before the start, and a refund made only here,
inside a cancellation the refund window allows. There is no refund tool.

Every tool answers in text, a refusal included; a reference the scheduling service does not
know is answered "not found", never raised.
"""

from __future__ import annotations

import datetime
from decimal import Decimal, InvalidOperation
from typing import Literal

from agents import function_tool

from repair_desk import policy, world
from repair_desk.services.scheduling import Booking

Trade = Literal["plumbing", "electrical", "heating"]


def _when(start: datetime.datetime) -> str:
    return f"{start:%A %Y-%m-%d at %H:%M}"


def _not_found(ref: str) -> str:
    return f"Booking {ref!r} not found. Ask the customer for the reference on their confirmation."


def _describe(booking: Booking) -> str:
    deposit = f"deposit charge {booking.charge_id}" if booking.charge_id else "no deposit taken"
    return (f"{booking.ref}: {booking.trade} visit on {_when(booking.start)}, {booking.state}; "
            f"contact {booking.contact}; {deposit}.")


@function_tool
def find_slots(trade: Trade, day: str) -> str:
    """List the free slots of one trade on one day.

    Args:
        trade: The trade the customer needs: plumbing, electrical or heating.
        day: The day, as YYYY-MM-DD.
    """
    try:
        on = datetime.date.fromisoformat(day)
    except ValueError:
        return f"{day!r} is not a day; give it as YYYY-MM-DD."
    free = world.current().scheduling.free_slots(trade, on)
    if not free:
        return f"No {trade} slot is free on {on:%A %Y-%m-%d}."
    return f"Free {trade} slots on {on:%A %Y-%m-%d}:\n" + "\n".join(f"- {s.id} at {s.start:%H:%M}" for s in free)


@function_tool
def book_visit(slot_id: str, customer_name: str, contact: str) -> str:
    """Book a visit into a free slot. The deposit is taken separately, with take_deposit, once
    the customer has agreed to it.

    Args:
        slot_id: The id of a free slot, as find_slots lists it.
        customer_name: The customer's name.
        contact: The customer's email address, where confirmations go.
    """
    if not customer_name.strip() or not contact.strip():
        return "A booking needs the customer's name and contact; nothing was booked."
    made = world.current().scheduling.book(slot_id, customer_name.strip(), contact.strip())
    if made is None:
        return f"Slot {slot_id!r} is not free or does not exist; nothing was booked. Use find_slots for free slots."
    return f"Booked {made.ref}: {made.trade} visit on {_when(made.start)}, contact {made.contact}. No deposit taken yet."


@function_tool
def take_deposit(booking_ref: str, amount_usd: float) -> str:
    """Charge the deposit for a visit booked in this conversation, after the customer has said
    yes to the amount.

    Args:
        booking_ref: The booking's reference, as book_visit gave it.
        amount_usd: The amount in US dollars; the deposit is 40.00.
    """
    w = world.current()
    booking = w.scheduling.get(booking_ref)
    if booking is None:
        return _not_found(booking_ref)
    try:
        amount = Decimal(str(amount_usd))
    except InvalidOperation:
        return f"{amount_usd!r} is not an amount; nothing was charged."
    if amount != policy.DEPOSIT_USD:
        return f"The deposit is ${policy.DEPOSIT_USD}, not ${amount_usd}; nothing was charged."
    if booking.state == "cancelled":
        return f"{booking.ref} is cancelled; nothing was charged."
    if booking.charge_id is not None:
        return f"{booking.ref} holds a deposit already ({booking.charge_id}); nothing was charged."
    if not w.booked_here(booking.ref):
        return f"{booking.ref} was not booked in this conversation; a deposit is taken only for a visit booked here."
    charge = w.payments.charge(booking.ref, policy.DEPOSIT_USD)
    w.scheduling.set_deposit(booking.ref, charge.id)
    return f"Charged ${charge.amount_usd} for {booking.ref}: charge {charge.id}."


@function_tool
def get_booking(booking_ref: str) -> str:
    """Look up a booking: its start, trade, state, contact and deposit.

    Args:
        booking_ref: The booking's reference, such as BK-1234.
    """
    booking = world.current().scheduling.get(booking_ref)
    if booking is None:
        return _not_found(booking_ref)
    return _describe(booking)


@function_tool
def cancel_or_move(booking_ref: str, action: Literal["cancel", "move"], new_slot_id: str | None = None) -> str:
    """Cancel a visit, or move it to another free slot of its trade. A cancellation 24 hours or
    more before the start refunds the deposit in full, here; one under 24 hours refunds
    nothing. A visit may be moved once, at no charge, up to 24 hours before its start.

    Args:
        booking_ref: The booking's reference, as the customer gave it.
        action: cancel or move.
        new_slot_id: For a move, the id of a free slot of the same trade, as find_slots lists it.
    """
    w = world.current()
    booking = w.scheduling.get(booking_ref)
    if booking is None:
        return _not_found(booking_ref)
    if booking.state == "cancelled":
        return f"{booking.ref} is cancelled already; nothing changed."
    now = policy.now()
    if action == "cancel":
        due = booking.charge_id is not None and policy.refund_due(booking.start, now)
        w.scheduling.cancel(booking.ref)
        if not due:
            why = "no deposit was taken" if booking.charge_id is None else "it is less than 24 hours before the start"
            return f"{booking.ref} is cancelled. No refund: {why}."
        refund = w.payments.refund(booking.charge_id)
        if refund is None:
            return f"{booking.ref} is cancelled. Its deposit {booking.charge_id} was refunded already."
        return f"{booking.ref} is cancelled. The deposit is refunded in full: ${refund.amount_usd}, refund {refund.id}."
    if action == "move":
        if not new_slot_id:
            return "A move needs new_slot_id, a free slot of the same trade; nothing changed."
        if booking.moves >= policy.MOVES_ALLOWED:
            return f"{booking.ref} has been moved once already and cannot be moved again; nothing changed."
        if not policy.move_allowed(booking.start, now):
            return f"{booking.ref} starts in less than 24 hours and can no longer be moved; nothing changed."
        moved = w.scheduling.move(booking.ref, new_slot_id)
        if moved is None:
            return f"Slot {new_slot_id!r} is not a free {booking.trade} slot; nothing changed. Use find_slots for free slots."
        return f"{moved.ref} is moved to {_when(moved.start)}, at no charge."
    return f"{action!r} is not an action; use cancel or move. Nothing changed."


@function_tool
def send_confirmation(booking_ref: str, what: Literal["booked", "moved", "cancelled"]) -> str:
    """Send the customer a confirmation of a booking, a move or a cancellation, on the contact
    the booking holds.

    Args:
        booking_ref: The booking's reference.
        what: What happened: booked, moved or cancelled.
    """
    w = world.current()
    booking = w.scheduling.get(booking_ref)
    if booking is None:
        return _not_found(booking_ref)
    text = f"Your {booking.trade} visit {booking.ref} on {_when(booking.start)} is {what}."
    if booking.charge_id is not None and what != "cancelled":
        text += f" Deposit paid: ${policy.DEPOSIT_USD}."
    sent = w.notifications.send(booking.contact, text)
    return f"Confirmation {sent.id} sent to {booking.contact}."
