from collections import Counter

from cfbratings.games import (
    FBS,
    FCS,
    OTHER,
    Team,
    divisions_from_fbs_feed,
    divisions_from_groups,
    read_games,
    read_overrides,
    read_teams,
    write_games,
    write_teams,
)
from tests.helpers import make_game


def test_games_round_trip(tmp_path):
    games = [
        make_game("1", "A", "B", 31, 24, week=2),
        make_game("2", "C", "D", None, None, week=3, neutral=True),
        make_game("3", "A", "C", 10, 7, week=1, season_type=3),
    ]
    path = tmp_path / "games.csv"
    write_games(path, games)
    loaded = read_games(path)
    assert sorted(loaded, key=lambda g: g.game_id) == sorted(games, key=lambda g: g.game_id)
    # Sorted by position in the season: postseason after the regular season.
    assert [g.game_id for g in loaded] == ["1", "2", "3"]


def test_teams_round_trip(tmp_path):
    teams = [Team("1", "Alpha", "ALP", "5", FBS, "112233"), Team("2", "Beta", "BET", "", FCS)]
    path = tmp_path / "teams.csv"
    write_teams(path, teams)
    assert read_teams(path) == {t.team_id: t for t in teams}


def test_overrides(tmp_path):
    path = tmp_path / "overrides.csv"
    path.write_text("team_id,division,note\n2449,FCS,checked\n\n", encoding="utf-8")
    assert read_overrides(path) == {"2449": "FCS"}
    assert read_overrides(tmp_path / "missing.csv") == {}


def test_divisions_from_groups():
    appearances = {
        "fbs": Counter({"80": 12, "81": 1}),  # one FCS opponent
        "fcs": Counter({"80": 1, "81": 11}),  # one FBS opponent
        "d2": Counter({"81": 1}),  # visited an FCS team once
    }
    labels = divisions_from_groups(appearances, fbs_group="80", fcs_group="81")
    assert labels == {"fbs": FBS, "fcs": FCS, "d2": OTHER}


def test_divisions_from_fbs_feed():
    games = []
    # Eight FBS teams play each other every week; FCS teams appear once or three times.
    fbs = [f"F{i}" for i in range(8)]
    for week in range(1, 11):
        for i in range(0, 8, 2):
            a, b = fbs[(i + week) % 8], fbs[(i + week + 1) % 8]
            games.append(make_game(f"{week}-{i}", a, b, 30, 20, week=week))
    games.append(make_game("x1", "F0", "S1", 50, 3))
    games += [make_game(f"x{k}", f"F{k}", "S3", 40, 10) for k in range(2, 5)]
    games.append(make_game("x9", "F1", "OLD", 40, 10))  # dropped from FBS last year
    labels = divisions_from_fbs_feed(games, previous_fbs=["OLD"])
    assert {t for t, d in labels.items() if d == FBS} == set(fbs)
    assert labels["S1"] == labels["S3"] == labels["OLD"] == FCS


def test_short_season_keeps_last_years_fbs_teams():
    games = [make_game(f"{w}", "A", "B", 20, 10, week=w) for w in range(1, 13)]
    games += [make_game(f"c{w}", "C", "D", 20, 10, week=w) for w in range(1, 4)]  # 3 games
    labels = divisions_from_fbs_feed(games, previous_fbs=["C", "D"])
    assert labels["C"] == labels["D"] == FBS
