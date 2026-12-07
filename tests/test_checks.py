"""Data checks: season rules, source comparisons, corrections."""

from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

from cfbratings import checks
from cfbratings.games import FBS, FCS, OTHER, Team
from cfbratings.sources import ncaa
from tests.helpers import make_game


def _teams(**divisions):
    return {t: Team(t, f"{t} Team", t, "", d) for t, d in divisions.items()}


def _found(issues, check):
    return [i for i in issues if i.check == check]


def test_clean_season_has_no_issues():
    teams = _teams(A=FBS, B=FBS, C=FBS, D=FBS)
    games = [
        make_game("1", "A", "B", 24, 17, week=1),
        make_game("2", "C", "D", 31, 30, week=1),
        make_game("3", "A", "C", 10, 7, week=8),
    ]
    assert checks.check_season(games, teams) == []


def test_season_rules_catch_bad_rows():
    teams = _teams(A=FBS, B=FBS, C=FCS, D=FCS)
    games = [
        make_game("1", "A", "B", 24, 17, week=1),
        make_game("1", "A", "B", 24, 17, week=1),  # same ID twice
        make_game("1b", "A", "B", 24, 17, week=2),  # same game under a second ID
        make_game("2", "C", "D", 21, 21, week=10),  # tie
        make_game("3", "A", "C", 120, 0, week=20),  # impossible score
        make_game("4", "B", "D", 1, 0, week=25),  # forfeit
        make_game("5", "B", "X", 30, 3, week=28),  # unknown team
    ]
    issues = checks.check_season(games, teams)
    assert {i.check for i in issues} >= {
        "duplicate-id",
        "duplicate-game",
        "tie",
        "impossible-score",
        "one-point-score",
        "unknown-team",
    }
    assert all(i.severity == checks.ERROR for i in _found(issues, "tie"))


def test_rescheduled_copy_is_only_a_note():
    teams = _teams(A=FCS, B=FCS)
    postponed = make_game("1", "A", "B", None, None, week=5)
    played = make_game("2", "A", "B", 28, 19, week=6)
    issues = checks.check_season([postponed, played], teams)
    assert [(i.severity, i.check) for i in issues] == [(checks.NOTE, "rescheduled-copy")]


def test_two_finals_within_four_days_is_flagged():
    teams = _teams(A=FBS, B=FBS, C=FBS)
    games = [make_game("1", "A", "B", 20, 10, week=5), make_game("2", "C", "A", 14, 13, week=7)]
    assert _found(checks.check_season(games, teams), "two-games-in-4-days")


def test_game_counts_only_for_finished_seasons_with_full_fcs():
    teams = _teams(A=FBS, B=FBS, C=FCS, D=FCS)
    games = [make_game("1", "A", "B", 20, 10), make_game("2", "C", "D", 20, 10, week=2)]
    issues = checks.check_season(games, teams, finished=True)
    assert {i.game_id for i in _found(issues, "game-count")} == {"A", "B", "C", "D"}
    assert not _found(checks.check_season(games, teams), "game-count")


def test_division_change_is_noted():
    before, now = _teams(A=FCS, B=FBS), _teams(A=FBS, B=FBS)
    games = [make_game("1", "A", "B", 20, 10)]
    issues = checks.check_season(games, now, previous_teams=before)
    assert [i.game_id for i in _found(issues, "division-change")] == ["A"]


def test_compare_same_ids():
    ours = [make_game("1", "A", "B", 20, 10), make_game("2", "A", "C", 30, 3, week=9)]
    theirs = [make_game("1", "A", "B", 20, 13), replace(ours[1], neutral=True)]
    issues = checks.compare_same_ids(ours, theirs, label="copy", division_i={"A", "B", "C"})
    assert [(i.game_id, i.check) for i in issues] == [
        ("1", "differs-from-copy"),
        ("2", "site-differs-from-copy"),
    ]


def _ncaa(contest, day, a, a_score, b, b_score, home="a"):
    return ncaa.NcaaGame(contest, 2025, day, a, a, a_score, b, b, b_score, home)


def _on(game, day: date):
    return replace(game, date=f"{day.isoformat()}T18:00Z")


def _ours():
    """Six Saturdays of a four-team league, every game with its own score."""
    pairs = [("A", "B"), ("C", "D"), ("A", "C"), ("B", "D"), ("A", "D"), ("B", "C")]
    games = []
    for week, (home, away) in enumerate(pairs, start=1):
        game = make_game(f"g{week}", home, away, 20 + week, 10 + week, week=week)
        games.append(_on(game, date(2025, 9, 6) + timedelta(days=7 * (week - 1))))
    return games


def _ncaa_copy(games, names):
    """The NCAA's view of our games, under different team names."""
    copies = []
    for g in games:
        day = checks.local_day(g)
        copies.append(
            _ncaa(
                f"n{g.game_id}", day, names[g.home_id], g.home_score, names[g.away_id], g.away_score
            )
        )
    return copies


