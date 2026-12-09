from __future__ import annotations

import pytest

from poker_ev.cards import parse_cards
from poker_ev.hand_flow import (
    STREETS,
    HandSession,
    cards_to_deal,
    street_for,
)


def make_session(**overrides: object) -> HandSession:
    defaults: dict[str, object] = {
        "hero": tuple(parse_cards("AsKs")),
        "villain_range_text": "QQ+,AK",
        "mode": "spin",
        "position": "BTN",
        "small_blind": 10.0,
        "big_blind": 20.0,
        "hero_stack": 500.0,
        "villain_stack": 500.0,
    }
    defaults.update(overrides)
    return HandSession(**defaults)  # type: ignore[arg-type]


def make_postflop(
    board: str = "Qh7d2c",
    *,
    pot: float = 100.0,
    to_call: float = 50.0,
) -> HandSession:
    return make_session(
        board=tuple(parse_cards(board)),
        starting_pot=pot,
        starting_to_call=to_call,
    )


def test_street_and_deal_sizes() -> None:
    assert STREETS == ("Preflop", "Flop", "Turn", "River")
    assert [street_for(size) for size in (0, 3, 4, 5)] == list(STREETS)
    assert [cards_to_deal(size) for size in (0, 3, 4)] == [3, 1, 1]
    with pytest.raises(ValueError):
        street_for(2)
    with pytest.raises(ValueError):
        cards_to_deal(5)


def test_preflop_first_in_posts_blinds() -> None:
    session = make_session()
    assert session.pot == pytest.approx(30.0)
    assert session.hero_stack == pytest.approx(500.0)
    assert session.villain_stack == pytest.approx(480.0)
    assert session.to_call == 0.0
    assert session.phase == "hero"
    assert session.street == "Preflop"


def test_preflop_facing_open_matches_pot() -> None:
    session = make_session(
        position="BB",
        opener="BTN",
        preflop_scenario="facing_open",
        open_to=60.0,
    )
    assert session.pot == pytest.approx(90.0)
    assert session.hero_stack == pytest.approx(480.0)
    assert session.villain_stack == pytest.approx(440.0)
    assert session.to_call == pytest.approx(40.0)


def test_preflop_facing_jam_sets_all_in() -> None:
    session = make_session(
        position="BB",
        opener="BTN",
        preflop_scenario="facing_jam",
    )
    assert session.pot == pytest.approx(530.0)
    assert session.villain_stack == 0.0
    assert session.to_call == pytest.approx(480.0)


def test_hero_open_and_villain_call_updates_pot() -> None:
    session = make_session()
    session.hero_bet(60.0)
    assert session.pot == pytest.approx(90.0)
    assert session.hero_stack == pytest.approx(440.0)
    assert session.phase == "response"

    session.villain_respond_call()
    assert session.pot == pytest.approx(130.0)
    assert session.hero_stack == pytest.approx(440.0)
    assert session.villain_stack == pytest.approx(440.0)
    assert session.phase == "deal"


def test_follow_flop_turn_river_updates_pot() -> None:
    session = make_session()
    session.hero_bet(60.0)
    session.villain_respond_call()
    session.deal(parse_cards("Qh7d2c"))
    assert session.street == "Flop"
    assert session.phase == "villain"

    session.villain_bet(50.0)
    assert session.pot == pytest.approx(180.0)
    assert session.to_call == pytest.approx(50.0)
    session.hero_call()
    assert session.pot == pytest.approx(230.0)
    assert session.hero_stack == pytest.approx(390.0)
    assert session.phase == "deal"

    session.deal(parse_cards("Th"))
    assert session.street == "Turn"
    session.villain_check()
    session.hero_check()
    assert session.phase == "deal"

    session.deal(parse_cards("2s"))
    assert session.street == "River"
    session.villain_check()
    session.hero_check()
    assert session.phase == "done"
    assert session.status == "complete"
    assert session.pot == pytest.approx(230.0)


