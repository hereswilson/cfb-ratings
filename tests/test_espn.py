import copy
import json
from pathlib import Path

from cfbratings.games import FBS, FCS, OTHER
from cfbratings.sources import espn

FIXTURE = Path(__file__).parent / "fixtures" / "espn_scoreboard_page.json"


def page_events():
    return espn.events_of(json.loads(FIXTURE.read_text(encoding="utf-8")))


def test_parses_real_scoreboard_events():
    events = page_events()
    assert len(events) == 3
    game, home, away = espn.parse_event(events[0])
    assert (game.game_id, game.season, game.season_type, game.week) == ("401858437", 2026, 2, 1)
    assert (game.home_name, game.home_score, game.away_name, game.away_score) == (
        "Washington Huskies",
        24,
        "Washington State Cougars",
        10,
    )
    assert game.completed and not game.neutral
    assert home.team_id == game.home_id and home.conference_id == "5"
    assert away.color  # team colours are kept for graphics


def test_unfinished_game_has_no_score():
    game, _, _ = espn.parse_event(page_events()[2])
    assert not game.completed
    assert game.home_score is None and game.away_score is None
    assert game.neutral  # Notre Dame vs Wisconsin at a neutral site


def test_site_api_shape_and_calendar():
    payload = {
        "events": page_events(),
        "leagues": [
            {
                "calendar": [
                    {
                        "label": "Regular Season",
                        "value": "2",
                        "entries": [{"value": "1"}, {"value": "2"}],
                    },
                    {"label": "Postseason", "value": "3", "entries": [{"value": "1"}]},
                ]
            }
        ],
    }
    assert len(espn.events_of(payload)) == 3
    assert espn.calendar_weeks(payload) == {2: [1, 2], 3: [1]}


def _event(event_id, week, home, away, home_score, away_score, final=True):
    """A copy of a real fixture event with new teams and scores."""
    event = copy.deepcopy(page_events()[0])
    event["id"] = event_id
    event["week"] = {"number": week}
    competition = event["competitions"][0]
    competition["status"]["type"]["name"] = "STATUS_FINAL" if final else "STATUS_SCHEDULED"
    competition["status"]["type"]["completed"] = final
    for competitor, (team, score) in zip(
        competition["competitors"], ((home, home_score), (away, away_score)), strict=True
    ):
        competitor["team"] = {**competitor["team"], "id": team, "displayName": f"Team {team}"}
        competitor["score"] = str(score)
    return event


def test_fetch_season_merges_feeds_and_labels_divisions(tmp_path):
    # Week 1: FBS teams F1/F2 play each other; F1 also hosts FCS team C1.
    # FCS teams C1/C2 play each other and C2 hosts a Division II visitor.
    fbs_games = [_event(f"f{w}", w, "F1", "F2", 30, 20) for w in range(1, 5)]
    fcs_games = [_event(f"c{w}", w, "C1", "C2", 21, 14) for w in range(1, 5)]
    crossover = _event("x1", 5, "F1", "C1", 45, 10)
    visitor = _event("d1", 5, "C2", "D2", 50, 0)
    later = _event("f9", 6, "F2", "F1", 0, 0, final=False)
    feeds = {
        ("2", "80"): {
            1: fbs_games[:1],
            2: fbs_games[1:2],
            3: fbs_games[2:3],
            4: fbs_games[3:4],
            5: [crossover],
            6: [later],
        },
        ("2", "81"): {
            1: fcs_games[:1],
            2: fcs_games[1:2],
            3: fcs_games[2:3],
            4: fcs_games[3:4],
            5: [crossover, visitor],
            6: [],
        },
    }
    calendar = {
        "leagues": [
            {
                "calendar": [
                    {"value": "2", "entries": [{"value": str(w)} for w in range(1, 7)]},
                    {"value": "3", "entries": []},
                ]
            }
        ]
    }
    requests = []

    def fake_fetch(url):
        requests.append(url)
        params = dict(part.split("=") for part in url.split("?")[1].split("&"))
        events = feeds[(params["seasontype"], params["groups"])][int(params["week"])]
        return json.dumps({"events": events, **calendar}).encode()

    games, teams = espn.fetch_season(2026, tmp_path, fetch=fake_fetch, pause=0, log=lambda _: None)
    assert len(games) == 11  # the crossover game is in both feeds but counted once
    assert {t: teams[t].division for t in teams} == {
        "F1": FBS,
        "F2": FBS,
        "C1": FCS,
        "C2": FCS,
        "D2": OTHER,
    }
    first_run = len(requests)
    assert first_run == 12  # six weeks x two feeds

    # A second run reuses every finished week and only re-asks for week 6: its FBS feed has
    # an unfinished game and its FCS feed was empty.
    espn.fetch_season(2026, tmp_path, fetch=fake_fetch, pause=0, log=lambda _: None)
    assert len(requests) - first_run == 2

    # Offline mode rebuilds from the cache without any requests.
    def no_network(url):
        raise AssertionError(f"offline run requested {url}")

    offline_games, offline_teams = espn.fetch_season(
        2026, tmp_path, fetch=no_network, offline=True, log=lambda _: None
    )
    assert len(offline_games) == len(games) and offline_teams.keys() == teams.keys()


def test_placeholder_slots_are_skipped():
    real = _event("r1", 1, "F1", "F2", 30, 20)
    tbd = _event("b1", 1, "-1", "-2", 0, 0, final=False)
    for competitor in tbd["competitions"][0]["competitors"]:
        competitor["team"]["displayName"] = "TBD"
    tba = _event("p1", 14, "112351", "112350", 0, 0, final=False)
    for competitor in tba["competitions"][0]["competitors"]:
        competitor["team"]["displayName"] = "TBA"
    assert not espn.is_placeholder(real)
    assert espn.is_placeholder(tbd) and espn.is_placeholder(tba)


def test_url_asks_for_the_whole_week():
    # ESPN silently returns only 25 games when limit is above 500.
    url = espn.scoreboard_url(2026, 2, 1, espn.FCS_GROUP)
    assert "groups=81" in url and "limit=500" in url
