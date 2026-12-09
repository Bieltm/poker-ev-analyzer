"""Simplified 3-handed Spin & Go charts and blind pressure.

A Spin & Go starts with three players, 500 chips and 10/20 blinds (25 big
blinds). There is no ante at the first level, but the blinds go up every few
minutes, so waiting for premium hands is expensive: folding a whole orbit
costs the small blind plus the big blind (1.5 BB) per player.

The charts are a *baseline guide* for study, not solver output. They are
deliberately wider than the 6-max 100 bb charts: three-handed and short-handed
play forces you to fight for the blinds. They assume the third player has
folded (heads-up after the open) and no ante.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .decisions import ev_call, required_equity
from .equity import equity_hand_vs_range
from .preflop import open_range as six_max_open_range
from .ranges import count_combos, hand_class, parse_range, range_classes

SPIN_PLAYERS = 3
SPIN_STACK = 500.0
SPIN_SMALL_BLIND = 10.0
SPIN_BIG_BLIND = 20.0

# Preflop action order in a 3-handed game: button, small blind, big blind.
SPIN_POSITIONS = ("BTN", "SB", "BB")
SPIN_SITUATIONS = ("open", "call", "three_bet")

SPIN_POSITION_NAMES = {
    "BTN": "BTN (button)",
    "SB": "SB (small blind)",
    "BB": "BB (big blind)",
}

SPIN_SITUATION_NAMES = {
    "open": "Open (RFI)",
    "call": "Call vs open",
    "three_bet": "3-bet vs open",
}

_POSITION_INDEX = {position: index for index, position in enumerate(SPIN_POSITIONS)}

# Open ranges. The button opens first and acts last postflop; the small blind
# only opens when the button has folded.
SPIN_OPEN_RANGES: dict[str, str] = {
    "BTN": (
        "22+,A2s+,K2s+,Q2s+,J4s+,T5s+,95s+,84s+,74s+,63s+,54s,53s,43s,"
        "A2o+,K4o+,Q6o+,J7o+,T7o+,97o+,87o,76o"
    ),
    "SB": (
        "22+,A2s+,K2s+,Q4s+,J6s+,T6s+,96s+,85s+,75s+,64s+,54s,43s,"
        "A2o+,K7o+,Q8o+,J8o+,T8o+,98o,87o,76o"
    ),
    "BB": "",
}

# Hero position -> opener -> flatting range. The small blind is out of
# position after the flop, so it flats a bit less than the big blind.
SPIN_CALL_VS_OPEN: dict[str, dict[str, str]] = {
    "SB": {
        "BTN": (
            "JJ-22,A9s+,K9s+,Q9s+,J9s+,T8s+,97s+,86s+,75s+,65s,54s,"
            "A9o+,KTo+,QTo+,JTo"
        ),
    },
    "BB": {
        "BTN": (
            "JJ-22,AQs-A2s,K2s+,Q4s+,J6s+,T6s+,96s+,85s+,75s+,64s+,"
            "54s,43s,A2o+,K7o+,Q8o+,J8o+,T8o+,98o,87o,76o,65o"
        ),
        "SB": (
            "JJ-22,AJs-A2s,K2s+,Q4s+,J6s+,T7s+,96s+,85s+,75s+,64s+,"
            "54s,43s,A2o+,K8o+,Q9o+,J9o+,T9o,98o,87o,76o"
        ),
    },
}

# Hero position -> opener -> 3-betting range. Some hands appear in both the
# call and the 3-bet charts on purpose: their strategy is mixed.
SPIN_THREE_BET_VS_OPEN: dict[str, dict[str, str]] = {
    "SB": {
        "BTN": "55+,AQs+,AKo,A5s-A2s,KQs,KJs,QJs,AJo+,KQo",
    },
    "BB": {
        "BTN": "QQ+,AKs,AKo,A5s-A3s,KQs,KJs,QJs,AJo+,KQo",
        "SB": "TT+,AQs+,AKo,A5s-A2s,KQs,KJs,QJs,AJo+,KQo",
    },
}

_TABLES = {"call": SPIN_CALL_VS_OPEN, "three_bet": SPIN_THREE_BET_VS_OPEN}

# Open-shove charts. They are simplified baselines for study, not Nash
# equilibria: below roughly 12 bb an open is a jam, and the shorter the stack
# the wider the shove. The big blind never opens (if everyone folds it wins).
SPIN_PUSH_THRESHOLD_BB = 12.0
SPIN_SHORT_STACK_BB = 8.0

SPIN_PUSH_RANGES: dict[str, dict[str, str]] = {
    "BTN": {
        "short": (
            "22+,A2s+,K2s+,Q2s+,J2s+,T2s+,92s+,82s+,72s+,62s+,52s+,42s+,32s,"
            "A2o+,K2o+,Q4o+,J6o+,T6o+,96o+,86o+,75o+,65o,54o"
        ),
        "medium": (
            "22+,A2s+,K2s+,Q2s+,J4s+,T5s+,95s+,84s+,74s+,63s+,54s,53s,43s,"
            "A2o+,K4o+,Q6o+,J7o+,T7o+,97o+,87o,76o"
        ),
    },
    "SB": {
        "short": (
            "22+,A2s+,K2s+,Q2s+,J2s+,T2s+,92s+,82s+,72s+,62s+,52s+,42s+,32s,"
            "A2o+,K2o+,Q3o+,J5o+,T6o+,95o+,85o+,74o+,64o+,54o"
        ),
        "medium": (
            "22+,A2s+,K2s+,Q4s+,J6s+,T6s+,96s+,85s+,75s+,64s+,54s,43s,"
            "A2o+,K7o+,Q8o+,J8o+,T8o+,98o,87o,76o"
        ),
    },
    "BB": {"short": "", "medium": ""},
}

# A jam at a deep stack is much tighter than an open. These ranges are only a
# rough baseline for the equity calculation (the app notes it in the UI).
SPIN_DEEP_JAM_RANGES: dict[str, str] = {
    "BTN": "TT+,AQs+,AKo,A5s-A3s,KQs",
    "SB": "TT+,AQs+,AKo,A5s-A3s,KQs,KJs,QJs,AJo+",
    "BB": "TT+,AQs+,AKo,A5s-A3s,KQs,KJs,QJs,AJo+",
}

# Hands that can profitably call an all-in from an earlier position. They are
# deliberately tighter than the push charts.
SPIN_CALL_JAM_RANGES: dict[str, dict[str, str]] = {
    "SB": {
        "BTN": "66+,A9s+,KTs+,QTs+,JTs,ATo+,KQo",
    },
    "BB": {
        "BTN": "55+,A9s+,KTs+,QTs+,JTs,ATo+,KQo",
        "SB": "44+,A8s+,K9s+,QTs+,JTs,A9o+,KJo+,QJo",
    },
}

# Typical Spin & Go blind levels. Only used to show how fast the stack shrinks
# in big blinds; the structure changes between sites.
SPIN_BLIND_LEVELS: tuple[tuple[float, float], ...] = (
    (10.0, 20.0),
    (15.0, 30.0),
    (20.0, 40.0),
    (25.0, 50.0),
    (30.0, 60.0),
    (50.0, 100.0),
    (75.0, 150.0),
    (100.0, 200.0),
)


@dataclass(frozen=True)
class SpinChart:
    """One preflop chart for a 3-handed Spin & Go."""

    position: str
    situation: str
    opener: str | None
    range_text: str
    combos: int
    classes: int
    percent: float

    @property
    def label(self) -> str:
        if self.situation == "open":
            return f"{self.position} - {SPIN_SITUATION_NAMES['open']}"
        return (
            f"{self.position} - {SPIN_SITUATION_NAMES[self.situation]} "
            f"(obre {self.opener})"
        )


@dataclass(frozen=True)
class SpinCallMath:
    """Whether calling a bet is profitable at the given price."""

    equity: float
    required_equity: float
    ev_call: float
    pot: float
    to_call: float
    iterations: int
    method: str

    @property
    def profitable(self) -> bool:
        return self.ev_call > 0.0


@dataclass(frozen=True)
class SpinAdvice:
    """A preflop recommendation for one Spin & Go spot."""

    position: str
    scenario: str
    opener: str | None
    stack_big_blinds: float
    hand: str
    action: str
    range_text: str
    in_range: bool
    reasons: tuple[str, ...]
    villain_range_text: str | None = None
    call: SpinCallMath | None = None


@dataclass(frozen=True)
class BlindPressure:
    """How much a stack costs in blinds while waiting for a hand."""

    stack: float
    small_blind: float
    big_blind: float
    players: int = SPIN_PLAYERS

    def __post_init__(self) -> None:
        if self.stack <= 0:
            raise ValueError("stack must be positive")
        if self.small_blind <= 0:
            raise ValueError("small_blind must be positive")
        if self.big_blind <= 0:
            raise ValueError("big_blind must be positive")
        if self.big_blind < self.small_blind:
            raise ValueError("big_blind cannot be smaller than small_blind")
        if self.players < 2:
            raise ValueError("players must be at least 2")

    @property
    def big_blinds(self) -> float:
        return self.stack / self.big_blind

    @property
    def cost_per_orbit(self) -> float:
        """Chips paid per orbit: one small blind plus one big blind."""
        return self.small_blind + self.big_blind

    @property
    def orbits_left(self) -> float:
        """Orbits you can fold before the stack reaches zero."""
        return self.stack / self.cost_per_orbit

    @property
    def hands_left(self) -> float:
        """Approximate number of hands in those orbits."""
        return self.orbits_left * self.players

    def stack_after(self, orbits: float) -> float:
        """Stack after folding ``orbits`` complete orbits."""
        if orbits < 0:
            raise ValueError("orbits must be non-negative")
        return max(0.0, self.stack - orbits * self.cost_per_orbit)


@dataclass(frozen=True)
class BlindLevel:
    """One blind level and the stack expressed in big blinds."""

    small_blind: float
    big_blind: float
    big_blinds: float

    @property
    def label(self) -> str:
        return f"{self.small_blind:g}/{self.big_blind:g}"


def blind_pressure(
    stack: float = SPIN_STACK,
    small_blind: float = SPIN_SMALL_BLIND,
    big_blind: float = SPIN_BIG_BLIND,
    players: int = SPIN_PLAYERS,
) -> BlindPressure:
    """Build a :class:`BlindPressure` with the Spin & Go defaults."""
    return BlindPressure(stack, small_blind, big_blind, players)


def blind_levels(stack: float = SPIN_STACK) -> list[BlindLevel]:
    """Stack in big blinds at each typical blind level."""
    if stack <= 0:
        raise ValueError("stack must be positive")
    return [
        BlindLevel(small_blind, big_blind, stack / big_blind)
        for small_blind, big_blind in SPIN_BLIND_LEVELS
    ]


def _check_position(position: str, label: str = "position") -> None:
    if position not in SPIN_POSITIONS:
        raise ValueError(
            f"unknown Spin & Go {label} {position!r}: expected one of "
            f"{', '.join(SPIN_POSITIONS)}"
        )


def spin_open_range(position: str) -> str:
    """Range the hero opens with when everyone folded before them."""
    _check_position(position)
    return SPIN_OPEN_RANGES[position]


def spin_openers_for(position: str) -> list[str]:
    """Positions that can open before ``position`` acts."""
    _check_position(position)
    return list(SPIN_POSITIONS[: _POSITION_INDEX[position]])


def spin_situations_for(position: str) -> list[str]:
    """Situations with a chart for ``position``."""
    _check_position(position)
    if position == "BTN":
        return ["open"]
    if position == "BB":
        return ["call", "three_bet"]
    return list(SPIN_SITUATIONS)


def spin_vs_open_range(
    hero: str, opener: str, *, situation: str = "call"
) -> str:
    """Range for ``hero`` facing an open from ``opener``."""
    _check_position(hero, "hero position")
    _check_position(opener, "opener position")
    if situation not in _TABLES:
        raise ValueError(
            f"unknown situation {situation!r}: expected one of "
            f"{', '.join(_TABLES)}"
        )
    if _POSITION_INDEX[hero] <= _POSITION_INDEX[opener]:
        raise ValueError(
            f"{hero} acts before {opener}; it cannot face an open from it"
        )
    try:
        return _TABLES[situation][hero][opener]
    except KeyError as error:  # pragma: no cover - defensive
        raise ValueError(
            f"no {situation} chart for {hero} against {opener}"
        ) from error


def spin_chart(
    position: str,
    situation: str = "open",
    opener: str | None = None,
) -> SpinChart:
    """Build one :class:`SpinChart`."""
    _check_position(position)
    if situation not in SPIN_SITUATIONS:
        raise ValueError(
            f"unknown situation {situation!r}: expected one of "
            f"{', '.join(SPIN_SITUATIONS)}"
        )

    if situation == "open":
        if opener is not None:
            raise ValueError("an open chart does not take an opener")
        text = spin_open_range(position)
    else:
        if opener is None:
            raise ValueError(f"a {situation} chart needs an opener")
        text = spin_vs_open_range(position, opener, situation=situation)

    combos = count_combos(text) if text.strip() else 0
    classes = len(range_classes(text)) if text.strip() else 0
    return SpinChart(
        position=position,
        situation=situation,
        opener=opener if situation != "open" else None,
        range_text=text,
        combos=combos,
        classes=classes,
        percent=combos / 1326,
    )


def open_width_gap(position: str) -> tuple[float, float]:
    """Open percentages (Spin & Go, 6-max) for ``position``.

    Only the button and the small blind have an open range. The gap shows how
    much wider the short-handed chart is because of the blind pressure.
    """
    _check_position(position)
    if not SPIN_OPEN_RANGES[position]:
        raise ValueError("the big blind does not open")
    spin_share = count_combos(SPIN_OPEN_RANGES[position]) / 1326
    six_share = count_combos(six_max_open_range(position)) / 1326
    return spin_share, six_share


# --------------------------------------------------------------------------- #
# Hand advice and push/fold helpers
# --------------------------------------------------------------------------- #


def _in_range(hand: str, range_text: str) -> bool:
    return bool(range_text.strip()) and hand in range_classes(range_text)


def _check_opener(hero: str, opener: str) -> None:
    _check_position(hero, "hero position")
    _check_position(opener, "opener position")
    if _POSITION_INDEX[opener] >= _POSITION_INDEX[hero]:
        raise ValueError(f"{opener} does not act before {hero}")


def _stack_bucket(stack_bb: float) -> str:
    if stack_bb <= 0:
        raise ValueError("stack_bb must be positive")
    if stack_bb <= SPIN_SHORT_STACK_BB:
        return "short"
    if stack_bb <= SPIN_PUSH_THRESHOLD_BB:
        return "medium"
    return "deep"


def spin_push_range(position: str, stack_bb: float) -> str:
    """Open-shove range for ``position`` at a short stack."""
    _check_position(position)
    bucket = _stack_bucket(stack_bb)
    if bucket == "deep":
        raise ValueError(
            f"push ranges only apply at or below {SPIN_PUSH_THRESHOLD_BB:g} bb"
        )
    return SPIN_PUSH_RANGES[position][bucket]


def spin_deep_jam_range(position: str) -> str:
    """Approximate range for a deep-stack jam (used by the equity math)."""
    _check_position(position)
    return SPIN_DEEP_JAM_RANGES[position]


def spin_jam_range(position: str, stack_bb: float) -> str:
    """Range assumed for an all-in from ``position`` at ``stack_bb``."""
    _check_position(position)
    if stack_bb <= 0:
        raise ValueError("stack_bb must be positive")
    if stack_bb <= SPIN_PUSH_THRESHOLD_BB:
        return spin_push_range(position, stack_bb)
    return spin_deep_jam_range(position)


def spin_call_jam_range(hero: str, jammer: str) -> str:
    """Range with which ``hero`` can call an all-in from ``jammer``."""
    _check_opener(hero, jammer)
    try:
        return SPIN_CALL_JAM_RANGES[hero][jammer]
    except KeyError as error:  # pragma: no cover - defensive
        raise ValueError(f"no call-jam chart for {hero} against {jammer}") from error


def spin_call_math(
    hero_cards: Sequence[int],
    villain_range_text: str,
    pot: float,
    to_call: float,
    *,
    iterations: int | None = None,
    seed: int | None = 7,
) -> SpinCallMath:
    """Equity, required equity and EV of calling with ``hero_cards``."""
    if not villain_range_text.strip():
        raise ValueError("villain range is empty")
    if pot <= 0:
        raise ValueError("pot must be positive")
    if to_call < 0:
        raise ValueError("to_call must be non-negative")

    hero = list(hero_cards)
    villain = parse_range(villain_range_text, hero)
    result = equity_hand_vs_range(hero, villain, iterations=iterations, seed=seed)
    required = required_equity(to_call, pot)
    value = ev_call(result.equity, pot, to_call)
    return SpinCallMath(
        equity=result.equity,
        required_equity=required,
        ev_call=value,
        pot=pot,
        to_call=to_call,
        iterations=result.iterations,
        method=result.method,
    )


def spin_recommendation(
    hero_cards: Sequence[int],
    position: str,
    scenario: str = "first_in",
    *,
    opener: str | None = None,
    stack_bb: float = SPIN_STACK / SPIN_BIG_BLIND,
    pot: float | None = None,
    to_call: float | None = None,
    iterations: int | None = None,
    seed: int | None = 7,
) -> SpinAdvice:
    """Recommend an action for a Spin & Go preflop spot.

    Scenarios are ``first_in`` (everyone folded), ``facing_open`` (someone
    raised normally) and ``facing_jam`` (someone is all-in).
    """
    _check_position(position)
    if scenario not in ("first_in", "facing_open", "facing_jam"):
        raise ValueError(
            f"unknown scenario {scenario!r}: expected first_in, facing_open "
            "or facing_jam"
        )
    if stack_bb <= 0:
        raise ValueError("stack_bb must be positive")

    hand = hand_class(hero_cards)
    short = stack_bb <= SPIN_PUSH_THRESHOLD_BB
    reasons: list[str] = []
    call: SpinCallMath | None = None
    villain_range_text: str | None = None

    if scenario == "first_in":
        if position == "BB":
            raise ValueError("the big blind cannot be first in")
        if short:
            text = spin_push_range(position, stack_bb)
            in_range = _in_range(hand, text)
            action = "PUSH" if in_range else "FOLD"
            reasons.append(
                f"Amb {stack_bb:.1f} bb (<= {SPIN_PUSH_THRESHOLD_BB:g}) "
                "l'obertura és push/fold."
            )
            reasons.append(
                f"{hand} {'és' if in_range else 'no és'} dins del rang de "
                f"push de {position}."
            )
            if not in_range:
                reasons.append("No obris amb raise: o push o fold.")
        else:
            text = spin_open_range(position)
            in_range = _in_range(hand, text)
            action = "OPEN" if in_range else "FOLD"
            reasons.append(
                f"Amb {stack_bb:.1f} bb jugues obertura normal (raise)."
            )
            reasons.append(
                f"{hand} {'és' if in_range else 'no és'} dins del rang "
                f"d'obertura de {position}."
            )

    elif scenario == "facing_open":
        if opener is None:
            raise ValueError("a facing-open advice needs an opener")
        _check_opener(position, opener)
        if position == "BTN":
            raise ValueError("the button cannot face an open")

        three = spin_chart(position, "three_bet", opener)
        flat = spin_chart(position, "call", opener)
        in_three = _in_range(hand, three.range_text)
        in_flat = _in_range(hand, flat.range_text)

        if in_three:
            in_range = True
            text = three.range_text
            action = "PUSH" if short else "THREE_BET"
            reasons.append(
                f"{hand} és dins del rang de 3-bet de {position} contra {opener}."
            )
            if short:
                reasons.append(
                    "Amb stack curt, el 3-bet és directament all-in (push)."
                )
        elif in_flat:
            in_range = True
            text = flat.range_text
            if short:
                action = "FOLD"
                reasons.append(
                    f"{hand} és al rang de call, però amb {stack_bb:.1f} bb "
                    "no facis flat: push o fold."
                )
            else:
                action = "CALL"
                reasons.append(
                    f"{hand} és dins del rang de call de {position} contra "
                    f"{opener}."
                )
        else:
            in_range = False
            text = flat.range_text
            action = "FOLD"
            reasons.append(
                f"{hand} no és ni al 3-bet ni al call de {position} contra "
                f"{opener}."
            )

        villain_range_text = spin_open_range(opener)
        if pot is not None and to_call is not None:
            call = spin_call_math(
                hero_cards,
                villain_range_text,
                pot,
                to_call,
                iterations=iterations,
                seed=seed,
            )
            reasons.append(
                f"Equity {call.equity:.1%} contra el rang d'obertura; en "
                f"necessites {call.required_equity:.1%} per pagar."
            )
            if action == "CALL" and not call.profitable:
                reasons.append(
                    "El rang diu call, però a aquest preu l'equity no arriba: "
                    "valora el fold."
                )
            elif action == "FOLD" and call.profitable:
                reasons.append(
                    "Fora del rang, però el preu fa el call rendible: és un "
                    "spot borderline."
                )

    else:  # facing_jam
        if opener is None:
            raise ValueError("a facing-jam advice needs the jammer")
        _check_opener(position, opener)
        if position == "BTN":
            raise ValueError("the button cannot face a jam")
        if pot is None or to_call is None:
            raise ValueError("a facing-jam advice needs pot and to_call")

        villain_range_text = spin_jam_range(opener, stack_bb)
        call = spin_call_math(
            hero_cards,
            villain_range_text,
            pot,
            to_call,
            iterations=iterations,
            seed=seed,
        )
        text = spin_call_jam_range(position, opener)
        in_range = _in_range(hand, text)
        action = "CALL" if call.profitable else "FOLD"

        if short:
            reasons.append(
                f"Amb {stack_bb:.1f} bb, l'all-in és el spot habitual de "
                "push/fold."
            )
        else:
            reasons.append(
                f"Amb {stack_bb:.1f} bb un jam és poc habitual; el rang del "
                "rival s'aproxima amb el seu rang tancat de jam."
            )
        reasons.append(
            f"Equity {call.equity:.1%} vs {call.required_equity:.1%} "
            f"requerida (pagues {to_call:g} per un pot de {pot:g})."
        )
        reasons.append(
            "El call és rendible segons l'equity."
            if call.profitable
            else "El call no és rendible: fold."
        )
        reasons.append(
            "La mà és dins del rang orientatiu de call-jam."
            if in_range
            else "La mà queda fora del rang orientatiu de call-jam."
        )
        if in_range and not call.profitable:
            reasons.append(
                "El rang és ampli, però el preu no acompanya: millor fold."
            )
        elif not in_range and call.profitable:
            reasons.append(
                "Fora del rang, però l'equity justifica el call: spot "
                "borderline."
            )

    return SpinAdvice(
        position=position,
        scenario=scenario,
        opener=opener,
        stack_big_blinds=stack_bb,
        hand=hand,
        action=action,
        range_text=text,
        in_range=in_range,
        reasons=tuple(reasons),
        villain_range_text=villain_range_text,
        call=call,
    )
