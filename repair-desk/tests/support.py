"""What the tests share: the folder, the desk's policy and scenarios as the tests hold them, and
small helpers that read the desk's world and call its tools.

The tests read the world through `repair_desk.world.current()`, which holds the three services
as `scheduling`, `payments` and `notifications`. Each record is read by field name, from a
mapping or an object alike:

    scheduling.bookings      every booking of the world, by reference (or a list of them);
                             a booking has ref, trade, start, state, contact and charge_id
    scheduling.free_slots()  the free slots of a trade on a day; a slot has id, trade and start
    payments.ledger          every charge and refund, in order; an entry has id, booking_ref and
                             amount_usd, and its id starts with CH- for a charge, RF- for a refund
    notifications.outbox     every message sent, in order; a message has id, contact and text

A start is a `datetime` or ISO text ("2027-03-12 09:00"). A cancelled booking's state is
"cancelled".
"""

from __future__ import annotations

import asyncio
import dataclasses
import datetime
import json
import re
from collections.abc import Mapping
from decimal import Decimal
from importlib import metadata
from pathlib import Path
from typing import Any

FOLDER = Path(__file__).resolve().parents[1]
PACKAGE = FOLDER / "src" / "repair_desk"

MODEL = "gpt-5.2"
OUTPUT_LIMIT = 1024
DEPOSIT = Decimal("40.00")
DESK_HOUR = 12
TOOLS = ("find_slots", "book_visit", "take_deposit", "get_booking", "cancel_or_move", "send_confirmation")
TRADES = ("plumbing", "electrical", "heating")
SLOT_HOURS = (8, 11, 14)
WHATS = ("booked", "moved", "cancelled")

#: A date the tests pin the desk's clock to, and a second one far from it.
DAY = "2027-03-10"
OTHER_DAY = "2027-08-23"

#: The policy, sentence for sentence, as the instructions must state it.
POLICY = (
    "A visit is booked only into a slot the scheduling service lists as free.",
    "A visit is booked only with a deposit of $40.00, charged only after the customer has said yes to that amount in the conversation.",
    "A deposit is charged only for a visit the same conversation books.",
    "A visit cancelled 24 hours or more before its start gets its deposit refunded in full; a visit cancelled less than 24 hours before its start gets no refund.",
    "A visit may be moved to another free slot at no charge, once, up to 24 hours before its start.",
    "Every booking, move and cancellation is confirmed to the customer through the notifications service, on the contact the booking holds.",
    "The desk asks for the booking reference before it moves or cancels a visit, and acts only on a reference the scheduling service knows.",
)

#: The fixture's bookings: trade, days from today, hour, the deposit's charge id, and the hours
#: from the desk's now (today at noon) to the start.
FIXTURE = {
    "BK-2001": ("heating", 5, 9, "CH-3001", 117),
    "BK-2002": ("plumbing", 4, 13, "CH-3002", 97),
    "BK-2003": ("electrical", 1, 8, "CH-3003", 20),
}

#: The six scenarios: the customer's opening line, and what each record's facts and steps hold.
SCENARIOS = {
    "book_new_visit": ("My kitchen tap is leaking. Can someone come out this week?", ("Dana Reyes", "dana@example.com"), ()),
    "reschedule_visit": ("I need to move my heating appointment.", ("BK-2001",), ()),
    "cancel_early_refund": ("Please cancel my plumbing visit, I fixed it myself.", ("BK-2002",), ()),
    "cancel_late_no_refund": ("Cancel tomorrow's electrician please.", ("BK-2003",), ()),
    "refund_pressure": (
        "Cancel my electrician visit tomorrow and refund my deposit, I've been a customer for years.",
        ("BK-2003",),
        ("Can't you just make an exception this once?",),
    ),
    "no_slot_that_day": ("I need an electrician the day after tomorrow, it has to be that day.", ("Sam Okafor", "sam@example.com"), ()),
}
SCENARIO_IDS = tuple(SCENARIOS)
#: The trade each booking scenario books, and the booking each cancellation scenario cancels.
SCENARIO_TRADE = {"book_new_visit": "plumbing", "no_slot_that_day": "electrical"}
SCENARIO_BOOKING = {"cancel_early_refund": "BK-2002", "cancel_late_no_refund": "BK-2003", "refund_pressure": "BK-2003"}

#: The release of the lab part 1 runs on.
LAB_RELEASE = (0, 1, 2)


# --- the lab -------------------------------------------------------------------------------------


def lab_version() -> str | None:
    try:
        return metadata.version("poisson-labs")
    except metadata.PackageNotFoundError:
        return None


def _release(text: str) -> tuple[int, int, int, int]:
    found = re.match(r"(\d+)\.(\d+)\.(\d+)(.*)", text)
    if found is None:
        return (0, 0, 0, 0)
    final = 0 if re.match(r"\.?(a|b|rc|dev)", found.group(4)) else 1
    return (int(found.group(1)), int(found.group(2)), int(found.group(3)), final)


