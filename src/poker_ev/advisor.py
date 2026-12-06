"""Rule based advice built on top of the equity engine.

The advisor turns raw equity into an explained action (FOLD, CALL, CHECK,
BET or RAISE). It is deliberately conservative and always reports the numbers
that justify the decision, so it can be used as a study tool.

Limitations
-----------
* The recommendation ignores reads, stack dynamics beyond the SPR and the
  villain's actual betting frequencies.
* The raise EV assumes the villain calls with the same range used for the
  equity calculation, so it is an upper bound.
"""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Sequence

from .decisions import (
    alpha,
    ev_call,
    ev_raise,
    mdf,
    raise_fold_equity,
    required_equity,
    spr,
)
from .equity import (
    DEFAULT_ITERATIONS,
    EquityResult,
    equity_hand_vs_range,
)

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
    seed: int = 7,
) -> Decision:
    """Recommend an action for the hero against ``villain_range``.

    ``pot`` is the pot including the bet faced and ``to_call`` is how much the
    hero needs to put in to continue (zero when the hero can check).
    """
    if pot <= 0:
        raise ValueError("pot must be positive")
    if to_call < 0:
        raise ValueError("to_call must be non-negative")
    if stack is not None and stack < 0:
        raise ValueError("stack must be non-negative")
    if iterations is not None and iterations <= 0:
        raise ValueError("iterations must be positive")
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
    evc = 0.0
    required = 0.0
    margin = 0.0
    mdf_value = 0.0
    spr_value = spr(stack, pot) if stack is not None else None

    if to_call <= 0:
        bet_size = round(0.66 * pot, 2)
        recommended, ev_bet = _recommend_when_first(pot, bet_size, equity)
        if recommended == "BET":
            ev_raise_value = ev_bet
            raise_size = bet_size
            reasons.append(
                f"Amb {equity:.1%} de equity tens valor suficient per apostar "
                f"{bet_size:.0f} (2/3 del pot) i fer créixer el pot."
            )
        else:
            reasons.append(
                f"Amb {equity:.1%} de equity no hi ha valor clar per apostar; "
                "passar (check) manté el pot petit i controla el risc."
            )
        confidence = "clara" if equity >= VALUE_BET_EQUITY or equity < 0.4 else "moderada"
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
                fold_equity = raise_fold_equity(pot, to_call, target)
                evr = ev_raise(equity, pot, to_call, target, fold_equity)
                ev_raise_value = evr
                raise_size = target
                reasons.append(
                    f"EV de pujar a {target:.0f} (fold equity {fold_equity:.1%}): "
                    f"{evr:+.2f} fitxes."
                )
                if (
                    equity >= 0.55
                    and margin >= RAISE_MARGIN
                    and evr > evc + 0.02 * pot
                ):
                    recommended = "RAISE"
                    reasons.append(
                        "Pujar guanya més que igualar: tens avantatge clar "
                        "i el rival hauria d'abandonar sovint."
                    )
                    reasons.append(
                        "Nota: el càlcul de pujar assumeix que el rival paga "
                        "amb el mateix rang; contra el seu rang de call la teva "
                        "equity seria menor."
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
    )


def _recommend_when_first(
    pot: float, bet_size: float, equity: float
) -> tuple[str, float]:
    """Simple bet/check rule used when nobody has bet yet."""
    fold_equity = alpha(pot, bet_size)
    # EV of betting assuming a value bet is called by the range and the rest
    # of the time everyone folds.
    ev_bet = fold_equity * pot + (1.0 - fold_equity) * (
        equity * (pot + 2.0 * bet_size) - bet_size
    )
    if equity >= VALUE_BET_EQUITY and ev_bet > 0:
        return "BET", ev_bet
    return "CHECK", ev_bet
