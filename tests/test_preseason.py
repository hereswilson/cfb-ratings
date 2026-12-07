"""Preseason corrections (round 2a): inputs, design, fitting, and the hook in History."""

import json

import numpy as np
import pytest

from cfbratings import preseason
from cfbratings.backtest import walk_forward
from cfbratings.games import FBS, FCS
from cfbratings.model import History, Params, Ratings, Season, StartingPoint, adjusted
from tests.helpers import DIVISIONS, STRENGTHS, league


def _write(folder, name, rows):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(json.dumps(rows), encoding="utf-8")


def test_load_inputs(tmp_path):
    _write(
        tmp_path / "teams", "all.json", [{"school": "Alpha", "id": 1}, {"school": "Beta", "id": 2}]
    )
    _write(
        tmp_path / "returning",
        "2024.json",
        [{"team": "Alpha", "percentPPA": 0.6, "usage": 0.5, "percentPassingPPA": 0.9}],
    )
    _write(tmp_path / "talent", "2024.json", [{"team": "Beta", "talent": 700.0}])
    for year, points in ((2021, 200.0), (2022, 220.0), (2024, 260.0)):
        _write(tmp_path / "recruiting", f"{year}.json", [{"team": "Alpha", "points": points}])
    inputs = preseason.load_inputs(tmp_path, [2024])[2024]
    assert inputs["1"] == {
        "returning": 0.6,
        "usage": 0.5,
        "returning_passing": 0.9,
        "recruiting": pytest.approx(680 / 3),
    }
    assert inputs["2"] == {"talent": 700.0}


def _ratings(values, divisions):
    return Ratings(
        season=2024,
        through_period=None,
        rating=dict(values),
        offense={t: v / 2 for t, v in values.items()},
        defense={t: v / 2 for t, v in values.items()},
        home_field=2.5,
        divisions=dict(divisions),
        games_used=dict.fromkeys(values, 12),
    )


def _fbs_league(n=12):
    teams = [f"T{i}" for i in range(n)]
    divisions = dict.fromkeys(teams, FBS) | {"F": FCS}
    values = {t: float(i - n / 2) for i, t in enumerate(teams)} | {"F": -30.0}
    start = StartingPoint(
        dict(values), {t: v / 2 for t, v in values.items()}, {t: v / 2 for t, v in values.items()}
    )
    return teams, divisions, _ratings(values, divisions), start


def test_design_centers_and_skips_fcs():
    teams, divisions, previous, start = _fbs_league()
    inputs = {t: {"returning": 0.1 * i, "talent": 500.0 + 10 * i} for i, t in enumerate(teams)}
    rows, x = preseason.design(
        ("returning", "talent", "returning_x_rating"), inputs, start, previous, divisions
    )
    assert rows == sorted(teams)  # FCS team left out
    assert np.allclose(x.mean(axis=0)[:2], 0)
    assert np.isclose(x[:, 1].std(), 1.0)


def test_projection_recovers_a_planted_effect_and_keeps_fbs_average():
    teams, divisions, previous, start = _fbs_league(30)
    rng = np.random.default_rng(3)
    names = ("returning",)
    inputs, starts, finals, prev, divs = {}, {}, {}, {}, {}
    for season in range(2014, 2020):
        share = {t: float(rng.uniform(0.2, 0.9)) for t in teams}
        inputs[season] = {t: {"returning": share[t]} for t in teams}
        final = {t: start.rating[t] + 10 * (share[t] - 0.55) + rng.normal(0, 0.5) for t in teams}
        starts[season], prev[season], divs[season] = start, previous, divisions
        finals[season] = _ratings(final | {"F": -30.0}, divisions)
    rows = preseason.training_rows(names, inputs, starts, finals, prev, divs)
    projection = preseason.leave_one_out(names, inputs, rows, list(range(2014, 2020)))
    assert projection.default[0] == pytest.approx(10, abs=0.5)
    correction = projection(2016, start, previous, divisions)
    assert set(correction) == set(teams)
    assert sum(correction.values()) == pytest.approx(0, abs=1e-9)


def test_adjusted_splits_between_offense_and_defense():
    start = StartingPoint({"A": 1.0}, {"A": 0.5}, {"A": 0.5})
    moved = adjusted(start, {"A": 4.0})
    assert (moved.rating["A"], moved.offense["A"], moved.defense["A"]) == (5.0, 2.5, 2.5)


def test_history_applies_the_adjustment():
    games = league(STRENGTHS, noise=8.0)
    seasons = {2025: Season(games=games, divisions=DIVISIONS)}
    calls = []

    def adjust(season, start, previous, divisions):
        calls.append(season)
        return {"A": 3.0}

    plain = History(seasons, Params(), units=False).start(2025)
    moved = History(seasons, Params(), units=False, adjust=adjust).start(2025)
    assert moved.rating["A"] == pytest.approx(plain.rating["A"] + 3.0)
    assert calls == [2025]
    assert len(walk_forward(seasons, Params(), 2025, 2025, adjust=adjust)) == len(
        walk_forward(seasons, Params(), 2025, 2025)
    )


def test_fcs_prior_weight_applies_to_fcs_teams_only():
    from cfbratings.model import _prior_weights

    params = Params(prior_weight=4.0, fcs_prior_weight=2.5)
    assert _prior_weights(["A", "F"], {"A": FBS, "F": FCS}, params) == {"A": 4.0, "F": 2.5}
    same = Params(prior_weight=4.0, fcs_prior_weight=0.0)
    assert _prior_weights(["A", "F"], {"A": FBS, "F": FCS}, same) == {"A": 4.0, "F": 4.0}


def test_portal_points_skip_late_and_withdrawn_entries():
    ids = {"Alpha": "1", "Beta": "2"}
    rows = [
        {"origin": "Alpha", "destination": "Beta", "stars": 4, "transferDate": "2024-01-03T00:00Z"},
        {"origin": "Beta", "destination": None, "stars": None, "transferDate": "2024-04-20T00:00Z"},
        {"origin": "Alpha", "destination": "Beta", "stars": 5, "transferDate": "2024-09-30T00:00Z"},
        {"origin": "Alpha", "destination": "Beta", "stars": 3, "eligibility": "Withdrawn"},
    ]
    moves = preseason._portal(rows, ids, 2024)
    assert moves["1"] == {"portal_in": 0.0, "portal_out": 2.0, "portal_net": -2.0}
    assert moves["2"] == {"portal_in": 2.0, "portal_out": 0.25, "portal_net": 1.75}


def test_stacked_adds_the_second_correction_on_top():
    _, divisions, previous, start = _fbs_league(4)

    class Fixed:
        def __init__(self, values):
            self.values = values
            self.seen = None

        def __call__(self, season, start, previous, divisions):
            self.seen = dict(start.rating)
            return dict(self.values)

    one, two = Fixed({"T0": 1.0, "T1": -1.0}), Fixed({"T0": 0.5, "T2": 2.0})
    total = preseason.Stacked(one, two)(2024, start, previous, divisions)
    assert total == {"T0": 1.5, "T1": -1.0, "T2": 2.0}
    assert two.seen["T0"] == pytest.approx(start.rating["T0"] + 1.0)  # sees the first correction
