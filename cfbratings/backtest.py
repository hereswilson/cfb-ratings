"""Walk-forward testing: predict each week using only the games played before it.

This is how the settings in ``model.Params`` are chosen, and how accuracy is reported.
"""

from __future__ import annotations

import itertools
import math
import statistics
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace

from cfbratings.games import FBS, FCS
from cfbratings.model import Adjust, History, Params, Season, eligible


@dataclass(frozen=True)
class Prediction:
    season: int
    period: int
    matchup: str  # "FBS-FBS", "FBS-FCS" or "FCS-FCS"
    predicted: float  # home margin
    actual: int
    game_id: str = ""


def _matchup(a: str, b: str) -> str:
    pair = sorted([a, b], key=lambda d: (d != FBS, d))
    return f"{pair[0]}-{pair[1]}"


def walk_forward(
    seasons: Mapping[int, Season],
    params: Params,
    first: int,
    last: int,
    *,
    adjust: Adjust | None = None,
    targets: Mapping[int, Mapping[str, float]] | None = None,
) -> list[Prediction]:
    """Predictions for every rated game from ``first`` to ``last`` season.

    Seasons before ``first`` are only used to build each team's starting point. ``adjust``
    corrects starting points (preseason experiments); ``targets`` replaces games' margins
    (round 3).
    """
    history = History(seasons, params, units=False, adjust=adjust, targets=targets)
    out: list[Prediction] = []
    for season in range(first, last + 1):
        if season not in seasons:
            continue
        data = seasons[season]
        games = [g for g in data.games if eligible(g, data.divisions)]
        for period in sorted({g.period for g in games}):
            ratings = history.at(season, period)
            for g in (g for g in games if g.period == period):
                out.append(
                    Prediction(
                        season=season,
                        period=period,
                        matchup=_matchup(data.divisions[g.home_id], data.divisions[g.away_id]),
                        predicted=ratings.predict(g.home_id, g.away_id, neutral=g.neutral),
                        actual=g.margin,
                        game_id=g.game_id,
                    )
                )
    return out


def phase(period: int) -> str:
    if period >= 100:
        return "postseason"
    if period <= 3:
        return "weeks 1-3"
    return "weeks 4-8" if period <= 8 else "weeks 9+"


def summarize(predictions: Iterable[Prediction]) -> dict[str, float]:
    rows = list(predictions)
    if not rows:
        return {"games": 0}
    errors = [p.actual - p.predicted for p in rows]
    decided = [p for p in rows if p.predicted != 0 and p.actual != 0]
    return {
        "games": len(rows),
        "mae": statistics.fmean(abs(e) for e in errors),
        "rmse": math.sqrt(statistics.fmean(e * e for e in errors)),
        "bias": statistics.fmean(errors),
        "winner_pct": (
            statistics.fmean((p.predicted > 0) == (p.actual > 0) for p in decided)
            if decided
            else float("nan")
        ),
    }


def breakdown(predictions: list[Prediction]) -> dict[str, dict[str, float]]:
    groups: dict[str, list[Prediction]] = {"all": predictions}
    for p in predictions:
        groups.setdefault(p.matchup, []).append(p)
        groups.setdefault(phase(p.period), []).append(p)
    return {name: summarize(rows) for name, rows in groups.items()}


GRID = {
    "prior_weight": [2.0, 3.0, 4.0, 6.0, 8.0],
    "carryover": [0.4, 0.5, 0.6, 0.7],
    "margin_cap": [17.0, 21.0, 24.0, 28.0, 35.0, 99.0],
}


def search(
    seasons: Mapping[int, Season],
    base: Params,
    first: int,
    last: int,
    grid: Mapping[str, list[float]] = GRID,
    target: str = "FBS-FBS",
) -> list[tuple[float, Params]]:
    """Every combination in ``grid``, best first, scored by mean absolute error on ``target``."""
    keys = list(grid)
    results = []
    for values in itertools.product(*(grid[k] for k in keys)):
        params = replace(base, **dict(zip(keys, values, strict=True)))
        rows = [p for p in walk_forward(seasons, params, first, last) if p.matchup == target]
        results.append((summarize(rows)["mae"], params))
    return sorted(results, key=lambda r: r[0])


