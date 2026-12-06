"""Poker decision math: pot odds, expected value, MDF and fold equity.

Conventions used across the module
----------------------------------
* ``pot`` is the size of the pot **when the decision happens**, including the
  bet the hero is facing.
* ``to_call`` is how many chips the hero has to put in to continue.
* ``stack`` is the hero's remaining stack *before* calling.

All results are expressed in chips (or in equity, between 0 and 1) so they can
be compared directly with the numbers shown by the app.
"""

from __future__ import annotations


def _require_non_negative(name: str, value: float) -> None:
    if value < 0:
        raise ValueError(f"{name} must be non-negative, got {value}")


def _require_pot(pot: float) -> None:
    if pot <= 0:
        raise ValueError(f"pot must be positive, got {pot}")


def _require_equity(name: str, value: float) -> None:
    if not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be between 0 and 1, got {value}")


def required_equity(to_call: float, pot: float) -> float:
    """Minimum equity for a break-even call.

    ``pot`` already includes the bet faced, so with a pot of 100 and a call of
    50 the hero needs ``50 / 150 = 33.3%`` equity.
    """
    _require_non_negative("to_call", to_call)
    _require_pot(pot)
    if to_call == 0:
        return 0.0
    return to_call / (pot + to_call)


def ev_call(equity: float, pot: float, to_call: float) -> float:
    """Expected value of calling, in chips.

    ``equity`` is the share of the final pot the hero expects to win.
    """
    _require_equity("equity", equity)
    _require_pot(pot)
    _require_non_negative("to_call", to_call)
    return equity * (pot + to_call) - to_call


def ev_fold() -> float:
    """Expected value of folding. It is always zero by definition."""
    return 0.0


def mdf(pot_before_bet: float, bet: float) -> float:
    """Minimum defence frequency against a bet.

    ``pot_before_bet`` must not include the bet. A half pot bet (50 into 100)
    requires defending ``100 / 150 = 66.7%`` of the time.
    """
    _require_pot(pot_before_bet)
    _require_non_negative("bet", bet)
    if bet == 0:
        return 0.0
    return pot_before_bet / (pot_before_bet + bet)


def alpha(pot_before_bet: float, bet: float) -> float:
    """Fold frequency that makes a bluff break even (``1 - mdf``)."""
    _require_pot(pot_before_bet)
    _require_non_negative("bet", bet)
    if bet == 0:
        return 0.0
    return bet / (pot_before_bet + bet)


def break_even_bluff_equity(bet: float, pot: float) -> float:
    """Fold equity a bluff needs to be profitable.

    ``pot`` is the pot before the bluff. A half pot bluff (50 into 100) needs
    ``50 / 150 = 33.3%`` folds.
    """
    return alpha(pot, bet)


def ev_bluff(bet: float, pot: float, fold_equity: float) -> float:
    """Expected value of a bluff, in chips."""
    _require_non_negative("bet", bet)
    _require_pot(pot)
    _require_equity("fold_equity", fold_equity)
    return fold_equity * pot - (1.0 - fold_equity) * bet


def spr(stack: float, pot: float) -> float:
    """Stack to pot ratio."""
    _require_non_negative("stack", stack)
    _require_pot(pot)
    return stack / pot


def ev_raise(
    equity_when_called: float,
    pot: float,
    to_call: float,
    raise_to: float,
    fold_equity: float,
) -> float:
    """Expected value of raising, in chips.

    ``raise_to`` is the total amount the hero puts in with the raise (it
    includes the call). When the villain folds the hero wins ``pot``; when the
    villain calls, the final pot is ``pot + raise_to + (raise_to - to_call)``
    and the hero's equity is ``equity_when_called``.

    This is only the arithmetic: it is the caller's job to pass a realistic
    ``equity_when_called`` (measured against the villain's calling range) and
    ``fold_equity``. See :func:`poker_ev.raise_analysis.analyze_raise`.
    """
    _require_equity("equity_when_called", equity_when_called)
    _require_pot(pot)
    _require_non_negative("to_call", to_call)
    _require_equity("fold_equity", fold_equity)
    if raise_to <= to_call:
        raise ValueError("raise_to must be larger than to_call")
    extra = raise_to - to_call
    final_pot = pot + raise_to + extra
    called = equity_when_called * final_pot - raise_to
    return fold_equity * pot + (1.0 - fold_equity) * called


def raise_fold_equity(pot: float, to_call: float, raise_to: float) -> float:
    """Fold equity of a raise if the villain defends exactly the MDF.

    The villain faces ``raise_to - to_call`` extra chips to win a pot of
    ``pot + raise_to``, so the fold frequency is
    ``extra / (pot + raise_to + extra)``.
    """
    if raise_to <= to_call:
        raise ValueError("raise_to must be larger than to_call")
    extra = raise_to - to_call
    final_pot = pot + raise_to + extra
    return extra / final_pot
