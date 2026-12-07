"""Command line: fetch games, rate teams, test the model.

python -m cfbratings fetch --season 2026
python -m cfbratings rate --season 2026
python -m cfbratings backtest --first 2014 --last 2025
python -m cfbratings check --season 2010-2026
python -m cfbratings fetch-cfbd --season 2014-2026
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
from collections import Counter
from pathlib import Path

import numpy as np

from cfbratings import backtest, checks, report
from cfbratings.games import (
    DIVISION_I,
    Game,
    Team,
    read_games,
    read_overrides,
    read_teams,
    write_games,
    write_teams,
)
from cfbratings.model import BEFORE_ROUND_2A, Adjust, History, Params, Season, eligible
from cfbratings.sources import cfbd, espn, http_get, ncaa, sportsdataverse

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUTPUT = ROOT / "output"
CONFIG = ROOT / "config"
OVERRIDES = CONFIG / "division_overrides.csv"
CORRECTIONS = CONFIG / "game_corrections.csv"
REVIEWED = CONFIG / "data_reviewed.csv"
NCAA_NAMES = CONFIG / "ncaa_names.csv"


def _season_range(text: str) -> list[int]:
    if "-" in text:
        first, last = (int(x) for x in text.split("-", 1))
        return list(range(first, last + 1))
    return [int(text)]


def load_season_data(season: int) -> tuple[list[Game], dict[str, Team], list[str]]:
    """A season's games with corrections applied, its teams with division overrides applied,
    and notes on corrections that no longer match the data."""
    games, stale = checks.apply_corrections(
        read_games(DATA / "games" / f"{season}.csv"), checks.read_corrections(CORRECTIONS)
    )
    overrides = read_overrides(OVERRIDES)
    teams = {
        t: dataclasses.replace(team, division=overrides.get(t, team.division))
        for t, team in read_teams(DATA / "teams" / f"{season}.csv").items()
    }
    return games, teams, stale


def load_seasons(up_to: int | None = None) -> dict[int, Season]:
    seasons: dict[int, Season] = {}
    for path in sorted((DATA / "games").glob("*.csv")):
        season = int(path.stem)
        if up_to is not None and season > up_to:
            continue
        games, teams, _ = load_season_data(season)
        divisions = {t: team.division for t, team in teams.items()}
        seasons[season] = Season(games=games, divisions=divisions)
    return seasons


def current_model(seasons: dict[int, Season]) -> tuple[Params, Adjust | None]:
    """The model's settings and its FBS preseason corrections.

    Without the CollegeFootballData files it falls back to the model before round 2a.
    """
    from cfbratings import preseason

    params = Params()
    if not params.preseason_inputs:
        return params, None
    projection = preseason.build_model_adjust(seasons, DATA / "raw" / "cfbd", params)
    if projection is None:
        print(
            "Note: no CollegeFootballData files (python -m cfbratings fetch-cfbd), so FBS "
            "starting points use last season's ratings only.\n"
        )
        return BEFORE_ROUND_2A, None
    inputs = (
        projection.first.inputs if isinstance(projection, preseason.Stacked) else projection.inputs
    )
    missing = [s for s in seasons if s >= preseason.DEV[0] and not inputs.get(s)]
    if missing:
        print(f"Note: no preseason inputs for {missing}; run fetch-cfbd --season {missing[-1]}\n")
    return params, projection


def cmd_fetch(args: argparse.Namespace) -> int:
    for season in _season_range(args.season):
        print(f"{season}: fetching from {args.source}")
        if args.source == "espn":
            games, teams = espn.fetch_season(
                season, DATA / "raw" / "espn", refresh=args.refresh, offline=args.offline
            )
        else:
            last_year = DATA / "teams" / f"{season - 1}.csv"
            previous_fbs = (
                [t for t, team in read_teams(last_year).items() if team.division == "FBS"]
                if last_year.exists()
                else []
            )
            games, teams = sportsdataverse.fetch_season(
                season, DATA / "raw" / "sportsdataverse", previous_fbs=previous_fbs
            )
        write_games(DATA / "games" / f"{season}.csv", games)
        write_teams(DATA / "teams" / f"{season}.csv", teams.values())
        divisions = Counter(t.division for t in teams.values())
        labels = {t: team.division for t, team in teams.items()}
        done = [g for g in games if g.completed]
        kinds = Counter("-".join(sorted((labels[g.home_id], labels[g.away_id]))) for g in done)
        print(f"  teams: {dict(divisions)}")
        print(
            f"  games: {len(games)} scheduled, {len(done)} final; finals by matchup {dict(kinds)}"
        )
        _quick_check(season)
    return 0


def _quick_check(season: int) -> None:
    """The season rules (no downloads), run after every fetch."""
    games, teams, stale = load_season_data(season)
    previous = DATA / "teams" / f"{season - 1}.csv"
    issues = checks.check_season(
        games, teams, previous_teams=read_teams(previous) if previous.exists() else None
    )
    reviewed = checks.read_reviewed(REVIEWED)
    open_issues = [i for i in issues if i.key not in reviewed and i.severity != checks.NOTE]
    for line in stale:
        print(f"  correction no longer matches: {line}")
    if not open_issues:
        print("  data checks: no problems")
        return
    print(f"  data checks: {len(open_issues)} to look at (full report: check --season {season})")
    for issue in open_issues[:10]:
        print(f"    {issue.severity}: {issue.check} {issue.game_id}: {issue.detail}")


def _period_label(period: int) -> str:
    return f"week-{period:02d}" if period < 100 else f"postseason-{period - 100}"


def cmd_rate(args: argparse.Namespace) -> int:
    seasons = load_seasons(up_to=args.season)
    if args.season not in seasons:
        print(f"No data for {args.season}. Run: python -m cfbratings fetch --season {args.season}")
        return 1
    data = seasons[args.season]
    finished = sorted({g.period for g in data.games if eligible(g, data.divisions)})
    if not finished:
        print("No finished Division I games yet.")
        return 1
    if args.through_week is not None:
        finished = [p for p in finished if p <= args.through_week]
    last = finished[-1]
    previous_period = finished[-2] if len(finished) > 1 else None

    params, adjust = current_model(seasons)
    history = History(seasons, params, adjust=adjust)
    current = history.at(args.season, last + 1)
    # Ratings a week earlier; after the first week that is the preseason starting point.
    previous = history.at(args.season, last if previous_period is None else previous_period + 1)
    teams = read_teams(DATA / "teams" / f"{args.season}.csv")
    rows = report.table(current, previous, teams, report.records(data.games, last + 1))

    label = _period_label(last)
    folder = OUTPUT / str(args.season) / f"through-{label}"
    report.write_csv(folder / "ratings.csv", rows)
    for division in DIVISION_I:
        played = sorted(int(r["games_rated"]) for r in rows if r["division"] == division)
        if not played:
            continue
        if played[len(played) // 2] < min(4, len(finished)):
            print(
                f"Skipping the {division} table: most {division} teams have only "
                f"{played[len(played) // 2]} rated games in this data. For full FCS "
                f"schedules run: python -m cfbratings fetch --season {args.season}\n"
            )
            continue
        title = f"{args.season} {division} ratings through {label.replace('-', ' ')}"
        text = report.markdown(rows, division, title, args.top)
        (folder / f"top{args.top}-{division.lower()}.md").write_text(text, encoding="utf-8")
        print(text)
    print(f"Home-field advantage: {current.home_field:.1f} points")
    print(f"Wrote {folder.relative_to(ROOT)}")
    return 0


def cmd_backtest(args: argparse.Namespace) -> int:
    seasons = load_seasons(up_to=args.last)
    params, adjust = current_model(seasons)
    if args.search:
        results = backtest.search(seasons, params, args.first, args.last)
        print("Best settings by FBS-vs-FBS mean absolute error:")
        for mae, p in results[:10]:
            print(
                f"  MAE {mae:.3f}  prior_weight={p.prior_weight} carryover={p.carryover} "
                f"margin_cap={p.margin_cap}"
            )
        params = results[0][1]
    rows = backtest.walk_forward(seasons, params, args.first, args.last, adjust=adjust)
    print(f"\nSettings: {dataclasses.asdict(params)}")
    print(f"{'group':<12} {'games':>6} {'MAE':>6} {'RMSE':>6} {'bias':>6} {'winner%':>8}")
    for name, s in backtest.breakdown(rows).items():
        if s["games"]:
            print(
                f"{name:<12} {s['games']:>6} {s['mae']:>6.2f} {s['rmse']:>6.2f} "
                f"{s['bias']:>6.2f} {100 * s['winner_pct']:>7.1f}%"
            )
    return 0


def cmd_ablate(args: argparse.Namespace) -> int:
    """Experiments in docs/experiments.md: round 1 (score-only ideas) or 2a (preseason)."""
    if args.round == "2a":
        return _round_2a()
    if args.round == "2b":
        return _round_2b()
    if args.round == "3":
        return _round_3(args.only)
    seasons = load_seasons()
    print("Development 2013-2021 | holdout 2023-2025 | fresh 2026 so far")
    print("Change = average miss vs current model, points (negative is better)\n")
    results, combined = backtest.run_round(seasons, BEFORE_ROUND_2A, backtest.ROUND_1)
    print(
        f"\n{'idea':<20} {'values tried: dev change':<46} {'pick':>6} {'dev':>7} {'z':>5} "
        f"{'seasons':>7} {'holdout':>8} {'fresh':>7}  adopted"
    )
    for r in results:
        tried = " ".join(f"{v}:{c.delta:+.3f}" for v, c in r.tried.items())
        dev = r.tried[r.pick]
        print(
            f"{r.setting:<20} {tried:<46} {r.pick!s:>6} {dev.delta:>+7.3f} {dev.z:>+5.1f} "
            f"{dev.seasons_better:>3}/{dev.seasons:<3} {r.holdout.delta:>+8.3f} "
            f"{r.fresh.delta:>+7.3f}  {'yes' if r.adopted else 'no'}"
        )
    base = results[0].holdout
    print(
        f"\nCurrent model average miss: holdout {base.base_mae:.3f} on {base.games} games, "
        f"fresh {results[0].fresh.base_mae:.3f} on {results[0].fresh.games} games"
    )
    if combined:
        print("Adopted ideas together:")
        for window, c in combined.items():
            print(
                f"  {window:<8} {c.delta:+.3f} (z {c.z:+.1f}, better in {c.seasons_better}/"
                f"{c.seasons} seasons)"
            )
    return 0


def _round_2a() -> int:
    from cfbratings import preseason

    cfbd_dir = DATA / "raw" / "cfbd"
    if not (cfbd_dir / "teams" / "all.json").exists():
        print("Needs CollegeFootballData files first: python -m cfbratings fetch-cfbd")
        return 1
    seasons = load_seasons()
    print("Round 2a, preseason inputs (FBS). Development 2014-2021 | holdout 2023-2025 | 2026")
    print("Change = average miss vs current model, points (negative is better)\n")
    results = preseason.run_round_2a(seasons, cfbd_dir, BEFORE_ROUND_2A)
    print(
        f"\n{'idea':<26} {'weight: dev change':<34} {'pick':>5} {'dev':>7} {'z':>5} "
        f"{'seasons':>7} {'holdout':>8} {'2026':>7}  adopted"
    )
    for r in results:
        tried = " ".join(f"{w}:{c.delta:+.3f}" for w, c in r.tried.items())
        dev = r.tried[r.pick]
        print(
            f"{r.idea:<26} {tried:<34} {r.pick:>5} {dev.delta:>+7.3f} {dev.z:>+5.1f} "
            f"{dev.seasons_better:>3}/{dev.seasons:<3} {r.holdout.delta:>+8.3f} "
            f"{r.fresh.delta:>+7.3f}  {'yes' if r.adopted else 'no'}"
        )
    print("\nReported only (at each idea's pick):")
    for r in results:
        parts = ", ".join(
            f"{k} {c.delta:+.3f} ({c.base_mae:.2f} base, {c.games} games)"
            for k, c in r.extra.items()
        )
        print(f"  {r.idea}: {parts}")
    print("\nCoefficients fitted on all development seasons (points per unit of input):")
    for r in results:
        print(
            "  "
            + r.idea
            + ": "
            + ", ".join(f"{n} {b:+.2f}" for n, b in zip(r.names, r.coefficients, strict=True))
        )
    base = results[0]
    print(
        f"\nCurrent model average miss: holdout {base.holdout.base_mae:.3f} on "
        f"{base.holdout.games} games, 2026 {base.fresh.base_mae:.3f} on {base.fresh.games} games"
    )
    return 0


def _round_2b() -> int:
    from cfbratings import preseason

    seasons = load_seasons()
    print("Round 2b, transfer portal (FBS), on top of the current model.")
    print("Fitted on 2021-2022 | check 2023-2025 | 2026 so far")
    print("Change = average miss vs current model, points (negative is better)\n")
    results = preseason.run_round_2b(seasons, DATA / "raw" / "cfbd", Params())
    print(f"\n{'idea':<30} {'check':>7} {'z':>5} {'seasons':>7} {'2026':>7}  adopted")
    for r in results:
        c = r.holdout
        print(
            f"{r.idea:<30} {c.delta:>+7.3f} {c.z:>+5.1f} {c.seasons_better:>3}/{c.seasons:<3} "
            f"{r.fresh.delta:>+7.3f}  {'yes' if r.adopted else 'no'}"
        )
    print("\nReported only:")
    for r in results:
        parts = ", ".join(f"{k} {c.delta:+.3f} ({c.games} games)" for k, c in r.extra.items())
        coefficients = ", ".join(
            f"{n} {b:+.2f}" for n, b in zip(r.names, r.coefficients, strict=True)
        )
        print(f"  {r.idea}: {parts}; points per standard deviation: {coefficients}")
    base = results[0].holdout
    print(f"\nCurrent model average miss 2023-2025: {base.base_mae:.3f} on {base.games} games")
    return 0


def _round_3(only: str | None) -> int:
    from cfbratings import gamestats

    box_dir = DATA / "raw" / "espn_box"
    seasons = load_seasons()
    missing = [
        s for s in range(2014, max(seasons) + 1) if not (box_dir / f"team_box_{s}.csv").exists()
    ]
    for season in missing:
        print(f"Downloading ESPN box scores for {season}")
        box_dir.mkdir(parents=True, exist_ok=True)
        (box_dir / f"team_box_{season}.csv").write_bytes(
            http_get(gamestats.BOX_URL.format(season=season))
        )
    params, adjust = current_model(seasons)
    inputs = gamestats.load_inputs(box_dir, DATA / "raw" / "cfbd", seasons)
    codes = [c.strip() for c in only.split(",")] if only else None
    ideas = list(gamestats.TURNOVER_IDEAS) + list(gamestats.EFFICIENCY_IDEAS)
    chosen = [i for i in ideas if codes is None or i.split()[0] in codes]
    print("Round 3, game stats beyond the score. Development 2014-2021 | holdout 2023-2025")
    print("Change = average miss vs current model, points (negative is better)\n")
    results = gamestats.run_round_3(seasons, inputs, params, adjust, only=chosen)
    print(
        f"\n{'idea':<34} {'tried: dev change':<36} {'pick':>5} {'dev':>7} {'z':>5} "
        f"{'seasons':>7} {'holdout':>8} {'2026':>7}  adopted"
    )
    for r in results:
        tried = " ".join(f"{v}:{c.delta:+.3f}" for v, c in r.tried.items())
        d = r.tried[r.pick]
        print(
            f"{r.idea:<34} {tried:<36} {r.pick:>5} {d.delta:>+7.3f} {d.z:>+5.1f} "
            f"{d.seasons_better:>3}/{d.seasons:<3} {r.holdout.delta:>+8.3f} "
            f"{r.fresh.delta:>+7.3f}  {'yes' if r.adopted else 'no'}"
        )
    print("\nReported only (at each pick):")
    for r in results:
        parts = ", ".join(f"{k} {c.delta:+.3f} ({c.games})" for k, c in r.extra.items())
        scale = "" if r.scale is None else f"; points per unit: {np.round(r.scale, 2).tolist()}"
        print(f"  {r.idea}: {parts}{scale}")
    if results:
        base = results[0].holdout
        print(f"\nCurrent model average miss 2023-2025: {base.base_mae:.3f} on {base.games} games")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    """Run every data check and write output/checks/issues.csv."""
    available = sorted(int(p.stem) for p in (DATA / "games").glob("*.csv"))
    wanted = [s for s in _season_range(args.season) if s in available]
    latest = available[-1]
    loaded = {s: load_season_data(s) for s in wanted}
    stale = [f"{s}: {line}" for s, (_, _, lines) in loaded.items() for line in lines]

    ncaa_games: dict[int, list[ncaa.NcaaGame]] = {}
    for season in wanted:
        try:
            ncaa_games[season] = ncaa.fetch_season(
                season, DATA / "raw" / "ncaa", refresh=args.refresh, offline=args.offline
            )
        except (OSError, FileNotFoundError) as error:
            print(f"{season}: NCAA comparison skipped ({error})")
            ncaa_games[season] = []
    names = checks.learn_names(
        [g for games, _, _ in loaded.values() for g in games],
        [g for games in ncaa_games.values() for g in games],
        known=checks.read_ncaa_names(NCAA_NAMES),
    )

    issues: list[checks.Issue] = []
    coverage: dict[int, tuple[int, int]] = {}
    for season, (games, teams, _) in loaded.items():
        previous = DATA / "teams" / f"{season - 1}.csv"
        issues += checks.check_season(
            games,
            teams,
            previous_teams=read_teams(previous) if previous.exists() else None,
            finished=season < latest,
        )
        twin_file = DATA / "raw" / "sportsdataverse" / f"cfb_schedule_{season}.csv"
        if games and games[0].source == "espn" and twin_file.exists():
            # Our ESPN parse against sportsdataverse's, before any hand corrections.
            twins, _ = sportsdataverse.parse_csv(twin_file.read_text(encoding="utf-8"))
            division_i = {t for t, team in teams.items() if team.division in DIVISION_I}
            issues += checks.compare_same_ids(
                read_games(DATA / "games" / f"{season}.csv"),
                twins,
                label="sportsdataverse",
                division_i=division_i,
            )
        found, matched, compared = checks.compare_ncaa(games, ncaa_games[season], teams, names)
        issues += found
        coverage[season] = (matched, compared)

    reviewed = checks.read_reviewed(REVIEWED)
    folder = OUTPUT / "checks"
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "issues.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["season", "severity", "check", "game_id", "detail", "reviewed"])
        for i in issues:
            writer.writerow(
                [i.season, i.severity, i.check, i.game_id, i.detail, reviewed.get(i.key, "")]
            )

    print("Games checked against NCAA = our Division I finals also found in the NCAA files")
    print(
        f"{'season':<7} {'games checked against NCAA':>27} {'errors':>6} {'warnings':>8} "
        f"{'notes':>6} {'reviewed':>8}"
    )
    for season in wanted:
        mine = [i for i in issues if i.season == season]
        done = [i for i in mine if i.key in reviewed]
        rest = [i for i in mine if i.key not in reviewed]
        count = Counter(i.severity for i in rest)
        matched, compared = coverage.get(season, (0, 0))
        checked = f"{matched} of {compared}" if compared else "-"
        print(
            f"{season:<7} {checked:>27} {count[checks.ERROR]:>6} {count[checks.WARNING]:>8} "
            f"{count[checks.NOTE]:>6} {len(done):>8}"
        )
    shown = [i for i in issues if i.key not in reviewed and (args.all or i.severity != checks.NOTE)]
    if shown:
        print()
    for i in shown:
        print(f"{i.season} {i.severity:<7} {i.check:<26} {i.game_id:<14} {i.detail}")
    for line in stale:
        print(f"correction no longer matches the data: {line}")
    print(f"\nWrote {(folder / 'issues.csv').relative_to(ROOT)}")
    errors = [i for i in issues if i.severity == checks.ERROR and i.key not in reviewed]
    return 1 if errors or stale else 0


def cmd_fetch_cfbd(args: argparse.Namespace) -> int:
    """Download CollegeFootballData responses into data/raw/cfbd (needs a free key)."""
    key = cfbd.find_key(ROOT)
    if key is None:
        print(
            "No CollegeFootballData key found. Get a free one at "
            "https://collegefootballdata.com/key, then add this line to a file named .env "
            f"in {ROOT}:\n\n    CFBD_API_KEY=your-key\n\n(.env is never committed.)"
        )
        return 1
    names = args.only.split(",") if args.only else list(cfbd.DEFAULT)
    unknown = [n for n in names if n not in cfbd.ENDPOINTS]
    if unknown:
        print(f"Unknown: {', '.join(unknown)}. Choose from {', '.join(cfbd.ENDPOINTS)}")
        return 1
    made = cfbd.download(
        _season_range(args.season),
        names,
        DATA / "raw" / "cfbd",
        key,
        refresh=args.refresh,
        limit=args.limit,
    )
    print(f"{made} requests made (free tier: 1,000 a month). Saved under data/raw/cfbd/")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cfbratings", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    fetch = sub.add_parser("fetch", help="download games for one season or a range (2014-2025)")
    fetch.add_argument("--season", required=True)
    fetch.add_argument("--source", choices=["espn", "sportsdataverse"], default="espn")
    fetch.add_argument("--refresh", action="store_true", help="ignore cached ESPN responses")
    fetch.add_argument(
        "--offline", action="store_true", help="rebuild from cached ESPN responses only"
    )
    fetch.set_defaults(func=cmd_fetch)

    rate = sub.add_parser("rate", help="rate every FBS and FCS team")
    rate.add_argument("--season", type=int, required=True)
    rate.add_argument("--through-week", type=int, help="default: latest finished week")
    rate.add_argument("--top", type=int, default=25)
    rate.set_defaults(func=cmd_rate)

    test = sub.add_parser("backtest", help="predict past weeks from earlier games")
    test.add_argument("--first", type=int, default=2014)
    test.add_argument("--last", type=int, default=2025)
    test.add_argument("--search", action="store_true", help="also try the settings grid")
    test.set_defaults(func=cmd_backtest)

    ablate = sub.add_parser("ablate", help="run model experiments (docs/experiments.md)")
    ablate.add_argument("--round", choices=["1", "2a", "2b", "3"], default="1")
    ablate.add_argument("--only", help="round 3: comma-separated idea codes, e.g. G1,G2")
    ablate.set_defaults(func=cmd_ablate)

    check = sub.add_parser("check", help="check game data for errors (docs/data-sources.md)")
    check.add_argument("--season", default="2010-2030", help="one season or a range")
    check.add_argument("--offline", action="store_true", help="use cached NCAA files only")
    check.add_argument("--refresh", action="store_true", help="re-download the NCAA files")
    check.add_argument("--all", action="store_true", help="also list notes")
    check.set_defaults(func=cmd_check)

    cfbd_cmd = sub.add_parser(
        "fetch-cfbd", help="download CollegeFootballData (needs a free key; see README)"
    )
    cfbd_cmd.add_argument("--season", default="2014-2026", help="one season or a range")
    cfbd_cmd.add_argument("--only", help=f"comma-separated subset of: {', '.join(cfbd.ENDPOINTS)}")
    cfbd_cmd.add_argument("--refresh", action="store_true", help="re-download saved responses")
    cfbd_cmd.add_argument("--limit", type=int, default=200, help="most requests to make")
    cfbd_cmd.set_defaults(func=cmd_fetch_cfbd)

    args = parser.parse_args(argv)
    return int(args.func(args))
