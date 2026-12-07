"""Weekly ratings tables: a full CSV and Top-N markdown tables per division."""

from __future__ import annotations

import csv
from collections import Counter
from collections.abc import Iterable, Mapping
from pathlib import Path

from cfbratings.games import FBS, FCS, Game, Team
from cfbratings.model import Ratings


def records(games: Iterable[Game], through_period: int | None) -> dict[str, tuple[int, int]]:
    """Win-loss records from every finished game, including games against non-D-I teams."""
    wins: Counter[str] = Counter()
    losses: Counter[str] = Counter()
    for g in games:
        if not g.completed or (through_period is not None and g.period >= through_period):
            continue
        if g.margin == 0:
            continue
        winner, loser = (g.home_id, g.away_id) if g.margin > 0 else (g.away_id, g.home_id)
        wins[winner] += 1
        losses[loser] += 1
    return {t: (wins[t], losses[t]) for t in set(wins) | set(losses)}


def _ranks(values: Mapping[str, float], teams: Iterable[str]) -> dict[str, int]:
    ordered = sorted(teams, key=lambda t: -values[t])
    return {t: i + 1 for i, t in enumerate(ordered)}


def table(
    current: Ratings,
    previous: Ratings | None,
    teams: Mapping[str, Team],
    record: Mapping[str, tuple[int, int]],
) -> list[dict[str, object]]:
    """One row per Division I team, ranked within its division."""
    rows: list[dict[str, object]] = []
    for division in (FBS, FCS):
        members = [t for t, d in current.divisions.items() if d == division]
        rank = _ranks(current.rating, members)
        before = _ranks(previous.rating, members) if previous else {}
        off_rank = _ranks(current.offense, members) if current.offense else {}
        def_rank = _ranks(current.defense, members) if current.defense else {}
        for team in sorted(members, key=rank.__getitem__):
            info = teams.get(team)
            wins, losses = record.get(team, (0, 0))
            rows.append(
                {
                    "division": division,
                    "rank": rank[team],
                    "rank_change": (before[team] - rank[team]) if team in before else "",
                    "team": info.name if info else team,
                    "abbreviation": info.abbreviation if info else "",
                    "record": f"{wins}-{losses}",
                    "rating": round(current.rating[team], 1),
                    "change": (
                        round(current.rating[team] - previous.rating[team], 1)
                        if previous and team in previous.rating
                        else ""
                    ),
                    "offense": round(current.offense[team], 1) if current.offense else "",
                    "offense_rank": off_rank.get(team, ""),
                    "defense": round(current.defense[team], 1) if current.defense else "",
                    "defense_rank": def_rank.get(team, ""),
                    "games_rated": current.games_used.get(team, 0),
                    "team_id": team,
                }
            )
    return rows


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _signed(value: object) -> str:
    if value == "" or value is None:
        return ""
    number = float(str(value))
    if number == 0:
        return "0"
    return f"+{value}" if number > 0 else f"{value}"


def markdown(rows: list[dict[str, object]], division: str, title: str, top: int) -> str:
    lines = [
        f"# {title}",
        "",
        "Rating = points better than an average FBS team on a neutral field.",
        "",
        "| # | Move | Team | Record | Rating | Change | Off (rank) | Def (rank) |",
        "|---:|---:|---|---|---:|---:|---:|---:|",
    ]
    for row in [r for r in rows if r["division"] == division][:top]:
        lines.append(
            f"| {row['rank']} | {_signed(row['rank_change'])} | {row['team']} | {row['record']} "
            f"| {row['rating']} | {_signed(row['change'])} "
            f"| {row['offense']} ({row['offense_rank']}) | {row['defense']} ({row['defense_rank']}) |"
        )
    return "\n".join(lines) + "\n"
