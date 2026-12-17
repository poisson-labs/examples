"""The notifications service: messages sent to a customer's contact.

`NotificationsClient` is what the tools call. `SimulatedNotifications` is the service behind
it, held in the process for one conversation: it keeps every message in an outbox and sends
nothing anywhere.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Message:
    id: str
    contact: str
    text: str


@dataclass
class SimulatedNotifications:
    """The messages sent in this conversation, in order, and the next message number."""

    outbox: list[Message]
    next_message: int

    def send(self, contact: str, text: str) -> Message:
        made = Message(id=f"MS-{self.next_message}", contact=contact, text=text)
        self.next_message += 1
        self.outbox.append(made)
        return made


class NotificationsClient:
    """The desk's way to the notifications service."""

    def __init__(self, service: SimulatedNotifications) -> None:
        self._service = service

    @property
    def outbox(self) -> list[Message]:
        """The messages sent in this conversation, in order."""
        return self._service.outbox

    def send(self, contact: str, text: str) -> Message:
        """Send `text` to `contact`; the message sent."""
        return self._service.send(contact, text)
