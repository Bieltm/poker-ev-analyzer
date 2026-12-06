"""Equity calculations for Texas Hold'em.

The module supports fixed hands, a hand against a range and range against
range. Small runouts (turn and river) are enumerated exactly, while bigger
spots (preflop and flop) fall back to a Monte Carlo simulation.

Equity is expressed as the share of the pot a player expects to win in the
long run: an outright win counts as 1 and a tie is split between the winners.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import combinations

from .cards import FULL_DECK
from .evaluator import Evaluator

_EVALUATOR = Evaluator()

BOARD_SIZE = 5
DEFAULT_ITERATIONS = 20_000
EXACT_THRESHOLD = 200_000

Hand = Sequence[int]
Range = Sequence[Sequence[int]]
HolesSampler = Callable[[random.Random], list[list[int]]]


def probability_of_hitting(
    outs: int, unseen: int = 47, cards_to_come: int = 2
) -> float:
    """Probability of hitting at least one out over the remaining streets.

    ``unseen`` defaults to 47, the number of cards left after the flop when
    only the hero's two cards and the three board cards are known.
    """
    if not 0 <= outs <= unseen:
        raise ValueError("outs must be between 0 and unseen")
    if not 0 <= cards_to_come <= unseen:
        raise ValueError("cards_to_come must be between 0 and unseen")
    if cards_to_come == 0:
        return 0.0
    misses = unseen - outs
    if misses < cards_to_come:
        return 1.0
    miss = math.comb(misses, cards_to_come) / math.comb(unseen, cards_to_come)
    return 1.0 - miss


@dataclass(frozen=True)
class EquityResult:
    """Outcome of an equity calculation."""

    equity: float
    win: float
    tie: float
    lose: float
    iterations: int
    method: str
    ci95: tuple[float, float] | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "equity": self.equity,
            "win": self.win,
            "tie": self.tie,
            "lose": self.lose,
            "iterations": self.iterations,
            "method": self.method,
            "ci95": self.ci95,
        }


def _validate_hole(cards: Hand, label: str = "hole cards") -> list[int]:
    hole = list(cards)
    if len(hole) != 2:
        raise ValueError(f"{label}: expected exactly two cards, got {len(hole)}")
    if len(set(hole)) != 2:
        raise ValueError(f"{label}: duplicate cards are not allowed")
    return hole


def _validate_board(cards: Hand) -> list[int]:
    board = list(cards)
    if len(board) > BOARD_SIZE:
        raise ValueError(f"board: expected at most {BOARD_SIZE} cards")
    if len(set(board)) != len(board):
        raise ValueError("board: duplicate cards are not allowed")
    return board


def _ensure_disjoint(holes: Sequence[Sequence[int]], board: Sequence[int]) -> None:
    seen = set(board)
    for hole in holes:
        for card in hole:
            if card in seen:
                raise ValueError("the same card appears more than once")
            seen.add(card)


def _normalize_range(cards: Range, label: str) -> list[list[int]]:
    combos = []
    for index, combo in enumerate(cards):
        hole = list(combo)
        if len(hole) != 2:
            raise ValueError(f"{label}[{index}]: expected exactly two cards")
        if len(set(hole)) != 2:
            raise ValueError(f"{label}[{index}]: duplicate cards are not allowed")
        combos.append(hole)
    if not combos:
        raise ValueError(f"{label}: the range is empty")
    return combos


def _filter_range(combos: Sequence[Sequence[int]], unavailable: set[int]) -> list[list[int]]:
    return [list(combo) for combo in combos if not (set(combo) & unavailable)]


def _hero_share(ranks: Sequence[int]) -> tuple[float, int]:
    best = min(ranks)
    winners = sum(1 for rank in ranks if rank == best)
    share = 1.0 / winners if ranks[0] == best else 0.0
    return share, winners


def _monte_carlo(
    sampler: HolesSampler,
    board: Sequence[int],
    iterations: int,
    rng: random.Random,
) -> EquityResult:
    if iterations <= 0:
        raise ValueError("iterations must be positive")

    board = list(board)
    cards_to_come = BOARD_SIZE - len(board)
    sum_share = 0.0
    sum_square = 0.0
    wins = ties = losses = 0

    for _ in range(iterations):
        holes = sampler(rng)
        used = set(board)
        for hole in holes:
            used.update(hole)
        available = [card for card in FULL_DECK if card not in used]
        if len(available) < cards_to_come:
            raise ValueError("not enough cards left to complete the board")

        runout = rng.sample(available, cards_to_come)
        full_board = board + runout
        ranks = [_EVALUATOR.evaluate(full_board + list(hole)) for hole in holes]
        share, winners = _hero_share(ranks)
        sum_share += share
        sum_square += share * share

        if ranks[0] != min(ranks):
            losses += 1
        elif winners == 1:
            wins += 1
        else:
            ties += 1

    mean = sum_share / iterations
    if iterations > 1:
        variance = max(0.0, (sum_square - iterations * mean * mean) / (iterations - 1))
        standard_error = math.sqrt(variance / iterations)
    else:
        standard_error = 0.0
    ci95 = (
        max(0.0, mean - 1.96 * standard_error),
        min(1.0, mean + 1.96 * standard_error),
    )

    return EquityResult(
        equity=mean,
        win=wins / iterations,
        tie=ties / iterations,
        lose=losses / iterations,
        iterations=iterations,
        method="monte-carlo",
        ci95=ci95,
    )


def _exact_fixed(holes: Sequence[Sequence[int]], board: Sequence[int]) -> EquityResult:
    board = list(board)
    used = set(board)
    for hole in holes:
        used.update(hole)
    available = [card for card in FULL_DECK if card not in used]
    cards_to_come = BOARD_SIZE - len(board)

    total = 0
    sum_share = 0.0
    wins = ties = losses = 0

    for runout in combinations(available, cards_to_come):
        full_board = board + list(runout)
        ranks = [_EVALUATOR.evaluate(full_board + list(hole)) for hole in holes]
        share, winners = _hero_share(ranks)
        sum_share += share
        if ranks[0] != min(ranks):
            losses += 1
        elif winners == 1:
            wins += 1
        else:
            ties += 1
        total += 1

    equity = sum_share / total
    return EquityResult(
        equity=equity,
        win=wins / total,
        tie=ties / total,
        lose=losses / total,
        iterations=total,
        method="exact",
        ci95=(equity, equity),
    )


def _exact_range_vs_range(
    hero_combos: Sequence[Sequence[int]],
    villain_combos: Sequence[Sequence[int]],
    board: Sequence[int],
    threshold: int,
) -> EquityResult | None:
    """Enumerate every compatible combo pair when the spot is small enough.

    Returns ``None`` when the number of scenarios is above ``threshold`` so
    the caller can fall back to Monte Carlo.
    """
    board = list(board)
    pairs: list[tuple[list[int], list[int]]] = []
    for hero in hero_combos:
        hero_cards = set(hero)
        for villain in villain_combos:
            if not (hero_cards & set(villain)):
                pairs.append((list(hero), list(villain)))
    if not pairs:
        raise ValueError("the ranges have no pair of compatible combos")

    cards_to_come = BOARD_SIZE - len(board)
    available_size = len(FULL_DECK) - len(board) - 4
    runouts = math.comb(available_size, cards_to_come)
    if len(pairs) * runouts > threshold:
        return None

    total = 0
    sum_share = 0.0
    wins = ties = losses = 0
    for hero, villain in pairs:
        used = set(board) | set(hero) | set(villain)
        available = [card for card in FULL_DECK if card not in used]
        for runout in combinations(available, cards_to_come):
            full_board = board + list(runout)
            ranks = [
                _EVALUATOR.evaluate(full_board + hero),
                _EVALUATOR.evaluate(full_board + villain),
            ]
            share, winners = _hero_share(ranks)
            sum_share += share
            if ranks[0] != min(ranks):
                losses += 1
            elif winners == 1:
                wins += 1
            else:
                ties += 1
            total += 1

    equity = sum_share / total
    return EquityResult(
        equity=equity,
        win=wins / total,
        tie=ties / total,
        lose=losses / total,
        iterations=total,
        method="exact",
        ci95=(equity, equity),
    )


def equity_fixed(
    hands: Sequence[Hand],
    board: Hand = (),
    *,
    iterations: int | None = None,
    exact_threshold: int = EXACT_THRESHOLD,
    seed: int | None = None,
) -> EquityResult:
    """Equity of ``hands[0]`` against the other fixed hands."""
    holes = [_validate_hole(hand, f"hands[{i}]") for i, hand in enumerate(hands)]
    if len(holes) < 2:
        raise ValueError("at least two hands are required")
    board_cards = _validate_board(board)
    _ensure_disjoint(holes, board_cards)

    if iterations is None:
        used = set(board_cards)
        for hole in holes:
            used.update(hole)
        runouts = math.comb(len(FULL_DECK) - len(used), BOARD_SIZE - len(board_cards))
        if runouts <= exact_threshold:
            return _exact_fixed(holes, board_cards)
        iterations = DEFAULT_ITERATIONS

    rng = random.Random(seed)
    return _monte_carlo(lambda _rng: [list(hole) for hole in holes], board_cards, iterations, rng)


def equity_hand_vs_range(
    hero: Hand,
    villain_range: Range,
    board: Hand = (),
    *,
    iterations: int | None = None,
    exact_threshold: int = EXACT_THRESHOLD,
    seed: int | None = None,
) -> EquityResult:
    """Equity of a fixed ``hero`` hand against a villain range.

    Exact enumeration is used on the turn and river when the range is small
    enough; otherwise the calculation falls back to Monte Carlo.
    """
    hero_hole = _validate_hole(hero, "hero")
    board_cards = _validate_board(board)
    _ensure_disjoint([hero_hole], board_cards)

    villain_combos = _normalize_range(villain_range, "villain_range")
    unavailable = set(board_cards) | set(hero_hole)
    valid = _filter_range(villain_combos, unavailable)
    if not valid:
        raise ValueError("the villain range has no combo compatible with the known cards")

    if iterations is None:
        exact = _exact_range_vs_range(
            [hero_hole], valid, board_cards, exact_threshold
        )
        if exact is not None:
            return exact
        iterations = DEFAULT_ITERATIONS

    def sampler(rng: random.Random) -> list[list[int]]:
        return [list(hero_hole), list(rng.choice(valid))]

    return _monte_carlo(sampler, board_cards, iterations, random.Random(seed))


def equity_range_vs_range(
    hero_range: Range,
    villain_range: Range,
    board: Hand = (),
    *,
    iterations: int | None = None,
    exact_threshold: int = EXACT_THRESHOLD,
    seed: int | None = None,
    max_attempts: int = 10_000,
) -> EquityResult:
    """Equity of ``hero_range`` against ``villain_range``."""
    board_cards = _validate_board(board)
    hero_combos = _filter_range(
        _normalize_range(hero_range, "hero_range"), set(board_cards)
    )
    villain_combos = _filter_range(
        _normalize_range(villain_range, "villain_range"), set(board_cards)
    )
    if not hero_combos or not villain_combos:
        raise ValueError("a range has no combo compatible with the board")

    if iterations is None:
        exact = _exact_range_vs_range(
            hero_combos, villain_combos, board_cards, exact_threshold
        )
        if exact is not None:
            return exact
        iterations = DEFAULT_ITERATIONS

    def sampler(rng: random.Random) -> list[list[int]]:
        for _ in range(max_attempts):
            hero_hole = rng.choice(hero_combos)
            villain_hole = rng.choice(villain_combos)
            if not (set(hero_hole) & set(villain_hole)):
                return [list(hero_hole), list(villain_hole)]
        raise RuntimeError(
            "could not sample two compatible combos; the ranges overlap too much"
        )

    return _monte_carlo(sampler, board_cards, iterations, random.Random(seed))
