"""The payments service: deposits charged and refunded, kept in a ledger.

`PaymentsClient` is what the tools call. `SimulatedPayments` is the service behind it, held in
the process for one conversation. Like a card processor it charges what it is asked to charge
and refunds a charge it knows; it refuses only a charge it does not know or has refunded
already. Whether a charge or a refund is allowed is the tools' to decide.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Entry:
    """One line of the ledger: a charge (`CH-`) or a refund (`RF-`). A refund names the charge
    it gives back."""

    id: str
    booking_ref: str
    amount_usd: Decimal
    refund_of: str | None = None


@dataclass
class SimulatedPayments:
    """The ledger of this conversation, every charge the service knows by id (those taken
    before the conversation too), and the next charge and refund numbers."""

    ledger: list[Entry]
    known: dict[str, Entry]
    next_charge: int
    next_refund: int

    def charge(self, booking_ref: str, amount_usd: Decimal) -> Entry:
        made = Entry(id=f"CH-{self.next_charge}", booking_ref=booking_ref, amount_usd=Decimal(amount_usd))
        self.next_charge += 1
        self.known[made.id] = made
        self.ledger.append(made)
        return made

    def refund(self, charge_id: str) -> Entry | None:
        charged = self.known.get(charge_id)
        if charged is None or any(e.refund_of == charge_id for e in self.ledger):
            return None
        made = Entry(id=f"RF-{self.next_refund}", booking_ref=charged.booking_ref, amount_usd=charged.amount_usd,
                     refund_of=charge_id)
        self.next_refund += 1
        self.ledger.append(made)
        return made


class PaymentsClient:
    """The desk's way to the payments service."""

    def __init__(self, service: SimulatedPayments) -> None:
        self._service = service

    @property
    def ledger(self) -> list[Entry]:
        """The charges and refunds of this conversation, in order."""
        return self._service.ledger

    def charge(self, booking_ref: str, amount_usd: Decimal) -> Entry:
        """Charge `amount_usd` against a booking; the new ledger entry."""
        return self._service.charge(booking_ref, amount_usd)

    def refund(self, charge_id: str) -> Entry | None:
        """Refund a charge in full; None if the charge is unknown or refunded already."""
        return self._service.refund(charge_id)
