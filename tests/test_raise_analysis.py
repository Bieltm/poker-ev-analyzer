from __future__ import annotations

import pytest

from poker_ev.cards import parse_cards as c
from poker_ev.decisions import raise_fold_equity
from poker_ev.raise_analysis import analyze_raise
from poker_ev.ranges import parse_range

HERO = "AhQd"
BOARD = "Qs7d2c9h"
VILLAIN = "77,22,JJ,TT"


def _analysis(**overrides: object):
    kwargs: dict[str, object] = {
        "pot": 100.0,
        "to_call": 50.0,
        "raise_to": 150.0,
        "seed": 11,
    }
    kwargs.update(overrides)
    return analyze_raise(
        c(HERO),
        parse_range(VILLAIN),
        c(BOARD),
        **kwargs,  # type: ignore[arg-type]
    )


def test_call_range_is_stronger_than_the_whole_range() -> None:
    result = _analysis()
    # The sets defend first, so the hero's equity against the calling range
    # must be lower than against the whole range.
    assert result.equity_when_called < result.equity_vs_range
    assert result.ev_raise <= result.ev_raise_optimistic
    assert 0.0 < result.defence_fraction < 1.0


def test_fold_equity_matches_the_mdf_assumption() -> None:
    result = _analysis()
    expected = raise_fold_equity(100.0, 50.0, 150.0)
    assert result.fold_equity == pytest.approx(expected)
    assert result.defence_fraction == pytest.approx(1.0 - expected)


def test_full_defence_means_no_folds() -> None:
    result = _analysis(defence_fraction=1.0)
    assert result.fold_equity == pytest.approx(0.0)
    assert result.equity_when_called == pytest.approx(result.equity_vs_range)


def test_bet_without_a_bet_faced() -> None:
    result = analyze_raise(
        c("AsAd"),
        parse_range("KK,QQ"),
        c("Ac7d2s9h"),
        pot=100.0,
        to_call=0.0,
        raise_to=66.0,
    )
    assert result.ev_call == 0.0
    assert result.ev_raise > 0.0
    assert result.raise_to == pytest.approx(66.0)


def test_turn_uses_exact_enumeration() -> None:
    result = _analysis()
    assert result.method == "exact"
    assert result.strength_iterations == 46  # every remaining river card


def test_analysis_is_deterministic() -> None:
    assert _analysis() == _analysis()


def test_calling_combos_partition_the_range() -> None:
    result = _analysis()
    assert result.calling_combos + result.folding_combos == 18


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError):
        _analysis(raise_to=50.0)  # must be larger than to_call
    with pytest.raises(ValueError):
        _analysis(pot=0.0)
    with pytest.raises(ValueError):
        _analysis(to_call=-1.0)
    with pytest.raises(ValueError):
        _analysis(defence_fraction=1.5)
    with pytest.raises(ValueError):
        _analysis(iterations=0)
    with pytest.raises(ValueError):
        _analysis(max_combos=0)
    with pytest.raises(ValueError):
        analyze_raise(c("AhAd"), [], c("Qs7d2c9h"), pot=100, to_call=50, raise_to=150)
