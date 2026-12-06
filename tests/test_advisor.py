from __future__ import annotations

import pytest

from poker_ev.advisor import analyze
from poker_ev.cards import parse_cards as c
from poker_ev.ranges import parse_range


def _analyze(hero: str, villain: str, board: str, **kwargs: object):
    return analyze(
        c(hero),
        parse_range(villain),
        c(board),
        **kwargs,  # type: ignore[arg-type]
    )


def test_losing_river_is_a_fold() -> None:
    decision = _analyze("6c8d", "KsKd", "Ah7c2d9s3h", pot=100, to_call=50)
    assert decision.equity == pytest.approx(0.0)
    assert decision.action == "FOLD"
    assert decision.ev_call == pytest.approx(-50.0)
    assert decision.required_equity == pytest.approx(1 / 3)
    assert any("perd diners" in reason for reason in decision.reasons)


def test_river_nuts_raise() -> None:
    decision = _analyze("AsAd", "KsKd", "Ah7c2d9s3h", pot=100, to_call=50)
    assert decision.equity == pytest.approx(1.0)
    assert decision.action == "RAISE"
    assert decision.ev_call == pytest.approx(100.0)
    assert decision.ev_raise is not None
    assert decision.raise_to is not None


def test_weak_hand_checks_when_first_to_act() -> None:
    decision = _analyze("6c8d", "KsKd", "Ah7c2d9s3h", pot=100, to_call=0)
    assert decision.action == "CHECK"
    assert decision.required_equity == 0.0
    assert decision.raise_to is None


def test_strong_hand_bets_when_first_to_act() -> None:
    decision = _analyze("AhAd", "KsKd", "Ac7d2s9h", pot=100, to_call=0)
    assert decision.action == "BET"
    assert decision.ev_raise is not None
    assert decision.ev_raise > 0
    assert decision.bet_size == pytest.approx(66.0)


def test_mdf_and_spr_are_reported() -> None:
    decision = _analyze(
        "AsAd", "KsKd", "Ah7c2d9s3h", pot=100, to_call=50, stack=300
    )
    # Half pot bet: villain must defend 50 / 100 of the pot before the bet.
    assert decision.mdf == pytest.approx(0.5)
    assert decision.spr == pytest.approx(3.0)


def test_exact_method_on_the_river() -> None:
    decision = _analyze("AsAd", "KsKd", "Ah7c2d9s3h", pot=100, to_call=50)
    assert decision.equity_result.method == "exact"
    assert decision.equity_result.iterations == 1


def test_raise_is_capped_by_the_stack() -> None:
    decision = _analyze(
        "AsAd",
        "KsKd",
        "Ah7c2d9s3h",
        pot=100,
        to_call=50,
        stack=100,
        raise_to=1_000,
    )
    assert decision.raise_to is not None
    assert decision.raise_to <= 100


def test_reasons_are_always_present() -> None:
    decision = _analyze("6c8d", "KsKd", "Ah7c2d9s3h", pot=100, to_call=50)
    assert decision.reasons
    assert all(isinstance(reason, str) and reason for reason in decision.reasons)


def test_raise_reports_the_calling_range_equity() -> None:
    decision = _analyze(
        "AhQd", "77,22,JJ,TT", "Qs7d2c9h", pot=100, to_call=50, stack=400
    )
    assert decision.equity_when_called is not None
    assert decision.equity_when_called <= decision.equity
    assert decision.fold_equity is not None
    assert decision.calling_combos is not None
    assert decision.folding_combos is not None
    assert decision.calling_combos + decision.folding_combos == 18
    assert decision.ev_raise_optimistic is not None
    assert any("call del rival" in reason for reason in decision.reasons)


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError):
        _analyze("2c3d", "KsKd", "Ah7c2d9s3h", pot=0, to_call=50)
    with pytest.raises(ValueError):
        _analyze("2c3d", "KsKd", "Ah7c2d9s3h", pot=100, to_call=-1)
    with pytest.raises(ValueError):
        _analyze(
            "2c3d", "KsKd", "Ah7c2d9s3h", pot=100, to_call=50, iterations=0
        )
    with pytest.raises(ValueError):
        analyze(
            c("2c3d"),
            [],
            c("Ah7c2d9s3h"),
            pot=100,
            to_call=50,
        )
