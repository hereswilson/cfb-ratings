"""Check the saved example without an ANVL installation or repository history."""

import json

import pytest

from scripts import build_viewing as guide


def test_saved_week():
    data = json.loads(guide.OUTPUT.read_bytes())
    teams = {t["team_id"]: t for t in data["teams"]}
    games = {g["id"]: g for g in data["games"]}
    assert len(teams) == len(data["teams"]) == 266
    assert len(games) == len(data["games"]) == 124
    assert data["games"][0]["id"] == "401866453"
    assert data["games"][-1]["id"] == "401864535"
    assert teams["61"]["rating"] == "23.6"
    assert teams["145"]["rank"] == "7"
    assert games["401856741"] == {
        "id": "401856741",
        "level": "FBS",
        "away": "61",
        "home": "145",
        "neutral": False,
        "date": "2026-11-08T00:30Z",
        "edge": 13,
        "score": 95,
    }
    # At home Chattanooga gains 2.5 points, still trailing Mercer by 0.4.
    assert games["401868343"]["edge"] == -4
    assert games["401868343"]["score"] == 90
    # Eastern Michigan has no home bonus on a neutral field.
    assert games["401866456"]["neutral"] is True
    assert games["401866456"]["edge"] == -15
    assert games["401866456"]["score"] == 52
    assert [g["id"] for g in games.values() if g["score"] is None] == ["401858290"]
    assert games["401858290"]["level"] == "Cross"
    assert games["401858290"]["edge"] == 514


def test_replay_without_outcomes():
    data = json.loads(guide.OUTPUT.read_bytes())
    # Reconstruct just the schedule columns. Exclude completion, scores and the saved edge.
    rows = [
        {
            "season": "2026",
            "season_type": "2",
            "week": "10",
            "game_id": g["id"],
            "home_id": g["home"],
            "away_id": g["away"],
            "date": g["date"],
            "neutral": str(g["neutral"]),
        }
        for g in data["games"]
    ]
    rows.extend([dict(rows[0], week="9"), dict(rows[0], season_type="3")])
    replay = guide.archive(data["teams"], rows, guide.reference)
    assert replay == data

    with pytest.raises(ValueError, match="Viewing score mismatch"):
        guide.archive(data["teams"], rows, lambda *_: -1)
    with pytest.raises(ValueError, match="unique IDs"):
        guide.archive(data["teams"], [*rows, rows[0]], guide.reference)
    data["teams"][1]["rank"] = "1"
    with pytest.raises(ValueError, match="Incomplete FBS ranks"):
        guide.archive(data["teams"], rows, guide.reference)


def test_rounding_and_clipping():
    assert guide.reference(1, 2, 3, 105) == 63
    assert guide.reference(2, 1, 3, 105) == 63
    assert guide.reference(1, 2, 3, 210) == 38
    assert guide.reference(1, 2, 3, 500) == 38
    assert guide.reference(1, 2, 3, 0) == 88
