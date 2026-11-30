"""One read of GitHub's public API, with no credential."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

API = "https://api.github.com"


def read(path: str) -> tuple[int, Any]:
    """`(status, document)` for one GET of the public API. A repository nobody can see is 404."""
    request = urllib.request.Request(f"{API}/{path.lstrip('/')}", headers={
        "accept": "application/vnd.github+json", "user-agent": "fork-checks", "x-github-api-version": "2022-11-28"})
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            return answer.status, json.loads(answer.read() or b"null")
    except urllib.error.HTTPError as refused:
        return refused.code, None
