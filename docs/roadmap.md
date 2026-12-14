# What else we need

Status on Oct 25, 2026: FBS and FCS ratings work end to end through week 8. 2022–2026 have full
FCS schedules from ESPN.

**December 2026 update.** Week 9 tables and a [Week 10 viewing replay](../README.md#week-10-viewing-guide)
are checked in. The replay exports ranking inputs and game scores for a viewing
guide. The weekly command still emits only its existing CSV and Markdown files.

## Decisions for you

- **Account name and look.** Name, colours and typeface for the graphics.
- **Team logos.** ESPN logo links are saved in `data/teams/`. Logos are trademarks; many
  analytics accounts use them anyway. The alternative is team colours plus abbreviations.

## 1. Before the first post

- [x] **Full FCS data.** 2022–2026 fetched from ESPN (131–138 FBS and about 130 FCS teams a
      season); FCS accuracy checked; FCS table produced. Optional: fetch 2014–2021 from ESPN
      for longer FCS history (`fetch --season 2014-2021`).
- [ ] **Ranking graphics.** Turn `top25-fbs.md` / `top25-fcs.md` into images sized for X.
      Inputs are ready (ratings, records, weekly change, team colours). Likely an HTML template
      rendered to PNG.
- [ ] **Weekly routine.** `scripts/weekly.ps1` on Sunday mornings, by hand or with Windows Task
      Scheduler.

## 2. Weekly formats

- [x] **One viewing replay.** Verify rank strength and expected closeness with ANVL
      and independent Python arithmetic. The [export](../output/2026/through-week-09/viewing.json)
      includes midweek games so readers can choose their own windows.
- [ ] **Repeatable guide.** Freeze each schedule and rating cutoff before kickoff,
      preserve postponements and missing opponents, and record coverage per
      subdivision. Test a second week with a bye, a neutral site and a changed
      kickoff. Withhold a score if a ranking population is incomplete.
- [ ] **Team outlooks.** Compare power, offensive and defensive ranks with actual
      results. Estimate remaining wins, a distribution of final records and
      conference standings only after checking the schedule and calibrating
      out-of-sample game probabilities by subdivision.

- [ ] **Risers and fallers.** `ratings.csv` already has `change` and `rank_change`; needs a graphic.
- [ ] **Résumé ranking** (your version of "most deserving"): for each team, the chance an average
      top-25 team would match its record against its schedule, plus margin versus that team's
      expected margin. Uses `model.win_probability` (spread of misses: 16.3 points).
- [ ] **Flipped close games.** Rerun the résumé ranking with every one-score game (8 points or
      fewer) and overtime game reversed.
- [ ] **Game predictions and upset alert.** ESPN's feed includes upcoming games; predicted margin
      and win chance come straight from the ratings.

## 3. Postseason

- [ ] **FCS playoff projections.** Need the 2026 bracket rules: field size, automatic bids by
      conference, seeding and selection date. Verify before building.
- [ ] **FBS playoff projections and simulation.** Need the 2026 CFP format and automatic-bid
      rules. Verify before building.
- [ ] **Weekly stakes.** Distinguish certain advancement, mathematical survival
      and selection estimates. Evaluate wins still needed, upset paths, bubble
      changes, projected seeds and byes, then compare with official fields and
      round-by-round outcomes. Preserve the original forecast for grading.

## 4. Credibility

- [x] **Data checks.** `check` compares every game with the NCAA's official schedules and runs
      basic rules after every fetch; first run fixed 16 bad games and two team labels
      ([data-sources.md](data-sources.md)).
- [ ] **Public methodology page**, starting from [method.md](method.md).
- [ ] **Accuracy against the spread.** Needs betting lines saved before kickoff. ESPN's scoreboard
      carries odds for many games; a Friday fetch could store them. The pick'em project has
      historical closing lines (Prediction Tracker, 2000–2022) for a historical comparison.

## 5. Offseason

- [ ] **Preseason guide.** Compare best games by week and team schedules, including
      home-only averages. Label the preseason release and test how rankings
      change as new information arrives.

- [x] Better FBS preseason ratings: returning production, recruiting and talent (round 2a,
      adopted Nov 4; weeks 1–3 miss 13.59 → 13.35). Run `fetch-cfbd --season 2027` each August.
- [x] Transfer portal (round 2b, adopted Nov 4): arrivals help, departures are mostly already
      counted by returning production. Weeks 1–3 miss now 13.26.
- [ ] Next preseason inputs: coaching changes, quarterback transfers specifically, and an FCS
      version of returning production built from NCAA player stats.
- [x] Round 1 of model experiments: six score-only ideas, none adopted
      ([experiments.md](experiments.md)).
- [x] Idea catalog from the public models, research and the pick'em project
      ([model-ideas.md](model-ideas.md)): 50 ideas with a suggested test order.
- [ ] Round 2: fetch 2014–2021 from ESPN, then test the ideas that need no new data.
- [ ] Bigger accuracy gains need new information: per-game efficiency stats (yards per play,
      success rate) and better preseason inputs.

## Taken from the pick'em project

| Kept | Where it went |
|---|---|
| Margin rating fit (`_fit_massey`) | `model.fit`, solved exactly, with starting points and a blowout cap |
| Offense/defense fit (`_fit_regularized_scores`) | `model._fit_units` |
| sportsdataverse schedule source | `sources/sportsdataverse.py` |
| ESPN scoreboard format (saved sample) | `sources/espn.py`, test fixture |
| Tooling: uv, ruff, pytest, line length 100 | `pyproject.toml` |

Left behind: pick'em contest tooling, line-archive and play-by-play research, the Mercer data
pilot, and the project register and qualification process.
