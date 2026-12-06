from __future__ import annotations

import pytest

from poker_ev.decisions import (
    alpha,
    break_even_bluff_equity,
    ev_bluff,
    ev_call,
    ev_fold,
    ev_raise,
    mdf,
    raise_fold_equity,
    required_equity,
    spr,
)


def test_required_equity_reference_values() -> None:
    # Pot 100, call 50 -> 50 / 150.
    assert required_equity(50, 100) == pytest.approx(1 / 3)
    assert required_equity(25, 100) == pytest.approx(0.2)
    assert required_equity(0, 100) == 0.0


def test_call_at_break_even_is_zero_ev() -> None:
    equity = required_equity(50, 100)
    assert ev_call(equity, 100, 50) == pytest.approx(0.0)


def test_ev_call_positive_and_negative() -> None:
    assert ev_call(0.55, 100, 50) == pytest.approx(32.5)
    assert ev_call(0.25, 100, 50) == pytest.approx(-12.5)
    assert ev_fold() == 0.0


def test_mdf_and_alpha_are_complementary() -> None:
    assert mdf(100, 50) == pytest.approx(2 / 3)
    assert alpha(100, 50) == pytest.approx(1 / 3)
    assert mdf(100, 50) + alpha(100, 50) == pytest.approx(1.0)
    assert mdf(100, 0) == 0.0


def test_break_even_bluff_matches_alpha() -> None:
    assert break_even_bluff_equity(50, 100) == pytest.approx(1 / 3)
    assert break_even_bluff_equity(100, 100) == pytest.approx(0.5)


def test_ev_bluff_at_break_even_is_zero() -> None:
    fold_equity = break_even_bluff_equity(50, 100)
    assert ev_bluff(50, 100, fold_equity) == pytest.approx(0.0)
    assert ev_bluff(50, 100, 0.5) == pytest.approx(25.0)
    assert ev_bluff(50, 100, 0.0) == pytest.approx(-50.0)


def test_spr() -> None:
    assert spr(300, 100) == pytest.approx(3.0)
    assert spr(0, 100) == pytest.approx(0.0)


def test_raise_fold_equity() -> None:
    # Raise to 150 facing a call of 50 in a pot of 100: villain risks 100 to
    # win 250, so the fold frequency is 100 / 350.
    assert raise_fold_equity(100, 50, 150) == pytest.approx(100 / 350)


def test_ev_raise_without_folds_equals_a_bigger_call() -> None:
    # No folds: it is just calling 150 into a final pot of 350.
    value = ev_raise(0.6, 100, 50, 150, 0.0)
    assert value == pytest.approx(0.6 * 350 - 150)


def test_ev_raise_with_certain_fold_wins_the_pot() -> None:
    assert ev_raise(0.6, 100, 50, 150, 1.0) == pytest.approx(100.0)


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError):
        required_equity(50, 0)
    with pytest.raises(ValueError):
        required_equity(-5, 100)
    with pytest.raises(ValueError):
        ev_call(1.5, 100, 50)
    with pytest.raises(ValueError):
        ev_call(0.5, 0, 50)
    with pytest.raises(ValueError):
        mdf(0, 50)
    with pytest.raises(ValueError):
        ev_bluff(50, 100, 1.2)
    with pytest.raises(ValueError):
        spr(100, 0)
    with pytest.raises(ValueError):
        ev_raise(0.5, 100, 50, 50, 0.2)
