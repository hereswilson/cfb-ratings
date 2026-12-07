"""sportsdataverse's daily ESPN schedule files on GitHub (FBS games only).

Useful for history back to 2002 and as a fallback when ESPN itself is unreachable. It
includes FCS teams only when they play an FBS team, so it cannot rate FCS on its own.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable
from pathlib import Path

from cfbratings.games import Game, Team, divisions_from_fbs_feed
from cfbratings.sources import http_get

URL = (
    "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
    "espn_cfb_schedules/cfb_schedule_{season}.csv"
)


def parse_csv(
    content: str, *, previous_fbs: Iterable[str] = ()
) -> tuple[list[Game], dict[str, Team]]:
    games: list[Game] = []
    names: dict[str, tuple[str, str]] = {}
    for row in csv.DictReader(io.StringIO(content)):
        completed = row["status"] == "STATUS_FINAL"
        games.append(
            Game(
                game_id=row["game_id"],
                season=int(row["season"]),
                season_type=int(row["season_type"]),
                week=int(row["week"]),
                date=row["game_date"],
                neutral=row["neutral_site"].lower() == "true",
                conference_game=row["conference_competition"].lower() == "true",
                completed=completed,
                home_id=row["home_id"],
                home_name=row["home_team"],
                home_score=int(float(row["home_score"])) if completed else None,
                away_id=row["away_id"],
                away_name=row["away_team"],
                away_score=int(float(row["away_score"])) if completed else None,
                source="sportsdataverse",
            )
        )
        names[row["home_id"]] = (row["home_team"], row.get("home_abbreviation", ""))
        names[row["away_id"]] = (row["away_team"], row.get("away_abbreviation", ""))
    labels = divisions_from_fbs_feed(games, previous_fbs=previous_fbs)
    teams = {
        team_id: Team(team_id, name, abbr, conference_id="", division=labels[team_id])
        for team_id, (name, abbr) in names.items()
    }
    return games, teams


def fetch_season(
    season: int, cache_dir: Path, *, previous_fbs: Iterable[str] = ()
) -> tuple[list[Game], dict[str, Team]]:
    content = http_get(URL.format(season=season)).decode("utf-8")
    cache = cache_dir / f"cfb_schedule_{season}.csv"
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(content, encoding="utf-8")
    return parse_csv(content, previous_fbs=previous_fbs)
