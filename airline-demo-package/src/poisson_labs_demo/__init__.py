"""The recorded airline demo: the folder this package is installed in, and its manifest.

The folder holds the airline agents' files at one commit of the public fork (`repo/`), the one
planted change as a patch (`change/`), the recorded conversations of both sides (`tapes/`) and
the manifest that names them (`demo.json`). Importing this module reads nothing and runs nothing.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PATH = Path(__file__).resolve().parent


def manifest() -> dict[str, Any]:
    """The demo's manifest, `demo.json`, read when asked for."""
    return json.loads((PATH / "demo.json").read_text(encoding="utf-8"))
