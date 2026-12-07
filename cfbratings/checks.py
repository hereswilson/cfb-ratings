"""Data checks: catch bad game data before it reaches the ratings.

Three layers:

1. ``check_season``: rules every season's games must satisfy (no duplicates, no ties, plausible
   scores, sensible game counts, every team known and labelled).
2. ``compare_same_ids``: two copies of the same ESPN games (our ESPN fetch and the
   sportsdataverse files) must agree. This catches our own parsing mistakes.
3. ``compare_ncaa``: an independent compilation (NCAA official schedules) must agree on which
   Division I games were played, the final score, the site and the date.

Each problem is an ``Issue``. Errors are things that would change ratings if wrong (a missing
game, a wrong score); warnings deserve a look; notes are listed for review only. A reviewed issue
can be silenced in ``config/data_reviewed.csv``; a confirmed data error is fixed in
``config/game_corrections.csv`` (``apply_corrections``), which keeps the downloaded data untouched
and every fix written down with its source.
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from itertools import pairwise
from pathlib import Path

from cfbratings.games import DIVISION_I, FBS, FCS, REGULAR_SEASON, Game, Team
from cfbratings.sources.ncaa import NcaaGame

ERROR, WARNING, NOTE = "error", "warning", "note"

# Plausible completed-game counts per team in a full season. 2020 is skipped (COVID).
GAME_COUNT_RANGE = {FBS: (10, 16), FCS: (9, 17)}  # FCS champions can play 17
SHORT_SEASONS = {2020}
BIG_MARGIN = 70
MAX_SCORE = 99


@dataclass(frozen=True)
class Issue:
    season: int
    severity: str
    check: str
    game_id: str
    detail: str

    @property
    def key(self) -> tuple[str, str, str]:
        return (str(self.season), self.check, self.game_id)


def _label(game: Game) -> str:
    return (
        f"{game.date[:10]} {game.away_name} {game.away_score} at {game.home_name} "
        f"{game.home_score}{' (neutral)' if game.neutral else ''}"
    )


def _kickoff(game: Game) -> datetime:
    return datetime.fromisoformat(game.date.replace("Z", "+00:00"))


def has_full_fcs(games: Iterable[Game], division: Mapping[str, str]) -> bool:
    """True when the data has complete FCS schedules, not just FCS teams' games against FBS.

    FBS-only sources still contain a few FCS-vs-FCS games (or mislabelled teams), so this asks
    for FCS-vs-FCS games to be at least a fifth of all Division I games.
    """
    kinds = Counter(
        frozenset((division.get(g.home_id), division.get(g.away_id)))
        for g in games
        if {division.get(g.home_id), division.get(g.away_id)} <= set(DIVISION_I)
    )
    total = sum(kinds.values())
    return total > 0 and kinds[frozenset((FCS,))] >= 0.2 * total


def local_day(game: Game) -> date:
    """Game day in US time. ESPN stores UTC, so evening kickoffs fall on the next UTC day."""
    return (_kickoff(game) - timedelta(hours=6)).date()


# --- 1. Rules for one season -------------------------------------------------------------


def check_season(
    games: Sequence[Game],
    teams: Mapping[str, Team],
    *,
    previous_teams: Mapping[str, Team] | None = None,
    finished: bool = False,
) -> list[Issue]:
    """Rules every season must satisfy. ``finished`` turns on whole-season game counts."""
    if not games:
        return []
    season = games[0].season
    issues: list[Issue] = []

    def add(severity: str, check: str, game_id: str, detail: str) -> None:
        issues.append(Issue(season, severity, check, game_id, detail))

    ids = Counter(g.game_id for g in games)
    for game_id, n in ids.items():
        if n > 1:
            add(ERROR, "duplicate-id", game_id, f"game ID appears {n} times")

    by_pair: dict[frozenset[str], list[Game]] = defaultdict(list)
    for game in games:
        by_pair[frozenset((game.home_id, game.away_id))].append(game)
    for pair_games in by_pair.values():
        ordered = sorted(pair_games, key=_kickoff)
        for first, second in pairwise(ordered):
            if first.game_id != second.game_id and (
                _kickoff(second) - _kickoff(first) < timedelta(days=4)
            ):
                both_final = first.completed and second.completed
                add(
                    ERROR if both_final else NOTE,
                    "duplicate-game" if both_final else "rescheduled-copy",
                    second.game_id,
                    f"same teams as game {first.game_id} within 4 days: {_label(second)}",
                )

    for game in games:
        if game.season != season:
            add(ERROR, "wrong-season", game.game_id, f"season {game.season} in {season} file")
        if game.home_id == game.away_id:
            add(ERROR, "self-game", game.game_id, f"team plays itself: {_label(game)}")
        for side in (game.home_id, game.away_id):
            if side not in teams:
                add(ERROR, "unknown-team", game.game_id, f"team {side} not in the teams file")
        if not game.completed:
            continue
        if game.home_score is None or game.away_score is None:
            add(ERROR, "missing-score", game.game_id, f"final without a score: {_label(game)}")
            continue
        scores = (game.home_score, game.away_score)
        if min(scores) < 0 or max(scores) > MAX_SCORE:
            add(ERROR, "impossible-score", game.game_id, _label(game))
        elif 1 in scores:
            add(
                WARNING,
                "one-point-score",
                game.game_id,
                f"1-0 is how forfeits are recorded; drop the game if it was not played: {_label(game)}",
            )
        if game.home_score == game.away_score:
            add(ERROR, "tie", game.game_id, f"ties ended in 1996: {_label(game)}")
        elif abs(game.margin) >= BIG_MARGIN:
            add(NOTE, "big-margin", game.game_id, _label(game))

    division_i = {t for t, team in teams.items() if team.division in DIVISION_I}
    by_team: dict[str, list[Game]] = defaultdict(list)
    for game in games:
        by_team[game.home_id].append(game)
        by_team[game.away_id].append(game)
    for team_id in division_i:
        ordered = sorted((g for g in by_team.get(team_id, []) if g.completed), key=_kickoff)
        for first, second in pairwise(ordered):
            if frozenset((first.home_id, first.away_id)) == frozenset(
                (second.home_id, second.away_id)
            ):
                continue  # already reported as a duplicate game if too close
            if _kickoff(second) - _kickoff(first) < timedelta(days=4):
                add(
                    WARNING,
                    "two-games-in-4-days",
                    second.game_id,
                    f"{teams[team_id].name}: {_label(first)} and {_label(second)}",
                )

    if finished and season not in SHORT_SEASONS:
        complete_fcs = has_full_fcs(games, {t: team.division for t, team in teams.items()})
        for team_id in sorted(division_i):
            division = teams[team_id].division
            if division == FCS and not complete_fcs:
                continue  # FBS-only source: FCS schedules are partial by design
            played = sum(1 for g in by_team.get(team_id, []) if g.completed)
            low, high = GAME_COUNT_RANGE[division]
            if not low <= played <= high:
                add(
                    WARNING,
                    "game-count",
                    team_id,
                    f"{teams[team_id].name} ({division}) has {played} completed games",
                )

    if previous_teams:
        for team_id, team in sorted(teams.items()):
            before = previous_teams.get(team_id)
            if (
                before
                and before.division != team.division
                and (team.division in DIVISION_I or before.division in DIVISION_I)
            ):
                add(
                    NOTE,
                    "division-change",
                    team_id,
                    f"{team.name}: {before.division} last season, {team.division} now",
                )
    return issues


# --- 2. Two copies of the same ESPN games -------------------------------------------------


def compare_same_ids(
    ours: Sequence[Game], theirs: Sequence[Game], *, label: str, division_i: set[str]
) -> list[Issue]:
    """Compare games that share ESPN game IDs (scores, teams, site, completion)."""
    if not ours:
        return []
    season = ours[0].season
    issues: list[Issue] = []
    other = {g.game_id: g for g in theirs}
    for game in ours:
        if not game.completed or not {game.home_id, game.away_id} <= division_i:
            continue
        twin = other.get(game.game_id)
        if twin is None:
            continue  # completeness is the NCAA comparison's job
        ours_view = (game.home_id, game.away_id, game.home_score, game.away_score)
        theirs_view = (twin.home_id, twin.away_id, twin.home_score, twin.away_score)
        if ours_view != theirs_view:
            issues.append(
                Issue(
                    season,
                    ERROR,
                    f"differs-from-{label}",
                    game.game_id,
                    f"ours {_label(game)}; {label} {_label(twin)}",
                )
            )
        elif game.neutral != twin.neutral:
            issues.append(
                Issue(
                    season,
                    WARNING,
                    f"site-differs-from-{label}",
                    game.game_id,
                    f"neutral {game.neutral} here, {twin.neutral} in {label}: {_label(game)}",
                )
            )
    return issues


# --- 3. An independent source: NCAA official schedules ------------------------------------


def learn_names(
    ours: Iterable[Game],
    ncaa_games: Iterable[NcaaGame],
    *,
    known: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """NCAA team name -> ESPN team ID, learned from games whose day and score agree.

    A game is evidence only when exactly one of our games has that day (give or take one) and
    that pair of scores. Pass several seasons at once: NCAA names stay the same across years.

    Two passes guard against coincidences (two unrelated games on one Saturday with the same
    score). The first pass fixes names seen at least three times with 80% agreement. The second
    keeps only games where a fixed name sits on the side it should; a game that contradicts a
    fixed name is thrown out. ``known`` holds hand-checked names (config/ncaa_names.csv), which
    always win.
    """
    index: dict[tuple[date, int, int], list[Game]] = defaultdict(list)
    for game in ours:
        if game.completed and game.home_score is not None and game.away_score is not None:
            high, low = max(game.home_score, game.away_score), min(game.home_score, game.away_score)
            index[(local_day(game), high, low)].append(game)
    evidence: list[tuple[str, str, str, str]] = []  # (ncaa name, espn id, ncaa name, espn id)
    for item in ncaa_games:
        if item.a_score == item.b_score:
            continue
        high, low = max(item.a_score, item.b_score), min(item.a_score, item.b_score)
        candidates = [
            g
            for shift in (-1, 0, 1)
            for g in index.get((item.day + timedelta(shift), high, low), [])
        ]
        if len(candidates) != 1:
            continue
        game = candidates[0]
        winner = game.home_id if game.home_score > game.away_score else game.away_id
        loser = game.away_id if winner == game.home_id else game.home_id
        if item.a_score > item.b_score:
            evidence.append((item.a_name, winner, item.b_name, loser))
        else:
            evidence.append((item.a_name, loser, item.b_name, winner))

    def tally(rows: Iterable[tuple[str, str, str, str]]) -> dict[str, Counter[str]]:
        votes: dict[str, Counter[str]] = defaultdict(Counter)
        for a_name, a_team, b_name, b_team in rows:
            votes[a_name][a_team] += 1
            votes[b_name][b_team] += 1
        return votes

    fixed = dict(known or {})
    for name, counter in tally(evidence).items():
        team, n = counter.most_common(1)[0]
        if name not in fixed and n >= 3 and n >= 0.8 * sum(counter.values()):
            fixed[name] = team
    anchored = [
        row
        for row in evidence
        if all(fixed.get(name, team) == team for name, team in ((row[0], row[1]), (row[2], row[3])))
        and (row[0] in fixed or row[2] in fixed)
    ]
    names = dict(fixed)
    for name, counter in tally(anchored).items():
        team, n = counter.most_common(1)[0]
        if name not in names and n > sum(counter.values()) / 2:
            names[name] = team
    return names


def compare_ncaa(
    ours: Sequence[Game],
    ncaa_games: Sequence[NcaaGame],
    teams: Mapping[str, Team],
    names: Mapping[str, str],
) -> tuple[list[Issue], int, int]:
    """Check our Division I games against the NCAA's: same games, scores, sites and dates.

    Returns the issues, how many of our Division I games were found in the NCAA files, and
    how many were eligible for comparison.

    Only games where both teams are Division I in our labels are compared. When our data has
    no FCS-vs-FCS games (an FBS-only source), only games with an FBS team are compared. Both
    sources are cut at the last day they have in common, so a newer fetch on one side is not
    reported as missing games.
    """
    if not ours or not ncaa_games:
        return [], 0, 0
    season = ours[0].season
    division = {t: team.division for t, team in teams.items()}
    full_fcs = has_full_fcs(ours, division)

    def wanted(a: str | None, b: str | None) -> bool:
        if a is None or b is None:
            return False
        kinds = {division.get(a), division.get(b)}
        if not kinds <= set(DIVISION_I):
            return False
        return full_fcs or FBS in kinds

    played = [g for g in ours if g.completed and g.home_score is not None]
    last_day = min(max(local_day(g) for g in played), max(n.day for n in ncaa_games))
    mine = [g for g in played if wanted(g.home_id, g.away_id) and local_day(g) <= last_day]
    issues: list[Issue] = []
    theirs: list[tuple[NcaaGame, str, str]] = []
    # Every Division I team lists its own schedule; lower-division opponents do not.
    ncaa_division_i = {n.a_name for n in ncaa_games} | {n.b_name for n in ncaa_games if n.b_listed}
    unmapped: Counter[str] = Counter()
    for item in ncaa_games:
        if item.day > last_day:
            continue
        a, b = names.get(item.a_name), names.get(item.b_name)
        if a is None or b is None:
            other_side = b if a is None else a
            relevant = full_fcs or division.get(other_side or "") == FBS
            for name, team in ((item.a_name, a), (item.b_name, b)):
                if team is None and name in ncaa_division_i and relevant:
                    unmapped[name] += 1
            continue
        if wanted(a, b):
            theirs.append((item, a, b))

    pool: dict[frozenset[str], list[Game]] = defaultdict(list)
    for game in mine:
        pool[frozenset((game.home_id, game.away_id))].append(game)
    for item, a, b in theirs:
        options = pool.get(frozenset((a, b)), [])
        if not options:
            issues.append(
                Issue(
                    season,
                    ERROR,
                    "missing-game",
                    f"ncaa:{item.contest_id}",
                    f"NCAA has {item.day} {item.a_name} {item.a_score}, {item.b_name} "
                    f"{item.b_score}; not in our data",
                )
            )
            continue
        game = min(options, key=lambda g: abs((local_day(g) - item.day).days))
        options.remove(game)
        scores = {a: item.a_score, b: item.b_score}
        if (scores[game.home_id], scores[game.away_id]) != (game.home_score, game.away_score):
            issues.append(
                Issue(
                    season,
                    ERROR,
                    "score-differs-from-ncaa",
                    game.game_id,
                    f"ours {_label(game)}; NCAA {item.a_name} {item.a_score}, "
                    f"{item.b_name} {item.b_score}",
                )
            )
        ncaa_home = {"a": a, "b": b, "": None}[item.home]
        our_home = None if game.neutral else game.home_id
        if ncaa_home != our_home:
            # Neutral vs home is usually a home game moved to another stadium, which sources
            # label either way (a note). Different home teams is a plain error (a warning).
            swapped = ncaa_home is not None and our_home is not None
            where = "neutral site" if ncaa_home is None else f"home team {teams[ncaa_home].name}"
            issues.append(
                Issue(
                    season,
                    WARNING if swapped else NOTE,
                    "home-team-differs-from-ncaa" if swapped else "neutral-differs-from-ncaa",
                    game.game_id,
                    f"ours {_label(game)}; NCAA has {where}",
                )
            )
        gap = abs((local_day(game) - item.day).days)
        if gap > 1:
            issues.append(
                Issue(
                    season,
                    WARNING,
                    "date-differs-from-ncaa",
                    game.game_id,
                    f"ours {_label(game)}; NCAA date {item.day}",
                )
            )
    unmatched_games = sum(len(left) for left in pool.values())
    for leftover in pool.values():
        for game in leftover:
            postseason = game.season_type != REGULAR_SEASON
            issues.append(
                Issue(
                    season,
                    NOTE if postseason else WARNING,
                    "not-in-ncaa",
                    game.game_id,
                    _label(game) + (" (NCAA files miss some playoff games)" if postseason else ""),
                )
            )
    if full_fcs:
        ncaa_members = {names[n] for n in ncaa_division_i if n in names}
        for team_id, team in sorted(teams.items()):
            ours_d1 = team.division in DIVISION_I
            if ours_d1 and team_id not in ncaa_members:
                issues.append(
                    Issue(
                        season,
                        WARNING,
                        "not-division-i-in-ncaa",
                        team_id,
                        f"{team.name} is {team.division} here but not a Division I team in the "
                        "NCAA files; if it is not Division I, set it to 'other' in "
                        "config/division_overrides.csv",
                    )
                )
            elif not ours_d1 and team_id in ncaa_members:
                issues.append(
                    Issue(
                        season,
                        WARNING,
                        "division-i-in-ncaa",
                        team_id,
                        f"{team.name} is '{team.division}' here but Division I in the NCAA files",
                    )
                )
    for name, n in sorted(unmapped.items()):
        issues.append(
            Issue(
                season,
                WARNING,
                "unmatched-ncaa-team",
                f"name:{name}",
                f"NCAA Division I team '{name}' ({n} games) could not be matched to an ESPN "
                "team; its games are not compared. Add it to config/ncaa_names.csv",
            )
        )
    return issues, len(mine) - unmatched_games, len(mine)


# --- Reviewed issues, hand-checked names and corrections ----------------------------------


def read_ncaa_names(path: Path) -> dict[str, str]:
    """Hand-checked NCAA name -> ESPN team ID pairs, for names the matching cannot learn."""
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as handle:
        return {
            row["ncaa_name"].strip(): row["espn_team_id"].strip()
            for row in csv.DictReader(handle)
            if row.get("ncaa_name", "").strip()
        }


def read_reviewed(path: Path) -> dict[tuple[str, str, str], str]:
    """Issues already looked at: (season, check, game_id) -> note."""
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as handle:
        return {
            (row["season"].strip(), row["check"].strip(), row["game_id"].strip()): row["note"]
            for row in csv.DictReader(handle)
            if row.get("season", "").strip()
        }


@dataclass(frozen=True)
class Correction:
    game_id: str
    field: str
    was: str
    value: str
    source: str


CORRECTABLE = {"home_score", "away_score", "neutral", "completed", "drop"}


def read_corrections(path: Path) -> list[Correction]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        rows = [row for row in csv.DictReader(handle) if row.get("game_id", "").strip()]
    corrections = [
        Correction(
            r["game_id"].strip(),
            r["field"].strip(),
            r["was"].strip(),
            r["value"].strip(),
            r["source"].strip(),
        )
        for r in rows
    ]
    for c in corrections:
        if c.field not in CORRECTABLE:
            raise ValueError(f"cannot correct field {c.field!r} (game {c.game_id})")
    return corrections


def apply_corrections(
    games: Sequence[Game], corrections: Sequence[Correction]
) -> tuple[list[Game], list[str]]:
    """Apply fixes whose 'was' value still matches. Returns games and notes on stale fixes.

    A fix whose 'was' no longer matches means the source has changed the game since the fix
    was written (often because the source corrected it too); it is skipped and reported.
    """
    by_game: dict[str, list[Correction]] = defaultdict(list)
    for c in corrections:
        by_game[c.game_id].append(c)
    fixed: list[Game] = []
    stale: list[str] = []
    for game in games:
        drop = False
        for c in by_game.get(game.game_id, []):
            if c.field == "drop":
                drop = True
                continue
            current = getattr(game, c.field)
            shown = "" if current is None else str(current)
            if shown.lower() != c.was.lower():
                stale.append(f"{c.game_id} {c.field}: expected {c.was!r}, found {shown!r}")
                continue
            if c.field in {"neutral", "completed"}:
                value: object = c.value.lower() in {"true", "1", "yes"}
            else:
                value = int(c.value) if c.value else None
            game = replace(game, **{c.field: value})
        if not drop:
            fixed.append(game)
    return fixed, stale
