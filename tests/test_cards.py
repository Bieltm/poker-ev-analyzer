from __future__ import annotations

import pytest

from poker_ev.cards import (
    FULL_DECK,
    format_card,
    format_cards,
    parse_card,
    parse_cards,
)


def test_full_deck_has_52_unique_cards() -> None:
    assert len(FULL_DECK) == 52
    assert len(set(FULL_DECK)) == 52


def test_every_card_round_trips() -> None:
    for card in FULL_DECK:
        assert parse_card(format_card(card)) == card


def test_parse_card_is_case_and_whitespace_insensitive() -> None:
    assert parse_card("as") == parse_card("AS")
    assert parse_card(" tD ") == parse_card("Td")


@pytest.mark.parametrize("bad", ["", "A", "Asx", "1s", "Ax", "10s"])
def test_invalid_cards_raise(bad: str) -> None:
    with pytest.raises(ValueError):
        parse_card(bad)


def test_parse_cards_accepts_several_formats() -> None:
    expected = parse_cards("As Kd Th")
    assert parse_cards("As,Kd,Th") == expected
    assert parse_cards("AsKdTh") == expected
    assert parse_cards(["As", "Kd", "Th"]) == expected


def test_format_cards() -> None:
    assert format_cards(parse_cards("AsKd")) == "As Kd"
