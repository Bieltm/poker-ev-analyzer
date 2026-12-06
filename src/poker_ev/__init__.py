"""Poker EV analyzer core package."""

from __future__ import annotations

__version__ = "0.2.0"

from .advisor import Decision, analyze
from .cards import (
    FULL_DECK,
    RANKS,
    SUITS,
    format_card,
    format_cards,
    parse_card,
    parse_cards,
)
from .decisions import (
    alpha,
    break_even_bluff_equity,
    ev_bluff,
    ev_call,
    ev_fold,
    ev_raise,
    mdf,
    required_equity,
    spr,
)
from .equity import (
    EquityResult,
    equity_fixed,
    equity_hand_vs_range,
    equity_range_vs_range,
    probability_of_hitting,
)
from .evaluator import Evaluator, category, evaluate
from .ranges import (
    all_classes,
    all_combos,
    combos_for_class,
    count_combos,
    parse_range,
    range_classes,
    range_grid,
)

__all__ = [
    "FULL_DECK",
    "RANKS",
    "SUITS",
    "Decision",
    "EquityResult",
    "Evaluator",
    "alpha",
    "all_classes",
    "all_combos",
    "analyze",
    "break_even_bluff_equity",
    "category",
    "combos_for_class",
    "count_combos",
    "equity_fixed",
    "equity_hand_vs_range",
    "equity_range_vs_range",
    "evaluate",
    "ev_bluff",
    "ev_call",
    "ev_fold",
    "ev_raise",
    "format_card",
    "format_cards",
    "mdf",
    "parse_card",
    "parse_cards",
    "parse_range",
    "probability_of_hitting",
    "range_classes",
    "range_grid",
    "required_equity",
    "spr",
]


def main(argv: list[str] | None = None) -> int:
    """Entry point used by ``python -m poker_ev``."""
    from .cli import main as cli_main

    return cli_main(argv)
