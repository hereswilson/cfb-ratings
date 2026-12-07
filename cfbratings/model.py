"""Opponent-adjusted power ratings.

Adapted from the pick'em project's baseline (``_fit_massey`` and ``_fit_regularized_scores``
in ``pickem/baseline.py``). Changes from that version:

* Solved exactly with least squares instead of a fixed 30 sweeps.
* Ratings are pulled toward a starting point (last season's rating, partly regressed to the
  division average) instead of toward zero, so early-season numbers keep a sensible scale.
* Blowout margins are capped before fitting, so running up the score earns little.
* FBS and FCS teams sit on one scale, linked by their head-to-head games.

A rating is points per game better or worse than an average FBS team on a neutral field.
The predicted margin of a game is ``home - away + home_field`` (no home field at neutral sites).
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field

import numpy as np

from cfbratings.games import DIVISION_I, FBS, FCS, Game


@dataclass(frozen=True)
class Params:
    """Model settings (docs/method.md).

    The first block was chosen by ``python -m cfbratings backtest`` on 2013-2025; the accuracy
    surface is flat near these values. The starting-point weights and ``preseason_inputs``
    come from round 2a and ``portal_inputs`` from round 2b (docs/experiments.md). The other switches are experiments whose
    defaults leave the model unchanged.
    """

    prior_weight: float = 4.0  # how many games' worth of evidence the starting point is worth
    carryover: float = 0.9  # share of last season's distance from average that carries over
    margin_cap: float = 45.0  # margins beyond this many points count as this many
    fcs_mean: float = -32.0  # FCS average vs FBS average, used when FCS history is too thin
    home_field_prior: float = 2.5  # home-field advantage, points
    home_field_weight: float = 200.0  # games' worth of evidence behind that value (near fixed)
    sigma: float = 16.3  # spread of actual margins around predictions, for win probabilities

    recency_halflife: float = 0.0  # weeks for an older game's weight to halve; 0 = all equal
    postseason_weight: float = 1.0  # weight of bowl and playoff games
    soft_margin: float = 0.0  # if > 0, margins shrink smoothly: s * asinh(margin / s)
    cap_cross_division: bool = True  # apply the blowout cap to FBS-vs-FCS games too
    two_year_blend: float = 0.0  # weight on the season before last in starting points
    units_blend: float = 0.0  # weight of offense + defense in the published rating
    fcs_prior_weight: float = 2.5  # if > 0, FCS teams' starting point counts this many games
    preseason_inputs: bool = True  # correct FBS starting points (cfbratings/preseason.py)
    portal_inputs: bool = True  # also correct them for transfers in and out (round 2b)


# The model before round 2a (Nov 2026): no preseason inputs, every starting point worth 2.5
# games. Rounds 1 and 2a are measured against it.
BEFORE_ROUND_2A = Params(
    prior_weight=2.5, fcs_prior_weight=0.0, preseason_inputs=False, portal_inputs=False
)


@dataclass(frozen=True)
class Ratings:
    season: int
    through_period: int | None  # games before this period were used; None means all
    rating: dict[str, float]
    offense: dict[str, float]
    defense: dict[str, float]
    home_field: float
    divisions: dict[str, str]
    games_used: dict[str, int] = field(default_factory=dict)

    def predict(self, home_id: str, away_id: str, *, neutral: bool) -> float:
        edge = 0.0 if neutral else self.home_field
        return self.rating[home_id] - self.rating[away_id] + edge


@dataclass(frozen=True)
class StartingPoint:
    rating: dict[str, float]
    offense: dict[str, float]
    defense: dict[str, float]


def win_probability(margin: float, sigma: float) -> float:
    """Chance the side favoured by ``margin`` points wins, assuming normal errors."""
    return 0.5 * (1.0 + math.erf(margin / (sigma * math.sqrt(2.0))))


def eligible(game: Game, divisions: Mapping[str, str]) -> bool:
    """Rated games: finished, both teams Division I."""
    return (
        game.completed
        and divisions.get(game.home_id) in DIVISION_I
        and divisions.get(game.away_id) in DIVISION_I
    )


def _division_means(previous: Ratings | None, params: Params) -> dict[str, float]:
    means = {FBS: 0.0, FCS: params.fcs_mean}
    if previous is None:
        return means
    established = [
        value
        for team, value in previous.rating.items()
        if previous.divisions.get(team) == FCS and previous.games_used.get(team, 0) >= 6
    ]
    if len(established) >= 40:  # a full FCS season was available last year
        means[FCS] = statistics.fmean(established)
    return means


def starting_point(
    previous: Ratings | None,
    divisions: Mapping[str, str],
    params: Params,
    *,
    before_previous: Ratings | None = None,
) -> StartingPoint:
    """Preseason ratings: last season's, regressed toward the division average.

    With ``two_year_blend`` the season before last is mixed in first. Teams new to the data
    start at their division's average. A team that changed division regresses toward the
    average of the division it was rated in.
    """
    means = _division_means(previous, params)
    blend = params.two_year_blend

    def past(team: str, kind: str) -> float:
        value = getattr(previous, kind)[team]
        older = getattr(before_previous, kind, {}) if before_previous is not None else {}
        if blend > 0 and team in older and before_previous.games_used.get(team, 0) > 0:
            value = (1 - blend) * value + blend * older[team]
        return value

    rating, offense, defense = {}, {}, {}
    for team, division in divisions.items():
        if division not in DIVISION_I:
            continue
        if previous is not None and previous.games_used.get(team, 0) > 0:
            mean = means[previous.divisions.get(team, division)]
            rating[team] = mean + params.carryover * (past(team, "rating") - mean)
            if team in previous.offense:
                offense[team] = mean / 2 + params.carryover * (past(team, "offense") - mean / 2)
                defense[team] = mean / 2 + params.carryover * (past(team, "defense") - mean / 2)
            else:  # previous season was fitted without units: split the rating evenly
                offense[team] = defense[team] = rating[team] / 2
        else:
            mean = means[division]
            rating[team], offense[team], defense[team] = mean, mean / 2, mean / 2
    return StartingPoint(rating, offense, defense)


def _solve(
    columns: np.ndarray,
    coefficients: np.ndarray,
    targets: np.ndarray,
    weights: np.ndarray,
    size: int,
    penalties: Mapping[int, tuple[float, float]],
) -> np.ndarray:
    """Weighted least squares on sparse rows plus ridge penalties.

    Row r has nonzero coefficients ``coefficients[r, k]`` in columns ``columns[r, k]`` and
    counts ``weights[r]`` times. ``penalties`` maps a column to (weight, target), pulling it
    toward the target.
    """
    matrix = np.zeros((size, size))
    vector = np.zeros(size)
    width = columns.shape[1] if columns.size else 0
    for p in range(width):
        np.add.at(vector, columns[:, p], coefficients[:, p] * targets * weights)
        for q in range(width):
            np.add.at(
                matrix,
                (columns[:, p], columns[:, q]),
                coefficients[:, p] * coefficients[:, q] * weights,
            )
    for column, (weight, target) in penalties.items():
        matrix[column, column] += weight
        vector[column] += weight * target
    return np.linalg.solve(matrix, vector)


def _position(period: int) -> float:
    """Weeks into the season; postseason games sit a few weeks after the last regular week."""
    return float(period) if period < 100 else 20.0 + min(period - 100, 5)


def game_weights(used: list[Game], through_period: int | None, params: Params) -> np.ndarray:
    """How much each game counts: older games fade (recency), bowls can count less."""
    weights = np.ones(len(used))
    if params.postseason_weight != 1.0:
        weights *= np.array([params.postseason_weight if g.period >= 100 else 1.0 for g in used])
    if params.recency_halflife > 0 and used:
        positions = np.array([_position(g.period) for g in used])
        now = _position(through_period) if through_period is not None else positions.max() + 1
        weights *= 0.5 ** ((now - positions) / params.recency_halflife)
    return weights


def _targets(
    used: list[Game],
    divisions: Mapping[str, str],
    params: Params,
    overrides: Mapping[str, float] | None = None,
) -> np.ndarray:
    """Margins as the model sees them: optionally shrunk smoothly, then capped.

    ``overrides`` replaces the target of a game (by game ID) with a value computed elsewhere
    (round 3: margins corrected for turnover luck or blended with efficiency stats).
    """
    margins = np.array([g.margin for g in used], dtype=float)
    if params.soft_margin > 0:
        margins = params.soft_margin * np.arcsinh(margins / params.soft_margin)
    caps = np.full(len(used), params.margin_cap)
    if not params.cap_cross_division:
        cross = np.array([divisions[g.home_id] != divisions[g.away_id] for g in used], dtype=bool)
        caps[cross] = np.inf
    targets = np.clip(margins, -caps, caps)
    if overrides:
        for i, game in enumerate(used):
            if game.game_id in overrides:
                targets[i] = overrides[game.game_id]
    return targets


def _prior_weights(
    teams: Iterable[str], divisions: Mapping[str, str], params: Params
) -> dict[str, float]:
    """Games' worth of evidence behind each team's starting point."""
    fcs = params.fcs_prior_weight if params.fcs_prior_weight > 0 else params.prior_weight
    return {t: fcs if divisions.get(t) == FCS else params.prior_weight for t in teams}


def fit(
    games: Iterable[Game],
    divisions: Mapping[str, str],
    start: StartingPoint,
    params: Params,
    *,
    season: int,
    through_period: int | None = None,
    units: bool = True,
    targets: Mapping[str, float] | None = None,
) -> Ratings:
    """Rate every Division I team from games before ``through_period`` (all if None).

    ``targets`` optionally replaces some games' margins (see ``_targets``).
    """
    used = [
        g
        for g in games
        if eligible(g, divisions) and (through_period is None or g.period < through_period)
    ]
    teams = sorted(start.rating)
    index = {team: i for i, team in enumerate(teams)}
    n = len(teams)
    counts = dict.fromkeys(teams, 0)
    for game in used:
        counts[game.home_id] += 1
        counts[game.away_id] += 1
    weights = game_weights(used, through_period, params)

    # Margin model: margin = home - away + home_field * (not neutral).
    home_idx = np.array([index[g.home_id] for g in used], dtype=int)
    away_idx = np.array([index[g.away_id] for g in used], dtype=int)
    edge = np.array([0.0 if g.neutral else 1.0 for g in used])
    ones = np.ones(len(used))
    columns = np.stack([home_idx, away_idx, np.full(len(used), n)], axis=1)
    coefficients = np.stack([ones, -ones, edge], axis=1)
    prior = _prior_weights(teams, divisions, params)
    penalties = {index[t]: (prior[t], start.rating[t]) for t in teams}
    penalties[n] = (params.home_field_weight, params.home_field_prior)
    solution = _solve(
        columns, coefficients, _targets(used, divisions, params, targets), weights, n + 1, penalties
    )
    fbs = [index[t] for t in teams if divisions.get(t) == FBS]
    shift = float(np.mean(solution[fbs])) if fbs else 0.0
    rating = {t: float(solution[index[t]]) - shift for t in teams}
    home_field = float(solution[n])

    offense: dict[str, float] = {}
    defense: dict[str, float] = {}
    if units or params.units_blend > 0:
        offense, defense, units_home = _fit_units(
            used,
            weights,
            teams,
            index,
            start,
            params,
            fbs,
            _prior_weights(teams, divisions, params),
        )
        if params.units_blend > 0:
            b = params.units_blend
            rating = {t: (1 - b) * rating[t] + b * (offense[t] + defense[t]) for t in teams}
            home_field = (1 - b) * home_field + b * units_home
    return Ratings(
        season=season,
        through_period=through_period,
        rating=rating,
        offense=offense,
        defense=defense,
        home_field=home_field,
        divisions={t: divisions[t] for t in teams},
        games_used=counts,
    )


def _fit_units(
    used: list[Game],
    weights: np.ndarray,
    teams: list[str],
    index: Mapping[str, int],
    start: StartingPoint,
    params: Params,
    fbs: list[int],
    prior: Mapping[str, float],
) -> tuple[dict[str, float], dict[str, float], float]:
    """Offense and defense: points scored and prevented per game vs an average FBS unit.

    Each team's score = base + its offense - opponent's defense (+ home field for the home
    team). Scores are not capped, so offense + defense will not exactly equal the rating.
    Returns offense, defense and the home-field advantage this model finds.
    """
    n = len(teams)
    base, home = 2 * n, 2 * n + 1
    count = len(used)
    h = np.array([index[g.home_id] for g in used], dtype=int)
    a = np.array([index[g.away_id] for g in used], dtype=int)
    edge = np.array([0.0 if g.neutral else 1.0 for g in used])
    ones = np.ones(count)
    # One row for each team's score: base + own offense - opponent defense (+ home field).
    columns = np.concatenate(
        [
            np.stack([np.full(count, base), h, n + a, np.full(count, home)], axis=1),
            np.stack([np.full(count, base), a, n + h, np.full(count, home)], axis=1),
        ]
    )
    coefficients = np.concatenate(
        [
            np.stack([ones, ones, -ones, edge], axis=1),
            np.stack([ones, ones, -ones, np.zeros(count)], axis=1),
        ]
    )
    scores = np.array([g.home_score for g in used] + [g.away_score for g in used], dtype=float)
    penalties = {index[t]: (prior[t], start.offense[t]) for t in teams}
    penalties.update({n + index[t]: (prior[t], start.defense[t]) for t in teams})
    penalties[base] = (1e-3, 28.0)
    penalties[home] = (params.home_field_weight, params.home_field_prior)
    solution = _solve(
        columns, coefficients, scores, np.concatenate([weights, weights]), 2 * n + 2, penalties
    )
    off_shift = float(np.mean(solution[fbs])) if fbs else 0.0
    def_shift = float(np.mean(solution[[n + i for i in fbs]])) if fbs else 0.0
    offense = {t: float(solution[index[t]]) - off_shift for t in teams}
    defense = {t: float(solution[n + index[t]]) - def_shift for t in teams}
    return offense, defense, float(solution[home])


@dataclass(frozen=True)
class Season:
    games: list[Game]
    divisions: dict[str, str]


# Preseason corrections: (season, starting point, last season's ratings, divisions) -> points
# to add to each team's starting rating. Used by experiments (cfbratings/preseason.py).
Adjust = Callable[[int, StartingPoint, "Ratings | None", Mapping[str, str]], Mapping[str, float]]


def adjusted(start: StartingPoint, correction: Mapping[str, float]) -> StartingPoint:
    """Add a correction to starting ratings; offense and defense each take half."""
    rating, offense, defense = dict(start.rating), dict(start.offense), dict(start.defense)
    for team, value in correction.items():
        rating[team] += value
        offense[team] += value / 2
        defense[team] += value / 2
    return StartingPoint(rating, offense, defense)


class History:
    """Final ratings season by season, each season starting from the one before."""

    def __init__(
        self,
        seasons: Mapping[int, Season],
        params: Params,
        *,
        units: bool = True,
        adjust: Adjust | None = None,
        targets: Mapping[int, Mapping[str, float]] | None = None,
    ):
        self.seasons = seasons
        self.params = params
        self.units = units
        self.adjust = adjust
        self.targets = targets or {}
        self._finals: dict[int, Ratings] = {}
        self._starts: dict[int, StartingPoint] = {}

    def final(self, season: int) -> Ratings | None:
        if season not in self.seasons:
            return None
        if season not in self._finals:
            self._finals[season] = self.at(season, None)
        return self._finals[season]

    def start(self, season: int) -> StartingPoint:
        """The season's starting point (cached: it only depends on earlier seasons)."""
        if season not in self._starts:
            data = self.seasons[season]
            previous = self.final(season - 1)
            before = self.final(season - 2) if self.params.two_year_blend > 0 else None
            start = starting_point(previous, data.divisions, self.params, before_previous=before)
            if self.adjust is not None:
                start = adjusted(start, self.adjust(season, start, previous, data.divisions))
            self._starts[season] = start
        return self._starts[season]

    def at(self, season: int, through_period: int | None) -> Ratings:
        data = self.seasons[season]
        start = self.start(season)
        return fit(
            data.games,
            data.divisions,
            start,
            self.params,
            season=season,
            through_period=through_period,
            units=self.units,
            targets=self.targets.get(season),
        )
