from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from poker_ev.cards import parse_cards
from poker_ev.hand_flow import HandSession

APP = Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py"


def _session(*, board: str = "", to_call: float = 0.0) -> HandSession:
    kwargs = {
        "hero": tuple(parse_cards("AsKs")),
        "villain_range_text": "QQ+,AK",
        "mode": "spin",
        "position": "BTN",
        "small_blind": 10.0,
        "big_blind": 20.0,
        "hero_stack": 500.0,
        "villain_stack": 500.0,
    }
    if board:
        kwargs["board"] = tuple(parse_cards(board))
        kwargs["starting_pot"] = 100.0
        kwargs["starting_to_call"] = to_call
    return HandSession(**kwargs)


def test_pending_range_is_applied_before_widget_instantiation() -> None:
    at = AppTest.from_file(str(APP), default_timeout=120)
    at.session_state["hand_session"] = _session()
    at.session_state["hand_range_pending"] = "22+,A2s+"
    at.run()

    assert not at.exception
    assert at.session_state["hand_range_edit"] == "22+,A2s+"
    assert "hand_range_pending" not in at.session_state


def test_card_grid_click_updates_picker_without_widget_error() -> None:
    session = _session()
    session.hero_bet(60.0)
    session.villain_respond_call()

    at = AppTest.from_file(str(APP), default_timeout=120)
    at.session_state["hand_session"] = session
    at.run()
    assert not at.exception
    assert at.session_state["hand_session"].phase == "deal"

    at.button(key="hand_board_pick_Qh").click()
    at.run()

    assert not at.exception
    assert parse_cards("Qh")[0] in at.session_state["hand_board_buffer"]
    assert at.session_state["hand_board_text"] == "Qh"


def test_flop_advice_is_shown_after_villain_action() -> None:
    session = _session(board="Qh7h2c")
    at = AppTest.from_file(str(APP), default_timeout=180)
    at.session_state["hand_session"] = session
    at.run()
    assert not at.exception
    assert at.session_state["hand_session"].phase == "villain"

    at.button(key="hand_villain_apply").click()
    at.run()

    assert not at.exception
    assert at.session_state["hand_session"].phase == "hero"
    banners = [block.value for block in at.success]
    assert any("Acció recomanada" in value for value in banners)
    ev_tables = [
        table
        for table in at.dataframe
        if "Recomanada" in list(table.value.columns)
    ]
    assert ev_tables


def test_spin_hand_picker_uses_fast_grid() -> None:
    at = AppTest.from_file(str(APP), default_timeout=180)
    at.run()
    assert not at.exception
    assert at.session_state["spin_hand_cards_text"] == "As Ks"
    spin_chip = next(
        block.value
        for block in at.markdown
        if "poker-card" in block.value and "A♠" in block.value
    )
    assert "K♠" in spin_chip
    assert "?" not in spin_chip
    assert "background:#f8fafc" in spin_chip

    markers = "".join(
        block.value
        for block in at.markdown
        if 'class="card-suit-box"' in block.value
    )
    assert all(suit in markers for suit in ("♠", "♥", "♦", "♣"))
    grid_css = "".join(
        block.value
        for block in at.markdown
        if "grid-template-columns: 2.25rem" in block.value
    )
    assert grid_css

    at.button(key="spin_hand_cards_clear").click()
    at.run()
    assert not at.exception
    assert at.session_state["spin_hand_cards_buffer"] == []

    at.button(key="spin_hand_cards_pick_Qh").click()
    at.run()
    assert not at.exception
    assert at.session_state["spin_hand_cards_text"] == "Qh"