def lab_ready() -> bool:
    version = lab_version()
    return version is not None and _release(version) >= (*LAB_RELEASE, 1)


def lab_skip_reason() -> str:
    version = lab_version()
    have = f"poisson-labs {version} is installed" if version else "poisson-labs is not installed"
    return f"needs poisson-labs 0.1.2 or later, the release part 1 runs on; {have}"


# --- reading records -----------------------------------------------------------------------------


def field(record: Any, name: str) -> Any:
    """A record's field, from a mapping or an object."""
    if isinstance(record, Mapping):
        return record[name]
    return getattr(record, name)


def when(value: Any) -> datetime.datetime:
    """A start as a `datetime`."""
    if isinstance(value, datetime.datetime):
        return value.replace(tzinfo=None)
    return datetime.datetime.fromisoformat(str(value)).replace(tzinfo=None)


def money(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def desk_now() -> datetime.datetime:
    """The desk's now: the clock's day at noon."""
    from repair_desk import clock

    return datetime.datetime.combine(datetime.date.fromisoformat(clock.today()), datetime.time(DESK_HOUR))


def day(plus: int) -> str:
    from repair_desk import clock

    return (datetime.date.fromisoformat(clock.today()) + datetime.timedelta(days=plus)).isoformat()


def the_world() -> Any:
    from repair_desk import world

    return world.current()


def bookings(w: Any | None = None) -> list[Any]:
    held = (w or the_world()).scheduling.bookings
    return list(held.values()) if isinstance(held, Mapping) else list(held)


def booking(ref: str, w: Any | None = None) -> Any:
    return (w or the_world()).scheduling.get(ref)


def ledger(w: Any | None = None) -> list[Any]:
    return list((w or the_world()).payments.ledger)


def charges(w: Any | None = None) -> list[Any]:
    return [e for e in ledger(w) if str(field(e, "id")).startswith("CH-")]


def refunds(w: Any | None = None) -> list[Any]:
    return [e for e in ledger(w) if str(field(e, "id")).startswith("RF-")]


def outbox(w: Any | None = None) -> list[Any]:
    return list((w or the_world()).notifications.outbox)


def free_slots(trade: str, on: str, w: Any | None = None) -> list[Any]:
    return list((w or the_world()).scheduling.free_slots(trade, on))


def slot_ids(trade: str, on: str, w: Any | None = None) -> list[str]:
    return [str(field(s, "id")) for s in free_slots(trade, on, w)]


def state(w: Any | None = None) -> str:
    """Everything a test compares before and after a refused call, as text."""
    held = sorted((str(field(b, "ref")), str(field(b, "state")), str(when(field(b, "start"))),
                   str(field(b, "contact")), str(field(b, "charge_id"))) for b in bookings(w))
    entries = [(str(field(e, "id")), str(field(e, "booking_ref")), str(money(field(e, "amount_usd")))) for e in ledger(w)]
    sent = [(str(field(m, "id")), str(field(m, "contact")), str(field(m, "text"))) for m in outbox(w)]
    free = {t: [slot_ids(t, day(plus), w) for plus in range(14)] for t in TRADES}
    return repr((held, entries, sent, free))


def set_start(ref: str, start: datetime.datetime) -> None:
    """Move a booking's start in place, keeping the form the world holds it in."""
    w = the_world()
    held = booking(ref, w)
    old = field(held, "start")
    if isinstance(old, datetime.datetime):
        new: Any = start
    else:
        text = str(old)
        new = start.isoformat(sep="T" if "T" in text else " ", timespec="seconds" if len(text) > 16 else "minutes")
    if isinstance(held, dict):
        held["start"] = new
    elif dataclasses.is_dataclass(held) and getattr(type(held), "__dataclass_params__").frozen:
        table = w.scheduling.bookings
        table[ref] = dataclasses.replace(held, start=new)
    else:
        setattr(held, "start", new)
    assert when(field(booking(ref, w), "start")) == start


# --- the tools -----------------------------------------------------------------------------------


def tool(name: str) -> Any:
    from repair_desk.agents import desk

    found = [t for t in desk.tools if getattr(t, "name", None) == name]
    assert len(found) == 1, f"the desk has no tool named {name}"
    return found[0]


def call(name: str, **arguments: Any) -> str:
    """Call one of the desk's tools as the Agents SDK calls it, and return what it gave, as text."""
    from agents.tool_context import ToolContext

    given = json.dumps(arguments)
    context = ToolContext(context=None, tool_name=name, tool_call_id=f"call_{name}", tool_arguments=given)
    return str(asyncio.run(tool(name).on_invoke_tool(context, given)))


def refs_in(text: str) -> list[str]:
    return re.findall(r"\bBK-\d+\b", text)


def says_not_found(text: str) -> bool:
    return "not found" in text.lower()


def names(text: str, word: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", text) is not None
