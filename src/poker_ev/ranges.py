"""Parsing of poker range notation into explicit combos.

Supported notation
------------------
* Pairs: ``AA``, ``TT-77``, ``22+``.
* Suited / offsuit: ``AKs``, ``AKo``, ``AK`` (both), ``A2s+``, ``KTo+``,
  ``A9s-A5s``.
* Explicit combos: ``QsQd``, ``AhKh``.

Everything is normalised to the canonical form with the highest rank first, so
``KAs`` is accepted and stored as ``AKs``.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from itertools import combinations

from .cards import FULL_DECK, RANKS, SUITS, format_card, parse_card

RANKS_DESC = RANKS[::-1]
_TOKEN_SPLIT = re.compile(r"[,\s]+")
_SUITEDNESS = ("s", "o")


def _parse_class(token: str) -> tuple[str, str | None, str | None]:
    """Split ``AKs`` into ``("A", "K", "s")``; pairs return a ``None`` low card."""
    body = token.strip()
    if not body:
        raise ValueError("empty hand class")

    kind: str | None = None
    if body[-1] in _SUITEDNESS:
        kind = body[-1]
        body = body[:-1]

    if len(body) != 2:
        raise ValueError(
            f"invalid hand class {token!r}: expected something like 'AKs' or 'QQ'"
        )
    high, low = body[0].upper(), body[1].upper()
    for rank in (high, low):
        if rank not in RANKS:
            raise ValueError(f"invalid hand class {token!r}: unknown rank {rank!r}")

    if high == low:
        if kind is not None:
            raise ValueError(
                f"invalid hand class {token!r}: a pair cannot be suited or offsuit"
            )
        return high, None, None

    if RANKS.index(high) < RANKS.index(low):
        high, low = low, high
    return high, low, kind


def _classes_plus(base: str) -> list[str]:
    high, low, kind = _parse_class(base)
    if low is None:
        start = RANKS.index(high)
        return [rank * 2 for rank in RANKS[start:]]

    labels: list[str] = []
    for index in range(RANKS.index(low), RANKS.index(high)):
        kicker = RANKS[index]
        if kind is None:
            labels.extend([high + kicker + "s", high + kicker + "o"])
        else:
            labels.append(high + kicker + kind)
    return labels


def _classes_between(left: str, right: str) -> list[str]:
    high_a, low_a, kind_a = _parse_class(left)
    high_b, low_b, kind_b = _parse_class(right)

    if low_a is None and low_b is None:
        first, last = sorted((RANKS.index(high_a), RANKS.index(high_b)))
        return [RANKS[index] * 2 for index in range(first, last + 1)]

    if low_a is None or low_b is None or high_a != high_b or kind_a != kind_b:
        raise ValueError(
            f"invalid range {left!r}-{right!r}: both ends must be pairs or share "
            "the same high card and suitedness"
        )

    first, last = sorted((RANKS.index(low_a), RANKS.index(low_b)))
    labels: list[str] = []
    for index in range(first, last + 1):
        kicker = RANKS[index]
        if kind_a is None:
            labels.extend([high_a + kicker + "s", high_a + kicker + "o"])
        else:
            labels.append(high_a + kicker + kind_a)
    return labels


def _classes_for_token(token: str) -> list[str]:
    text = token.strip()
    if not text:
        raise ValueError("empty range token")

    # Explicit combo, e.g. "QsQd".
    if len(text) == 4 and text[1].lower() in SUITS and text[3].lower() in SUITS:
        first = text[0].upper() + text[1].lower()
        second = text[2].upper() + text[3].lower()
        parse_card(first)
        parse_card(second)
        if first == second:
            raise ValueError(f"invalid combo {token!r}: the same card twice")
        return [first + second]

    if text.endswith("+"):
        return _classes_plus(text[:-1])
    if "-" in text:
        left, right = text.split("-", 1)
        return _classes_between(left, right)

    high, low, kind = _parse_class(text)
    if low is None:
        return [high + high]
    if kind is None:
        return [high + low + "s", high + low + "o"]
    return [high + low + kind]


def combos_for_class(label: str) -> list[list[int]]:
    """Return every two card combo that belongs to ``label``."""
    if len(label) == 4:  # explicit combo like "QsQd"
        return [[parse_card(label[:2]), parse_card(label[2:])]]

    high, low, kind = _parse_class(label)
    if low is None:
        cards = [high + suit for suit in SUITS]
        return [
            [parse_card(first), parse_card(second)]
            for first, second in combinations(cards, 2)
        ]
    if kind == "s":
        return [[parse_card(high + suit), parse_card(low + suit)] for suit in SUITS]
    return [
        [parse_card(high + first), parse_card(low + second)]
        for first in SUITS
        for second in SUITS
        if first != second
    ]


def range_classes(text: str) -> set[str]:
    """Return the set of hand classes contained in a range text."""
    if not text or not text.strip():
        raise ValueError("the range is empty")
    classes: set[str] = set()
    for token in _TOKEN_SPLIT.split(text.strip()):
        if token:
            classes.update(_classes_for_token(token))
    return classes


def hand_class(cards: Sequence[int]) -> str:
    """Canonical hand class for two cards, e.g. ``"AA"``, ``"AKs"`` or ``"AKo"``."""
    hole = list(cards)
    if len(hole) != 2:
        raise ValueError(f"hand_class expects two cards, got {len(hole)}")
    if len(set(hole)) != 2:
        raise ValueError("hand_class: duplicate cards are not allowed")

    first, second = (format_card(card) for card in hole)
    high_rank, high_suit = first[0].upper(), first[1].lower()
    low_rank, low_suit = second[0].upper(), second[1].lower()

    if high_rank == low_rank:
        return high_rank + high_rank
    if RANKS.index(high_rank) < RANKS.index(low_rank):
        high_rank, low_rank = low_rank, high_rank
        high_suit, low_suit = low_suit, high_suit
    kind = "s" if high_suit == low_suit else "o"
    return high_rank + low_rank + kind


def all_classes() -> list[str]:
    """The 169 canonical hand classes, in 13x13 grid order."""
    labels: list[str] = []
    for row, high in enumerate(RANKS_DESC):
        for column, low in enumerate(RANKS_DESC):
            if row == column:
                labels.append(high + high)
            elif row < column:
                labels.append(high + low + "s")
            else:
                labels.append(low + high + "o")
    return labels


def parse_range(text: str, dead: tuple[int, ...] | list[int] = ()) -> list[list[int]]:
    """Expand a range text into explicit, de-duplicated combos.

    ``dead`` cards (board or hero cards) are removed from the result.
    """
    classes = range_classes(text)
    dead_set = set(dead)

    combos: list[list[int]] = []
    seen: set[tuple[int, ...]] = set()
    for label in sorted(classes):
        for combo in combos_for_class(label):
            if dead_set & set(combo):
                continue
            key = tuple(sorted(combo))
            if key in seen:
                continue
            seen.add(key)
            combos.append(combo)

    if not combos:
        raise ValueError("the range has no combo compatible with the known cards")
    return combos


def count_combos(text: str, dead: tuple[int, ...] | list[int] = ()) -> int:
    """Number of combos in a range after removing dead cards."""
    return len(parse_range(text, dead))


def range_grid(text: str) -> dict[str, bool]:
    """Map each of the 169 hand classes to whether the range includes it."""
    classes = range_classes(text)
    return {label: label in classes for label in all_classes()}


def all_combos() -> list[list[int]]:
    """Every possible starting hand (1326 combos), used as a random range."""
    return [[first, second] for first, second in combinations(FULL_DECK, 2)]
