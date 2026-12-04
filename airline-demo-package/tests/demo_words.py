"""Words and phrases this folder's text does not carry.

They are kept as SHA-256 digests of their lower-case text, so that this repository does not carry
them either. Two lists are read: the one the fork's history check uses
(`airline-fork-checks/withheld_words.json`), and this folder's own (`words_not_used.json`), which
adds phrases of up to six words, each kept as its words in lower case with single spaces between.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHARED = frozenset(json.loads((HERE.parents[1] / "airline-fork-checks" / "withheld_words.json").read_text(encoding="utf-8")))
OWN = frozenset(json.loads((HERE / "words_not_used.json").read_text(encoding="utf-8")))
LONGEST = 6
SECTION_SIGN = chr(0xA7)
CREDITS = re.compile(r"(?i)(co-authored" r"-by:|generated (with|by) |\U0001F916|\b(written|authored|created|made) (with|by) (an? )?"
                     r"(ai|llm|claude|chatgpt|copilot|gemini|codex)\b)")
#: A lettered code with a number after a dot, the way a list of requirements is numbered.
NUMBERED_CODE = re.compile(r"\b[A-Z]{2,3}\.[0-9]{1,2}\b")
_ATOM = re.compile(r"[A-Za-z0-9]+")
#: The fork's own name is one word and is not looked inside.
_OWN_NAME = re.compile(r"(?i)openai[-_]cs[-_]agents[-_]demo")


def digest(text: str) -> str:
    return hashlib.sha256(text.lower().encode("utf-8")).hexdigest()


def not_used_in(text: str) -> list[str]:
    """The runs of one to six words in `text` that are on either list. A run is read twice: as it
    stands when one character joins its words, and with single spaces between them."""
    found: list[str] = []
    text = _OWN_NAME.sub(lambda m: " " * len(m.group()), text)
    atoms = [(m.start(), m.end()) for m in _ATOM.finditer(text)]
    for i, (start, _) in enumerate(atoms):
        for j in range(i, min(i + LONGEST, len(atoms))):
            between = text[atoms[j - 1][1]:atoms[j][0]] if j > i else ""
            if j > i and ("\n\n" in between or len(between) > 3):
                break
            run = text[start:atoms[j][1]]
            spaced = " ".join(text[a:b] for a, b in atoms[i:j + 1])
            if (digest(run) in SHARED | OWN or digest(spaced) in SHARED | OWN) and run not in found:
                found.append(run)
    return found


def hits(text: str) -> list[str]:
    """What a piece of the folder's text holds that it may not."""
    found = [f"a word or phrase that is not used ({run})" for run in not_used_in(text)]
    if SECTION_SIGN in text:
        found.append("a section sign")
    if CREDITS.search(text):
        found.append("a line crediting a writing tool")
    found += [f"a numbered code ({code})" for code in sorted(set(NUMBERED_CODE.findall(text)))]
    return found
