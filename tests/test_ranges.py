from __future__ import annotations

import pytest

from poker_ev.cards import parse_cards
from poker_ev.ranges import (
    all_classes,
    all_combos,
    combos_for_class,
    count_combos,
    hand_class,
    parse_range,
    range_classes,
    range_grid,
)


def test_pair_combos() -> None:
    assert len(combos_for_class("AA")) == 6
    combos = combos_for_class("AA")
    assert len({tuple(combo) for combo in combos}) == 6


def test_suited_and_offsuit_combo_counts() -> None:
    assert len(combos_for_class("AKs")) == 4
    assert len(combos_for_class("AKo")) == 12


def test_plus_notation() -> None:
    assert count_combos("QQ+") == 18  # QQ, KK, AA
    assert count_combos("22+") == 78  # all 13 pairs
    assert count_combos("A2s+") == 48  # A2s..AKs, 12 classes
    assert count_combos("KTo+") == 36  # KTo, KJo, KQo
    assert count_combos("JJ+") == 24


def test_dash_notation() -> None:
    assert count_combos("TT-77") == 24
    assert count_combos("A9s-A5s") == 20
    assert count_combos("72o-76o") == 60


def test_explicit_combos() -> None:
    assert count_combos("QsQd") == 1
    assert count_combos("QsQd,AhKh") == 2
    combos = parse_range("QsQd")
    assert combos == [parse_cards("QsQd")]


def test_plain_hand_class_means_both_suitedness() -> None:
    assert count_combos("AK") == 16


def test_rank_order_is_normalised() -> None:
    assert range_classes("KAs") == {"AKs"}
    assert range_classes("kas") == {"AKs"}


def test_dead_cards_are_removed() -> None:
    dead = parse_cards("As")
    assert count_combos("AA", dead) == 3
    assert count_combos("AKs", dead) == 3
    assert count_combos("AKo", parse_cards("AsKs")) == 6


def test_range_classes_and_grid() -> None:
    classes = range_classes("QQ+, AKs")
    assert classes == {"QQ", "KK", "AA", "AKs"}

    grid = range_grid("QQ+, AKs")
    assert len(grid) == 169
    assert grid["KK"] is True
    assert grid["AKs"] is True
    assert grid["AQo"] is False


def test_all_classes_has_169_unique_labels() -> None:
    classes = all_classes()
    assert len(classes) == 169
    assert len(set(classes)) == 169
    assert classes[0] == "AA"
    assert classes[-1] == "22"


def test_all_combos_is_the_full_deck() -> None:
    combos = all_combos()
    assert len(combos) == 1326
    assert len({tuple(sorted(combo)) for combo in combos}) == 1326


def test_duplicate_classes_are_deduplicated() -> None:
    assert count_combos("AKs,AKs,AK") == 16


@pytest.mark.parametrize(
    "bad",
    ["", "AXs", "AKQ", "AAs", "QQ-", "AKs-KQs", "1s", "AsAs"],
)
def test_invalid_ranges_raise(bad: str) -> None:
    with pytest.raises(ValueError):
        parse_range(bad)


def test_empty_after_blockers_raises() -> None:
    dead = parse_cards("AsAhAdAc")
    with pytest.raises(ValueError):
        parse_range("AA", dead)


def test_hand_class_normalises_two_cards() -> None:
    assert hand_class(parse_cards("As Ah")) == "AA"
    assert hand_class(parse_cards("Ah Kh")) == "AKs"
    assert hand_class(parse_cards("Kh As")) == "AKo"
    assert hand_class(parse_cards("2c 7d")) == "72o"


def test_hand_class_rejects_bad_input() -> None:
    with pytest.raises(ValueError):
        hand_class(parse_cards("As"))
    with pytest.raises(ValueError):
        hand_class(parse_cards("As As"))
