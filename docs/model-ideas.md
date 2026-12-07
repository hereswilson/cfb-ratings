# Model idea catalog

Compiled Oct 25, 2026. Every idea worth testing that we found in the public college football
models, the research literature and the pick'em project's own experiments. Nothing here is
tested yet except where noted; tests follow the rules in [experiments.md](experiments.md).

**Bottom line:** 50 ideas in 9 groups. The best-supported ideas that need no new data are
combining several of our own rating methods, letting team strength drift through the season,
and pooling teams toward their conference. The biggest likely gains need more data:
per-game box scores and drives (one extra ESPN request per game) and preseason roster inputs
(returning production, recruiting). The last section gives a suggested test order.

## How the reputable models work

| Model | Core data | Opponent adjustment | Preseason start | Ideas worth taking |
|---|---|---|---|---|
| **SP+** (Connelly, ESPN) | Play-by-play: success rate, explosiveness, finishing drives, field position, turnovers ([five factors](https://www.footballstudyhall.com/2014/3/31/5563418/college-football-five-factors-statistics)) | Yes | Last year's rating plus returning production (about two-thirds of the formula), recruiting including transfers, a "sliver" of the last four seasons ([SI](https://www.si.com/college/arizonastate/asu-sun-devils-football-big-12-texas-tech-kansas-state)) | Efficiency over points; turnover luck; returning production; multi-year history |
| **FPI** (ESPN) | Expected points added per play, by offense, defense, special teams ([Wikipedia](https://en.wikipedia.org/wiki/Football_Power_Index)) | Yes | Bayesian priors: last four seasons weighted to recent, returning starters with extra QB weight, head coach returning, recruiting with transfers | Rest and travel distance in game predictions; 10,000-season simulations. FPI found altitude and seasonal effects not significant in college. |
| **FEI** (Fremeau) | Drives: points per possession versus the value of the starting field position ([FEI overview](https://www.bluegraysky.com/forum/index.php?id=4263)) | Yes, extra weight on games against strong teams | "Program FEI" from five seasons weighted to recent, adjusted for returning starters and a small conference factor | Drive-based efficiency; garbage drives removed; field-position value |
| **Massey** | Scores, venue, date ([method](https://masseyratings.com/theory/massey.htm), [least squares](https://masseyratings.com/theory/ls.htm)) | Least squares | Prior final ratings, fading during the season | Diminishing returns on margin; per-team home field with a strong prior; win-loss "Bayesian correction"; exponential recency weighting |
| **Sagarin** | Scores | Yes | Starting ranks used only until the schedule is connected ([Wikipedia](https://en.wikipedia.org/wiki/Jeff_Sagarin)) | Combining a margin rating with a wins-only rating; diminishing returns |
| **Elo** (FiveThirtyEight style) | Scores ([method](https://neilpaine.substack.com/p/nfl-elo-ratings-are-back)) | Implicit, game by game | Regress one-third to the mean each season | Margin multiplier ln(margin+1) with a correction so favorites don't inflate; fast game-by-game updates |
| **The Power Rank** (Feng) | Margin; yards-per-play variants; an ensemble ([guide](https://thepowerrank.com/guide-cfb-rankings/)) | Least squares | — | Ensembles; its margin-based ratings did about as well as the closing line on 339 bowl games (2005–2014) |
| **Massey-Peabody** | Rushing, passing, scoring, play success ([guide](https://thepowerrank.com/guide-cfb-rankings/)) | Yes | — | Weighted mix of efficiency components |
| **TeamRankings** | Predictive ratings with a preseason prior that fades ([page](https://www.teamrankings.com/ncf/rankings/)) | Yes | Yes | Separate first-half and second-half ratings; "luck" and "consistency" measures |
| **PFF** | Weekly player grades ([page](https://www.pff.com/betting/ncaa-power-rankings)) | Yes | Adjusted for coach, quarterback and the betting market | QB value in points; 10,000-season simulations |
| **CFBD SRS** | Scores, FBS and FCS ([docs](https://apinext.collegefootballdata.com/srs-ratings.md)) | Least squares | — | Extreme margins limited; FCS games included |
| **CFBNumbers consensus** | Win totals plus an average of SP+, FPI, KFord and others ([post](https://cfbnumbers.substack.com/p/2024-cfb-preseason-power-ratings)) | — | Betting win totals | Preseason ratings from the market; consensus of models |

Research and other evidence:

- **State-space models** (Glickman and Stern; [Lopez](https://statsbylopez.netlify.com/post/a-state-space-model-to-evaluate-sports-teams/)): team strength drifts week to week and regresses between seasons, with uncertainty tracked.
- **Logistic regression / Markov chain (LRMC):** ratings from a network of who beat whom and by how much. In the pick'em project's college test it cut average miss by 0.32 points versus its own baseline, better in all five seasons; it failed only on a small bias rule (`docs/lrmc-margin-results-2026-09-09.md`).
- **Wins-only mixed models** ([Karl 2014](https://arxiv.org/pdf/1403.7642)): how FCS teams are pooled visibly changes rankings.
- **Box-score machine learning** ([JSA paper](https://doi.org/10.3233/JSA-190314)): from 83 season-to-date box-score features plus recruiting, a lasso picked 75.0% of 2015 winners; fancier models did no better.
- **Drive-level model with "complementary football"** ([Skripnikov and Sivadanam 2025](https://arxiv.org/pdf/2506.03057)): one unit's turnovers and field position change the other unit's next drive; schedule adjustment mattered more in college than the NFL.
- **Margin caps** ([Football Perspective](https://footballperspective.com/whats-the-correct-margin-of-victory-cap-for-the-nfl)): in the NFL, margins past about 34 points tell you little more about which team is better.
- **Consensus** ([KenPom](https://kenpom.com/blog/wp-json/wp/v2/posts/279), basketball): an average of three preseason systems beat each one.
- **Returning production** ([Connelly, 2025](https://6abc.com/15951013/)): teams returning 70% or more improved 70% of the time, by 7.1 SP+ points on average; teams under 40% declined 75% of the time.

The pick'em project's NFL experiments add three lessons:

- Multi-season history with decay helped: margin miss fell from 10.85 to 10.63.
- A dynamic Bayesian (drifting-strength) model cut margin miss by 0.16.
- Last season's yards per play, pace and possession counts did not help.

## The ideas

Data cost: **have** = in our data now; **scoreboard** = in the weekly ESPN scoreboard we already
download (a field we currently drop); **per game** = one extra ESPN request per game, about 1,700
a season; **external** = a new source. Value is a judgment from the evidence above.

### A. Score-only: use data we already have

| # | Idea | Borrowed from | Data | Evidence | Value |
|---|---|---|---|---|---|
| A1 | Blend in the offense/defense (points scored) model | Massey offense/defense, our units model | have | Round 1 near-miss: better in 7 of 9 seasons, holdout and 2026 | Medium |
| A2 | No blowout cap on FBS-vs-FCS games | Round 1 | have | Round 1 near-miss on full-FCS seasons | Low–medium |
| A3 | Blend in a wins-only rating | Sagarin, Massey's win-loss correction | have | Sagarin and Massey both combine margin and wins | Medium |
| A4 | LRMC network rating as a component | LRMC; pick'em E-011 | have | −0.32 average miss in the pick'em college test | High |
| A5 | Elo with margin multiplier as a component | FiveThirtyEight | have | Different error pattern than least squares, which helps an ensemble | Medium |
| A6 | Strength that drifts week to week (Kalman filter) | Glickman-Stern, pick'em E-008 | have | −0.16 margin miss in the pick'em NFL test; differs from the simple recency weights that failed in round 1 | High |
| A7 | Starting point from 3–5 seasons, weighted to recent | SP+, FPI, FEI, pick'em E-010 | have | Public models all do it; pick'em NFL gain; round 1's two-year blend was tiny | Medium |
| A8 | Pool teams toward their conference (team = conference + team) | Karl 2014, FEI conference factor, pick'em lower-division audit | have from 2022 (needs conference IDs for earlier seasons) | Helps teams with few cross-conference games, especially FCS | Medium–high for FCS |
| A9 | Robust loss (Huber or Student-t) instead of a hard cap | Pick'em lower-division audit | have | Hard caps and smooth shrink were neutral-to-worse in round 1 | Low–medium |
| A10 | Home field per division, or per team with a strong prior | Massey, pick'em audit | have | Leftover FBS-vs-FCS bias of 2.7 points in our backtest | Low–medium |
| A11 | Starting-point strength that depends on how connected a team is | Sagarin | have | Weakly connected FCS teams | Low |

### B. Small extras already in the weekly scoreboard

| # | Idea | Borrowed from | Data | Evidence | Value |
|---|---|---|---|---|---|
| B1 | Garbage-time-aware margin: discount fourth-quarter points once a game is out of hand | SP+, FEI garbage-time filters | scoreboard (quarter scores) | Core to every efficiency model | Medium |
| B2 | First-half and second-half ratings blended | TeamRankings | scoreboard | Untested | Low–medium |
| B3 | Rest days, byes and short weeks | FPI | have (dates) | FPI includes it | Low |
| B4 | Travel distance and time zones | FPI | scoreboard venue + a one-time campus location table | Worth about half a point in extreme NFL trips | Low |
| B5 | "Neutral" games near one team's home (Florida-Georgia in Jacksonville) | — | scoreboard venue | Small number of games | Low |
| B6 | Kickoff time and body clock | — | scoreboard | FPI found altitude and season effects not significant in college | Low |

### C. Box score and drives (one request per game)

| # | Idea | Borrowed from | Data | Evidence | Value |
|---|---|---|---|---|---|
| C1 | Opponent-adjusted yards per play, offense and defense | The Power Rank, Massey-Peabody, JSA paper | per game | Pick'em NFL: last season's yards per play didn't help; in-season college is untested | High |
| C2 | Turnover luck: credit forced fumbles and passes defensed (skill), discount who recovered and how many deflections became interceptions (luck); about 5 points per turnover | SP+ ([2013 method](https://www.footballstudyhall.com/2014/1/15/5311386/college-football-turnovers-luck-in-2013), [2025](https://6abc.action.news/post/turnovers-roster-upgrades-teams-could-turnaround-2025/16301652)) | per game (plays: fumbles, recoveries, interceptions, breakups) | Offenses recover about half of fumbles over time; about 21–22% of passes defensed become interceptions; teams far off those rates tend to swing back the next year | Medium–high |
| C3 | Drive efficiency: points per drive versus starting field position | FEI | per game (drives) | FEI's core | High |
| C4 | Finishing drives: points per trip inside the 40 | SP+ five factors | per game (drives) | 75% win rate for teams winning it (2013) | Medium |
| C5 | Field position margin | FEI, SP+ | per game (drives) | Teams with a 60% field-position share won about 90% (FEI) | Medium |
| C6 | Postgame win expectancy: rate each game by its stats, not just the score | SP+ | per game | Less noisy than final margin | High |

### D. Play-by-play (one request per game, larger downloads)

| # | Idea | Borrowed from | Data | Evidence | Value |
|---|---|---|---|---|---|
| D1 | Success rate and explosiveness | SP+ | per game (plays) | The two strongest of SP+'s five factors (83% and 86% win rates) | High |
| D2 | Expected points added per play | FPI, CFBD | per game (plays); fit our own expected-points model | FPI's core | High, but the largest build |
| D3 | Garbage-time play filter | SP+, FEI | per game (plays) | Needed for D1–D2 | Supports D1–D2 |
| D4 | Field goal kicking: makes versus expected by distance | FPI, FEI special teams | per game (plays: every attempt with distance and result) | Kicker skill should repeat more than other special-teams events; unmeasured so far | Low–medium |
| D5 | Punting, kickoffs, coverage and returns, valued as field position | FPI, FEI | per game (plays: distance, return, fair catch) | Separate unit in FPI and FEI | Low–medium |
| D6 | Blocked kicks and punts | — | per game (plays) | Rare: 3 in 12 games sampled (2 blocked punts, 1 blocked field goal); likely mostly noise for prediction | Low |
| D7 | Luck-adjusted margin: rate teams on the score minus turnover luck and kicking luck, instead of the raw score | SP+ turnover luck, FEI | per game (plays) | Keeps the model score-based while removing its least repeatable parts | High |
| D8 | Havoc: tackles for loss, sacks, forced fumbles and breakups per play | SP+ | per game (plays) | Measures defensive disruption that the score may not show | Medium |
| D9 | Run and pass efficiency split by unit, and matchups (strong run defense vs run-heavy offense) | SP+, Massey-Peabody | per game (plays) | Matchup terms add many parameters and can fit noise | Low–medium |
| D10 | Starting quarterback changes during the season (injury, benching) | FPI, PFF (QB value in points) | per game (plays name the passer) | A team's rating can be wrong after a QB change until several games pass | Medium–high for affected games |
| D11 | Game control: how long a team led and how safe its lead was, not just the final margin | TeamRankings-style measures; ESPN's per-play win probability | per game (plays, scores by time) | Separates a wire-to-wire win from a late collapse with the same margin | Medium |
| D12 | Penalty rate per play, offense and defense, split into pre-snap (false starts, offsides) and post-snap (holding, interference) | — | per game (box score count and yards; plays name the foul) | Studies find penalty totals barely relate to winning ([Eleven Warriors](https://www.elevenwarriors.com/2013/06/23180/math-wednesday-who-cares-about-penalties), [FootballScoop](https://www.footballscoop.com/correlation-disciplined-play-less-penalties-equating-wins)); their cost already shows in yards and points | Low; one cheap check |

### I. Who's playing this week

| # | Idea | Borrowed from | Data | Evidence | Value |
|---|---|---|---|---|---|
| I1 | Injury and availability reports: lower a team's rating when key players are out | FPI and PFF (QB value), NFL Elo QB adjustments | external: conference availability reports. Big Ten since 2023 (four per conference game since Aug 2026, [report](https://www.fantasynerds.com/news/story/2026/08/29/big-ten-enhances-player-availability-reporting-to-combat-sports-betting-insider-info-1609878)), SEC since 2024, ACC, Big 12 and Mountain West since 2025 ([SI](https://www.si.com/college/boise-state/football/mountain-west-follows-lead-power-four-adds-player-availability-reports-2025-football-season)). Conference games only; separate formats; no ESPN feed for college | A report says who is out, not how much he matters, so it needs a player-value measure (for example, share of team production) | Medium–high for quarterbacks; low for most others; costly to collect |
| I2 | Usage shifts: who is getting the carries and targets, to catch benchings and returns | — | per game (plays name rushers, receivers, tacklers; linemen are invisible) | Mostly matters for the quarterback (D10) | Low except QB |
| I3 | Interim head coach after a midseason firing | FPI uses coaching continuity preseason | external (news) | Rare | Low |

### E. Preseason inputs (fix weeks 1–3, where misses run about a point higher)

| # | Idea | Borrowed from | Data | Evidence | Value |
|---|---|---|---|---|---|
| E1 | Returning production, including transfers | SP+, FPI, FEI | external (CFBD, free API key) | 70%+ returning improved 70% of the time by 7.1 points | High for early weeks |
| E2 | Recruiting and team talent, including transfers | SP+, FPI, JSA paper | external (CFBD) | In every major preseason model | Medium–high |
| E3 | New head coach | FPI | external (CFBD or a manual list) | FPI input | Low–medium |
| E4 | Returning starting quarterback | FPI, PFF | external | FPI weights QB more; PFF prices QBs in points | Medium |
| E5 | Preseason ratings from betting win totals | CFBNumbers, Bud Davis | external (market) | Captures portal moves quickly; makes the model partly market-based | Optional |

### F. Combining models

| # | Idea | Borrowed from | Data | Evidence | Value |
|---|---|---|---|---|---|
| F1 | Ensemble: average our margin, offense/defense, Elo, LRMC and wins-only ratings | The Power Rank, Massey-Peabody, consensus evidence | have | Averages of systems usually beat their members | High |
| F2 | Average with outside ratings (SP+, FPI, Massey composite) | CFBNumbers, Massey composite | external | Accurate, but the ratings would no longer be ours | Not recommended |

### G. Win probabilities and simulations (do not change the ratings)

| # | Idea | Borrowed from | Data | Evidence | Value |
|---|---|---|---|---|---|
| G1 | Spread of outcomes grows with the size of the mismatch | — | have | Check backtest misses by predicted margin | Needed for résumé ranking |
| G2 | Fat tails (Student-t) so upsets aren't underpriced | — | have | Checked: best fit is a Student-t with about 45 degrees of freedom, nearly a bell curve; matters only for 40+ point misses ([experiments.md](experiments.md)) | Low |
| G3 | Simulate seasons with rating uncertainty, 10,000 times | FPI, PFF | have | Standard practice | Needed for playoff odds |
| G4 | Show each rating with a range (posterior uncertainty), wider early in the season and for thinly connected FCS teams | Bayesian reading of our model, FPI priors | have (from the same least-squares fit) | Doesn't change accuracy; makes ratings and probabilities honest | High for credibility |

Checked and not supported (diagnostics in [experiments.md](experiments.md)): team-specific
consistency or volatility, a team-specific "plays up against weak teams" trait, and a spread of
outcomes that grows with the mismatch.

### H. Benchmark

| # | Idea | Borrowed from | Data | Evidence | Value |
|---|---|---|---|---|---|
| H1 | Measure accuracy against the betting line | Prediction Tracker style | scoreboard for upcoming games; per game for past games | ESPN listed a DraftKings line for all 56 FBS games in week 9, and game pages keep the line after kickoff | High for credibility |

## Suggested test order

1. **Round 2, data we have:** A4 LRMC, A5 Elo, A3 wins-only, A1 offense/defense, combined as F1
   ensembles. Then A6 drifting strength, A7 multi-season start and A8 conference pooling. Fetch
   2014–2021 from ESPN first so development seasons include FCS.
2. **Cheap data:** re-download scoreboards keeping quarter scores and venues, then B1 garbage-time
   margin and B3 rest.
3. **Box scores and drives** for 2022–2026 first (about 8,000 requests through the browser), then
   C6, C1, C2, C3.
4. **Preseason inputs** (needs your free CollegeFootballData API key): E1, E2, E4.
5. **Benchmark** H1 alongside, so every result can be compared with the betting line.
6. **Play-by-play efficiency** (D1–D3) only if box scores and drives show efficiency data helps.

Already ruled out in round 1: recency weights, smooth margin shrink, down-weighting bowls.
Already ruled out in the pick'em NFL tests: pace and possession counts, separate total and margin
models.
