"""The experiment switches in Params and the paired comparison harness."""

from dataclasses import replace

import pytest

from cfbratings import backtest
from cfbratings.backtest import Prediction
from cfbratings.games import FBS, FCS
from cfbratings.model import (
    Params,
    Ratings,
    _targets,
    fit,
    game_weights,
    starting_point,
)
from tests.helpers import DIVISIONS, STRENGTHS, league, make_game


def test_switches_default_to_off():
    games = league(STRENGTHS, noise=8.0)
    start = starting_point(None, DIVISIONS, Params())
    plain = fit(games, DIVISIONS, start, Params(), season=2025)
    explicit = replace(Params(), recency_halflife=0.0, postseason_weight=1.0, units_blend=0.0)
    assert fit(games, DIVISIONS, start, explicit, season=2025).rating == plain.rating


def test_recency_and_postseason_weights():
    games = [
        make_game("1", "A", "B", 20, 10, week=1),
        make_game("2", "A", "B", 20, 10, week=3),
        make_game("3", "A", "B", 20, 10, week=1, season_type=3),
    ]
    params = replace(Params(), recency_halflife=2.0, postseason_weight=0.5)
    weights = game_weights(games, None, params)
    # Reference is one week after the latest game (postseason sits at position 21).
    assert weights[0] == pytest.approx(0.5 ** ((22 - 1) / 2))
    assert weights[1] == pytest.approx(0.5 ** ((22 - 3) / 2))
    assert weights[2] == pytest.approx(0.5 * 0.5 ** (1 / 2))
    assert list(game_weights(games, None, Params())) == [1.0, 1.0, 1.0]


def test_margin_handling():
    divisions = {"A": FBS, "B": FBS, "C": FCS}
    games = [make_game("1", "A", "B", 70, 0), make_game("2", "A", "C", 70, 0)]
    assert list(_targets(games, divisions, Params())) == [45.0, 45.0]
    uncapped = replace(Params(), cap_cross_division=False)
    assert list(_targets(games, divisions, uncapped)) == [45.0, 70.0]
    soft = _targets(games[:1], divisions, replace(Params(), soft_margin=28.0, margin_cap=99.0))
    assert 28.0 < soft[0] < 70.0


def _ratings(values):
    teams = list(values)
    return Ratings(
        season=2024,
        through_period=None,
        rating=values,
        offense={t: v / 2 for t, v in values.items()},
        defense={t: v / 2 for t, v in values.items()},
        home_field=2.5,
        divisions=dict.fromkeys(teams, FBS),
        games_used=dict.fromkeys(teams, 12),
    )


def test_two_year_blend_mixes_seasons_before_regressing():
    last, before = _ratings({"A": 10.0}), _ratings({"A": 20.0})
    params = replace(Params(), carryover=1.0, two_year_blend=0.25)
    start = starting_point(last, {"A": FBS}, params, before_previous=before)
    assert start.rating["A"] == pytest.approx(12.5)
    assert starting_point(last, {"A": FBS}, replace(params, two_year_blend=0)).rating["A"] == 10


def test_units_blend_replaces_rating_with_offense_plus_defense():
    games = league(STRENGTHS, noise=8.0)
    start = starting_point(None, DIVISIONS, Params())
    full = fit(games, DIVISIONS, start, replace(Params(), units_blend=1.0), season=2025)
    for team in STRENGTHS:
        assert full.rating[team] == pytest.approx(full.offense[team] + full.defense[team])


def test_compare_pairs_the_same_games():
    base = [
        Prediction(2024, 1, "FBS-FBS", 3.0, 10, "a"),
        Prediction(2025, 1, "FBS-FBS", 0.0, -7, "b"),
    ]
    better = [
        Prediction(2024, 1, "FBS-FBS", 7.0, 10, "a"),
        Prediction(2025, 1, "FBS-FBS", -5.0, -7, "b"),
    ]
    result = backtest.compare(base, better)
    assert result.delta == pytest.approx(((3 - 7) + (2 - 7)) / 2)
    assert result.seasons_better == 2 and result.seasons == 2
    with pytest.raises(ValueError):
        backtest.compare(base, better[:1])


def test_adoption_rule():
    def comparison(delta, se=0.01, better=7):
        return backtest.Comparison(1000, 12.5, 12.5 + delta, delta, se, better, 9)

    assert backtest.adoption(comparison(-0.03), comparison(-0.01))
    assert not backtest.adoption(comparison(-0.015), comparison(-0.01))  # under 2 std errors
    assert not backtest.adoption(comparison(-0.03, better=5), comparison(-0.01))  # 5 of 9
    assert not backtest.adoption(comparison(-0.03), comparison(+0.01))  # holdout worse
