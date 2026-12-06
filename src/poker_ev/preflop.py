"""Simplified 6-max preflop charts.

The charts are a *baseline guide* for study, not solver output. They assume a
100 bb stack, a single raise and no reads. They are useful to visualise how the
opening range widens towards the button, not to claim GTO frequencies.

Situations
----------
* ``open``: raise first in (everyone folded before the hero). The big blind
  does not open, so its range is empty.
* ``call``: flat the open of an earlier position.
* ``three_bet``: re-raise the open of an earlier position.

Openers ``UTG`` and ``MP`` share the same charts (group ``EP``): the difference
between them is small at this level of detail and keeping them together avoids
a wall of nearly identical tables.
"""

from __future__ import annotations

from dataclasses import dataclass

from .ranges import count_combos, range_classes

POSITIONS = ("UTG", "MP", "CO", "BTN", "SB", "BB")
SITUATIONS = ("open", "call", "three_bet")

POSITION_NAMES = {
    "UTG": "UTG (under the gun)",
    "MP": "MP (middle position)",
    "CO": "CO (cutoff)",
    "BTN": "BTN (button)",
    "SB": "SB (small blind)",
    "BB": "BB (big blind)",
}

SITUATION_NAMES = {
    "open": "Open (RFI)",
    "call": "Call vs open",
    "three_bet": "3-bet vs open",
}

_POSITION_INDEX = {position: index for index, position in enumerate(POSITIONS)}
_OPENER_GROUP = {
    "UTG": "EP",
    "MP": "EP",
    "CO": "CO",
    "BTN": "BTN",
    "SB": "SB",
    "BB": "BB",
}

OPEN_RANGES: dict[str, str] = {
    "UTG": "77+,ATs+,KTs+,QTs+,JTs,T9s,98s,AJo+,KQo",
    "MP": "66+,A9s+,KTs+,QTs+,JTs,T9s,98s,87s,AJo+,KJo+,QJo",
    "CO": (
        "44+,A2s+,K9s+,Q9s+,J9s+,T8s+,97s+,87s,76s,65s,"
        "A9o+,KTo+,QTo+,JTo"
    ),
    "BTN": (
        "22+,A2s+,K2s+,Q4s+,J6s+,T6s+,96s+,85s+,74s+,64s+,54s,53s,"
        "A2o+,K7o+,Q8o+,J8o+,T8o+,98o"
    ),
    "SB": (
        "22+,A2s+,K4s+,Q6s+,J7s+,T7s+,96s+,85s+,75s+,64s+,54s,"
        "A4o+,K8o+,Q9o+,J9o+,T9o"
    ),
    "BB": "",
}

# Hero position -> opener group -> flatting range.
CALL_VS_OPEN: dict[str, dict[str, str]] = {
    "MP": {
        "EP": "77-22,AJs,KQs,ATs,KJs,QJs,JTs,T9s,98s,AQo",
    },
    "CO": {
        "EP": "77-22,AQs,AJs,ATs,KQs,KJs,QJs,JTs,T9s,98s,87s,AQo",
        "CO": "66-22,AJs,ATs,KTs,QJs,JTs,T9s,98s,87s,76s,AJo,KQo",
    },
    "BTN": {
        "EP": "77-22,AQs,AJs,ATs,KQs,KJs,QJs,JTs,T9s,98s,87s,AQo",
        "CO": "66-22,AJs,ATs,KTs,QJs,JTs,T9s,98s,87s,76s,65s,AJo,KQo,QJo",
    },
    "SB": {
        "EP": "77-22,AJs,ATs,KQs,KJs,QJs,JTs,T9s,98s,AQo",
        "CO": "66-22,AJs,ATs,KTs,QJs,JTs,T9s,98s,87s,AJo,KQo",
        "BTN": "55-22,A7s+,KTs+,QTs+,JTs,T9s,98s,87s,76s,AJo,KQo,QJo",
    },
    "BB": {
        "EP": (
            "99-22,AJs,A9s-A2s,KQs,KTs,K9s,QJs,QTs,JTs,T9s,98s,87s,"
            "76s,AQo,AJo,KQo"
        ),
        "CO": (
            "66-22,A9s-A2s,KTs-K8s,QTs,Q9s,J9s,T9s,98s,87s,76s,65s,"
            "AJo,ATo,KJo,QJo"
        ),
        "BTN": (
            "55-22,A9s-A2s,K9s-K5s,Q9s-Q7s,J8s,J7s,T8s,T7s,97s,86s,"
            "75s,64s,54s,A8o,A7o,KTo,K9o,QTo,JTo,T9o"
        ),
        "SB": (
            "44-22,A9s-A2s,K9s-K4s,Q9s-Q5s,J9s-J6s,T8s,T7s,96s,85s,"
            "75s,64s,54s,A7o-A2o,K9o,K8o,Q9o,Q8o,J9o,T9o,98o"
        ),
    },
}

