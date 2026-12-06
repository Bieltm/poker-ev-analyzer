from __future__ import annotations

import pytest

from poker_ev.cards import parse_cards
from poker_ev.equity import (
    equity_fixed,
    equity_hand_vs_range,
    equity_range_vs_range,
    probability_of_hitting,
)


def _cards(text: str) -> list[int]:
    return parse_cards(text)


def test_river_showdown_is_deterministic() -> None:
    result = equity_fixed(
        [_cards("AsAd"), _cards("KsKd")], board=_cards("Ah7c2d9s3h")
    )
    assert result.method == "exact"
    assert result.iterations == 1
    assert result.equity == 1.0
    assert result.win == 1.0


def test_tie_splits_the_pot() -> None:
    result = equity_fixed(
        [_cards("2c3d"), _cards("4h5h")], board=_cards("AsKsQsJsTs")
    )
    assert result.equity == 0.5
    assert result.tie == 1.0


def test_flop_exact_matches_monte_carlo() -> None:
    hero = _cards("AhKh")
    villain = _cards("9s9d")
    board = _cards("Qh7h2c")

    exact = equity_fixed([hero, villain], board=board)
    simulated = equity_fixed(
        [hero, villain], board=board, iterations=10_000, seed=7
    )

    assert exact.method == "exact"
    assert simulated.method == "monte-carlo"
    assert abs(exact.equity - simulated.equity) < 0.03


def test_preflop_aces_are_a_favourite() -> None:
    result = equity_fixed(
        [_cards("AsAd"), _cards("KsKd")], iterations=10_000, seed=1
    )
    assert 0.78 <= result.equity <= 0.86
    assert result.ci95 is not None
    low, high = result.ci95
    assert low <= result.equity <= high


def test_ak_versus_pair_is_a_coin_flip() -> None:
    result = equity_fixed(
        [_cards("AsKs"), _cards("2c2d")], iterations=10_000, seed=2
    )
    assert 0.45 <= result.equity <= 0.55


def test_hand_vs_single_combo_range_matches_fixed_on_river() -> None:
    hero = _cards("AhKh")
    villain = _cards("QsQd")
    board = _cards("Qh7h2c9s3d")

    fixed = equity_fixed([hero, villain], board=board)
    ranged = equity_hand_vs_range(hero, [villain], board=board)

    assert ranged.equity == fixed.equity
    assert ranged.method == "exact"


def test_range_filters_out_impossible_combos() -> None:
    hero = _cards("AhAd")
    board = _cards("Qh7h2c")
    villain_range = [_cards("KhKd"), _cards("AhKs")]

    result = equity_hand_vs_range(
        hero, villain_range, board=board, iterations=5_000, seed=4
    )

    assert 0.5 <= result.equity <= 1.0
    assert result.iterations == 5_000


def test_range_vs_range_single_combos_match_fixed_on_river() -> None:
    board = _cards("Qh7h2c9s3d")
    fixed = equity_fixed([_cards("AhKh"), _cards("QsQd")], board=board)
    ranged = equity_range_vs_range(
        [_cards("AhKh")], [_cards("QsQd")], board=board
    )

    assert ranged.equity == fixed.equity


def test_overlapping_fixed_hands_raise() -> None:
    with pytest.raises(ValueError):
        equity_fixed([_cards("AsAd"), _cards("AsKd")], iterations=100)


def test_invalid_iterations_raise() -> None:
    with pytest.raises(ValueError):
        equity_fixed([_cards("AsAd"), _cards("KsKd")], iterations=0)


def test_outs_probabilities_match_reference_values() -> None:
    # Two cards to come, 47 unseen after the flop.
    assert probability_of_hitting(9, 47, 2) == pytest.approx(0.3497, abs=0.001)
    assert probability_of_hitting(8, 47, 2) == pytest.approx(0.3145, abs=0.001)
    assert probability_of_hitting(4, 47, 2) == pytest.approx(0.1647, abs=0.001)
    # One card to come on the turn.
    assert probability_of_hitting(9, 46, 1) == pytest.approx(9 / 46)


def test_outs_probability_handles_edge_cases() -> None:
    assert probability_of_hitting(0, 47, 2) == 0.0
    assert probability_of_hitting(47, 47, 2) == 1.0
    assert probability_of_hitting(9, 47, 0) == 0.0
    with pytest.raises(ValueError):
        probability_of_hitting(-1, 47, 2)