def test_learn_names_and_clean_comparison():
    ours = _ours()
    names = {"A": "Alpha St.", "B": "Beta", "C": "Gamma U.", "D": "Delta"}
    theirs = _ncaa_copy(ours, names)
    learned = checks.learn_names(ours, theirs)
    assert learned == {v: k for k, v in names.items()}
    teams = _teams(A=FBS, B=FBS, C=FBS, D=FBS)
    issues, matched, compared = checks.compare_ncaa(ours, theirs, teams, learned)
    assert issues == [] and matched == compared == 6


def test_compare_ncaa_finds_wrong_scores_missing_games_and_sites():
    ours = _ours()
    names = {"A": "Alpha St.", "B": "Beta", "C": "Gamma U.", "D": "Delta"}
    theirs = _ncaa_copy(ours, names)
    learned = {v: k for k, v in names.items()}
    teams = _teams(A=FBS, B=FBS, C=FBS, D=FBS)
    wrong_score = replace(ours[0], home_score=99)
    neutral = replace(ours[1], neutral=True)
    swapped = replace(
        ours[2],
        home_id=ours[2].away_id,
        away_id=ours[2].home_id,
        home_score=ours[2].away_score,
        away_score=ours[2].home_score,
    )
    edited = [wrong_score, neutral, swapped, ours[4], ours[5]]  # game 4 missing from ours
    issues, matched, compared = checks.compare_ncaa(edited, theirs, teams, learned)
    found = {(i.check, i.severity) for i in issues}
    assert ("score-differs-from-ncaa", checks.ERROR) in found
    assert ("neutral-differs-from-ncaa", checks.NOTE) in found
    assert ("home-team-differs-from-ncaa", checks.WARNING) in found
    assert ("missing-game", checks.ERROR) in found
    assert (matched, compared) == (5, 5)


def test_compare_ncaa_flags_teams_that_are_not_division_i():
    ours = [*_ours(), _on(make_game("x", "A", "E", 70, 0), date(2025, 12, 1))]
    names = {"A": "Alpha St.", "B": "Beta", "C": "Gamma U.", "D": "Delta"}
    theirs = _ncaa_copy(ours[:-1], names)
    teams = _teams(A=FCS, B=FCS, C=FCS, D=FCS, E=FCS)  # all FCS: full FCS schedules
    issues, _, _ = checks.compare_ncaa(ours, theirs, teams, {v: k for k, v in names.items()})
    assert [i.game_id for i in _found(issues, "not-division-i-in-ncaa")] == ["E"]
    teams["E"] = replace(teams["E"], division=OTHER)
    issues, _, _ = checks.compare_ncaa(ours, theirs, teams, {v: k for k, v in names.items()})
    assert not _found(issues, "not-division-i-in-ncaa")


def test_learn_names_ignores_coincidences():
    """A lower-division game with the same day and score as an unrelated game of ours."""
    ours = _ours()
    names = {"A": "Alpha St.", "B": "Beta", "C": "Gamma U.", "D": "Delta"}
    theirs = _ncaa_copy(ours, names)
    first = ours[0]
    fluke = _ncaa("z", checks.local_day(first), "Beta", first.home_score, "Tiny College", 0)
    fluke = replace(fluke, b_score=first.away_score)  # same day, same score as game g1
    learned = checks.learn_names(ours, [*theirs, fluke])
    assert "Tiny College" not in learned
    assert learned["Beta"] == "B"


def test_corrections(tmp_path: Path):
    path = tmp_path / "fix.csv"
    path.write_text(
        "game_id,field,was,value,source,note\n"
        "1,away_score,10,13,box score,\n"
        "2,drop,,,duplicate,\n"
        "3,home_score,99,98,stale,\n"
        "4,neutral,false,true,site,\n",
        encoding="utf-8",
    )
    games = [
        make_game("1", "A", "B", 20, 10),
        make_game("2", "A", "B", 20, 10),
        make_game("3", "A", "B", 20, 10),
        make_game("4", "A", "B", 20, 10),
    ]
    fixed, stale = checks.apply_corrections(games, checks.read_corrections(path))
    assert [g.game_id for g in fixed] == ["1", "3", "4"]
    assert fixed[0].away_score == 13 and fixed[2].neutral is True
    assert fixed[1].home_score == 20 and len(stale) == 1


def test_reviewed_file(tmp_path: Path):
    path = tmp_path / "reviewed.csv"
    path.write_text("season,check,game_id,note\n2021,tie,7,checked\n", encoding="utf-8")
    assert checks.read_reviewed(path) == {("2021", "tie", "7"): "checked"}


def test_local_day_moves_evening_kickoffs_back():
    late = make_game("1", "A", "B", 1, 0)
    assert checks.local_day(replace(late, date="2025-09-07T02:30Z")) == date(2025, 9, 6)
    assert checks.local_day(replace(late, date="2025-09-06T17:00Z")) == date(2025, 9, 6)
