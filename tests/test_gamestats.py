"""Round 3 inputs: turnover-luck margins, efficiency margins and blends, target overrides."""

import json

import numpy as np
import pytest

from cfbratings import gamestats
from cfbratings.games import FBS
from cfbratings.model import Params, Season, StartingPoint, fit
from tests.helpers import make_game

HEADER = "fumblesLost,interceptions,turnovers,team_id,home_away,game_id,season\n"


def test_load_turnovers_needs_both_sides(tmp_path):
    (tmp_path / "team_box_2024.csv").write_text(
        HEADER + "2,1,3,10,home,g1,2024\n0,0,0,20,away,g1,2024\n1,0,1,30,home,g2,2024\n",
        encoding="utf-8",
    )
    assert gamestats.load_turnovers(tmp_path, 2024) == {"g1": {"home": (2, 1), "away": (0, 0)}}


def _season(games):
    return {2024: Season(games=games, divisions={"A": FBS, "B": FBS})}


def test_turnover_targets_remove_luck_from_the_margin():
    game = make_game("g1", "A", "B", 24, 21, season=2024)
    inputs = gamestats.Inputs(
        turnovers={2024: {"g1": {"home": (0, 1), "away": (2, 0)}}}, efficiency={}
    )
    fumbles = gamestats.turnover_targets(
        _season([game]), inputs, Params(), k=3, interceptions=False
    )
    assert fumbles[2024]["g1"] == pytest.approx(3 - 3 * 2)  # home recovered two fumbles
    everything = gamestats.turnover_targets(
        _season([game]), inputs, Params(), k=3, interceptions=True
    )
    assert everything[2024]["g1"] == pytest.approx(3 - 3 * (2 - 1))


def test_load_efficiency_and_blend(tmp_path):
    (tmp_path / "teams").mkdir()
    (tmp_path / "teams" / "all.json").write_text(
        json.dumps([{"school": "Alpha", "id": "A"}, {"school": "Beta", "id": "B"}])
    )
    for folder, rows in {
        "advanced": [
            {"gameId": 1, "team": "Alpha", "offense": {"totalPPA": 20.0, "successRate": 0.5}},
            {"gameId": 1, "team": "Beta", "offense": {"totalPPA": 5.0, "successRate": 0.4}},
        ],
        "havoc": [
            {"gameId": 1, "team": "Alpha", "defense": {"havocRate": 0.2}},
            {"gameId": 1, "team": "Beta", "defense": {"havocRate": 0.1}},
        ],
    }.items():
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "2024.json").write_text(json.dumps(rows))
    stats = gamestats.load_efficiency(tmp_path, 2024, gamestats.team_ids(tmp_path))
    game = make_game("1", "A", "B", 30, 10, season=2024)
    assert gamestats.stat_margin(game, stats, "epa") == pytest.approx(15.0)
    assert gamestats.stat_margin(game, stats, "havoc") == pytest.approx(0.1)
    assert gamestats.stat_margin(game, stats, "epa_all") is None

    inputs = gamestats.Inputs(turnovers={}, efficiency={2024: stats})
    targets = gamestats.blend_targets(
        _season([game]), inputs, Params(), names=("epa",), scale=np.array([2.0]), weight=0.25
    )
    assert targets[2024]["1"] == pytest.approx(0.75 * 20 + 0.25 * 30)


def test_efficiency_scale_recovers_a_known_slope():
    games, stats = [], {}
    rng = np.random.default_rng(0)
    for i in range(200):
        epa = float(rng.normal(0, 10))
        home = round(30 + 1.5 * epa / 2)
        away = round(30 - 1.5 * epa / 2)
        if home == away:
            home += 1
        games.append(make_game(str(i), "A", "B", home, away, season=2024))
        stats[str(i)] = {"A": {"epa": epa / 2}, "B": {"epa": -epa / 2}}
    inputs = gamestats.Inputs(turnovers={}, efficiency={2024: stats})
    scale = gamestats.efficiency_scale(_season(games), inputs, ("epa",), [2024])
    assert scale[0] == pytest.approx(1.5, abs=0.05)


def test_fit_uses_target_overrides():
    games = [make_game("g1", "A", "B", 40, 0), make_game("g2", "B", "A", 10, 7, week=2)]
    divisions = {"A": FBS, "B": FBS}
    start = StartingPoint({"A": 0.0, "B": 0.0}, {"A": 0.0, "B": 0.0}, {"A": 0.0, "B": 0.0})
    params = Params(prior_weight=1e-6, home_field_weight=1e6, home_field_prior=0.0)
    plain = fit(games, divisions, start, params, season=2025, units=False)
    changed = fit(games, divisions, start, params, season=2025, units=False, targets={"g1": 10.0})
    gap = lambda r: r.rating["A"] - r.rating["B"]  # noqa: E731
    assert gap(plain) == pytest.approx((40 + -3) / 2, abs=1e-3)
    assert gap(changed) == pytest.approx((10 + -3) / 2, abs=1e-3)
