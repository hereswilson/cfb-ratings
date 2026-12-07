from cfbratings import report
from cfbratings.games import FBS, FCS, Team
from cfbratings.model import Params, fit, starting_point
from tests.helpers import DIVISIONS, STRENGTHS, league, make_game


def test_records_count_every_finished_game_before_the_cutoff():
    games = [
        make_game("1", "A", "B", 30, 20, week=1),
        make_game("2", "B", "A", 30, 20, week=2),
        make_game("3", "A", "C", 30, 20, week=3),
        make_game("4", "A", "C", None, None, week=4),
    ]
    assert report.records(games, None) == {"A": (2, 1), "B": (1, 1), "C": (0, 1)}
    assert report.records(games, 3) == {"A": (1, 1), "B": (1, 1)}


def test_table_ranks_within_division_and_tracks_movement():
    games = league(STRENGTHS, noise=4.0)
    start = starting_point(None, DIVISIONS, Params())
    before = fit(games, DIVISIONS, start, Params(), season=2025, through_period=6)
    after = fit(games, DIVISIONS, start, Params(), season=2025)
    teams = {t: Team(t, f"Team {t}", t, "", d) for t, d in DIVISIONS.items()}
    rows = report.table(after, before, teams, report.records(games, None))
    fbs = [r for r in rows if r["division"] == FBS]
    fcs = [r for r in rows if r["division"] == FCS]
    assert [r["team"] for r in fbs] == ["Team A", "Team B", "Team C", "Team D", "Team E"]
    assert [r["rank"] for r in fcs] == [1, 2]
    assert all(isinstance(r["change"], float) for r in rows)

    text = report.markdown(rows, FBS, "Test", top=3)
    assert "Team C" in text and "Team D" not in text  # top 3 only
