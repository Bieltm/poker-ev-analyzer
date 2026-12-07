"""Poker EV analyzer core package."""

from __future__ import annotations

__version__ = "0.4.0"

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
from .raise_analysis import RaiseAnalysis, analyze_raise
from .preflop import (
    POSITIONS,
    SITUATIONS,
    PreflopChart,
    open_range,
    openers_for,
    preflop_chart,
    situations_for,
    vs_open_range,
)
from .scenarios import (
    Scenario,
    delete_scenario,
    list_scenarios,
    load_scenario,
    save_scenario,
)
from .spin import (
    SPIN_BIG_BLIND,
    SPIN_PLAYERS,
    SPIN_POSITIONS,
    SPIN_SITUATIONS,
    SPIN_SMALL_BLIND,
    SPIN_STACK,
    BlindLevel,
    BlindPressure,
    SpinChart,
    blind_levels,
    blind_pressure,
    open_width_gap,
    spin_chart,
    spin_open_range,
    spin_openers_for,
    spin_situations_for,
    spin_vs_open_range,
)

__all__ = [
    "FULL_DECK",
    "POSITIONS",
    "RANKS",
    "SITUATIONS",
    "SPIN_BIG_BLIND",
    "SPIN_PLAYERS",
    "SPIN_POSITIONS",
    "SPIN_SITUATIONS",
    "SPIN_SMALL_BLIND",
    "SPIN_STACK",
    "SUITS",
    "BlindLevel",
    "BlindPressure",
    "Decision",
    "EquityResult",
    "Evaluator",
    "PreflopChart",
    "RaiseAnalysis",
    "Scenario",
    "SpinChart",
    "alpha",
    "all_classes",
    "all_combos",
    "analyze",
    "analyze_raise",
    "blind_levels",
    "blind_pressure",
    "break_even_bluff_equity",
    "category",
    "combos_for_class",
    "count_combos",
    "delete_scenario",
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
    "list_scenarios",
    "load_scenario",
    "mdf",
    "open_range",
    "open_width_gap",
    "openers_for",
    "parse_card",
    "parse_cards",
    "parse_range",
    "preflop_chart",
    "probability_of_hitting",
    "range_classes",
    "range_grid",
    "required_equity",
    "save_scenario",
    "situations_for",
    "spin_chart",
    "spin_open_range",
    "spin_openers_for",
    "spin_situations_for",
    "spin_vs_open_range",
    "spr",
    "vs_open_range",
]


def main(argv: list[str] | None = None) -> int:
    """Entry point used by ``python -m poker_ev``."""
    from .cli import main as cli_main

    return cli_main(argv)
