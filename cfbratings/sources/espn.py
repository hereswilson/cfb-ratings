"""ESPN's public scoreboard: the one free source with full FBS and FCS schedules and scores.

The scoreboard is queried once per week for the FBS group and once for the FCS group.
Games between an FBS and an FCS team appear in both and are de-duplicated by game ID.
Raw responses are cached under data/raw/espn/; a week is only re-downloaded while it
still has unfinished games, so weekly runs make few requests.
"""

from __future__ import annotations

import json
import time
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from cfbratings.games import POSTSEASON, REGULAR_SEASON, Game, Team, divisions_from_groups
from cfbratings.sources import http_get

SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/football/college-football/scoreboard"
FBS_GROUP = "80"
FCS_GROUP = "81"
GROUPS = (FBS_GROUP, FCS_GROUP)
FINISHED_STATES = {"STATUS_FINAL", "STATUS_CANCELED", "STATUS_POSTPONED", "STATUS_FORFEIT"}

Fetcher = Callable[[str], bytes]


def scoreboard_url(season: int, season_type: int, week: int, group: str) -> str:
    # ESPN returns the whole week for limit values up to 500, but silently falls back to
    # 25 games for larger ones (checked Oct 2026: limit=1000 gave 25 of 99 FBS games).
    return (
        f"{SCOREBOARD}?dates={season}&seasontype={season_type}&week={week}&groups={group}&limit=500"
    )


def events_of(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Events from the site API (top-level) or ESPN's page data (content.sbData)."""
    if "events" in payload:
        return list(payload["events"])
    return list(payload.get("content", {}).get("sbData", {}).get("events", []))


def calendar_weeks(payload: dict[str, Any]) -> dict[int, list[int]]:
    """Weeks per season type from the scoreboard's calendar, if the response has one."""
    weeks: dict[int, list[int]] = {}
    for league in payload.get("leagues", []):
        for block in league.get("calendar", []):
            if not isinstance(block, dict) or "entries" not in block:
                continue
            try:
                season_type = int(block["value"])
                weeks[season_type] = sorted(int(e["value"]) for e in block["entries"])
            except (KeyError, TypeError, ValueError):
                continue
    return weeks


def _score(competitor: dict[str, Any]) -> int | None:
    value = competitor.get("score")
    if isinstance(value, dict):
        value = value.get("value", value.get("displayValue"))
    if value in (None, ""):
        return None
    return int(float(value))


def _team(competitor: dict[str, Any]) -> Team:
    team = competitor["team"]
    return Team(
        team_id=str(team["id"]),
        name=team.get("displayName") or team.get("name") or str(team["id"]),
        abbreviation=team.get("abbreviation", ""),
        conference_id=str(team.get("conferenceId", "")),
        division="",  # assigned after the whole season is read
        color=team.get("color", ""),
        alternate_color=team.get("alternateColor", ""),
        logo=team.get("logo", ""),
    )


PLACEHOLDER_NAMES = {"TBD", "TBA"}


def is_placeholder(event: dict[str, Any]) -> bool:
    """Bowl and playoff slots whose teams aren't set yet ("TBD", "TBA", negative IDs)."""
    competitions = event.get("competitions") or []
    if not competitions or len(competitions[0].get("competitors", [])) != 2:
        return True
    for competitor in competitions[0]["competitors"]:
        team = competitor.get("team") or {}
        name = str(team.get("displayName", "")).strip().upper()
        if name in PLACEHOLDER_NAMES or str(team.get("id", "-")).startswith("-"):
            return True
    return False


def parse_event(event: dict[str, Any], *, week: int | None = None) -> tuple[Game, Team, Team]:
    competition = event["competitions"][0]
    by_side = {c["homeAway"]: c for c in competition["competitors"]}
    home, away = by_side["home"], by_side["away"]
    status = (competition.get("status") or event.get("status") or {}).get("type", {})
    completed = bool(status.get("completed")) and status.get("name") != "STATUS_CANCELED"
    season = event.get("season", {})
    event_week = event.get("week", {}).get("number", week)
    if event_week is None:
        raise ValueError(f"event {event.get('id')} has no week")
    game = Game(
        game_id=str(event["id"]),
        season=int(season["year"]),
        season_type=int(season.get("type", REGULAR_SEASON)),
        week=int(event_week),
        date=competition.get("date") or event.get("date", ""),
        neutral=bool(competition.get("neutralSite", False)),
        conference_game=bool(competition.get("conferenceCompetition", False)),
        completed=completed,
        home_id=str(home["team"]["id"]),
        home_name=home["team"].get("displayName", ""),
        home_score=_score(home) if completed else None,
        away_id=str(away["team"]["id"]),
        away_name=away["team"].get("displayName", ""),
        away_score=_score(away) if completed else None,
        source="espn",
    )
    return game, _team(home), _team(away)


def _week_is_settled(payload: dict[str, Any]) -> bool:
    events = events_of(payload)
    return bool(events) and all(
        (e["competitions"][0].get("status") or e.get("status", {})).get("type", {}).get("name")
        in FINISHED_STATES
        for e in events
    )


def _load(
    url: str, cache: Path, fetch: Fetcher, *, refresh: bool, offline: bool
) -> tuple[dict[str, Any], bool]:
    """The week's scoreboard and whether it was downloaded (False: read from the cache)."""
    if cache.exists() and not refresh:
        cached = json.loads(cache.read_text(encoding="utf-8"))
        if offline or _week_is_settled(cached):
            return cached, False
    if offline:
        return {"events": []}, False
    payload = json.loads(fetch(url))
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(payload), encoding="utf-8")
    return payload, True


