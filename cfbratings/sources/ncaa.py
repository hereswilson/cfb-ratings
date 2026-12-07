"""NCAA official schedules and results (stats.ncaa.org), used to cross-check our games.

The files come from the sportsdataverse project, which republishes stats.ncaa.org team
schedules on GitHub. They cover every Division I team (FBS and FCS) from 2013, one row per team
per game. NCAA team IDs change every season and differ from ESPN's, so games are matched to ours
by team name, learned from games whose date and score agree (see ``checks.compare_ncaa``).

This is a second, independent compilation of the same games: ESPN and the NCAA rarely make the
same mistake, so a disagreement points at a game worth a look.
"""

from __future__ import annotations

import csv
import gzip
import io
import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path

from cfbratings.sources import http_get

URL = (
    "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
    "ncaa_mfb_schedule/ncaa_mfb_schedule_{season}.csv.gz"
)
FIRST_SEASON = 2013

_RESULT = re.compile(r"^\s*([WLT])\s*(\d+)\s*-\s*(\d+)")
_NEUTRAL = re.compile(r"\s@\s?[A-Z][^@]*$")  # "Toledo @Boca Raton, FL"
_RANK = re.compile(r"^#\d+\s+")  # "#6 Samford"
_EVENT = re.compile(r"\s+(?:\d{4}\s+)?(?:NCAA Division I|FCS) Football Championship.*$")
_RECORD = re.compile(r"\s*\(\d+-\d+(?:-\d+)?\).*$")  # "Kennesaw St. Owls (10-4) *Myrtle Beach Bowl"


@dataclass(frozen=True)
class NcaaGame:
    """One game as the NCAA lists it. ``home`` is "a", "b" or "" for a neutral site."""

    contest_id: str
    season: int
    day: date  # local date of the game
    a_id: str
    a_name: str
    a_score: int
    b_id: str
    b_name: str
    b_score: int
    home: str
    espn_game_id: str = ""
    conflict: str = ""  # set when the two teams' own listings disagree
    b_listed: bool = True  # False when b has no schedule of its own (not Division I)


def _clean_opponent(text: str) -> tuple[str, str]:
    """Split "@ Wake Forest" / "Toledo @Boca Raton, FL" into (name, site of the listing team)."""
    text = _EVENT.sub("", text.strip())
    site = "home"
    if text.startswith("@"):
        text, site = text[1:].strip(), "away"
    elif _NEUTRAL.search(text):
        text, site = _NEUTRAL.sub("", text).strip(), "neutral"
    return _RANK.sub("", text).strip(), site


def _scores(row: dict[str, str]) -> tuple[int, int] | None:
    team, opponent = row.get("team_score", ""), row.get("opponent_score", "")
    if team.strip() and opponent.strip():
        return int(float(team)), int(float(opponent))
    match = _RESULT.match(row.get("result", ""))
    return (int(match.group(2)), int(match.group(3))) if match else None


def _day(text: str) -> date | None:
    try:
        return datetime.strptime(text.strip()[:10], "%m/%d/%Y").date()
    except ValueError:
        return None


def _espn_id(text: str) -> str:
    text = (text or "").strip()
    return str(int(float(text))) if text else ""


def parse_csv(content: str, season: int) -> list[NcaaGame]:
    """Turn per-team schedule rows into one record per game with a final score.

    Each Division I team lists its own games, so a game between two Division I teams appears
    twice; one against a lower-division opponent appears once. Canceled and unplayed games
    (no score) are dropped.
    """
    rows = list(csv.DictReader(io.StringIO(content)))
    listed = {_espn_id(row["team_id"]) for row in rows}
    names: dict[str, str] = {}
    for row in rows:
        opponent_id = _espn_id(row.get("opponent_id", ""))
        if opponent_id:
            names.setdefault(opponent_id, _clean_opponent(row["opponent"])[0])
    games: dict[str, NcaaGame] = {}
    for row in rows:
        contest = _espn_id(row.get("contest_id", ""))
        day = _day(row.get("date", ""))
        scores = _scores(row)
        if not contest or day is None or scores is None:
            continue
        team_id = _espn_id(row["team_id"])
        opponent_id = _espn_id(row.get("opponent_id", "")) or f"name:{row['opponent']}"
        opponent_name, site = _clean_opponent(row["opponent"])
        if contest in games:
            first = games[contest]
            mirrored = (first.b_id, first.b_score, first.a_score, first.day)
            if (team_id, scores[0], scores[1], day) != mirrored:
                note = f"{first.b_name} lists {scores[0]}-{scores[1]} on {day}"
                games[contest] = replace(first, conflict=note)
            continue
        team_name = names.get(team_id) or _RECORD.sub("", row["team_name"]).strip()
        games[contest] = NcaaGame(
            contest_id=contest,
            season=season,
            day=day,
            a_id=team_id,
            a_name=team_name,
            a_score=scores[0],
            b_id=opponent_id,
            b_name=opponent_name,
            b_score=scores[1],
            home={"home": "a", "away": "b", "neutral": ""}[site],
            espn_game_id=_espn_id(row.get("espn_game_id", "")),
            b_listed=opponent_id in listed,
        )
    return _drop_repeats(games.values())


def _drop_repeats(games: Iterable[NcaaGame]) -> list[NcaaGame]:
    """The NCAA occasionally lists one game under two contest IDs (2020 has a few)."""
    seen: set[tuple[object, ...]] = set()
    kept = []
    for game in sorted(games, key=lambda g: (g.day, g.contest_id)):
        sides = sorted(
            [
                (g_id, score)
                for g_id, score in ((game.a_id, game.a_score), (game.b_id, game.b_score))
            ]
        )
        key = (game.day, *sides)
        if key not in seen:
            seen.add(key)
            kept.append(game)
    return kept


def fetch_season(
    season: int, cache_dir: Path, *, refresh: bool = False, offline: bool = False
) -> list[NcaaGame]:
    """NCAA games for a season, downloaded once and cached as the original .csv.gz file."""
    if season < FIRST_SEASON:
        return []
    path = cache_dir / f"ncaa_mfb_schedule_{season}.csv.gz"
    if refresh or not path.exists():
        if offline:
            raise FileNotFoundError(f"{path} is not cached")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(http_get(URL.format(season=season)))
    return parse_csv(gzip.decompress(path.read_bytes()).decode("utf-8"), season)