# Hero position -> opener group -> 3-betting range.
THREE_BET_VS_OPEN: dict[str, dict[str, str]] = {
    "MP": {
        "EP": "QQ+,AKs,AKo",
    },
    "CO": {
        "EP": "QQ+,AKs,AKo,AQs",
        "CO": "TT+,AQs+,AKo",
    },
    "BTN": {
        "EP": "QQ+,AKs,AKo,AQs",
        "CO": "TT+,AQs+,AKo,A5s,A4s",
    },
    "SB": {
        "EP": "QQ+,AKs,AKo",
        "CO": "TT+,AQs+,AKo",
        "BTN": "77+,A9s+,KTs+,QTs+,JTs,ATo+,KQo",
    },
    "BB": {
        "EP": "QQ+,AKs,AKo",
        "CO": "TT+,AQs+,AKo",
        "BTN": "77+,A9s+,KTs+,QTs+,JTs,ATo+,KQo",
        "SB": "55+,A2s+,K9s+,Q9s+,J9s+,T8s+,98s,A8o+,KTo+,QTo+,JTo",
    },
}

_TABLES = {"call": CALL_VS_OPEN, "three_bet": THREE_BET_VS_OPEN}


@dataclass(frozen=True)
class PreflopChart:
    """One preflop chart with its size in combos."""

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
            return f"{self.position} · {SITUATION_NAMES['open']}"
        return (
            f"{self.position} · {SITUATION_NAMES[self.situation]} "
            f"(obre {self.opener})"
        )


def _check_position(position: str, label: str = "position") -> None:
    if position not in POSITIONS:
        raise ValueError(
            f"unknown {label} {position!r}: expected one of {', '.join(POSITIONS)}"
        )


def open_range(position: str) -> str:
    """Range the hero opens with when everyone folded before them."""
    _check_position(position)
    return OPEN_RANGES[position]


def openers_for(position: str) -> list[str]:
    """Positions that can open before ``position`` acts."""
    _check_position(position)
    index = _POSITION_INDEX[position]
    return list(POSITIONS[:index])


def situations_for(position: str) -> list[str]:
    """Situations with a chart for ``position``."""
    _check_position(position)
    if position == "UTG":
        return ["open"]
    if position == "BB":
        return ["call", "three_bet"]
    return list(SITUATIONS)


def vs_open_range(hero: str, opener: str, *, situation: str = "call") -> str:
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
    group = _OPENER_GROUP[opener]
    try:
        return _TABLES[situation][hero][group]
    except KeyError as error:  # pragma: no cover - defensive
        raise ValueError(
            f"no {situation} chart for {hero} against {opener}"
        ) from error


def preflop_chart(
    position: str,
    situation: str = "open",
    opener: str | None = None,
) -> PreflopChart:
    """Build one :class:`PreflopChart`."""
    _check_position(position)
    if situation not in SITUATIONS:
        raise ValueError(
            f"unknown situation {situation!r}: expected one of "
            f"{', '.join(SITUATIONS)}"
        )

    if situation == "open":
        if opener is not None:
            raise ValueError("an open chart does not take an opener")
        text = open_range(position)
    else:
        if opener is None:
            raise ValueError(f"a {situation} chart needs an opener")
        text = vs_open_range(position, opener, situation=situation)

    combos = count_combos(text) if text.strip() else 0
    classes = len(range_classes(text)) if text.strip() else 0
    return PreflopChart(
        position=position,
        situation=situation,
        opener=opener if situation != "open" else None,
        range_text=text,
        combos=combos,
        classes=classes,
        percent=combos / 1326,
    )
