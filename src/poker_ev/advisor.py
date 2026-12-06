"""Rule based advice built on top of the equity engine.

The advisor turns raw equity into an explained action (FOLD, CALL, CHECK,
BET or RAISE). It is deliberately conservative and always reports the numbers
that justify the decision, so it can be used as a study tool.

Limitations
-----------
* The recommendation ignores reads and the villain's actual betting
  frequencies: continuation is modelled with the MDF and the strongest combos.
* The hero's raise is evaluated against the villain's *calling* range (the
  strongest ``defence_fraction`` of it), not against the full range. The
  previous optimistic estimate is still reported for comparison.
"""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Sequence

from .decisions import (
    ev_call,
    mdf,
    required_equity,
    spr,
)
from .equity import (
    DEFAULT_ITERATIONS,
    EquityResult,
    equity_hand_vs_range,
)
from .raise_analysis import MAX_STRENGTH_COMBOS, analyze_raise

VALUE_BET_EQUITY = 0.62
RAISE_MARGIN = 0.08
CLOSE_MARGIN = 0.03

Action = str


@dataclass(frozen=True)
class Decision:
    """Explained recommendation for one decision point."""

    action: Action
    equity: float
    required_equity: float
    ev_call: float
    ev_raise: float | None
    ev_fold: float
    mdf: float
    spr: float | None
    margin: float
    pot: float
    to_call: float
    bet_size: float | None
    raise_to: float | None
    confidence: str
    reasons: tuple[str, ...]
    equity_result: EquityResult
    ev_raise_optimistic: float | None = None
    equity_when_called: float | None = None
    fold_equity: float | None = None
    calling_combos: int | None = None
    folding_combos: int | None = None

    @property
    def is_aggressive(self) -> bool:
        return self.action in ("BET", "RAISE")


def _confidence(margin: float, evc: float, pot: float) -> str:
    if abs(margin) <= CLOSE_MARGIN:
        return "molt ajustada"
    if evc >= 0.1 * pot:
        return "clara"
    return "moderada"


