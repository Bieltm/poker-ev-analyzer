from __future__ import annotations

import json

import pytest

from poker_ev.scenarios import (
    Scenario,
    delete_scenario,
    list_scenarios,
    load_scenario,
    save_scenario,
)


def make_scenario(**overrides: object) -> Scenario:
    data: dict[str, object] = {
        "name": "AA al flop sec",
        "hero": "AhAd",
        "board": "Qh7c2d",
        "villain_range": "QQ+,AKs",
        "pot": 100.0,
        "to_call": 50.0,
        "stack": 300.0,
        "iterations": 20_000,
        "seed": 7,
    }
    data.update(overrides)
    return Scenario(**data)  # type: ignore[arg-type]


def test_roundtrip(tmp_path) -> None:
    scenario = make_scenario()
    path = save_scenario(scenario, tmp_path)
    assert path.exists()
    assert path.suffix == ".json"

    loaded = load_scenario("AA al flop sec", tmp_path)
    assert loaded.name == scenario.name
    assert loaded.hero == "AhAd"
    assert loaded.board == "Qh7c2d"
    assert loaded.villain_range == "QQ+,AKs"
    assert loaded.pot == pytest.approx(100.0)
    assert loaded.to_call == pytest.approx(50.0)
    assert loaded.iterations == 20_000
    assert loaded.seed == 7


def test_file_contains_a_version(tmp_path) -> None:
    path = save_scenario(make_scenario(), tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["version"] == 1
    assert data["created_at"]


def test_list_sorts_and_delete(tmp_path) -> None:
    save_scenario(make_scenario(name="B escenari"), tmp_path)
    save_scenario(make_scenario(name="A escenari"), tmp_path)
    assert [item.name for item in list_scenarios(tmp_path)] == [
        "A escenari",
        "B escenari",
    ]

    assert delete_scenario("A escenari", tmp_path) is True
    assert delete_scenario("A escenari", tmp_path) is False
    assert [item.name for item in list_scenarios(tmp_path)] == ["B escenari"]


def test_no_overwrite_without_permission(tmp_path) -> None:
    save_scenario(make_scenario(), tmp_path)
    with pytest.raises(FileExistsError):
        save_scenario(make_scenario(), tmp_path, overwrite=False)
    save_scenario(make_scenario(pot=200.0), tmp_path)
    assert load_scenario("AA al flop sec", tmp_path).pot == pytest.approx(200.0)


def test_broken_files_are_ignored(tmp_path) -> None:
    (tmp_path / "broken.json").write_text("{not json", encoding="utf-8")
    save_scenario(make_scenario(), tmp_path)
    assert len(list_scenarios(tmp_path)) == 1


def test_missing_scenario(tmp_path) -> None:
    with pytest.raises(ValueError):
        load_scenario("no existeix", tmp_path)


def test_invalid_scenarios_are_rejected() -> None:
    with pytest.raises(ValueError):
        make_scenario(name="   ")
    with pytest.raises(ValueError):
        make_scenario(pot=0.0)
    with pytest.raises(ValueError):
        make_scenario(to_call=-1.0)
    with pytest.raises(ValueError):
        make_scenario(board="Qh7c2d9s3h2c")
    with pytest.raises(ValueError):
        make_scenario(board="Ah7c2d")
    with pytest.raises(ValueError):
        make_scenario(villain_range="ZZ")
    with pytest.raises(ValueError):
        make_scenario(raise_to=10.0)


def test_unknown_fields_are_ignored(tmp_path) -> None:
    path = save_scenario(make_scenario(), tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["future_field"] = "whatever"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert load_scenario(path.name, tmp_path).name == "AA al flop sec"
