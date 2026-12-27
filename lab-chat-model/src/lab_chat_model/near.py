"""When two wordings are near copies of each other.

1. Take the wording as it will be sent, with each placeholder taken out.
2. Unicode NFKC, lower case, curly quotes made straight, the short forms in SHORT written out.
3. Everything that is not a letter or a digit becomes a space. Split on spaces.
4. Drop the words in FILLER. Cut one ending from each word left: the first of ENDINGS that fits and leaves three
   letters or more.
5. Two wordings are near copies when the words they share are 50 in 100 or more of all the words the two have, each
   word counted once. Two wordings with no word left are near copies.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from . import settled

SHORT = {"what's": "what is", "where's": "where is", "who's": "who is", "how's": "how is", "that's": "that is", "it's": "it is", "there's": "there is",
         "i'm": "i am", "i've": "i have", "i'd": "i would", "i'll": "i will", "we're": "we are", "we've": "we have", "you're": "you are",
         "don't": "do not", "doesn't": "does not", "didn't": "did not", "isn't": "is not", "aren't": "are not", "wasn't": "was not",
         "weren't": "were not", "can't": "can not", "cannot": "can not", "couldn't": "could not", "won't": "will not", "wouldn't": "would not",
         "haven't": "have not", "hasn't": "has not", "let's": "let us"}
FILLER = frozenset("""a an the this that these those it its i me my we us our you your is are am was were be been do does did have has had
    can could would will shall may might please kindly just now then so ok okay hey hi hello well actually really maybe also and or but
    of to in on at for from with by as if there here tell show give let want need like know see check find out get""".split())
ENDINGS = ("ing", "ed", "es", "s", "e")
PLACE = re.compile(r"\{[a-z_0-9]+\}")
STRAIGHT = str.maketrans("’‘“”", "''\"\"")


def words(wording: str) -> frozenset[str]:
    text = unicodedata.normalize("NFKC", PLACE.sub(" ", wording)).lower().translate(STRAIGHT)
    text = " ".join(SHORT.get(one.strip(".,;:!?\"()"), one) for one in text.split())
    out = set()
    for one in re.sub(r"[^a-z0-9]+", " ", text).split():
        if one in FILLER:
            continue
        for end in ENDINGS:
            if one.endswith(end) and len(one) - len(end) >= 3:
                one = one[: -len(end)]
                break
        out.add(one)
    return frozenset(out)


def _share(a: frozenset[str], b: frozenset[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 1.0


def _near(a: frozenset[str], b: frozenset[str]) -> bool:
    return 100 * len(a & b) >= settled.NEAR_IN_100 * len(a | b)


def alike(a: str, b: str) -> float:
    """The share of all their words that two wordings have in common."""
    return _share(words(a), words(b))


def near(a: str, b: str) -> bool:
    return _near(words(a), words(b))


class Seen:
    """Wordings in the order they came, each with what it stands for, so that a new one is held against all of them
    without a look at every one: only those that share a word with it can be near it."""

    def __init__(self) -> None:
        self._held: list[tuple[frozenset[str], Any]] = []
        self._by_word: dict[str | None, list[int]] = {}

    def add(self, wording: str, what: Any) -> None:
        held = words(wording)
        for one in held or {None}:
            self._by_word.setdefault(one, []).append(len(self._held))
        self._held.append((held, what))

    def first(self, wording: str) -> Any:
        """What the earliest wording near this one stands for; None when there is none."""
        new = words(wording)
        for at in sorted({at for one in new or {None} for at in self._by_word.get(one, ())}):
            held, what = self._held[at]
            if _near(new, held):
                return what
        return None