def test_hero_raise_matches_commitments() -> None:
    session = make_postflop()
    session.hero_raise_to(150.0)
    assert session.hero_stack == pytest.approx(350.0)
    assert session.pot == pytest.approx(250.0)
    assert session.pending_aggression == pytest.approx(150.0)

    session.villain_respond_call()
    assert session.hero_stack == pytest.approx(350.0)
    assert session.villain_stack == pytest.approx(400.0)
    assert session.pot == pytest.approx(350.0)
    assert session.phase == "deal"


def test_hero_call_starts_postflop() -> None:
    session = make_postflop()
    session.hero_call()
    assert session.hero_stack == pytest.approx(450.0)
    assert session.pot == pytest.approx(150.0)
    assert session.to_call == 0.0
    assert session.phase == "deal"


def test_fold_ends_hand() -> None:
    session = make_postflop()
    session.hero_fold()
    assert session.status == "folded"
    assert session.winner == "villain"
    assert session.phase == "done"
    assert session.is_over
    with pytest.raises(ValueError):
        session.hero_call()


def test_all_in_runs_out_the_board() -> None:
    session = make_session()
    session.hero_all_in()
    assert session.status == "allin"
    assert session.hero_stack == 0.0
    session.villain_respond_call()
    assert session.villain_stack == 0.0
    assert session.pot == pytest.approx(1010.0)

    session.deal(parse_cards("Qh7d2c"))
    session.deal(parse_cards("Th"))
    session.deal(parse_cards("2s"))
    assert session.phase == "done"
    assert session.street == "River"


def test_board_validation() -> None:
    session = make_session()
    session.hero_bet(60.0)
    session.villain_respond_call()

    with pytest.raises(ValueError):
        session.deal(parse_cards("Qh7d"))

    session.deal(parse_cards("Qh7d2c"))
    with pytest.raises(ValueError):
        session.deal(parse_cards("Qh"))
    with pytest.raises(ValueError):
        session.deal(parse_cards("Qh"))

    session.villain_check()
    session.hero_check()
    session.deal(parse_cards("Th"))
    session.villain_check()
    session.hero_check()
    session.deal(parse_cards("2s"))
    session.villain_check()
    session.hero_check()
    with pytest.raises(ValueError):
        session.deal(parse_cards("3s"))


def test_duplicate_cards_are_rejected() -> None:
    ace = parse_cards("As")[0]
    with pytest.raises(ValueError):
        make_session(hero=(ace, ace))
    with pytest.raises(ValueError):
        make_session(board=tuple(parse_cards("As7d2c")))
    with pytest.raises(ValueError):
        make_session(board=tuple(parse_cards("QhQd2c")))


def test_action_log_records_streets_and_pots() -> None:
    session = make_session()
    session.hero_bet(60.0)
    session.villain_respond_call()
    session.deal(parse_cards("Qh7d2c"))
    session.villain_bet(50.0)

    labels = [(a.actor, a.label, a.amount) for a in session.actions]
    assert labels == [
        ("hero", "Open", 60.0),
        ("villain", "Call", 40.0),
        ("villain", "Bet", 50.0),
    ]
    assert [a.street for a in session.actions] == ["Preflop", "Preflop", "Flop"]
    assert session.actions[-1].pot_after == pytest.approx(180.0)


def test_villain_range_is_filtered_by_known_cards() -> None:
    session = make_session(villain_range_text="AA")
    combos = session.villain_range()
    assert combos
    for combo in combos:
        assert not set(combo) & set(session.hero)

    session.set_villain_range("QQ+,AK")
    assert session.villain_range_text == "QQ+,AK"
    with pytest.raises(ValueError):
        session.set_villain_range("ZZ")

    empty = make_session(villain_range_text="AsKs")
    with pytest.raises(ValueError):
        empty.villain_range()


def test_advice_returns_a_decision() -> None:
    session = make_session(villain_range_text="QQ+,AK")
    decision = session.advice(iterations=200)
    assert decision.action
    assert 0.0 <= decision.equity <= 1.0
