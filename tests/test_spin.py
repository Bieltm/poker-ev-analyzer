from __future__ import annotations

import pytest

from poker_ev.cards import parse_cards
from poker_ev.preflop import open_range as six_max_open_range
from poker_ev.ranges import count_combos
from poker_ev.spin import (
    SPIN_PLAYERS,
    SPIN_POSITIONS,
    SPIN_PUSH_THRESHOLD_BB,
    SPIN_SHORT_STACK_BB,
    SPIN_STACK,
    blind_levels,
    blind_pressure,
    open_width_gap,
    spin_call_jam_range,
    spin_chart,
    spin_open_range,
    spin_openers_for,
    spin_push_range,
    spin_recommendation,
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


def test_push_ranges_widen_as_the_stack_shrinks() -> None:
    for position in ("BTN", "SB"):
        short = spin_push_range(position, SPIN_SHORT_STACK_BB)
        medium = spin_push_range(position, SPIN_PUSH_THRESHOLD_BB)
        assert count_combos(short) > count_combos(medium)
    with pytest.raises(ValueError):
        spin_push_range("BTN", SPIN_PUSH_THRESHOLD_BB + 1)


def test_deep_first_in_opens_or_folds() -> None:
    strong = spin_recommendation(
        parse_cards("As Ah"), "BTN", "first_in", stack_bb=25
    )
    assert strong.action == "OPEN"
    assert strong.in_range
    weak = spin_recommendation(parse_cards("7c 2d"), "BTN", "first_in", stack_bb=25)
    assert weak.action == "FOLD"
    assert not weak.in_range


def test_short_first_in_is_push_or_fold() -> None:
    strong = spin_recommendation(
        parse_cards("As Ah"), "BTN", "first_in", stack_bb=8
    )
    assert strong.action == "PUSH"
    weak = spin_recommendation(parse_cards("7c 2d"), "SB", "first_in", stack_bb=5)
    assert weak.action == "FOLD"


def test_facing_open_three_bets_calls_or_folds() -> None:
    three_bet = spin_recommendation(
        parse_cards("As Ah"),
        "BB",
        "facing_open",
        opener="BTN",
        stack_bb=25,
        pot=70,
        to_call=20,
    )
    assert three_bet.action == "THREE_BET"
    assert three_bet.call is not None and three_bet.call.profitable

    call = spin_recommendation(
        parse_cards("9h 8h"),
        "BB",
        "facing_open",
        opener="BTN",
        stack_bb=25,
        pot=70,
        to_call=20,
    )
    assert call.action == "CALL"

    fold = spin_recommendation(
        parse_cards("7c 2d"),
        "BB",
        "facing_open",
        opener="BTN",
        stack_bb=25,
        pot=70,
        to_call=20,
    )
    assert fold.action == "FOLD"


def test_short_stack_flat_becomes_push_or_fold() -> None:
    advice = spin_recommendation(
        parse_cards("9h 8h"),
        "BB",
        "facing_open",
        opener="BTN",
        stack_bb=8,
        pot=70,
        to_call=20,
    )
    assert advice.action == "FOLD"
    assert any("no facis flat" in reason for reason in advice.reasons)


def test_facing_jam_uses_equity_and_call_chart() -> None:
    strong = spin_recommendation(
        parse_cards("As Ah"),
        "BB",
        "facing_jam",
        opener="BTN",
        stack_bb=25,
        pot=530,
        to_call=480,
    )
    assert strong.action == "CALL"
    assert strong.call is not None and strong.call.profitable

    weak = spin_recommendation(
        parse_cards("7c 2d"),
        "BB",
        "facing_jam",
        opener="BTN",
        stack_bb=25,
        pot=530,
        to_call=480,
    )
    assert weak.action == "FOLD"
    assert weak.call is not None and not weak.call.profitable


def test_call_jam_ranges_are_tighter_than_push_ranges() -> None:
    for hero, jammer in (("SB", "BTN"), ("BB", "BTN"), ("BB", "SB")):
        call_jam = spin_call_jam_range(hero, jammer)
        shove = spin_push_range(jammer, SPIN_SHORT_STACK_BB)
        assert count_combos(call_jam) < count_combos(shove)


def test_invalid_recommendations_raise() -> None:
    with pytest.raises(ValueError):
        spin_recommendation(parse_cards("As Ah"), "BB", "first_in")
    with pytest.raises(ValueError):
        spin_recommendation(parse_cards("As Ah"), "BTN", "facing_open", opener="SB")
    with pytest.raises(ValueError):
        spin_recommendation(parse_cards("As Ah"), "BB", "facing_open")
    with pytest.raises(ValueError):
        spin_recommendation(parse_cards("As Ah"), "BB", "facing_jam", opener="BTN")
    with pytest.raises(ValueError):
        spin_recommendation(parse_cards("As Ah"), "BB", "unknown")


def test_package_exposes_the_spin_advice_helpers() -> None:
    import poker_ev

    for name in (
        "SpinAdvice",
        "SpinCallMath",
        "spin_call_math",
        "spin_recommendation",
        "spin_push_range",
    ):
        assert name in poker_ev.__all__
        assert hasattr(poker_ev, name)
