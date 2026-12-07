from dataclasses import replace

import pytest

from cfbratings import backtest
from cfbratings.model import Params, Season
from tests.helpers import DIVISIONS, STRENGTHS, league


def seasons():
    return {
        2024: Season(league(STRENGTHS, season=2024, noise=6.0, seed=3), DIVISIONS),
        2025: Season(league(STRENGTHS, season=2025, noise=6.0, seed=4), DIVISIONS),
    }


def test_walk_forward_only_uses_earlier_games():
    rows = backtest.walk_forward(seasons(), Params(), 2025, 2025)
    assert len(rows) == len(seasons()[2025].games)
    # Week 1 predictions come from last season alone, so they must differ from a fit
    # that has seen week 1: check that they equal the preseason prediction.
    from cfbratings.model import History

    preseason = History(seasons(), Params(), units=False).at(2025, 1)
    week1 = [r for r in rows if r.period == 1]
    games = [g for g in seasons()[2025].games if g.week == 1]
    for row, game in zip(week1, games, strict=True):
        assert row.predicted == pytest.approx(
            preseason.predict(game.home_id, game.away_id, neutral=game.neutral)
        )


def test_summary_and_matchups():
    rows = backtest.walk_forward(seasons(), Params(), 2025, 2025)
    groups = backtest.breakdown(rows)
    assert {"all", "FBS-FBS", "FBS-FCS", "FCS-FCS"} <= set(groups)
    assert groups["all"]["games"] == len(rows)
    assert groups["all"]["mae"] < 10  # strong signal, modest noise
    assert 0.5 < groups["all"]["winner_pct"] <= 1.0


def test_search_ranks_settings():
    grid = {"prior_weight": [1.0, 50.0]}
    results = backtest.search(seasons(), replace(Params(), carryover=0.0), 2025, 2025, grid)
    # With no carry-over, a heavy pull toward the average should predict worse.
    assert results[0][1].prior_weight == 1.0
    assert results[0][0] < results[1][0]
