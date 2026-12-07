# Data sources and data checks

Written Oct 25, 2026. Builds on the pick'em project's source survey
(`docs/source-landscape-audit-2026-09-04.md` and `config/sources/inventory.json` there) rather
than repeating it.

## What the ratings use today

| Data | Seasons | Source | How it is fetched |
|---|---|---|---|
| Every FBS and FCS game | 2022–2026 | ESPN scoreboard | `fetch --season N` (from this PC's browser so far) |
| Games involving an FBS team | 2010–2021 | sportsdataverse copies of ESPN schedules (GitHub) | `fetch --source sportsdataverse` |
| Cross-check of every Division I game | 2013–2026 | NCAA official schedules (stats.ncaa.org, republished by sportsdataverse on GitHub) | `check` downloads them automatically |

## Data checks

`python -m cfbratings check --season 2010-2026` runs three layers of checks and writes
`output/checks/issues.csv`. The season rules also run after every `fetch`.

1. **Season rules.** Repeated game IDs, the same game listed twice, teams playing twice within
   four days, ties, impossible scores, 1-0 forfeits, unknown teams, game counts outside 10–16
   (FBS) or 9–17 (FCS) in finished seasons, and teams changing division.
2. **Our ESPN parse against sportsdataverse's** (2022–2026, same ESPN game IDs). Catches mistakes
   in our own reading of ESPN's data.
3. **ESPN against the NCAA.** An independent compilation of the same games: every Division I game
   must appear in both, with the same final score, date and site. Teams are matched by name,
   learned from games whose date and score agree (ESPN and NCAA IDs differ). The NCAA's list of
   Division I teams also checks our FBS/FCS labels.

Severity: **errors** would change ratings if wrong (a missing game, a wrong score); **warnings**
need a look; **notes** are listed with `--all` only (big margins, division changes, neutral-site
labelling).

How problems are handled, so the downloaded data stays untouched and every fix is written down:

| File | Use |
|---|---|
| `config/game_corrections.csv` | Fix or drop a game: `game_id, field, was, value, source, note`. Applied whenever data is loaded. If the source later changes the game, the fix stops applying and `check` says so. |
| `config/division_overrides.csv` | Set a team's division by hand. |
| `config/data_reviewed.csv` | Issues looked at and found fine (`season, check, game_id, note`). Hidden from the report. |
| `config/ncaa_names.csv` | NCAA team names the automatic matching can't learn. Empty so far. |

### First run (Oct 25, 2026)

Every Division I final from 2013 on was found in the NCAA files (for example 1,625 of 1,625 in
2025; 748 of 748 in 2026 up to Oct 10, the NCAA files' latest date). What the checks found:

| Season | Problem | Source of the error | Fix |
|---|---|---|---|
| 2012 | 7 conference title and regular-season games listed twice under different IDs | sportsdataverse file | Dropped the copies |
| 2013 | 2 bowl games listed twice | sportsdataverse file | Dropped the copies |
| 2023 | 5 Northwestern State games stored as 1-0 wins; the school canceled the rest of its season ([CBS Sports](https://www.cbssports.com/college-football/news/northwestern-state-football-cancels-rest-of-season-coach-resigns-after-shooting-death-of-player)) | ESPN | Dropped (not games) |
| 2022 | Prairie View 25, Alabama State 15; it was 24-15 ([Prairie View](https://pvpanthers.com/news/2022/9/24/panther-football-outlasts-alabama-state.aspx)) | ESPN | Score fixed |
| 2025 | CFP title game stored as an Indiana home game; it was at Hard Rock Stadium, Miami's home field | ESPN | Treated as neutral |
| 2022–2026 | Lincoln (CA) and Virginia-Lynchburg labelled FCS; neither is NCAA Division I | Our division rule (ESPN groups them with FCS) | Set to "other". FCS teams that played them drop by up to 4 points |
| 2021 | NCAA has BYU 34, Georgia Southern 16; it was 34-17 | NCAA | Ours is right; marked reviewed |
| 2022 | NCAA has Montana State 41, Weber State 38; it was 43-38 | NCAA | Ours is right; marked reviewed |

Also confirmed real: Coastal Carolina's two games in four days in 2018 (Hurricane Florence),
Illinois State's 17 games in 2025 (FCS title run), and a 2026 Campbell–Western Carolina game
postponed a day (ESPN keeps the postponed copy, unplayed, which the ratings already ignore).

Effect on accuracy is small: FBS-vs-FBS average miss stays 12.85; FCS-vs-FCS (2023–2025) goes
from 12.41 to 12.31, mostly because blowouts of the two non-Division I teams no longer count as
FCS games. But these are the errors that would have embarrassed a post: a team credited with
wins it never played, a wrong score in a recap, two non-Division I teams in the FCS table.

### Still open

- **44 games where ESPN and the NCAA disagree on neutral site** (about 3 a season). Almost all
  are home games moved to another stadium (Washington at Illinois in Soldier Field, Georgia Tech
  games in Mercedes-Benz Stadium, Maryland at Michigan State in Ford Field). Sources label these
  either way, it is worth at most a home-field edge (about 2.5 points) on one game, and they are
  listed as notes. A consistent rule could be tested later as a model idea.
- **2010–2012 have no independent check** (the NCAA files start in 2013). They only feed the
  starting point for 2013. The pick'em project's Prediction Tracker files (FBS games, 2000–2022)
  could cover them.
- **2010–2021 still come from sportsdataverse**, whose 2012 and 2013 files had the duplicate
  games. Fetching 2014–2021 from ESPN would give one source for the seasons the model is tested
  on, with full FCS schedules (round 2, step 1 in [experiments.md](experiments.md)).

## Other sources, by what they would add

Checked from here on Oct 25, 2026 unless marked otherwise. "GitHub" files download directly
in this workspace and on your PC; ESPN and most websites need your browser.

### Deeper game data (box scores, drives, plays)

| Source | What it has | Coverage | Access | Notes |
|---|---|---|---|---|
| NCAA team box scores (sportsdataverse `ncaa_mfb_team_stats`) | Plays, yards, first downs, rushing, passing, interceptions, by quarter | Every Division I game, 2013–2026 (1,664 games in 2024), linked to ESPN game IDs | GitHub, CSV | Best route to FCS box scores. The 2024 file lacks penalties, fumbles and punting; the 2014 and 2019 files are four times larger and may have more |
| NCAA play-by-play and drives (`ncaa_mfb_pbp`, `ncaa_mfb_drives`) | Every play and drive | Division I, 2013+ (12 MB a season) | GitHub, Parquet | Needs the `pyarrow` package, which this workspace can't install; untested on your PC |
| ESPN play-by-play (`espn_cfb_pbp`) | Every play | Games ESPN tracks play by play, 2004+ (about 50 MB a season) | GitHub, Parquet | The usual source for success-rate and expected-points models. Same `pyarrow` need |
| ESPN team box scores (`espn_cfb_team_box`) | Yards, turnovers, fumbles, penalties, third downs, possession time | 966 games in 2024, mostly with an FBS team | GitHub, CSV | Penalties and turnovers for idea D12 and the turnover ideas |
| ESPN game summary (per game) | Box score, drives, plays, win probability, betting line | Any game ESPN covers, FCS included | Browser, like the scoreboard | One request per game: about 110 a week for FBS and FCS |

### Betting lines and other models (for "how do we compare with Vegas")

| Source | What it has | Coverage | Access | Notes |
|---|---|---|---|---|
| The Prediction Tracker | Opening and closing line plus dozens of computer models (Sagarin, Massey and many others) for every game, with scores | FBS games, 2000–2026; this week's predictions in `ncaapredictions.csv` | Browser (2023–2026 confirmed today); the pick'em project already has 2000–2022 | The benchmark for an accuracy post. FBS-vs-FBS only |
| ESPN betting (`espn_cfb_betting`, scoreboard odds) | Spread and total | Mostly FBS | GitHub CSV; ESPN feed | No timestamps; fine for "against the closing line" |
| The Odds API | Lines from each sportsbook with update times | Live from now; history is paid (2020+) | Free key, 500 requests a month | Your decision (needs a key) |

### Preseason inputs (the biggest known gap)

| Source | What it has | Access | Notes |
|---|---|---|---|
| sportsdataverse `cfb_returning_production`, `cfb_team_talent`, `cfb_recruits`, `cfb_team_portal` | Returning production, roster talent, recruiting, transfers | GitHub (Parquet) | Built from CollegeFootballData, so the same terms question applies |
| CollegeFootballData API ([tiers](https://collegefootballdata.com/api-tiers), [terms](https://collegefootballdata.com/terms)) | All of the above plus lines, weather, advanced stats | Free key: 1,000 requests a month; $1 a month for 5,000 plus weather | Terms allow private caching and publishing ratings and graphics built from it. Your pick'em project ruled it out (Sept 4 decision); a free key costs nothing, so it is your call for this project |

### Injuries, benchings, weather

| Source | What it has | Notes |
|---|---|---|
| Conference availability reports | Who is out, before each conference game | Big Ten since 2023, SEC since 2024, ACC, Big 12 and Mountain West since 2025, plus the MAC and the CFP (e.g. [CBS Sports](https://www.cbssports.com/college-football/news/big-12-to-mandate-player-availability-reports-for-football-basketball-starting-in-2025-26)). Only a season or two of history, too little to test yet. Worth saving each week from now on |
| sportsdataverse `espn_cfb_injuries`, `espn_cfb_game_rosters` | ESPN injury lists and who dressed | Files exist; layout not checked yet |
| Open-Meteo, NOAA | Historical and forecast weather by stadium | Free; stadium locations come with ESPN's venue data |

### Cross-checks

| Source | Use | Status |
|---|---|---|
| NCAA schedules | Every Division I game, independent of ESPN | In use (`check`) |
| [Massey Ratings score files](https://masseyratings.com/scorehelp.htm) | Every level of college football; asks for credit to MasseyRatings.com | Not tried; a third opinion when ESPN and NCAA disagree |
| The Prediction Tracker | Scores for FBS games 2000–2026 | Would cover 2010–2012 |
| School and conference sites, Wikipedia | Settling a disagreement by hand | Used for the fixes above |

### Not to use

Sports Reference (its terms restrict use for predictive models), PFF (paid; its terms restrict
automated extraction) and 247Sports/On3 recruiting pages (no permission) stay out, as in the
pick'em project.

## Decisions for you

1. **CollegeFootballData free key:** yes (Oct 25). `fetch-cfbd` is ready; it needs the key in a
   `.env` file (see the README) and runs from your own terminal, because neither this workspace
   nor the PC sandbox can reach the site.
2. **Fetch 2014–2021 from ESPN** (through the browser, as for 2022–2026): replaces the
   sportsdataverse seasons and adds full FCS history.
3. **Accuracy against Vegas:** download the Prediction Tracker files for 2023–2026 and compare our
   predictions with the closing line and the other models on the same games.
