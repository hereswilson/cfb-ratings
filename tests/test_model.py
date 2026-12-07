import math
import statistics
from dataclasses import replace

import pytest

from cfbratings.games import FBS, FCS
from cfbratings.model import History, Params, Season, fit, starting_point, win_probability
from tests.helpers import DIVISIONS, STRENGTHS, league, make_game

# Nearly no pull toward the starting point and no cap: the fit should recover the truth.
LOOSE = replace(
    Params(), prior_weight=1e-6, fcs_prior_weight=1e-6, margin_cap=99.0, home_field_weight=1e-6
)


def fbs_relative(strengths):
    mean = statistics.fmean(v for t, v in strengths.items() if DIVISIONS[t] == FBS)
    return {t: v - mean for t, v in strengths.items()}


def test_recovers_known_ratings_and_home_field():
    games = league(STRENGTHS, home_field=3.0)
    start = starting_point(None, DIVISIONS, LOOSE)
    ratings = fit(games, DIVISIONS, start, LOOSE, season=2025)
    expected = fbs_relative(STRENGTHS)
    for team, value in expected.items():
        assert ratings.rating[team] == pytest.approx(value, abs=0.6)  # scores are rounded
    assert ratings.home_field == pytest.approx(3.0, abs=0.3)


def test_ratings_are_centered_on_the_fbs_average():
    games = league(STRENGTHS, noise=10.0)
    ratings = fit(
        games, DIVISIONS, starting_point(None, DIVISIONS, Params()), Params(), season=2025
    )
    fbs = [v for t, v in ratings.rating.items() if DIVISIONS[t] == FBS]
    assert statistics.fmean(fbs) == pytest.approx(0.0, abs=1e-9)
    assert statistics.fmean(ratings.offense[t] for t in ratings.rating if DIVISIONS[t] == FBS) == (
        pytest.approx(0.0, abs=1e-9)
    )


def test_prediction_matches_rating_gap_plus_home_field():
    games = league(STRENGTHS)
    ratings = fit(games, DIVISIONS, starting_point(None, DIVISIONS, LOOSE), LOOSE, season=2025)
    gap = ratings.rating["A"] - ratings.rating["C"]
    assert ratings.predict("A", "C", neutral=True) == pytest.approx(gap)
    assert ratings.predict("A", "C", neutral=False) == pytest.approx(gap + ratings.home_field)


def test_offense_and_defense_recover_scoring_split():
    # Team X scores 40 and allows 20 against everyone; Y and Z score/allow the average.
    divisions = {"X": FBS, "Y": FBS, "Z": FBS}
    games = [
        make_game("1", "X", "Y", 40, 20, neutral=True),
        make_game("2", "Y", "X", 20, 40, neutral=True),
        make_game("3", "X", "Z", 40, 20, neutral=True),
        make_game("4", "Z", "X", 20, 40, neutral=True),
        make_game("5", "Y", "Z", 27, 27, neutral=True),
    ]
    ratings = fit(games, divisions, starting_point(None, divisions, LOOSE), LOOSE, season=2025)
    assert ratings.offense["X"] > ratings.offense["Y"] + 5
    assert ratings.defense["X"] > ratings.defense["Y"] + 5
    assert ratings.offense["X"] + ratings.defense["X"] == pytest.approx(ratings.rating["X"], abs=1)


def test_margin_cap_limits_blowouts():
    divisions = {"A": FBS, "B": FBS}
    games = [make_game("1", "A", "B", 70, 0, neutral=True)]
    capped = replace(LOOSE, margin_cap=21.0)
    ratings = fit(games, divisions, starting_point(None, divisions, capped), capped, season=2025)
    assert ratings.rating["A"] - ratings.rating["B"] == pytest.approx(21.0, abs=0.01)


def test_team_without_games_keeps_its_starting_point():
    divisions = {**DIVISIONS, "H": FCS}
    games = league(STRENGTHS)
    ratings = fit(
        games, divisions, starting_point(None, divisions, Params()), Params(), season=2025
    )
    assert ratings.games_used["H"] == 0
    # H moves only with the shift that re-centers the FBS average at zero, which is small here.
    assert ratings.rating["H"] == pytest.approx(Params().fcs_mean, abs=1.5)


def test_games_after_the_cutoff_are_ignored():
    games = league(STRENGTHS)
    early = fit(
        games,
        DIVISIONS,
        starting_point(None, DIVISIONS, Params()),
        Params(),
        season=2025,
        through_period=4,
    )
    used = sum(early.games_used.values()) // 2
    assert used == sum(1 for g in games if g.week < 4)


def test_starting_point_carries_last_season_over():
    seasons = {
        2024: Season(league(STRENGTHS, season=2024), DIVISIONS),
        2025: Season([], DIVISIONS),
    }
    params = replace(Params(), carryover=0.5)
    history = History(seasons, params)
    last = history.final(2024)
    preseason = history.at(2025, None)
    for team in ("A", "E"):
        assert preseason.rating[team] == pytest.approx(0.5 * last.rating[team], abs=0.5)


def test_new_team_starts_at_its_division_average():
    start = starting_point(None, {"N": FCS, "M": FBS}, Params())
    assert start.rating == {"N": Params().fcs_mean, "M": 0.0}


def test_non_division_one_teams_are_not_rated():
    divisions = {"A": FBS, "B": FBS, "D2": "other"}
    games = [
        make_game("1", "A", "B", 30, 20),
        make_game("2", "A", "D2", 70, 0),
    ]
    ratings = fit(
        games, divisions, starting_point(None, divisions, Params()), Params(), season=2025
    )
    assert "D2" not in ratings.rating
    assert ratings.games_used["A"] == 1


def test_win_probability():
    assert win_probability(0.0, 16.0) == pytest.approx(0.5)
    assert win_probability(7.0, 16.0) + win_probability(-7.0, 16.0) == pytest.approx(1.0)
    assert win_probability(16.0, 16.0) == pytest.approx(0.5 * (1 + math.erf(1 / math.sqrt(2))))