def analyze(
    hero: Sequence[int],
    villain_range: Sequence[Sequence[int]],
    board: Sequence[int] = (),
    *,
    pot: float,
    to_call: float,
    stack: float | None = None,
    raise_to: float | None = None,
    iterations: int | None = None,
    strength_iterations: int | None = None,
    defence_fraction: float | None = None,
    max_raise_combos: int = MAX_STRENGTH_COMBOS,
    seed: int = 7,
) -> Decision:
    """Recommend an action for the hero against ``villain_range``.

    ``pot`` is the pot including the bet faced and ``to_call`` is how much the
    hero needs to put in to continue (zero when the hero can check).

    ``defence_fraction`` is the share of the villain range that continues
    against a raise; ``None`` uses the MDF. ``strength_iterations`` controls
    the sampling used to order the villain range by strength.
    """
    if pot <= 0:
        raise ValueError("pot must be positive")
    if to_call < 0:
        raise ValueError("to_call must be non-negative")
    if stack is not None and stack < 0:
        raise ValueError("stack must be non-negative")
    if iterations is not None and iterations <= 0:
        raise ValueError("iterations must be positive")
    if strength_iterations is not None and strength_iterations <= 0:
        raise ValueError("strength_iterations must be positive")
    if defence_fraction is not None and not 0.0 <= defence_fraction <= 1.0:
        raise ValueError("defence_fraction must be between 0 and 1")
    if not villain_range:
        raise ValueError("the villain range is empty")

    board_cards = list(board)
    if len(board_cards) > 5:
        raise ValueError("the board can have at most five cards")

    result = equity_hand_vs_range(
        hero,
        villain_range,
        board_cards,
        iterations=iterations,
        seed=seed,
    )
    equity = result.equity

    reasons: list[str] = [
        f"Equity estimada: {equity:.1%} contra el rang del rival "
        f"({result.method}, {result.iterations} escenaris)."
    ]

    bet_size: float | None = None
    raise_size: float | None = None
    ev_raise_value: float | None = None
    ev_raise_optimistic: float | None = None
    equity_when_called: float | None = None
    fold_equity: float | None = None
    calling_combos: int | None = None
    folding_combos: int | None = None
    evc = 0.0
    required = 0.0
    margin = 0.0
    mdf_value = 0.0
    spr_value = spr(stack, pot) if stack is not None else None

    if to_call <= 0:
        bet_size = round(0.66 * pot, 2)
        recommended = "CHECK"
        if equity >= VALUE_BET_EQUITY and bet_size > 0:
            analysis = analyze_raise(
                hero,
                villain_range,
                board_cards,
                pot=pot,
                to_call=0.0,
                raise_to=bet_size,
                defence_fraction=defence_fraction,
                iterations=strength_iterations,
                max_combos=max_raise_combos,
                seed=seed,
            )
            ev_raise_optimistic = analysis.ev_raise_optimistic
            equity_when_called = analysis.equity_when_called
            fold_equity = analysis.fold_equity
            calling_combos = analysis.calling_combos
            folding_combos = analysis.folding_combos
            if analysis.ev_raise > 0:
                recommended = "BET"
                ev_raise_value = analysis.ev_raise
                raise_size = bet_size
                reasons.append(
                    f"Amb {equity:.1%} de equity tens valor suficient per "
                    f"apostar {bet_size:.0f} (2/3 del pot). Contra el rang de "
                    f"call del rival la teva equity és "
                    f"{analysis.equity_when_called:.1%} i el rival s'abandona "
                    f"el {analysis.fold_equity:.1%}."
                )
                reasons.append(
                    f"EV d'apostar: {analysis.ev_raise:+.2f} fitxes "
                    f"(l'estimació optimista seria "
                    f"{analysis.ev_raise_optimistic:+.2f})."
                )
        if recommended == "CHECK":
            reasons.append(
                f"Amb {equity:.1%} de equity no hi ha valor clar per apostar; "
                "passar (check) manté el pot petit i controla el risc."
            )
        confident = equity >= VALUE_BET_EQUITY or equity < 0.4
        confidence = "clara" if confident else "moderada"
    else:
        required = required_equity(to_call, pot)
        evc = ev_call(equity, pot, to_call)
        margin = equity - required
        mdf_value = mdf(pot - to_call, to_call) if pot > to_call else 0.0

        reasons.append(
            f"Apostes {to_call:.0f} per guanyar un pot de {pot + to_call:.0f}: "
            f"necessites com a mínim {required:.1%} d'equity."
        )
        reasons.append(f"EV d'igualar: {evc:+.2f} fitxes.")

        if evc <= 0:
            recommended = "FOLD"
            reasons.append(
                f"La teva equity ({equity:.1%}) no arriba al mínim "
                f"({required:.1%}); igualar perd diners a llarg termini."
            )
        else:
            recommended = "CALL"
            reasons.append(
                f"La teva equity supera el mínim per {margin:.1%}; "
                "igualar és rendible."
            )

            target = raise_to if raise_to is not None else 3.0 * to_call
            if stack is not None:
                target = min(target, stack)
            if target > to_call:
                analysis = analyze_raise(
                    hero,
                    villain_range,
                    board_cards,
                    pot=pot,
                    to_call=to_call,
                    raise_to=target,
                    defence_fraction=defence_fraction,
                    iterations=strength_iterations,
                    max_combos=max_raise_combos,
                    seed=seed,
                )
                evr = analysis.ev_raise
                ev_raise_value = evr
                raise_size = target
                ev_raise_optimistic = analysis.ev_raise_optimistic
                equity_when_called = analysis.equity_when_called
                fold_equity = analysis.fold_equity
                calling_combos = analysis.calling_combos
                folding_combos = analysis.folding_combos
                method = "exacte" if analysis.method == "exact" else "mostreig"
                reasons.append(
                    f"Rang de call del rival: el {analysis.defence_fraction:.0%} "
                    f"més fort ({analysis.calling_combos} combos, càlcul {method}). "
                    f"Contra aquest rang la teva equity baixa de {equity:.1%} a "
                    f"{analysis.equity_when_called:.1%}."
                )
                reasons.append(
                    f"EV de pujar a {target:.0f} (fold equity "
                    f"{analysis.fold_equity:.1%}): {evr:+.2f} fitxes "
                    f"(l'estimació optimista seria "
                    f"{analysis.ev_raise_optimistic:+.2f})."
                )
                if (
                    equity >= 0.55
                    and margin >= RAISE_MARGIN
                    and evr > evc + 0.02 * pot
                ):
                    recommended = "RAISE"
                    reasons.append(
                        "Pujar guanya més que igualar: tens avantatge clar "
                        "i el rival s'abandona prou sovint."
                    )

        if abs(margin) <= CLOSE_MARGIN:
            reasons.append(
                "Decisió molt ajustada: la diferència entre equity i equity "
                "requerida és petita, així que el resultat és sensible a les "
                "hipòtesis."
            )
        confidence = _confidence(margin, evc, pot)

    return Decision(
        action=recommended,
        equity=equity,
        required_equity=required,
        ev_call=evc,
        ev_raise=ev_raise_value,
        ev_fold=0.0,
        mdf=mdf_value,
        spr=spr_value,
        margin=margin,
        pot=pot,
        to_call=to_call,
        bet_size=bet_size,
        raise_to=raise_size,
        confidence=confidence,
        reasons=tuple(reasons),
        equity_result=result,
        ev_raise_optimistic=ev_raise_optimistic,
        equity_when_called=equity_when_called,
        fold_equity=fold_equity,
        calling_combos=calling_combos,
        folding_combos=folding_combos,
    )
