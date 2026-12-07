"""Preseason corrections to FBS starting points from CollegeFootballData inputs.

Round 2a in docs/experiments.md. The current starting point is last season's rating pulled 10%
toward the FBS average. Here a linear fit adds a correction for what that misses: how much of
last season's production returns, how talented the roster is, and how well the team has
recruited. The correction is fitted on (final rating - starting point) in past seasons.

Inputs come from data/raw/cfbd/ (``python -m cfbratings fetch-cfbd``). FCS teams get no
correction: CollegeFootballData has no FCS returning production.
"""

from __future__ import annotations

import json
import statistics
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from cfbratings.backtest import Comparison, Prediction, compare, walk_forward
from cfbratings.games import FBS
from cfbratings.model import (
    BEFORE_ROUND_2A,
    History,
    Params,
    Ratings,
    Season,
    StartingPoint,
    adjusted,
)

RETURNING = ("returning", "usage", "returning_passing", "returning_x_rating")
TALENT = ("talent", "recruiting")
IDEAS: dict[str, tuple[str, ...]] = {
    "A returning production": RETURNING,
    "B talent and recruiting": TALENT,
    "C everything": RETURNING + TALENT,
}


def _read(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def load_inputs(cfbd_dir: Path, seasons: Iterable[int]) -> dict[int, dict[str, dict[str, float]]]:
    """Raw inputs per season and ESPN team ID (CollegeFootballData uses ESPN's IDs)."""
    ids = {t["school"]: str(t["id"]) for t in _read(cfbd_dir / "teams" / "all.json")}
    classes: dict[int, dict[str, float]] = {}
    for path in sorted((cfbd_dir / "recruiting").glob("*.json")):
        classes[int(path.stem)] = {
            ids[r["team"]]: float(r["points"]) for r in _read(path) if r.get("team") in ids
        }
    out: dict[int, dict[str, dict[str, float]]] = {}
    fields = {
        "returning": (
            ("returning", "percentPPA"),
            ("usage", "usage"),
            ("returning_passing", "percentPassingPPA"),
        ),
        "talent": (("talent", "talent"),),
    }
    for season in seasons:
        values: dict[str, dict[str, float]] = {}
        for folder, pairs in fields.items():
            for r in _read(cfbd_dir / folder / f"{season}.json"):
                if r.get("team") not in ids:
                    continue
                for name, key in pairs:
                    if r.get(key) is not None:
                        values.setdefault(ids[r["team"]], {})[name] = float(r[key])
        portal = cfbd_dir / "portal" / f"{season}.json"
        if portal.exists():
            for team_id, moves in _portal(_read(portal), ids, season).items():
                values.setdefault(team_id, {}).update(moves)
        recent = [classes[y] for y in range(season - 3, season + 1) if y in classes]
        for team in {t for c in recent for t in c}:
            points = [c[team] for c in recent if team in c]
            values.setdefault(team, {})["recruiting"] = statistics.fmean(points)
        out[season] = values
    return out


# Round 2b: a transfer counts by its 247Sports stars; unrated players count a little.
STAR_POINTS = {5: 3.0, 4: 2.0, 3: 1.0, 2: 0.5}
UNRATED_POINTS = 0.25


def _portal(rows: list[dict], ids: Mapping[str, str], season: int) -> dict[str, dict[str, float]]:
    """Points arriving at and leaving each team before the season (every team starts at 0).

    Entries after Aug 15 of the season are not known in the preseason; withdrawn entries are
    players who stayed.
    """
    moves = {team_id: {"portal_in": 0.0, "portal_out": 0.0} for team_id in ids.values()}
    cutoff = f"{season}-08-15"
    for r in rows:
        if r.get("eligibility") == "Withdrawn" or (r.get("transferDate") or "")[:10] > cutoff:
            continue
        points = STAR_POINTS.get(r.get("stars") or 0, UNRATED_POINTS)
        if r.get("destination") in ids:
            moves[ids[r["destination"]]]["portal_in"] += points
        if r.get("origin") in ids:
            moves[ids[r["origin"]]]["portal_out"] += points
    for m in moves.values():
        m["portal_net"] = m["portal_in"] - m["portal_out"]
    return moves


def design(
    names: Sequence[str],
    inputs: Mapping[str, Mapping[str, float]],
    start: StartingPoint,
    previous: Ratings | None,
    divisions: Mapping[str, str],
) -> tuple[list[str], np.ndarray]:
    """Rows for FBS teams rated last season; columns are ``names``, centered within the season.

    Missing values count as the FBS average (zero after centering). Talent and recruiting are
    also scaled to standard deviations.
    """
    teams = sorted(
        t
        for t, d in divisions.items()
        if d == FBS
        and t in start.rating
        and previous is not None
        and previous.games_used.get(t, 0) > 0
    )
    if not teams:
        return [], np.zeros((0, len(names)))

    def column(raw: str, scale: bool) -> np.ndarray:
        present = [inputs[t][raw] for t in teams if raw in inputs.get(t, {})]
        if len(present) < 10:
            return np.zeros(len(teams))
        mean = statistics.fmean(present)
        sd = statistics.pstdev(present) if scale else 1.0
        return np.array(
            [(inputs[t][raw] - mean) / sd if raw in inputs.get(t, {}) else 0.0 for t in teams]
        )

    rating = np.array([start.rating[t] for t in teams])
    rating = rating - rating.mean()
    built = {
        "returning": column("returning", False),
        "usage": column("usage", False),
        "returning_passing": column("returning_passing", False),
        "talent": column("talent", True),
        "recruiting": column("recruiting", True),
        "portal_in": column("portal_in", True),
        "portal_out": column("portal_out", True),
        "portal_net": column("portal_net", True),
    }
    built["returning_x_rating"] = built["returning"] * rating
    return teams, np.stack([built[n] for n in names], axis=1)


@dataclass
class Projection:
    """Corrections to FBS starting points, with coefficients chosen per target season."""

    names: tuple[str, ...]
    inputs: Mapping[int, Mapping[str, Mapping[str, float]]]
    coefficients: Mapping[int, np.ndarray]
    default: np.ndarray

    def __call__(
        self,
        season: int,
        start: StartingPoint,
        previous: Ratings | None,
        divisions: Mapping[str, str],
    ) -> dict[str, float]:
        teams, x = design(self.names, self.inputs.get(season, {}), start, previous, divisions)
        if not teams:
            return {}
        beta = self.coefficients.get(season, self.default)
        correction = x @ beta
        correction = correction - correction.mean()  # FBS as a whole does not move
        return {t: float(c) for t, c in zip(teams, correction, strict=True)}


def training_rows(
    names: Sequence[str],
    inputs: Mapping[int, Mapping[str, Mapping[str, float]]],
    starts: Mapping[int, StartingPoint],
    finals: Mapping[int, Ratings],
    previous: Mapping[int, Ratings | None],
    divisions: Mapping[int, Mapping[str, str]],
) -> dict[int, tuple[np.ndarray, np.ndarray]]:
    """Per season: inputs and the target (final rating - starting point) for FBS teams."""
    rows = {}
    for season, start in starts.items():
        teams, x = design(names, inputs.get(season, {}), start, previous[season], divisions[season])
        if teams:
            y = np.array([finals[season].rating[t] - start.rating[t] for t in teams])
            rows[season] = (x, y - y.mean())
    return rows


def fit_coefficients(
    rows: Mapping[int, tuple[np.ndarray, np.ndarray]], seasons: Iterable[int]
) -> np.ndarray:
    """Least squares on the given seasons (targets and inputs are already centered)."""
    chosen = [rows[s] for s in seasons if s in rows]
    x = np.concatenate([c[0] for c in chosen])
    y = np.concatenate([c[1] for c in chosen])
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    return beta


def leave_one_out(
    names: Sequence[str],
    inputs: Mapping[int, Mapping[str, Mapping[str, float]]],
    rows: Mapping[int, tuple[np.ndarray, np.ndarray]],
    dev: Sequence[int],
) -> Projection:
    """Development seasons use coefficients fitted without them; later seasons use all of dev."""
    coefficients = {s: fit_coefficients(rows, [d for d in dev if d != s]) for s in dev}
    return Projection(tuple(names), inputs, coefficients, fit_coefficients(rows, dev))


@dataclass
class Result:
    idea: str
    names: tuple[str, ...]
    tried: dict[float, Comparison]
    pick: float
    holdout: Comparison
    fresh: Comparison
    extra: dict[str, Comparison]  # reported only: early weeks, FBS vs FBS
    coefficients: np.ndarray
    adopted: bool


def _subset(base: list[Prediction], variant: list[Prediction], keep) -> Comparison:
    return compare([p for p in base if keep(p)], [p for p in variant if keep(p)])


def run_round_2a(
    seasons: Mapping[int, Season],
    cfbd_dir: Path,
    base: Params,
    *,
    dev: tuple[int, int] = (2014, 2021),
    holdout: tuple[int, int] = (2023, 2025),
    fresh: tuple[int, int] = (2026, 2026),
    weights: Sequence[float] = (2.5, 4.0, 6.0),
    log=print,
) -> list[Result]:
    """Round 2a of docs/experiments.md, exactly as written there before it was run."""
    years = range(dev[0], fresh[1] + 1)
    inputs = load_inputs(cfbd_dir, years)
    history = History(seasons, base, units=False)
    dev_years = [s for s in range(dev[0], dev[1] + 1) if s in seasons]
    starts = {s: history.start(s) for s in dev_years}
    finals = {s: history.final(s) for s in dev_years}
    previous = {s: history.final(s - 1) for s in dev_years}
    divisions = {s: seasons[s].divisions for s in dev_years}
    windows = {"dev": dev, "holdout": holdout, "fresh": fresh}
    baseline = {k: walk_forward(seasons, base, *w) for k, w in windows.items()}
    early = lambda p: p.period <= 3  # noqa: E731
    both_fbs = lambda p: p.matchup == "FBS-FBS"  # noqa: E731
    results = []
    for idea, names in IDEAS.items():
        rows = training_rows(names, inputs, starts, finals, previous, divisions)
        projection = leave_one_out(names, inputs, rows, dev_years)
        runs = {
            w: walk_forward(seasons, replace(base, prior_weight=w), *dev, adjust=projection)
            for w in weights
        }
        tried = {w: compare(baseline["dev"], run) for w, run in runs.items()}
        pick = min(tried, key=lambda w: tried[w].delta)
        params = replace(base, prior_weight=pick)
        hold_run = walk_forward(seasons, params, *holdout, adjust=projection)
        fresh_run = walk_forward(seasons, params, *fresh, adjust=projection)
        hold = compare(baseline["holdout"], hold_run)
        new = compare(baseline["fresh"], fresh_run)
        extra = {
            "dev weeks 1-3": _subset(baseline["dev"], runs[pick], early),
            "holdout weeks 1-3": _subset(baseline["holdout"], hold_run, early),
            "dev FBS-FBS": _subset(baseline["dev"], runs[pick], both_fbs),
            "holdout FBS-FBS": _subset(baseline["holdout"], hold_run, both_fbs),
        }
        dev_pick = tried[pick]
        adopted = (
            dev_pick.delta <= -2 * dev_pick.se and dev_pick.seasons_better >= 6 and hold.delta <= 0
        )
        result = Result(idea, names, tried, pick, hold, new, extra, projection.default, adopted)
        results.append(result)
        log(
            f"  {idea}: weight {pick}, dev {dev_pick.delta:+.3f} (z {dev_pick.z:+.1f}, "
            f"{dev_pick.seasons_better}/{dev_pick.seasons}), holdout {hold.delta:+.3f}, "
            f"adopted={adopted}"
        )
    return results


ADOPTED = IDEAS["C everything"]
DEV = (2014, 2021)


def build_projection(
    seasons: Mapping[int, Season],
    cfbd_dir: Path,
    *,
    names: Sequence[str] = ADOPTED,
    base: Params = BEFORE_ROUND_2A,
    dev: tuple[int, int] = DEV,
) -> Projection | None:
    """The corrections adopted in round 2a, built exactly as tested: coefficients fitted on
    2014-2021 against the model before round 2a. None when the input files are missing."""
    if not (cfbd_dir / "teams" / "all.json").exists():
        return None
    last = max(seasons)
    inputs = load_inputs(cfbd_dir, range(dev[0], last + 1))
    history = History(seasons, base, units=False)
    years = [s for s in range(dev[0], dev[1] + 1) if s in seasons]
    rows = training_rows(
        names,
        inputs,
        {s: history.start(s) for s in years},
        {s: history.final(s) for s in years},
        {s: history.final(s - 1) for s in years},
        {s: seasons[s].divisions for s in years},
    )
    return leave_one_out(names, inputs, rows, years)


PORTAL_IDEAS: dict[str, tuple[str, ...]] = {
    "D net transfers": ("portal_net",),
    "E arrivals and departures": ("portal_in", "portal_out"),
    "F roster talent, portal era": ("talent",),
}


@dataclass
class Stacked:
    """A second correction fitted on top of the first (round 2b on top of round 2a)."""

    first: Projection
    second: Projection

    def __call__(
        self,
        season: int,
        start: StartingPoint,
        previous: Ratings | None,
        divisions: Mapping[str, str],
    ) -> dict[str, float]:
        one = self.first(season, start, previous, divisions)
        two = self.second(season, adjusted(start, one), previous, divisions)
        return {t: one.get(t, 0.0) + two.get(t, 0.0) for t in set(one) | set(two)}


PORTAL_ADOPTED = PORTAL_IDEAS["E arrivals and departures"]
PORTAL_FIT = (2021, 2022)


def build_portal_projection(
    seasons: Mapping[int, Season],
    first: Projection,
    params: Params,
    *,
    names: Sequence[str] = PORTAL_ADOPTED,
    fit_years: Sequence[int] = PORTAL_FIT,
) -> Projection:
    """Round 2b's transfer correction, fitted on 2021-2022 on top of ``first`` (round 2a)."""
    history = History(seasons, params, units=False, adjust=first)
    years = [s for s in fit_years if s in seasons]
    rows = training_rows(
        names,
        first.inputs,
        {s: history.start(s) for s in years},
        {s: history.final(s) for s in years},
        {s: history.final(s - 1) for s in years},
        {s: seasons[s].divisions for s in years},
    )
    return leave_one_out(names, first.inputs, rows, years)


def build_model_adjust(
    seasons: Mapping[int, Season], cfbd_dir: Path, params: Params
) -> Projection | Stacked | None:
    """The preseason corrections the current model uses, per ``params``."""
    if not params.preseason_inputs:
        return None
    first = build_projection(seasons, cfbd_dir)
    if first is None or not params.portal_inputs:
        return first
    return Stacked(first, build_portal_projection(seasons, first, params))


def run_round_2b(
    seasons: Mapping[int, Season],
    cfbd_dir: Path,
    params: Params,
    *,
    fit_years: Sequence[int] = (2021, 2022),
    check: tuple[int, int] = (2023, 2025),
    fresh: tuple[int, int] = (2026, 2026),
    log=print,
) -> list[Result]:
    """Round 2b of docs/experiments.md, exactly as written there before it was run."""
    first = build_projection(seasons, cfbd_dir)
    if first is None:
        raise FileNotFoundError("CollegeFootballData files are missing")
    baseline = {
        "check": walk_forward(seasons, params, *check, adjust=first),
        "fresh": walk_forward(seasons, params, *fresh, adjust=first),
    }
    early = lambda p: p.period <= 3  # noqa: E731
    both_fbs = lambda p: p.matchup == "FBS-FBS"  # noqa: E731
    results = []
    for idea, names in PORTAL_IDEAS.items():
        second = build_portal_projection(seasons, first, params, names=names, fit_years=fit_years)
        stacked = Stacked(first, second)
        run = walk_forward(seasons, params, *check, adjust=stacked)
        new = walk_forward(seasons, params, *fresh, adjust=stacked)
        result_check = compare(baseline["check"], run)
        extra = {
            "check weeks 1-3": _subset(baseline["check"], run, early),
            "check FBS-FBS": _subset(baseline["check"], run, both_fbs),
            "2026 FBS-FBS": _subset(baseline["fresh"], new, both_fbs),
        }
        adopted = result_check.delta <= -2 * result_check.se and result_check.seasons_better >= 2
        result = Result(
            idea,
            names,
            {params.prior_weight: result_check},
            params.prior_weight,
            result_check,
            compare(baseline["fresh"], new),
            extra,
            second.default,
            adopted,
        )
        results.append(result)
        log(
            f"  {idea}: check {result_check.delta:+.3f} (z {result_check.z:+.1f}, "
            f"{result_check.seasons_better}/{result_check.seasons}), adopted={adopted}"
        )
    return results
