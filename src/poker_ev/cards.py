"""Card parsing and formatting helpers.

The rest of the package works with the integer card representation used by
``treys``. These helpers make it easy to move back and forth between that
representation and human readable strings such as ``"As"`` or ``"Td"``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from treys import Card as _TreysCard

RANKS = "23456789TJQKA"
SUITS = "shdc"

RANK_VALUES: dict[str, int] = {rank: value for value, rank in enumerate(RANKS, start=2)}
_SUIT_SET = frozenset(SUITS)
_TOKEN_SPLIT = re.compile(r"[\s,]+")


def parse_card(text: str) -> int:
    """Parse a single card such as ``"As"`` or ``"td"`` into a treys int."""
    if not isinstance(text, str):
        raise TypeError(f"card must be a string, got {type(text)!r}")
    token = text.strip()
    if len(token) != 2:
        raise ValueError(
            f"invalid card {text!r}: expected two characters such as 'As'"
        )
    rank, suit = token[0].upper(), token[1].lower()
    if rank not in RANKS:
        raise ValueError(f"invalid card {text!r}: unknown rank {rank!r}")
    if suit not in _SUIT_SET:
        raise ValueError(f"invalid card {text!r}: unknown suit {suit!r}")
    return _TreysCard.new(rank + suit)


def parse_cards(cards: str | Iterable[str]) -> list[int]:
    """Parse several cards.

    Accepts a string with whitespace/comma separated cards (``"As Kd Th"``),
    a compact string (``"AsKdTh"``) or any iterable of card strings.
    """
    if isinstance(cards, str):
        tokens = [token for token in _TOKEN_SPLIT.split(cards.strip()) if token]
        if len(tokens) == 1 and len(tokens[0]) > 2:
            compact = tokens[0]
            if len(compact) % 2:
                raise ValueError(f"invalid card list {cards!r}")
            tokens = [compact[i : i + 2] for i in range(0, len(compact), 2)]
        return [parse_card(token) for token in tokens]
    return [parse_card(card) for card in cards]


def format_card(card: int) -> str:
    """Format a treys card integer as ``"As"`` style text."""
    return _TreysCard.int_to_str(card)


def format_cards(cards: Iterable[int]) -> str:
    """Format several cards as a space separated string."""
    return " ".join(format_card(card) for card in cards)


FULL_DECK: tuple[int, ...] = tuple(
    _TreysCard.new(rank + suit) for rank in RANKS for suit in SUITS
)
