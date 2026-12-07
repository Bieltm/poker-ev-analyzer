from __future__ import annotations

import pytest

from poker_ev.preflop import open_range as six_max_open_range
from poker_ev.ranges import count_combos
from poker_ev.spin import (
    SPIN_PLAYERS,
    SPIN_POSITIONS,
    SPIN_STACK,
    blind_levels,
    blind_pressure,
    open_width_gap,
    spin_chart,
    spin_open_range,
    spin_openers_for,
    spin_situations_for,
    spin_vs_open_range,
)


def test_every_spin_chart_is_valid() -> None:
    for position in SPIN_POSITIONS:
        for situation in spin_situations_for(position):
            if situation == "open":
                chart = spin_chart(position, "open")
                if chart.range_text:
                    assert chart.combos == count_combos(chart.range_text)
                continue
            for opener in spin_openers_for(position):
                chart = spin_chart(position, situation, opener)
                assert chart.combos > 0
                assert chart.range_text.strip()
                assert chart.opener == opener


def test_spin_opens_are_wider_than_six_max() -> None:
    for position in ("BTN", "SB"):
        spin_share, six_share = open_width_gap(position)
        assert spin_share > six_share
        assert count_combos(spin_open_range(position)) > count_combos(
            six_max_open_range(position)
        )


def test_button_opens_wider_than_small_blind() -> None:
    assert count_combos(spin_open_range("BTN")) > count_combos(
        spin_open_range("SB")
    )


def test_big_blind_does_not_open() -> None:
    chart = spin_chart("BB", "open")
    assert chart.range_text == ""
    assert chart.combos == 0
    assert "open" not in spin_situations_for("BB")


def test_positions_are_ordered() -> None:
    assert spin_openers_for("BTN") == []
    assert spin_openers_for("SB") == ["BTN"]
    assert spin_openers_for("BB") == ["BTN", "SB"]


def test_three_bet_ranges_are_tighter_than_calls() -> None:
    for hero, opener in (("SB", "BTN"), ("BB", "BTN"), ("BB", "SB")):
        calls = spin_chart(hero, "call", opener)
        three_bets = spin_chart(hero, "three_bet", opener)
        assert three_bets.combos < calls.combos


def test_blind_pressure_defaults() -> None:
    pressure = blind_pressure()
    assert pressure.players == SPIN_PLAYERS
    assert pressure.big_blinds == pytest.approx(SPIN_STACK / 20)
    assert pressure.cost_per_orbit == pytest.approx(30)
    assert pressure.orbits_left == pytest.approx(SPIN_STACK / 30)
    assert pressure.hands_left == pytest.approx(SPIN_STACK / 30 * SPIN_PLAYERS)
    assert pressure.stack_after(1) == pytest.approx(SPIN_STACK - 30)
    assert pressure.stack_after(100) == 0


def test_blind_levels_shrink_the_stack() -> None:
    levels = blind_levels(SPIN_STACK)
    assert levels[0].label == "10/20"
    assert levels[0].big_blinds == pytest.approx(25)
    assert levels[-1].big_blinds < levels[0].big_blinds
    assert all(level.big_blinds > 0 for level in levels)


def test_invalid_requests() -> None:
    with pytest.raises(ValueError):
        spin_chart("XX", "open")
    with pytest.raises(ValueError):
        spin_chart("SB", "call")
    with pytest.raises(ValueError):
        spin_chart("BTN", "open", "SB")
    with pytest.raises(ValueError):
        spin_vs_open_range("BTN", "SB")
    with pytest.raises(ValueError):
        spin_vs_open_range("SB", "BTN", situation="limpar")
    with pytest.raises(ValueError):
        blind_pressure(stack=0)
    with pytest.raises(ValueError):
        blind_pressure(big_blind=5, small_blind=10)
