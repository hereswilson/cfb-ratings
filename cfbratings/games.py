"""Games and teams in one normalized CSV format, plus FBS/FCS division labels.

Every source (ESPN, sportsdataverse) is converted to these records, keyed by ESPN team IDs,
so the rating code never needs to know where a game came from.
"""

from __future__ import annotations

import csv
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, fields
from pathlib import Path

FBS = "FBS"
FCS = "FCS"
OTHER = "other"  # Division II, III, NAIA: kept for records, excluded from ratings
DIVISION_I = (FBS, FCS)

REGULAR_SEASON = 2
POSTSEASON = 3


@dataclass(frozen=True)
class Game:
    game_id: str
    season: int
    season_type: int  # ESPN convention: 2 regular season, 3 postseason
    week: int
    date: str  # kickoff, ISO 8601 UTC
    neutral: bool
    conference_game: bool
    completed: bool
    home_id: str
    home_name: str
    home_score: int | None
    away_id: str
    away_name: str
    away_score: int | None
    source: str

    @property
    def period(self) -> int:
        """Sortable position within a season: regular-season week, then postseason."""
        return self.week if self.season_type == REGULAR_SEASON else 100 + self.week

    @property
    def margin(self) -> int:
        """Home score minus away score. Only defined for completed games."""
        if self.home_score is None or self.away_score is None:
            raise ValueError(f"game {self.game_id} has no final score")
        return self.home_score - self.away_score


@dataclass(frozen=True)
class Team:
    team_id: str
    name: str
    abbreviation: str
    conference_id: str
    division: str
    color: str = ""
    alternate_color: str = ""
    logo: str = ""


def _to_bool(value: str) -> bool:
    return value.strip().lower() in {"true", "1", "yes"}


def _to_score(value: str) -> int | None:
    value = value.strip()
    return int(float(value)) if value else None


def write_games(path: Path, games: Iterable[Game]) -> None:
    rows = sorted(games, key=lambda g: (g.season, g.period, g.date, g.game_id))
    path.parent.mkdir(parents=True, exist_ok=True)
    names = [f.name for f in fields(Game)]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=names, lineterminator="\n")
        writer.writeheader()
        for game in rows:
            row = asdict(game)
            row["home_score"] = "" if game.home_score is None else game.home_score
            row["away_score"] = "" if game.away_score is None else game.away_score
            writer.writerow(row)


def read_games(path: Path) -> list[Game]:
    with path.open(newline="", encoding="utf-8") as handle:
        return [
            Game(
                game_id=row["game_id"],
                season=int(row["season"]),
                season_type=int(row["season_type"]),
                week=int(row["week"]),
                date=row["date"],
                neutral=_to_bool(row["neutral"]),
                conference_game=_to_bool(row["conference_game"]),
                completed=_to_bool(row["completed"]),
                home_id=row["home_id"],
                home_name=row["home_name"],
                home_score=_to_score(row["home_score"]),
                away_id=row["away_id"],
                away_name=row["away_name"],
                away_score=_to_score(row["away_score"]),
                source=row["source"],
            )
            for row in csv.DictReader(handle)
        ]


def write_teams(path: Path, teams: Iterable[Team]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    names = [f.name for f in fields(Team)]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=names, lineterminator="\n")
        writer.writeheader()
        for team in sorted(teams, key=lambda t: (t.division, t.name)):
            writer.writerow(asdict(team))


def read_teams(path: Path) -> dict[str, Team]:
    with path.open(newline="", encoding="utf-8") as handle:
        return {row["team_id"]: Team(**row) for row in csv.DictReader(handle)}


def read_overrides(path: Path) -> dict[str, str]:
    """Manual division labels (team_id,division), for edge cases the automatic rules miss."""
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as handle:
        rows = [row for row in csv.DictReader(handle) if row.get("team_id", "").strip()]
    return {row["team_id"].strip(): row["division"].strip() for row in rows}


def divisions_from_groups(
    appearances: Mapping[str, Counter[str]],
    *,
    fbs_group: str,
    fcs_group: str,
    min_games: int = 4,
) -> dict[str, str]:
    """Label teams from how often they appear in ESPN's FBS and FCS scoreboards.

    An FBS team appears in the FBS feed for every game and in the FCS feed only for games
    against FCS opponents, and the reverse holds for FCS teams. Counting the whole published
    schedule (finished and upcoming games) separates them from week 1. Division II and NAIA
    teams show up only when they visit an FCS or FBS team, so they fall under ``min_games``.
    """
    labels: dict[str, str] = {}
    for team_id, counts in appearances.items():
        in_fbs, in_fcs = counts.get(fbs_group, 0), counts.get(fcs_group, 0)
        if max(in_fbs, in_fcs) < min_games:
            labels[team_id] = OTHER
        else:
            labels[team_id] = FBS if in_fbs > in_fcs else FCS
    return labels


def divisions_from_fbs_feed(
    games: Iterable[Game], *, previous_fbs: Iterable[str] = ()
) -> dict[str, str]:
    """Label teams when only an FBS feed is available (every game involves an FBS team).

    FBS teams play their whole schedule in the feed; most FCS teams appear once or twice,
    a few up to four times. A team is FBS if it has at least half as many games as the
    busiest teams. Last season's FBS teams need only a quarter as many, which covers 2020's
    short schedules without keeping teams that moved down (they play one or two FBS games).
    Everyone else is labelled FCS, which is right for nearly all of them.
    """
    counts: Counter[str] = Counter()
    for game in games:
        counts[game.home_id] += 1
        counts[game.away_id] += 1
    if not counts:
        return {}
    ordered = sorted(counts.values())
    busiest = ordered[int(0.9 * (len(ordered) - 1))]
    known = set(previous_fbs)
    labels = {}
    for team, n in counts.items():
        threshold = max(3.0, (0.25 if team in known else 0.5) * busiest)
        labels[team] = FBS if n >= threshold else FCS
    return labels