def fcs_matchups(predictions: list[Prediction]) -> list[Prediction]:
    return [p for p in predictions if FCS in p.matchup]


# --- Comparing a variant with the baseline (docs/experiments.md) ---------------------------


@dataclass(frozen=True)
class Comparison:
    games: int
    base_mae: float
    variant_mae: float
    delta: float  # variant minus baseline; negative means the variant misses by less
    se: float  # standard error of the paired difference
    seasons_better: int
    seasons: int

    @property
    def z(self) -> float:
        return self.delta / self.se if self.se > 0 else 0.0


def compare(base: list[Prediction], variant: list[Prediction]) -> Comparison:
    """Same games, both models: how much smaller (or larger) the variant's misses are."""
    by_game = {(p.season, p.game_id): p for p in base}
    diffs: list[float] = []
    per_season: dict[int, list[float]] = {}
    for v in variant:
        b = by_game[(v.season, v.game_id)]
        d = abs(v.actual - v.predicted) - abs(b.actual - b.predicted)
        diffs.append(d)
        per_season.setdefault(v.season, []).append(d)
    if len(diffs) != len(base):
        raise ValueError("baseline and variant predicted different games")
    se = statistics.stdev(diffs) / math.sqrt(len(diffs)) if len(diffs) > 1 else 0.0
    return Comparison(
        games=len(diffs),
        base_mae=statistics.fmean(abs(p.actual - p.predicted) for p in base),
        variant_mae=statistics.fmean(abs(p.actual - p.predicted) for p in variant),
        delta=statistics.fmean(diffs),
        se=se,
        seasons_better=sum(1 for ds in per_season.values() if statistics.fmean(ds) < 0),
        seasons=len(per_season),
    )


ROUND_1: dict[str, list[object]] = {
    "recency_halflife": [3.0, 6.0, 10.0, 16.0],
    "postseason_weight": [0.5, 0.75],
    "soft_margin": [14.0, 21.0, 28.0],
    "cap_cross_division": [False],
    "two_year_blend": [0.2, 0.35, 0.5],
    "units_blend": [0.25, 0.5],
}


@dataclass(frozen=True)
class IdeaResult:
    setting: str
    tried: dict[object, Comparison]  # development results for every value tried
    pick: object
    holdout: Comparison
    fresh: Comparison
    adopted: bool


def adoption(dev: Comparison, holdout: Comparison) -> bool:
    """The rule written in docs/experiments.md before round 1 was run."""
    return dev.delta <= -2 * dev.se and dev.seasons_better >= 6 and holdout.delta <= 0


def run_round(
    seasons: Mapping[int, Season],
    base: Params,
    ideas: Mapping[str, list[object]],
    *,
    dev: tuple[int, int] = (2013, 2021),
    holdout: tuple[int, int] = (2023, 2025),
    fresh: tuple[int, int] = (2026, 2026),
    log=print,
) -> tuple[list[IdeaResult], dict[str, Comparison] | None]:
    """Tune each idea on development seasons, check its pick on holdout and fresh seasons,
    then check every adopted idea together."""
    windows = {"dev": dev, "holdout": holdout, "fresh": fresh}
    baseline = {k: walk_forward(seasons, base, *w) for k, w in windows.items()}
    results = []
    for setting, values in ideas.items():
        tried = {
            value: compare(
                baseline["dev"], walk_forward(seasons, replace(base, **{setting: value}), *dev)
            )
            for value in values
        }
        pick = min(tried, key=lambda v: tried[v].delta)
        params = replace(base, **{setting: pick})
        hold = compare(baseline["holdout"], walk_forward(seasons, params, *holdout))
        new = compare(baseline["fresh"], walk_forward(seasons, params, *fresh))
        result = IdeaResult(setting, tried, pick, hold, new, adoption(tried[pick], hold))
        results.append(result)
        log(
            f"  {setting}={pick}: dev {tried[pick].delta:+.3f} (z {tried[pick].z:+.1f}), "
            f"holdout {hold.delta:+.3f}, adopted={result.adopted}"
        )
    adopted = {r.setting: r.pick for r in results if r.adopted}
    combined = None
    if len(adopted) > 1:
        params = replace(base, **adopted)
        combined = {
            k: compare(baseline[k], walk_forward(seasons, params, *w)) for k, w in windows.items()
        }
    return results, combined
