"""Replay the saved 2026 Week 10 schedule against the Week 9 power ratings."""

import argparse
import csv
import json
import os
import subprocess
from collections import Counter
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "ed26f34f3e4e8ebff1cca6d524f059891b33f7e6"
FOLDER = "output/2026/through-week-09"
OUTPUT = ROOT / FOLDER / "viewing.json"
ANVL = os.environ.get("ANVL") or Path.home() / "dev/repos/AILang/target/release" / (
    "anvl.exe" if os.name == "nt" else "anvl"
)
FIELDS = ("team_id", "division", "abbreviation", "team", "rating", "record", "rank", "rank_change")
SIZES = {"FBS": 138, "FCS": 128}


def read_pinned(path):
    data = subprocess.check_output(["git", "show", f"{SOURCE}:{path}"], cwd=ROOT, encoding="utf-8")
    return csv.DictReader(data.splitlines())


def reference(a, b, n, gap):
    """Independent exact fractions, normalized to the unit interval before rounding half up."""
    quality = 1 - (Fraction(a - 1, n - 1) + Fraction(b - 1, n - 1)) / 2
    closeness = max(0, 1 - Fraction(gap, 210))
    return int(50 * (quality + closeness) + Fraction(1, 2))


def run_anvl(a, b, n, gap, *, error=None):
    args = [str(value) for value in (a, b, n, gap)]
    result = subprocess.run(
        [
            ANVL,
            "run",
            Path(__file__).with_name("guide.anvl"),
            "--unwrap",
            "--compare-lowered",
            "--",
            *args,
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    diagnostics = result.stderr.splitlines()
    if "lowered: matched" in diagnostics:
        if error and result.returncode == 1 and f"anvl: Error::{error}" in diagnostics:
            return None
        if not error and result.returncode == 0 and result.stdout.strip().isdigit():
            return int(result.stdout)
    raise RuntimeError(f"Check ANVL for {args}: {result.stdout} {result.stderr}")


def check_boundaries():
    # Hand-calculated scores exercise clipping, rank symmetry and rounding 6.25 to 6.3.
    for args, expected in (
        ((1, 1, 2, 0), 100),
        ((2, 2, 2, 420), 0),
        ((1, 2, 2, 210), 25),
        ((2, 1, 2, 0), 75),
        ((1, 2, 3, 105), 63),
        ((5, 5, 5, 105), 25),
    ):
        if run_anvl(*args) != expected or reference(*args) != expected:
            raise ValueError(f"Expected {expected} for {args}")
    run_anvl(0, 1, 4, 30, error="Rank")
    run_anvl(2, 5, 4, 20, error="Rank")
    run_anvl(1, 1, 1, 0, error="FieldSize")
    run_anvl(1, 2, 100001, 0, error="FieldSize")


def archive(ratings, schedule, score=run_anvl):
    teams = [{key: row[key] for key in FIELDS} for row in ratings]
    lookup = {team["team_id"]: team for team in teams}
    if len(lookup) != len(teams) or len(lookup) != sum(SIZES.values()):
        raise ValueError("Expected all 266 unique Week 9 teams")
    for level, size in SIZES.items():
        ranks = [int(t["rank"]) for t in teams if t["division"] == level]
        if sorted(ranks) != list(range(1, size + 1)):
            raise ValueError(f"Incomplete {level} ranks")

    games = []
    for g in schedule:
        # Never consult completion flags or point totals, even for midweek games.
        if (g["season"], g["season_type"], g["week"]) != ("2026", "2", "10"):
            continue
        home, away = lookup[g["home_id"]], lookup[g["away_id"]]
        neutral = {"True": True, "False": False}[g["neutral"]]
        edge = round((Fraction(home["rating"]) - Fraction(away["rating"])) * 10)
        if not neutral:
            edge += 25
        level = home["division"] if home["division"] == away["division"] else "Cross"
        value = None
        if level != "Cross":
            args = (int(away["rank"]), int(home["rank"]), SIZES[level], abs(edge))
            value = score(*args)
            if value != reference(*args):
                raise ValueError(f"Viewing score mismatch for game {g['game_id']}")
        games.append(
            {
                "id": g["game_id"],
                "level": level,
                "away": g["away_id"],
                "home": g["home_id"],
                "neutral": neutral,
                "date": g["date"],
                "edge": edge,
                "score": value,
            }
        )

    if len({g["id"] for g in games}) != 124 or Counter(g["level"] for g in games) != {
        "FBS": 62,
        "FCS": 61,
        "Cross": 1,
    }:
        raise ValueError("Expected 62 FBS, 61 FCS and one crossover fixture with unique IDs")
    return {"teams": teams, "games": games}


def encode(data):
    # One line per team or fixture keeps future data changes visible in Git.
    tables = []
    for name, rows in data.items():
        body = ",\n".join("    " + json.dumps(row, ensure_ascii=False) for row in rows)
        tables.append(f'  "{name}": [\n{body}\n  ]')
    return ("{\n" + ",\n".join(tables) + "\n}\n").encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write", action="store_true", help="replace viewing.json after verification"
    )
    args = parser.parse_args()
    check_boundaries()
    data = archive(read_pinned(f"{FOLDER}/ratings.csv"), read_pinned("data/games/2026.csv"))
    expected = encode(data)
    if args.write:
        OUTPUT.write_bytes(expected)
    elif OUTPUT.read_bytes() != expected:
        raise SystemExit("viewing.json differs. Inspect the inputs before rerunning with --write.")
    print("Verified 6 hand scores, 4 errors, 123 ANVL scores and one unscored crossover.")


if __name__ == "__main__":
    main()
