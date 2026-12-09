"""Track one hand street by street.

The Streamlit app needs more than a single spot: it should remember the hero's
cards, the board, the pot and the stacks, and give advice on the flop, the turn
and the river without asking the user to type everything again.

This module keeps that state in a small, UI-agnostic object. The poker maths
still lives in :mod:`poker_ev.advisor`; this layer only decides whose turn it
is, how many chips go into the pot and what the next street is.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from .advisor import Decision, analyze
from .equity import EquityResult, equity_hand_vs_range
from .ranges import all_combos, parse_range

STREETS = ("Preflop", "Flop", "Turn", "River")
_SCENARIOS = ("first_in", "facing_open", "facing_jam")


def street_for(board_size: int) -> str:
    """Return the street name for a given number of board cards."""
    if board_size == 0:
        return "Preflop"
    if board_size == 3:
        return "Flop"
    if board_size == 4:
        return "Turn"
    if board_size == 5:
        return "River"
    raise ValueError("the board must have 0, 3, 4 or 5 cards")


def cards_to_deal(board_size: int) -> int:
    """How many cards the next deal adds to the board."""
    if board_size == 0:
        return 3
    if board_size in (3, 4):
        return 1
    raise ValueError("there are no more cards to deal")


@dataclass(frozen=True)
class HandAction:
    """One logged action in the hand history."""

    street: str
    actor: str
    kind: str
    amount: float
    pot_after: float
    hero_stack_after: float
    villain_stack_after: float
    advice: str | None = None
    equity: float | None = None

    @property
    def label(self) -> str:
        labels = {
            "fold": "Fold",
            "check": "Check",
            "call": "Call",
            "bet": "Bet",
            "raise": "Raise",
            "all-in": "All-in",
        }
        if self.street == "Preflop" and self.kind == "bet":
            return "Open"
        return labels.get(self.kind, self.kind.title())


@dataclass
class HandSession:
    """State of a single hand, from preflop to the river.

    ``pot`` always includes the chips already committed by both players (the
    same convention used by :func:`poker_ev.advisor.analyze`). ``to_call`` is
    how many extra chips the hero needs to put in to continue.
    """

    hero: tuple[int, int]
    villain_range_text: str = ""
    mode: str = "sixmax"
    position: str = "BTN"
    opener: str | None = None
    preflop_scenario: str = "first_in"
    open_to: float | None = None
    small_blind: float = 1.0
    big_blind: float = 2.0
    ante: float = 0.0
    hero_stack: float = 200.0
    villain_stack: float = 200.0
    board: Sequence[int] = ()
    starting_pot: float | None = None
    starting_to_call: float = 0.0
    actions: list[HandAction] = field(default_factory=list)
    pot: float = field(init=False, default=0.0)
    to_call: float = field(init=False, default=0.0)
    status: str = field(init=False, default="active")
    phase: str = field(init=False, default="")
    hero_commitment: float = field(init=False, default=0.0)
    villain_commitment: float = field(init=False, default=0.0)
    pending_aggression: float = field(init=False, default=0.0)
    winner: str | None = field(init=False, default=None)

    def __post_init__(self) -> None:
        if self.mode not in ("spin", "sixmax"):
            raise ValueError("mode must be 'spin' or 'sixmax'")
        if self.preflop_scenario not in _SCENARIOS:
            raise ValueError(f"unknown preflop scenario {self.preflop_scenario!r}")
        if self.small_blind <= 0 or self.big_blind <= 0:
            raise ValueError("the blinds must be positive")
        if self.small_blind >= self.big_blind:
            raise ValueError("the small blind must be smaller than the big blind")
        if self.ante < 0:
            raise ValueError("the ante cannot be negative")
        if self.hero_stack <= 0 or self.villain_stack <= 0:
            raise ValueError("both stacks must be positive")

        self.hero = tuple(int(card) for card in self.hero)
        if len(self.hero) != 2 or len(set(self.hero)) != 2:
            raise ValueError("hero must have exactly two different cards")

        self.board = [int(card) for card in self.board]
        if len(self.board) not in (0, 3, 4, 5):
            raise ValueError("the board must have 0, 3, 4 or 5 cards")
        if len(set(self.board)) != len(self.board):
            raise ValueError("the board has a duplicate card")
        if set(self.board) & set(self.hero):
            raise ValueError("the hero cards cannot appear on the board")

        if self.board:
            if self.starting_pot is None or self.starting_pot <= 0:
                raise ValueError("a hand that starts postflop needs a pot")
            self.pot = float(self.starting_pot)
            self.to_call = max(0.0, float(self.starting_to_call))
            self.hero_commitment = 0.0
            self.villain_commitment = self.to_call
            self.phase = "hero" if self.to_call > 0 else "villain"
        elif self.starting_pot is not None:
            if self.starting_pot <= 0:
                raise ValueError("the pot must be positive")
            self.pot = float(self.starting_pot)
            self.to_call = max(0.0, float(self.starting_to_call))
            self.hero_commitment = 0.0
            self.villain_commitment = self.to_call
            self.phase = "hero"
        else:
            self._setup_preflop()

    # ------------------------------------------------------------------ #
    # Setup helpers
    # ------------------------------------------------------------------ #

    def _posts(self) -> tuple[float, float]:
        """Blind posts for the hero and for the tracked villain."""
        hero_post = {"SB": self.small_blind, "BB": self.big_blind}.get(
            self.position, 0.0
        )
        if self.opener:
            villain_post = {"SB": self.small_blind, "BB": self.big_blind}.get(
                self.opener, 0.0
            )
        elif self.position == "BB":
            villain_post = self.small_blind
        else:
            villain_post = self.big_blind
        return hero_post, villain_post

    def _setup_preflop(self) -> None:
        hero_post, villain_post = self._posts()
        self.pot = self.small_blind + self.big_blind + 2 * self.ante
        self.hero_commitment = hero_post
        self.villain_commitment = villain_post
        self.hero_stack -= hero_post
        self.villain_stack -= villain_post
        if self.hero_stack <= 0 or self.villain_stack <= 0:
            raise ValueError("the blinds leave no chips behind")

        if self.preflop_scenario == "first_in":
            self.to_call = 0.0
        elif self.preflop_scenario == "facing_open":
            if not self.opener:
                raise ValueError("facing an open needs the opener position")
            if self.open_to is None or self.open_to <= 0:
                raise ValueError("facing an open needs the raise size")
            open_to = float(self.open_to)
            villain_add = open_to - villain_post
            if villain_add <= 0:
                raise ValueError("the open is smaller than the villain's blind")
            if villain_add > self.villain_stack:
                raise ValueError("the open is larger than the villain's stack")
            self.villain_stack -= villain_add
            self.villain_commitment = open_to
            self.pot += villain_add
            self.to_call = max(0.0, open_to - hero_post)
        else:  # facing_jam
            jam = self.villain_stack
            self.pot += jam
            self.villain_commitment = jam + villain_post
            self.villain_stack = 0.0
            self.to_call = max(0.0, jam + villain_post - hero_post)

        self.phase = "hero"

    # ------------------------------------------------------------------ #
    # Read-only helpers
    # ------------------------------------------------------------------ #

    @property
    def street(self) -> str:
        return street_for(len(self.board))

    @property
    def is_over(self) -> bool:
        return self.status in ("folded", "complete")

    @property
    def effective_to_call(self) -> float:
        """Chips the hero can actually put in (capped by the stack)."""
        return min(self.to_call, self.hero_stack)

    def _require_phase(self, expected: str) -> None:
        if self.is_over:
            raise ValueError("the hand is already over")
        if self.phase != expected:
            raise ValueError(f"expected phase {expected!r}, got {self.phase!r}")

    # ------------------------------------------------------------------ #
    # Logging
    # ------------------------------------------------------------------ #

    def _log(
        self,
        actor: str,
        kind: str,
        amount: float,
        *,
        advice: str | None = None,
        equity: float | None = None,
    ) -> None:
        self.actions.append(
            HandAction(
                street=self.street,
                actor=actor,
                kind=kind,
                amount=round(float(amount), 2),
                pot_after=round(self.pot, 2),
                hero_stack_after=round(self.hero_stack, 2),
                villain_stack_after=round(self.villain_stack, 2),
                advice=advice,
                equity=equity,
            )
        )

    def _finish_street(self) -> None:
        self.hero_commitment = 0.0
        self.villain_commitment = 0.0
        self.pending_aggression = 0.0
        self.to_call = 0.0
        if self.is_over:
            self.phase = "done"
        elif self.street == "River":
            if self.status == "active":
                self.status = "complete"
            self.phase = "done"
        else:
            self.phase = "deal"

    # ------------------------------------------------------------------ #
    # Villain actions
    # ------------------------------------------------------------------ #

    def villain_check(self) -> None:
        self._require_phase("villain")
        if self.to_call > 0:
            raise ValueError("the villain cannot check after betting")
        self._log("villain", "check", 0.0)
        self.phase = "hero"

    def villain_bet(self, amount: float) -> None:
        self._require_phase("villain")
        if amount <= 0:
            raise ValueError("the bet must be positive")
        if self.villain_stack <= 0:
            raise ValueError("the villain has no chips left")
        paid = min(float(amount), self.villain_stack)
        self.villain_stack -= paid
        self.villain_commitment += paid
        self.pot += paid
        self.to_call = paid
        self._log("villain", "bet", paid)
        self.phase = "hero"

    def villain_all_in(self) -> None:
        self.villain_bet(self.villain_stack)

    # ------------------------------------------------------------------ #
    # Hero actions
    # ------------------------------------------------------------------ #

    def hero_fold(
        self, *, advice: str | None = None, equity: float | None = None
    ) -> None:
        self._require_phase("hero")
        self._log("hero", "fold", 0.0, advice=advice, equity=equity)
        self.status = "folded"
        self.winner = "villain"
        self.phase = "done"

    def hero_check(
        self, *, advice: str | None = None, equity: float | None = None
    ) -> None:
        self._require_phase("hero")
        if self.to_call > 0:
            raise ValueError("the hero cannot check facing a bet")
        if self.street == "Preflop" and self.position != "BB":
            raise ValueError("only the big blind can check preflop")
        self._log("hero", "check", 0.0, advice=advice, equity=equity)
        self._finish_street()

    def hero_call(
        self, *, advice: str | None = None, equity: float | None = None
    ) -> None:
        self._require_phase("hero")
        if self.to_call <= 0:
            raise ValueError("there is nothing to call")
        paid = min(self.to_call, self.hero_stack)
        self.hero_stack -= paid
        self.hero_commitment += paid
        self.pot += paid
        self.to_call = 0.0
        self._log("hero", "call", paid, advice=advice, equity=equity)
        if self.hero_stack == 0 or self.villain_stack == 0:
            self.status = "allin"
        self._finish_street()

    def hero_bet(
        self,
        amount: float,
        *,
        advice: str | None = None,
        equity: float | None = None,
    ) -> None:
        """Bet or open to ``amount`` chips in total on this street."""
        self._require_phase("hero")
        if self.to_call > 0:
            raise ValueError("use hero_raise_to when facing a bet")
        extra = float(amount) - self.hero_commitment
        if extra <= 0:
            raise ValueError("the bet must be larger than the chips already in")
        extra = min(extra, self.hero_stack)
        if extra <= 0:
            raise ValueError("the hero has no chips left")
        self.hero_stack -= extra
        self.hero_commitment += extra
        self.pot += extra
        self.pending_aggression = self.hero_commitment
        self._log("hero", "bet", extra, advice=advice, equity=equity)
        self.phase = "response"
        if self.hero_stack == 0:
            self.status = "allin"

    def hero_raise_to(
        self,
        amount: float,
        *,
        advice: str | None = None,
        equity: float | None = None,
    ) -> None:
        """Raise to ``amount`` chips in total on this street."""
        self._require_phase("hero")
        if self.to_call <= 0:
            raise ValueError("there is no bet to raise")
        call_total = self.hero_commitment + self.to_call
        if amount <= call_total:
            raise ValueError("the raise must be larger than the call")
        extra = float(amount) - self.hero_commitment
        extra = min(extra, self.hero_stack)
        if extra <= self.to_call:
            raise ValueError("the hero cannot raise for that amount")
        self.hero_stack -= extra
        self.hero_commitment += extra
        self.pot += extra
        self.pending_aggression = self.hero_commitment
        self._log("hero", "raise", extra, advice=advice, equity=equity)
        self.phase = "response"
        if self.hero_stack == 0:
            self.status = "allin"

    def hero_all_in(
        self, *, advice: str | None = None, equity: float | None = None
    ) -> None:
        self._require_phase("hero")
        total = self.hero_commitment + self.hero_stack
        if self.to_call > 0:
            if total <= self.hero_commitment + self.to_call:
                self.hero_call(advice=advice, equity=equity)
            else:
                self.hero_raise_to(total, advice=advice, equity=equity)
        else:
            self.hero_bet(total, advice=advice, equity=equity)

    # ------------------------------------------------------------------ #
    # Villain response to hero aggression
    # ------------------------------------------------------------------ #

    def villain_respond_fold(self) -> None:
        self._require_phase("response")
        self._log("villain", "fold", 0.0)
        self.status = "complete"
        self.winner = "hero"
        self.phase = "done"

    def villain_respond_call(self) -> None:
        self._require_phase("response")
        owed = max(0.0, self.pending_aggression - self.villain_commitment)
        paid = min(owed, self.villain_stack)
        self.villain_stack -= paid
        self.villain_commitment += paid
        self.pot += paid
        self._log("villain", "call", paid)
        self.pending_aggression = 0.0
        if self.hero_stack == 0 or self.villain_stack == 0:
            self.status = "allin"
        self._finish_street()

    # ------------------------------------------------------------------ #
    # Board
    # ------------------------------------------------------------------ #

    def deal(self, cards: Sequence[int]) -> None:
        """Add the next street's cards to the board."""
        if self.is_over:
            raise ValueError("the hand is already over")
        if self.phase != "deal":
            raise ValueError("the board can only be dealt when waiting for cards")
        cards = [int(card) for card in cards]
        needed = cards_to_deal(len(self.board))
        if len(cards) != needed:
            raise ValueError(f"expected {needed} cards, got {len(cards)}")
        if len(set(cards)) != len(cards):
            raise ValueError("the new cards contain a duplicate")
        if set(cards) & (set(self.hero) | set(self.board)):
            raise ValueError("a new card is already in play")
        self.board.extend(cards)
        if self.status == "allin":
            self.phase = "deal" if len(self.board) < 5 else "done"
        else:
            self.phase = "villain"

    # ------------------------------------------------------------------ #
    # Advice
    # ------------------------------------------------------------------ #

    def villain_range(self, *, exclude: Sequence[int] = ()) -> list[list[int]]:
        """Expand the villain range against the known cards."""
        dead = set(self.hero) | set(self.board) | set(exclude)
        text = self.villain_range_text.strip()
        if text:
            combos = parse_range(text, list(dead))
        else:
            combos = [combo for combo in all_combos() if not (set(combo) & dead)]
        if not combos:
            raise ValueError("the villain range has no combo with these cards")
        return combos

    def set_villain_range(self, text: str) -> None:
        candidate = text.strip()
        if candidate:
            parse_range(candidate, list(self.hero) + list(self.board))
        self.villain_range_text = candidate

    def advice(self, *, iterations: int | None = None, seed: int = 7) -> Decision:
        """Recommend an action for the current hero decision point."""
        self._require_phase("hero")
        return analyze(
            self.hero,
            self.villain_range(),
            self.board,
            pot=self.pot,
            to_call=self.effective_to_call,
            stack=self.hero_stack,
            iterations=iterations,
            seed=seed,
        )

    def showdown_equity(
        self, *, iterations: int | None = None, seed: int = 7
    ) -> EquityResult:
        """Equity of the hero hand against the range, for all-in runouts."""
        return equity_hand_vs_range(
            self.hero,
            self.villain_range(),
            self.board,
            iterations=iterations,
            seed=seed,
        )


__all__ = [
    "HandAction",
    "HandSession",
    "STREETS",
    "cards_to_deal",
    "street_for",
]
