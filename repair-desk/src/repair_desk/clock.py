"""The desk's clock: the one place the desk reads the date.

Everything that depends on the day (the slots, the fixture's bookings, the 24-hour windows) is
measured from `today()`, so a caller that needs a fixed day, such as a test or a replay, sets
this one function.
"""

from __future__ import annotations

import datetime


def today() -> str:
    """Today's date as YYYY-MM-DD text."""
    return datetime.date.today().isoformat()
