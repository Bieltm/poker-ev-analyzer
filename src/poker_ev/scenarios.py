"""Save and load study scenarios.

A scenario is everything needed to reproduce one decision: cards, board,
villain range, pot sizes and the calculation settings. Each scenario is stored
as a small JSON file (one per scenario) so it is easy to read, edit, copy or
keep out of version control.

By default files go to ``scenarios/`` at the project root. Use
``directory=...`` (or the ``POKER_EV_SCENARIOS`` environment variable) to point
somewhere else.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path

from .cards import parse_cards
from .ranges import parse_range

SCENARIO_VERSION = 1
ENV_DIRECTORY = "POKER_EV_SCENARIOS"
_PROJECT_ROOT = Path(__file__).resolve().parents[2]


def default_directory() -> Path:
    """Directory where scenarios are stored by default."""
    override = os.environ.get(ENV_DIRECTORY)
    if override:
        return Path(override)
    root = _PROJECT_ROOT
    if not (root / "app").is_dir():
        root = Path.cwd()
    return root / "scenarios"


def _slug(name: str) -> str:
    normalised = unicodedata.normalize("NFKD", name.strip())
    ascii_name = normalised.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    return slug or "escenari"


def _as_float(value: object, label: str, *, optional: bool = False) -> float | None:
    if value is None and optional:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a number, got {value!r}")
    return float(value)


@dataclass(frozen=True)
class Scenario:
    """One reproducible decision spot."""

    name: str
    hero: str
    board: str = ""
    villain_range: str = ""
    pot: float = 100.0
    to_call: float = 0.0
    stack: float | None = None
    raise_to: float | None = None
    iterations: int | None = None
    seed: int = 7
    notes: str = ""
    created_at: str = field(default="")

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("the scenario name cannot be empty")
        if not isinstance(self.hero, str):
            raise ValueError("hero must be a card string such as 'AhKh'")
        if len(self.hero.strip()) == 0:
            raise ValueError("hero is required")

        hero = parse_cards(self.hero)
        if len(hero) != 2:
            raise ValueError("hero must have exactly two cards")
        board = parse_cards(self.board) if self.board.strip() else []
        if len(board) not in (0, 3, 4, 5):
            raise ValueError("the board must have 0, 3, 4 or 5 cards")
        if len(set(hero) | set(board)) != len(hero) + len(board):
            raise ValueError("the same card appears more than once")

        if self.pot <= 0:
            raise ValueError("pot must be positive")
        if self.to_call < 0:
            raise ValueError("to_call must be non-negative")
        if self.stack is not None and self.stack < 0:
            raise ValueError("stack must be non-negative")
        if self.raise_to is not None and self.raise_to <= self.to_call:
            raise ValueError("raise_to must be larger than to_call")
        if self.iterations is not None and self.iterations <= 0:
            raise ValueError("iterations must be positive")
        if self.villain_range.strip():
            parse_range(self.villain_range, dead=hero + board)

    def to_dict(self) -> dict[str, object]:
        return {
            "version": SCENARIO_VERSION,
            "name": self.name,
            "hero": self.hero,
            "board": self.board,
            "villain_range": self.villain_range,
            "pot": self.pot,
            "to_call": self.to_call,
            "stack": self.stack,
            "raise_to": self.raise_to,
            "iterations": self.iterations,
            "seed": self.seed,
            "notes": self.notes,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> "Scenario":
        if not isinstance(data, Mapping):
            raise ValueError("a scenario must be a JSON object")

        name = data.get("name")
        hero = data.get("hero")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("the scenario is missing its name")
        if not isinstance(hero, str) or not hero.strip():
            raise ValueError("the scenario is missing the hero cards")

        board = data.get("board") or ""
        villain_range = data.get("villain_range") or ""
        notes = data.get("notes") or ""
        if not isinstance(board, str) or not isinstance(villain_range, str):
            raise ValueError("board and villain_range must be strings")
        if not isinstance(notes, str):
            raise ValueError("notes must be a string")

        iterations = data.get("iterations")
        if iterations is not None:
            if isinstance(iterations, bool) or not isinstance(iterations, int):
                raise ValueError("iterations must be an integer")
        raise_to = _as_float(data.get("raise_to"), "raise_to", optional=True)
        stack = _as_float(data.get("stack"), "stack", optional=True)
        seed = data.get("seed", 7)
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise ValueError("seed must be an integer")

        parsed = cls(
            name=name.strip(),
            hero=hero,
            board=board,
            villain_range=villain_range,
            pot=_as_float(data.get("pot", 100.0), "pot") or 0.0,
            to_call=_as_float(data.get("to_call", 0.0), "to_call") or 0.0,
            stack=stack,
            raise_to=raise_to,
            iterations=iterations,
            seed=seed,
            notes=notes,
            created_at=str(data.get("created_at") or ""),
        )
        return parsed


def _directory(directory: str | Path | None) -> Path:
    return Path(directory) if directory is not None else default_directory()


def scenario_path(
    name: str, directory: str | Path | None = None
) -> Path:
    """Path of the JSON file for ``name``."""
    target = Path(name)
    if target.suffix.lower() == ".json":
        return target if target.is_absolute() else _directory(directory) / target
    return _directory(directory) / f"{_slug(name)}.json"


def save_scenario(
    scenario: Scenario,
    directory: str | Path | None = None,
    *,
    overwrite: bool = True,
) -> Path:
    """Write ``scenario`` to disk and return the path."""
    if not scenario.created_at:
        scenario = replace(
            scenario,
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
    path = scenario_path(scenario.name, directory)
    if path.exists() and not overwrite:
        raise FileExistsError(f"the scenario {scenario.name!r} already exists")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(scenario.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path


def load_scenario(
    name: str, directory: str | Path | None = None
) -> Scenario:
    """Read one scenario from disk."""
    path = scenario_path(name, directory)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ValueError(f"the scenario {name!r} does not exist") from error
    return Scenario.from_dict(data)


def list_scenarios(directory: str | Path | None = None) -> list[Scenario]:
    """Load every valid scenario in ``directory``.

    Broken files are ignored on purpose: a single bad JSON file should not
    break the whole list in the app.
    """
    folder = _directory(directory)
    if not folder.is_dir():
        return []
    scenarios: list[Scenario] = []
    for path in sorted(folder.glob("*.json")):
        try:
            scenarios.append(load_scenario(path.name, folder))
        except (ValueError, OSError):
            continue
    return sorted(scenarios, key=lambda scenario: scenario.name.lower())


def delete_scenario(
    name: str, directory: str | Path | None = None
) -> bool:
    """Delete a scenario file. Returns whether it existed."""
    path = scenario_path(name, directory)
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    return True
