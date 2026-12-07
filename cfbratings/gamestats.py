"""Per-game stats beyond the final score: turnover luck and efficiency (round 3).

The rating model fits one number per game, its margin. This module builds alternatives to that
number for the experiments in docs/experiments.md (round 3):

* margins corrected for turnover luck, from ESPN team box scores
  (sportsdataverse files, data/raw/espn_box/);
* margins blended with an efficiency margin (EPA, success rate, havoc), from CollegeFootballData
  per-game stats (data/raw/cfbd/advanced, advanced_all, havoc).

Every value is from the home team's point of view, like the margin itself.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from cfbratings.backtest import Comparison, Prediction, compare, walk_forward
from cfbratings.games import Game
from cfbratings.model import Adjust, Params, Season

BOX_URL = (
    "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
    "espn_cfb_team_box/team_box_{season}.csv"
)


def _int(text: str | None) -> int | None:
    try:
        return int(float(text)) if text not in (None, "") else None
    except ValueError:
        return None


def load_turnovers(box_dir: Path, season: int) -> dict[str, dict[str, tuple[int, int]]]:
    """Game ID -> {"home"/"away": (fumbles lost, interceptions thrown)}. Games missing a side
    or a value are left out."""
    path = box_dir / f"team_box_{season}.csv"
    if not path.exists():
        return {}
    sides: dict[str, dict[str, tuple[int, int]]] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            fumbles, picks = _int(row.get("fumblesLost")), _int(row.get("interceptions"))
            if fumbles is None or picks is None or row.get("home_away") not in ("home", "away"):
                continue
            sides.setdefault(row["game_id"], {})[row["home_away"]] = (fumbles, picks)
    return {g: s for g, s in sides.items() if len(s) == 2}


def _read(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def team_ids(cfbd_dir: Path) -> dict[str, str]:
    return {t["school"]: str(t["id"]) for t in _read(cfbd_dir / "teams" / "all.json")}


def load_efficiency(
    cfbd_dir: Path, season: int, ids: Mapping[str, str]
) -> dict[str, dict[str, dict[str, float]]]:
    """Game ID -> team ID -> per-game stats from CollegeFootballData.

    Keys: ``epa`` and ``success`` (garbage time removed), ``epa_all`` (garbage time kept),
    ``havoc`` (share of the opponent's plays that the team's defense disrupted).
    """
    out: dict[str, dict[str, dict[str, float]]] = {}

    def put(game: object, team: object, name: str, value: object) -> None:
        if game is None or team not in ids or value is None:
            return
        out.setdefault(str(game), {}).setdefault(ids[str(team)], {})[name] = float(value)

    for row in _read(cfbd_dir / "advanced" / f"{season}.json"):
        offense = row.get("offense") or {}
        put(row.get("gameId"), row.get("team"), "epa", offense.get("totalPPA"))
        put(row.get("gameId"), row.get("team"), "success", offense.get("successRate"))
    for row in _read(cfbd_dir / "advanced_all" / f"{season}.json"):
        offense = row.get("offense") or {}
        put(row.get("gameId"), row.get("team"), "epa_all", offense.get("totalPPA"))
    for row in _read(cfbd_dir / "havoc" / f"{season}.json"):
        defense = row.get("defense") or {}
        put(row.get("gameId"), row.get("team"), "havoc", defense.get("havocRate"))
    return out


def stat_margin(
    game: Game, stats: Mapping[str, Mapping[str, Mapping[str, float]]], name: str
) -> float | None:
    """Home minus away for one stat, if both teams have it."""
    teams = stats.get(game.game_id, {})
    home, away = teams.get(game.home_id, {}), teams.get(game.away_id, {})
    if name not in home or name not in away:
        return None
    return home[name] - away[name]


@dataclass(frozen=True)
class Inputs:
    """Everything round 3 reads, by season."""

    turnovers: Mapping[int, Mapping[str, Mapping[str, tuple[int, int]]]]
    efficiency: Mapping[int, Mapping[str, Mapping[str, Mapping[str, float]]]]


def load_inputs(box_dir: Path, cfbd_dir: Path, seasons: Iterable[int]) -> Inputs:
    ids = team_ids(cfbd_dir)
    years = list(seasons)
    return Inputs(
        turnovers={s: load_turnovers(box_dir, s) for s in years},
        efficiency={s: load_efficiency(cfbd_dir, s, ids) for s in years},
    )


def turnover_targets(
    seasons: Mapping[int, Season],
    inputs: Inputs,
    params: Params,
    *,
    k: float,
    interceptions: bool,
) -> dict[int, dict[str, float]]:
    """Margin minus k points per turnover of difference (fumbles only, or all turnovers)."""
    out: dict[int, dict[str, float]] = {}
    for season, data in seasons.items():
        box = inputs.turnovers.get(season, {})
        targets = {}
        for game in data.games:
            sides = box.get(game.game_id)
            if not game.completed or sides is None or game.home_score is None:
                continue
            (home_fum, home_int), (away_fum, away_int) = sides["home"], sides["away"]
            gained = away_fum - home_fum + (away_int - home_int if interceptions else 0)
            value = game.margin - k * gained
            targets[game.game_id] = float(np.clip(value, -params.margin_cap, params.margin_cap))
        out[season] = targets
    return out


def efficiency_scale(
    seasons: Mapping[int, Season],
    inputs: Inputs,
    names: Sequence[str],
    years: Iterable[int],
) -> np.ndarray:
    """Least squares of final margin on the stat margins (no intercept), over ``years``."""
    rows, margins = [], []
    for season in years:
        stats = inputs.efficiency.get(season, {})
        for game in seasons[season].games:
            if not game.completed or game.home_score is None:
                continue
            values = [stat_margin(game, stats, n) for n in names]
            if all(v is not None for v in values):
                rows.append(values)
                margins.append(game.margin)
    if len(rows) < 100:
        raise ValueError(f"too few games with {names} in {list(years)}")
    beta, *_ = np.linalg.lstsq(np.array(rows), np.array(margins, dtype=float), rcond=None)
    return beta


def blend_targets(
    seasons: Mapping[int, Season],
    inputs: Inputs,
    params: Params,
    *,
    names: Sequence[str],
    scale: np.ndarray,
    weight: float,
) -> dict[int, dict[str, float]]:
    """(1 - weight) x capped margin + weight x capped efficiency margin (in points)."""
    cap = params.margin_cap
    out: dict[int, dict[str, float]] = {}
    for season, data in seasons.items():
        stats = inputs.efficiency.get(season, {})
        targets = {}
        for game in data.games:
            if not game.completed or game.home_score is None:
                continue
            values = [stat_margin(game, stats, n) for n in names]
            if any(v is None for v in values):
                continue
            efficiency = float(np.clip(np.dot(scale, values), -cap, cap))
            margin = float(np.clip(game.margin, -cap, cap))
            targets[game.game_id] = (1 - weight) * margin + weight * efficiency
        out[season] = targets
    return out


EFFICIENCY_IDEAS: dict[str, tuple[str, ...]] = {
    "G3 EPA blend": ("epa",),
    "G4 success-rate blend": ("success",),
    "G5 EPA blend, garbage time kept": ("epa_all",),
    "G6 EPA and havoc blend": ("epa", "havoc"),
}
TURNOVER_IDEAS: dict[str, bool] = {"G1 fumble luck": False, "G2 turnover luck": True}


@dataclass
class Result:
    idea: str
    tried: dict[float, Comparison]
    pick: float
    holdout: Comparison
    fresh: Comparison
    extra: dict[str, Comparison]
    scale: np.ndarray | None
    adopted: bool


def _subset(base: list[Prediction], variant: list[Prediction], keep) -> Comparison:
    return compare([p for p in base if keep(p)], [p for p in variant if keep(p)])


def run_round_3(
    seasons: Mapping[int, Season],
    inputs: Inputs,
    params: Params,
    adjust: Adjust | None,
    *,
    dev: tuple[int, int] = (2014, 2021),
    holdout: tuple[int, int] = (2023, 2025),
    fresh: tuple[int, int] = (2026, 2026),
    ks: Sequence[float] = (2.0, 3.0, 4.0),
    weights: Sequence[float] = (0.25, 0.5, 0.75),
    only: Iterable[str] | None = None,
    log=print,
) -> list[Result]:
    """Round 3 of docs/experiments.md, exactly as written there before it was run."""
    windows = {"dev": dev, "holdout": holdout, "fresh": fresh}
    baseline = {k: walk_forward(seasons, params, *w, adjust=adjust) for k, w in windows.items()}
    late = lambda p: 9 <= p.period < 100  # noqa: E731
    both_fbs = lambda p: p.matchup == "FBS-FBS"  # noqa: E731
    dev_years = [s for s in range(dev[0], dev[1] + 1) if s in seasons]
    wanted = set(only) if only is not None else None

    def run(idea: str, options: Mapping[float, dict], scale: np.ndarray | None) -> Result:
        def predict(targets, window):
            return walk_forward(seasons, params, *window, adjust=adjust, targets=targets)

        runs = {value: predict(targets, dev) for value, targets in options.items()}
        tried = {value: compare(baseline["dev"], r) for value, r in runs.items()}
        pick = min(tried, key=lambda v: tried[v].delta)
        hold_run, fresh_run = predict(options[pick], holdout), predict(options[pick], fresh)
        hold, new = compare(baseline["holdout"], hold_run), compare(baseline["fresh"], fresh_run)
        extra = {
            "dev weeks 9+": _subset(baseline["dev"], runs[pick], late),
            "holdout weeks 9+": _subset(baseline["holdout"], hold_run, late),
            "holdout FBS-FBS": _subset(baseline["holdout"], hold_run, both_fbs),
            "2026 FBS-FBS": _subset(baseline["fresh"], fresh_run, both_fbs),
        }
        d = tried[pick]
        adopted = d.delta <= -2 * d.se and d.seasons_better >= 6 and hold.delta <= 0
        log(
            f"  {idea}: pick {pick}, dev {d.delta:+.3f} (z {d.z:+.1f}, {d.seasons_better}/"
            f"{d.seasons}), holdout {hold.delta:+.3f}, adopted={adopted}"
        )
        return Result(idea, tried, pick, hold, new, extra, scale, adopted)

    results = []
    for idea, with_picks in TURNOVER_IDEAS.items():
        if wanted is not None and idea not in wanted:
            continue
        options = {
            k: turnover_targets(seasons, inputs, params, k=k, interceptions=with_picks) for k in ks
        }
        results.append(run(idea, options, None))
    for idea, names in EFFICIENCY_IDEAS.items():
        if wanted is not None and idea not in wanted:
            continue
        try:
            scale = efficiency_scale(seasons, inputs, names, dev_years)
        except ValueError as error:
            log(f"  {idea}: skipped ({error})")
            continue
        options = {
            w: blend_targets(seasons, inputs, params, names=names, scale=scale, weight=w)
            for w in weights
        }
        results.append(run(idea, options, scale))
    return results
