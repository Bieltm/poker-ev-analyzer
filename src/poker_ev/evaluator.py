"""Five to seven card hand evaluation built on top of :mod:`treys`.

``treys`` uses a lower-is-better ranking (1 is a royal flush and 7462 is the
worst high card hand). This module wraps that API so the rest of the code can
evaluate any 5 to 7 card set with a single call, regardless of how the cards
are split between board and hole cards.
"""

from __future__ import annotations

from collections.abc import Sequence
from itertools import combinations

from treys import Evaluator as _TreysEvaluator

MIN_CARDS = 5
MAX_CARDS = 7


class Evaluator:
    """Evaluate 5 to 7 card poker hands."""

    def __init__(self) -> None:
        self._engine = _TreysEvaluator()

    def evaluate(self, cards: Sequence[int]) -> int:
        """Return the treys rank of the best five card hand.

        Lower is better: 1 is a royal flush and 7462 is the worst high card.
        """
        hand = list(cards)
        size = len(hand)
        if not MIN_CARDS <= size <= MAX_CARDS:
            raise ValueError(
                f"expected {MIN_CARDS} to {MAX_CARDS} cards, got {size}"
            )
        if len(set(hand)) != size:
            raise ValueError("duplicate cards are not allowed")
        # treys expects a 3-5 card board and exactly two hole cards. Any 5-7
        # card set can be split that way without changing the best five.
        board, hole = hand[: size - 2], hand[size - 2 :]
        return self._engine.evaluate(board, hole)

    def category(self, rank: int) -> str:
        """Return the hand category name for a rank returned by evaluate()."""
        return self._engine.class_to_string(self._engine.get_rank_class(rank))

    def category_of(self, cards: Sequence[int]) -> str:
        """Return the hand category name for a set of cards."""
        return self.category(self.evaluate(cards))

    def best_five(self, cards: Sequence[int]) -> tuple[int, list[int]]:
        """Return ``(rank, cards)`` for the best five card hand."""
        hand = list(cards)
        if not MIN_CARDS <= len(hand) <= MAX_CARDS:
            raise ValueError(
                f"expected {MIN_CARDS} to {MAX_CARDS} cards, got {len(hand)}"
            )
        if len(set(hand)) != len(hand):
            raise ValueError("duplicate cards are not allowed")

        best_rank: int | None = None
        best_cards: list[int] = []
        for combo in combinations(hand, 5):
            rank = self.evaluate(combo)
            if best_rank is None or rank < best_rank:
                best_rank = rank
                best_cards = list(combo)
        assert best_rank is not None  # combinations() is never empty here
        return best_rank, best_cards


_EVALUATOR = Evaluator()


def evaluate(cards: Sequence[int]) -> int:
    """Module level shortcut for :meth:`Evaluator.evaluate`."""
    return _EVALUATOR.evaluate(cards)


def category(cards: Sequence[int]) -> str:
    """Module level shortcut for :meth:`Evaluator.category_of`."""
    return _EVALUATOR.category_of(cards)
