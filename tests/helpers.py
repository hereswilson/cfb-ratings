"""Synthetic seasons with known team strengths, for testing the model."""

from __future__ import annotations

import itertools
import random

from cfbratings.games import FBS, FCS, Game


def make_game(
    gid: str,
    home: str,
    away: str,
    home_score: int | None,
    away_score: int | None,
    *,
    season: int = 2025,
    week: int = 1,
    neutral: bool = False,
    season_type: int = 2,
) -> Game:
    completed = home_score is not None
    return Game(
        game_id=gid,
        season=season,
        season_type=season_type,
        week=week,
        date=f"{season}-09-{week:02d}T18:00Z",
        neutral=neutral,
        conference_game=False,
        completed=completed,
        home_id=home,
        home_name=home,
        home_score=home_score,
        away_id=away,
        away_name=away,
        away_score=away_score,
        source="test",
    )


def league(
    strengths: dict[str, float],
    *,
    season: int = 2025,
    home_field: float = 3.0,
    noise: float = 0.0,
    seed: int = 1,
) -> list[Game]:
    """Every pair plays twice (home and away), one round per week, scores from strengths."""
    rng = random.Random(seed)
    games = []
    pairs = list(itertools.combinations(sorted(strengths), 2))
    for i, (a, b) in enumerate(pairs):
        for leg, (home, away) in enumerate(((a, b), (b, a))):
            margin = strengths[home] - strengths[away] + home_field + rng.gauss(0, noise)
            home_score = 30 + round(margin / 2)
            away_score = 30 - round(margin / 2)
            games.append(
                make_game(
                    f"{season}-{i}-{leg}",
                    home,
                    away,
                    home_score,
                    away_score,
                    season=season,
                    week=1 + (2 * i + leg) % 12,
                )
            )
    return games


STRENGTHS = {"A": 14.0, "B": 7.0, "C": 0.0, "D": -7.0, "E": -14.0, "F": -24.0, "G": -34.0}
DIVISIONS = {"A": FBS, "B": FBS, "C": FBS, "D": FBS, "E": FBS, "F": FCS, "G": FCS}