def fetch_season(
    season: int,
    cache_dir: Path,
    *,
    fetch: Fetcher = http_get,
    refresh: bool = False,
    offline: bool = False,
    pause: float = 0.3,
    log: Callable[[str], None] = print,
) -> tuple[list[Game], dict[str, Team]]:
    """Download (or reuse cached) FBS and FCS scoreboards for every week of a season.

    ``offline`` rebuilds from the cache alone, without any network requests.
    """
    games: dict[str, Game] = {}
    teams: dict[str, Team] = {}
    seen: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))

    def read_week(season_type: int, week: int, group: str) -> dict[str, Any]:
        cache = cache_dir / str(season) / f"t{season_type}-w{week:02d}-g{group}.json"
        url = scoreboard_url(season, season_type, week, group)
        payload, downloaded = _load(url, cache, fetch, refresh=refresh, offline=offline)
        if downloaded:
            time.sleep(pause)
        for event in events_of(payload):
            if is_placeholder(event):
                continue
            game, home, away = parse_event(event, week=week)
            for team in (home, away):
                seen[team.team_id][group].add(game.game_id)
                teams.setdefault(team.team_id, team)
            games[game.game_id] = game
        return payload

    first = read_week(REGULAR_SEASON, 1, FBS_GROUP)
    schedule = calendar_weeks(first) or {REGULAR_SEASON: list(range(1, 17)), POSTSEASON: [1]}
    for season_type in (REGULAR_SEASON, POSTSEASON):
        for week in schedule.get(season_type, []):
            for group in GROUPS:
                if (season_type, week, group) == (REGULAR_SEASON, 1, FBS_GROUP):
                    continue
                read_week(season_type, week, group)
        log(f"  season type {season_type}: {len(schedule.get(season_type, []))} weeks read")

    # An FBS-vs-FCS game is in both feeds, so it counts once in each team's two tallies.
    appearances = {
        team: Counter({group: len(ids) for group, ids in groups.items()})
        for team, groups in seen.items()
    }
    labels = divisions_from_groups(appearances, fbs_group=FBS_GROUP, fcs_group=FCS_GROUP)
    labelled = {
        team_id: replace(team, division=labels.get(team_id, "")) for team_id, team in teams.items()
    }
    return sorted(games.values(), key=lambda g: (g.period, g.date)), labelled
