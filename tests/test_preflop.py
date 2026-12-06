from __future__ import annotations

import pytest

from poker_ev.preflop import (
    POSITIONS,
    open_range,
    openers_for,
    preflop_chart,
    situations_for,
    vs_open_range,
)
from poker_ev.ranges import count_combos


def test_every_chart_is_valid_and_non_empty() -> None:
    for position in POSITIONS:
        for situation in situations_for(position):
            if situation == "open":
                chart = preflop_chart(position, "open")
                if chart.range_text:
                    assert chart.combos == count_combos(chart.range_text)
                continue
            for opener in openers_for(position):
                chart = preflop_chart(position, situation, opener)
                assert chart.combos > 0
                assert chart.range_text.strip()
                assert chart.opener == opener


def test_open_ranges_widen_towards_the_button() -> None:
    assert count_combos(open_range("UTG")) < count_combos(open_range("CO"))
    assert count_combos(open_range("CO")) < count_combos(open_range("BTN"))
    assert count_combos(open_range("UTG")) < count_combos(open_range("SB"))


def test_big_blind_does_not_open() -> None:
    chart = preflop_chart("BB", "open")
    assert chart.range_text == ""
    assert chart.combos == 0
    assert "open" not in situations_for("BB")


def test_positions_are_ordered() -> None:
    assert openers_for("UTG") == []
    assert openers_for("MP") == ["UTG"]
    assert openers_for("BB") == ["UTG", "MP", "CO", "BTN", "SB"]


def test_three_bet_ranges_are_tighter_than_calls() -> None:
    # Against an early open every position should re-raise with a tighter
    # range than the one it flats with.
    for position in ("MP", "CO", "BTN", "SB", "BB"):
        calls = preflop_chart(position, "call", "UTG")
        three_bets = preflop_chart(position, "three_bet", "UTG")
        assert three_bets.combos < calls.combos


def test_utg_cannot_face_an_open() -> None:
    with pytest.raises(ValueError):
        vs_open_range("UTG", "MP")
    with pytest.raises(ValueError):
        vs_open_range("MP", "MP")


def test_invalid_chart_requests() -> None:
    with pytest.raises(ValueError):
        preflop_chart("XX", "open")
    with pytest.raises(ValueError):
        preflop_chart("BTN", "call")
    with pytest.raises(ValueError):
        preflop_chart("BTN", "open", "CO")
    with pytest.raises(ValueError):
        preflop_chart("BTN", "limpar")
