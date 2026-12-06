"""Realistic expected value of betting and raising.

The simple formula in :func:`poker_ev.decisions.ev_raise` needs two inputs:
the hero's equity when the villain calls and how often the villain folds. The
optimistic version of the tool used the equity against the *whole* villain
range and assumed the villain folds exactly the MDF. That overestimates the
raise, because the villain only continues with the strongest part of its range.

This module fixes that: the villain's range is ordered from strongest to
weakest and only the top ``defence_fraction`` (the MDF by default) continues.
The hero's equity is then measured against that stronger sub-range, so it is
lower than against the full range. That is the realistic number.

How the range is ordered
------------------------
* On the river there is nothing left to deal: combos are ordered by the
  strength of the made hand, which is exact and cheap.
* On the flop, turn and preflop each combo is scored by its equity against a
  random hand over the same runouts (a standard "hand strength" measure). The
  runouts are enumerated exactly when that is cheap and sampled otherwise, so
  the ordering is deterministic for a given seed.

The split is a *mixed strategy*: the last combo of the calling range defends
only the fraction needed to reach the MDF. That keeps the fold equity exactly
equal to the MDF assumption instead of rounding it to a whole number of combos.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations

from .cards import FULL_DECK
from .decisions import ev_call, ev_raise, raise_fold_equity
from .evaluator import Evaluator

_EVALUATOR = Evaluator()

DEFAULT_STRENGTH_ITERATIONS = 200
MAX_STRENGTH_COMBOS = 400
EXACT_STRENGTH_LIMIT = 60_000


@dataclass(frozen=True)
class RaiseAnalysis:
    """Result of a realistic betting/raising analysis."""

    raise_to: float
    defence_fraction: float
    fold_equity: float
    equity_vs_range: float
    equity_when_called: float
    ev_raise: float
    ev_raise_optimistic: float
    ev_call: float
    calling_combos: int
    folding_combos: int
    strength_iterations: int
    method: str

    @property
    def gain_over_call(self) -> float:
        """Extra chips the raise wins compared with just calling."""
        return self.ev_raise - self.ev_call


def _hero_share(rank: int, reference: int) -> float:
    """Share of the pot the hero wins against ``reference``."""
    if rank < reference:
        return 1.0
    if rank == reference:
        return 0.5
    return 0.0


def _runouts(
    available: Sequence[int],
    cards_to_come: int,
    combos: int,
    iterations: int | None,
    rng: random.Random,
) -> tuple[list[tuple[int, ...]], str]:
    """Return the runouts to evaluate and how they were obtained."""
    total = math.comb(len(available), cards_to_come)
    if iterations is None and total * max(combos, 1) <= EXACT_STRENGTH_LIMIT:
        return list(combinations(available, cards_to_come)), "exact"
    samples = DEFAULT_STRENGTH_ITERATIONS if iterations is None else iterations
    if samples <= 0:
        raise ValueError("iterations must be positive")
    if samples >= total:
        return list(combinations(available, cards_to_come)), "exact"
    sampled = [
        tuple(rng.sample(list(available), cards_to_come))
        for _ in range(samples)
    ]
    return sampled, "sampled"


def _strength_table(
    hero: Sequence[int],
    combos: Sequence[Sequence[int]],
    board: Sequence[int],
    *,
    iterations: int | None,
    seed: int,
) -> tuple[list[float], list[float], int, str]:
    """Score the villain combos.

    Returns ``(strength, hero_equity, scenarios, method)`` where ``strength``
    only matters for its ordering (higher is stronger) and ``hero_equity[i]``
    is the hero's equity against combo ``i``.
    """
    board = list(board)
    hero = list(hero)
    hero_set = set(hero)
    combo_sets = [set(combo) for combo in combos]
    base = set(board) | hero_set
    cards_to_come = 5 - len(board)
    count = len(combos)

    strength = [0.0] * count
    hero_equity = [0.0] * count
    samples = [0] * count

    if cards_to_come == 0:
        hero_rank = _EVALUATOR.evaluate(board + hero)
        for index, combo in enumerate(combos):
            rank = _EVALUATOR.evaluate(board + list(combo))
            hero_equity[index] = _hero_share(hero_rank, rank)
            strength[index] = float(-rank)
            samples[index] = 1
        return strength, hero_equity, 1, "exact"

    rng = random.Random(seed)
    available = [card for card in FULL_DECK if card not in base]
    runouts, method = _runouts(available, cards_to_come, count, iterations, rng)

    scenarios = 0
    for runout in runouts:
        runout_set = set(runout)
        full_board = board + list(runout)
        hero_rank = _EVALUATOR.evaluate(full_board + hero)

        pool = [card for card in available if card not in runout_set]
        if len(pool) < 2:
            continue
        reference = rng.sample(pool, 2)
        reference_rank = _EVALUATOR.evaluate(full_board + reference)
        reference_set = set(reference)

        for index, combo in enumerate(combos):
            if combo_sets[index] & base:
                continue
            if combo_sets[index] & runout_set:
                continue
            if combo_sets[index] & reference_set:
                continue
            rank = _EVALUATOR.evaluate(full_board + list(combo))
            strength[index] += _hero_share(rank, reference_rank)
            hero_equity[index] += _hero_share(hero_rank, rank)
            samples[index] += 1
        scenarios += 1

    for index in range(count):
        if samples[index]:
            strength[index] /= samples[index]
            hero_equity[index] /= samples[index]

    return strength, hero_equity, scenarios, method


def analyze_raise(
    hero: Sequence[int],
    villain_range: Sequence[Sequence[int]],
    board: Sequence[int] = (),
    *,
    pot: float,
    to_call: float,
    raise_to: float,
    defence_fraction: float | None = None,
    iterations: int | None = None,
    max_combos: int = MAX_STRENGTH_COMBOS,
    seed: int = 7,
) -> RaiseAnalysis:
    """EV of raising to ``raise_to`` against ``villain_range``.

    ``pot`` includes the bet faced and ``raise_to`` is the total amount the
    hero puts in (it includes the call). ``defence_fraction`` is how much of
    the villain range continues; by default it is the MDF, so the villain
    folds ``raise_fold_equity(pot, to_call, raise_to)`` of the time.

    The villain continues with its strongest combos. ``iterations`` controls
    the runout sampling used to rank the combos; ``None`` uses exact
    enumeration when it is cheap (turn, river) and a sample otherwise.
    """
    hero = list(hero)
    board = list(board)
    combos = [list(combo) for combo in villain_range]

    if len(hero) != 2 or len(set(hero)) != 2:
        raise ValueError("hero must have exactly two different cards")
    if len(board) > 5:
        raise ValueError("the board can have at most five cards")
    if pot <= 0:
        raise ValueError("pot must be positive")
    if to_call < 0:
        raise ValueError("to_call must be non-negative")
    if raise_to <= to_call:
        raise ValueError("raise_to must be larger than to_call")
    if iterations is not None and iterations <= 0:
        raise ValueError("iterations must be positive")
    if max_combos <= 0:
        raise ValueError("max_combos must be positive")
    if defence_fraction is not None and not 0.0 <= defence_fraction <= 1.0:
        raise ValueError("defence_fraction must be between 0 and 1")

    known = set(hero) | set(board)
    valid = [combo for combo in combos if not (set(combo) & known)]
    if not valid:
        raise ValueError(
            "the villain range has no combo compatible with the known cards"
        )

    rng = random.Random(seed)
    if len(valid) > max_combos:
        chosen = rng.sample(range(len(valid)), max_combos)
        valid = [valid[index] for index in sorted(chosen)]

    strengths, hero_equities, scenarios, method = _strength_table(
        hero, valid, board, iterations=iterations, seed=seed
    )

    if defence_fraction is None:
        defence_fraction = 1.0 - raise_fold_equity(pot, to_call, raise_to)
    fold_equity = 1.0 - defence_fraction

    count = len(valid)
    equity_vs_range = sum(hero_equities) / count
    budget = defence_fraction * count
    order = sorted(range(count), key=lambda index: (-strengths[index], index))

    weights = [0.0] * count
    remaining = budget
    for index in order:
        if remaining <= 0.0:
            break
        weight = min(1.0, remaining)
        weights[index] = weight
        remaining -= weight

    defended = sum(weights)
    if defended > 0.0:
        equity_when_called = sum(
            weight * hero_equities[index]
            for index, weight in enumerate(weights)
        ) / defended
    else:
        equity_when_called = equity_vs_range

    calling_combos = sum(1 for weight in weights if weight > 0.0)
    optimistic_fold_equity = raise_fold_equity(pot, to_call, raise_to)

    return RaiseAnalysis(
        raise_to=raise_to,
        defence_fraction=defence_fraction,
        fold_equity=fold_equity,
        equity_vs_range=equity_vs_range,
        equity_when_called=equity_when_called,
        ev_raise=ev_raise(
            equity_when_called, pot, to_call, raise_to, fold_equity
        ),
        ev_raise_optimistic=ev_raise(
            equity_vs_range, pot, to_call, raise_to, optimistic_fold_equity
        ),
        ev_call=ev_call(equity_vs_range, pot, to_call) if to_call > 0 else 0.0,
        calling_combos=calling_combos,
        folding_combos=count - calling_combos,
        strength_iterations=scenarios,
        method=method,
    )
