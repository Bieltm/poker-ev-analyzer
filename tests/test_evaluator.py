from __future__ import annotations

import pytest

from poker_ev.cards import parse_cards
from poker_ev.evaluator import Evaluator

EVALUATOR = Evaluator()


def _rank(text: str) -> int:
    return EVALUATOR.evaluate(parse_cards(text))


def test_category_names() -> None:
    cases = {
        "AsKsQsJsTs2c3d": "Royal Flush",
        "9s8s7s6s5s2c3d": "Straight Flush",
        "AcAdAhAsKc2d3h": "Four of a Kind",
        "AcAdAhKcKd2s3h": "Full House",
        "AhKh9h6h2hAcKd": "Flush",
        "9cTdJhQsKc2h3d": "Straight",
        "AcAdAh9c5d2s3h": "Three of a Kind",
        "AcAdKcKd9h5s2c": "Two Pair",
        "AcAd9c7d5h3s2c": "Pair",
        "AcKd9h7s5c3d2h": "High Card",
    }
    for text, expected in cases.items():
        assert EVALUATOR.category_of(parse_cards(text)) == expected


def test_better_hands_have_lower_rank() -> None:
    hands = [
        "AsKsQsJsTs2c3d",  # straight flush
        "AcAdAhAsKc2d3h",  # four of a kind
        "AcAdAhKcKd2s3h",  # full house
        "AhKh9h6h2hAcKd",  # flush
        "9cTdJhQsKc2h3d",  # straight
        "AcAdAh9c5d2s3h",  # three of a kind
        "AcAdKcKd9h5s2c",  # two pair
        "AcAd9c7d5h3s2c",  # pair
        "AcKd9h7s5c3d2h",  # high card
    ]
    ranks = [_rank(hand) for hand in hands]
    assert ranks == sorted(ranks)
    assert len(set(ranks)) == len(ranks)


def test_wheel_is_a_straight_and_the_lowest_one() -> None:
    wheel = "Ac2d3h4s5cKdQh"
    six_high = "2c3d4h5s6cKdQh"
    assert EVALUATOR.category_of(parse_cards(wheel)) == "Straight"
    assert EVALUATOR.category_of(parse_cards(six_high)) == "Straight"
    # Lower rank is better, so the wheel must be worse than the six high.
    assert _rank(wheel) > _rank(six_high)


def test_best_five_selects_the_royal_flush() -> None:
    cards = parse_cards("AcKcQcJcTc9c8c")
    rank, best = EVALUATOR.best_five(cards)
    assert EVALUATOR.category(rank) == "Royal Flush"
    assert set(best) == set(parse_cards("AcKcQcJcTc"))


def test_supports_five_and_six_card_hands() -> None:
    assert EVALUATOR.category_of(parse_cards("9s8s7s6s5s")) == "Straight Flush"
    assert EVALUATOR.category_of(parse_cards("9s8s7s6s5s2c")) == "Straight Flush"


def test_order_does_not_matter() -> None:
    assert _rank("AsKsQsJsTs2c3d") == _rank("2c3dAsKsQsJsTs")


def test_duplicate_cards_are_rejected() -> None:
    with pytest.raises(ValueError):
        EVALUATOR.evaluate(parse_cards("AsAsKdQhJc"))


@pytest.mark.parametrize("count", [0, 1, 4, 8])
def test_invalid_card_counts_are_rejected(count: int) -> None:
    cards = list(parse_cards("AsKdQhJcTs9d8h7s"))[:count]
    with pytest.raises(ValueError):
        EVALUATOR.evaluate(cards)
