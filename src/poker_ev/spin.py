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

from dataclasses import dataclass

from .preflop import open_range as six_max_open_range
from .ranges import count_combos, range_classes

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
