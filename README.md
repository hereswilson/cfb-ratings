# cfb-ratings

Power ratings for FBS and FCS teams on one scale, measured in points above or below
an average FBS team on a neutral field. The two divisions have separate rankings.

Open the saved 2026 week 9 [FBS table](output/2026/through-week-09/top25-fbs.md),
[FCS table](output/2026/through-week-09/top25-fcs.md) or [full CSV](output/2026/through-week-09/ratings.csv)
without installing anything. Compare with [week 8](output/2026/through-week-08/ratings.csv)
to see how teams moved. These are dated snapshots. A clean checkout lacks the optional
preseason cache, so rerunning `rate` can replace the saved files with different values.

Read the [vision](VISION.md), [method](docs/method.md), [next change](PLAN.md)
and [roadmap](docs/roadmap.md). [Contributor instructions](AGENTS.md) cover checks.

## Week 10 viewing guide

[The saved export](output/2026/through-week-09/viewing.json) pairs the 266 Week 9 teams
with all 124 regular-season Week 10 matchups in the 2026 archive. This is a replay.
The archive does not establish when a rating or kickoff change first became public.
The [builder](scripts/build_viewing.py) ignores Week 10 results and completion flags.
It preserves schedule order, UTC kickoffs, string IDs and the text of the selected
rating columns. Use each team's own subdivision for ranking and weekly movement.

- `edge` is the signed home advantage in tenths of a point. Subtract the away power
  rating from the home rating using the saved one-decimal values. Add a fixed 2.5
  points at home and zero at neutral sites.
- `score` is an editorial viewing score in tenths, from 0 through 100. The
  [ANVL rule](scripts/guide.anvl) awards up to five points for the average of the
  two teams' rank strengths (first = 1, last = 0, linearly spaced). An even matchup
  earns five more, falling linearly to zero at a 21-point gap. Round the sum half
  up to one decimal. These weights are a design choice. A 9.5 score says nothing
  about a 95% chance of winning or the size of the audience.
- A Georgia visit to Ole Miss gives the hosts 22.4 − 23.6 + 2.5 = 1.3 points,
  so `edge` is 13. Ranks 3 and 7 in a field of 138 produce `score` 95. Mercer at
  Chattanooga scores 90 within FCS. Merrimack at Wake Forest keeps its margin
  but has `level` equal to `Cross` and `score` equal to `null` because the two ranks
  come from different fields.

The saved file and regular tests need no ANVL installation. To verify the exact
bytes offline, use a Git checkout containing `ed26f34f3e4e8ebff1cca6d524f059891b33f7e6`,
Python 3.12+ and an ANVL CLI supporting `run --unwrap --compare-lowered`. Set
`ANVL` to the executable path or use `~/dev/repos/AILang/target/release/anvl`
(`anvl.exe` on Windows). Run the check from the repo root.

```powershell
uv run --locked python scripts/build_viewing.py
```

Both ANVL interpreters must agree on six hand examples, four rejected inputs,
62 FBS and 61 FCS fixtures. Python checks the values using exact fractions.
The script reads the [ratings CSV](output/2026/through-week-09/ratings.csv) and
[schedule](data/games/2026.csv) from the pinned commit, independent of local refreshes.
After an intentional change, append `--write` to regenerate only `viewing.json`,
inspect its diff, and rerun the verification command. This replay does not publish
anything or change the weekly ratings pipeline.

## Setup

Needs [uv](https://docs.astral.sh/uv/). From this folder:

```powershell
uv sync --locked  # install the locked Python 3.12+ environment
```

### CollegeFootballData key (optional)

Get a free key at <https://collegefootballdata.com/key> (it arrives by email). Create a file
named `.env` in this folder containing one line:

```
CFBD_API_KEY=your-key
```

`.env` is listed in `.gitignore`, so the key never goes into git. Don't paste the key into
chats or code. The free tier allows 1,000 requests a month.

## Weekly use

```powershell
./scripts/weekly.ps1
```

That runs the two steps below for the current season:

```powershell
uv run python -m cfbratings fetch --season 2026   # FBS + FCS games from ESPN
uv run python -m cfbratings rate --season 2026    # ratings through the latest finished week
```

Output lands in `output/2026/through-week-NN/`:

| File | Contents |
|---|---|
| `ratings.csv` | Every FBS and FCS team: rank, record, rating, weekly change, offense, defense |
| `top25-fbs.md`, `top25-fcs.md` | Top 25 tables, ready to turn into graphics |

The FCS table is skipped for any season whose data lacks full FCS schedules (seasons loaded with
`--source sportsdataverse`).

## Commands

| Command | What it does |
|---|---|
| `fetch --season 2026` | Download a season from ESPN (FBS and FCS). Cached; reruns only re-download unfinished weeks. |
| `fetch --season 2026 --offline` | Rebuild a season from the cached ESPN responses, no network. |
| `fetch --season 2010-2021 --source sportsdataverse` | FBS-only history from sportsdataverse on GitHub. Already in `data/`. |
| `rate --season 2026 [--through-week 8] [--top 25]` | Rate every Division I team. |
| `backtest [--first 2014 --last 2025] [--search]` | Predict each past week from earlier games only; `--search` tries other settings. |
| `ablate [--round 1\|2a\|2b\|3]` | Rerun a model experiment: round 1 score-only ideas, 2a preseason inputs, 2b transfer portal, 3 game stats (may download missing box scores) ([docs/experiments.md](docs/experiments.md); candidate ideas in [docs/model-ideas.md](docs/model-ideas.md)). |
| `fetch-cfbd [--season 2014-2026] [--only talent,returning]` | Download CollegeFootballData: returning production, roster talent, recruiting, transfers, betting lines, SP+, and per-game success rate, EPA and havoc (needs a free key, below). About 115 requests for 2014–2026; files already saved are skipped. Saved under `data/raw/cfbd/`. |
| `check [--season 2010-2026] [--offline] [--all]` | Check the game data for errors, including against the NCAA's official schedules ([docs/data-sources.md](docs/data-sources.md)). Writes `output/checks/issues.csv`. |

## Data

- `data/games/<season>.csv`: one row per game, keyed by ESPN game and team IDs.
- `data/teams/<season>.csv`: names, division (FBS, FCS or other), ESPN colours and logo links.
- `config/division_overrides.csv`: set a team's division by hand when the automatic rule is wrong.
- `config/game_corrections.csv`: fixes for confirmed data errors (drop a duplicate, fix a score),
  each with its source. Applied whenever data is loaded; the files in `data/games/` stay as
  downloaded.
- `config/data_reviewed.csv`: data-check issues looked at and found fine.
- `data/raw/` is a local download cache and is not committed.

Every `fetch` runs the basic data checks; `check` runs all of them. The first full run found
and fixed duplicate games, forfeits stored as 1-0 wins, a wrong score and two non-Division I
teams in the FCS table ([docs/data-sources.md](docs/data-sources.md)).

2022–2026 come from ESPN with full FBS and FCS schedules. 2010–2021 come from sportsdataverse,
which only has games involving an FBS team; fetching those seasons from ESPN would add full FCS
history. Other sources worth adding are listed in [docs/data-sources.md](docs/data-sources.md).

## Accuracy

Walk-forward test: each week predicted only from games before it.

| Games | Seasons | Count | Average miss (points) | Winner picked |
|---|---|---:|---:|---:|
| FBS vs FBS | 2014–2025 | 9,085 | 12.75 | 72.9% |
| FCS vs FCS | 2023–2025 | 2,009 | 12.31 | 73.7% |
| FBS vs FCS | 2014–2025 | 1,285 | 13.65 | 93.8% |
| Weeks 1–3 | 2014–2025 | 3,085 | 13.26 | 81.7% |
| Weeks 9+ | 2014–2025 | 5,112 | 12.59 | 73.7% |

Closing betting lines miss FBS games by roughly 12–12.5 points. FCS-vs-FCS accuracy starts in
2023, the first season whose starting points come from a full FCS season. The FBS preseason
corrections (returning production, recruiting and transfers; rounds 2a and 2b in
[docs/experiments.md](docs/experiments.md)) cut the weeks 1–3 miss from 13.59 to 13.26; without
the CollegeFootballData files the model falls back to the version before them.

## Layout

```
cfbratings/
  games.py            game/team records, CSV format, FBS/FCS labels
  sources/espn.py     ESPN scoreboard (FBS + FCS)
  sources/sportsdataverse.py   FBS-only history files
  sources/ncaa.py     NCAA official schedules, for cross-checking
  sources/cfbd.py     CollegeFootballData downloads (needs a key)
  checks.py           data checks and corrections
  model.py            the rating model
  backtest.py         walk-forward testing and settings search
  report.py           tables
  cli.py              commands
tests/                pytest; fixtures include a real ESPN scoreboard sample
scripts/weekly.ps1    weekly run
```

Development: `uv run pytest` and `uv run ruff check .`
