# Model experiments

## Round 1 plan (written Oct 25, 2026, before any round 1 results)

### Question

Which changes make the ratings predict games better than the current model (Params defaults
as of Oct 25, 2026)?

### Ideas tested

Each is a switch in `model.Params`; the default leaves the current model unchanged.

| Idea | Setting | Values tried on development seasons |
|---|---|---|
| Recent games count more | `recency_halflife` (weeks for a game's weight to halve) | 3, 6, 10, 16 |
| Bowls and playoffs count less (opt-outs, motivation) | `postseason_weight` | 0.5, 0.75 |
| Smooth diminishing returns on big margins | `soft_margin` (s in s·asinh(margin/s)) | 14, 21, 28 |
| No blowout cap on FBS-vs-FCS games | `cap_cross_division` | False |
| Starting point blends the last two seasons | `two_year_blend` (weight on the season before last) | 0.2, 0.35, 0.5 |
| Blend in the offense/defense (points scored) model | `units_blend` | 0.25, 0.5 |

### Seasons

- **Development (tuning): 2013–2021.** Games involving an FBS team (FCS-vs-FCS games are not in
  this data). Each idea's value is picked here, by mean absolute error on all rated games.
- **Holdout: 2023–2025.** All Division I games, including FCS vs FCS. Used once per idea, at
  the value picked on development seasons. Caveat: the current defaults were tuned on 2013–2025,
  so these seasons are not perfectly fresh for the baseline; none of the new ideas has seen them.
- **Fresh check: 2026 weeks 1–8.** Never used for any tuning. Reported, not used to decide
  (about 1,000 games, too few to separate small differences).
- 2022 is unused: it is the first full-FCS season, so its FCS starting points are rough.

### Measure

Every week is predicted only from earlier games (walk-forward). For each game, compare the
variant's miss with the baseline's miss on the same game. Report the average difference, its
standard error, and in how many seasons the variant was better.

### Adoption rule

An idea is adopted only if all three hold:

1. Development: average miss improves by at least 2 standard errors of the paired difference.
2. Development: better in at least 6 of the 9 seasons.
3. Holdout: average miss on all Division I games is not worse than the baseline.

Ideas that pass are then combined and the combination is checked again against rule 3. Ties go
to the simpler model. Failed ideas stay documented here with their numbers.

### Results (run Oct 25, 2026; `python -m cfbratings ablate`)

Change in average miss versus the current model, in points (negative is better). "z" is that
change divided by its standard error; the rule needs -2 or lower.

| Idea | Dev change by value tried | Pick | Dev z | Dev seasons better | Holdout | 2026 so far | Adopted |
|---|---|---:|---:|---:|---:|---:|---|
| Recent games count more | 3: +0.839, 6: +0.259, 10: +0.091, 16: +0.031 | 16 | +2.1 | 2/9 | +0.036 | +0.020 | no |
| Bowls count less | 0.5: +0.003, 0.75: +0.001 | 0.75 | +0.4 | 3/9 | +0.001 | −0.004 | no |
| Smooth margin shrink | 14: +0.477, 21: +0.186, 28: +0.065 | 28 | +2.8 | 2/9 | +0.048 | +0.070 | no |
| No cap on FBS vs FCS | −0.006 | off | −0.5 | 5/9 | −0.025 | −0.132 | no |
| Two-season starting point | 0.2: −0.007, 0.35: +0.018, 0.5: +0.066 | 0.2 | −0.6 | 4/9 | −0.011 | −0.078 | no |
| Blend in offense/defense model | 0.25: −0.018, 0.5: −0.020 | 0.5 | −1.8 | 7/9 | −0.029 | −0.132 | no |

Baseline average miss: holdout 12.490 (4,802 games); 2026 weeks 1–8 12.759 (979 games).

**Nothing is adopted.** The model stays as it was.

What the round says:

- Weighting recent games or shrinking big margins makes predictions worse at every value tried.
  A full season of scores, every game counted equally, is the better signal.
- Down-weighting bowls changes nothing measurable.
- Two ideas point the right way everywhere but fall short of the development bar:
  - **Blending in the offense/defense model** improved development (7 of 9 seasons, z −1.8),
    holdout and 2026. The best value tried (0.5) was the largest, so the best value may be
    higher.
  - **No cap on FBS-vs-FCS games** barely moved development but helped holdout and 2026, the
    seasons with full FCS schedules. The development seasons have almost no FCS data, so they
    can't show an FCS effect.
- Every score-only tweak is worth at most a few hundredths of a point. Bigger gains will need
  new information, not new handling of final scores.

## Diagnostics: is team inconsistency real? (Oct 25, 2026)

Exploratory, development seasons 2013–2021 only (7,596 games), current model's walk-forward
misses. No model change; anything acted on still goes through a registered round.

| Question | Result | Reading |
|---|---|---|
| Are huge misses more common than a normal curve predicts? | Beyond 3 SD: 0.41% vs 0.27%; excess kurtosis 0.14 | Slightly heavier tails; a robust (Student-t) fit can only help a little |
| Does a team's surprise carry into its next game? | Correlation +0.02 (next game), +0.035 (next three) | The model already updates by about the right amount |
| After a 21+ point surprise? | Next game moves 0.9 points the same way (2,632 cases) | Slight under-reaction; a drifting-strength model might recover some |
| Is inconsistency a stable team trait? | Odd vs even games of a season: r = +0.04; season to season: r = +0.07 | No: which teams look volatile is mostly luck |
| Do some teams reliably beat weak teams by more? | Split-half r = −0.22 (164 team-seasons) | No stable "plays up to weak teams" trait |
| Do misses grow with the size of the mismatch? | Spread 16.5 to 17.0 across all bins | No; one spread works for all games |
| Do big favorites hit their number? | 28+ point favorites fall 1.1 points short; others within 0.2 | Mild; FBS-vs-FCS games on full-FCS seasons went the other way (+2.7) |

## Diagnostics: which curve fits the misses? (Oct 25, 2026)

Same development seasons and misses. Each curve was fitted on eight seasons and scored on the
ninth (log score = average log of the probability given to what happened; higher is better).

| Curve | Log score per game | Win-probability log loss | Brier | Fitted shape |
|---|---:|---:|---:|---|
| Bell curve (normal) | −4.2309 | 0.4851 | 0.1613 | sd 16.6 |
| Student-t | −4.2306 | 0.4849 | 0.1613 | 45 degrees of freedom, scale 16.3 |
| Two-bell mixture | −4.2305 | 0.4849 | 0.1612 | 96% at sd 17.0, 4% at sd 6.3 |
| Logistic | −4.2367 | 0.4847 | 0.1612 | scale 9.5 |
| Laplace (sharp peak, fat tails) | −4.2703 | 0.4863 | 0.1617 | scale 13.2 |

| Miss larger than | Actual | Bell | Student-t | Logistic | Laplace |
|---|---:|---:|---:|---:|---:|
| 30 points | 7.20% | 7.14% | 7.18% | 8.05% | 10.23% |
| 40 points | 1.78% | 1.62% | 1.79% | 2.87% | 4.79% |
| 50 points | 0.41% | 0.27% | 0.36% | 1.01% | 2.24% |

The spread narrows through the season (sd 17.3 in weeks 1–3, 16.5 in weeks 4–8, 16.2 in weeks
9+, 17.2 in the postseason), but a width that changes by phase improves the log score by only
0.0001. Misses are symmetric (skew +0.001).

Reading: the bell curve is nearly right. A Student-t with about 45 degrees of freedom matches the
rare 40+ point misses better and could be used for long-shot upset odds; for ordinary win
probabilities the choice makes no practical difference. Sharp-peaked, fat-tailed curves
(Laplace, logistic) overstate blowouts.

### Proposed round 2 (not yet run)

1. Fetch 2014–2021 from ESPN so development seasons have full FCS schedules.
2. Retest the two near-misses: offense/defense blend at 0.5, 0.75 and 1.0; no cap on
   FBS-vs-FCS games. Same adoption rule.

## Round 2a plan: preseason inputs for FBS (written Nov 4, 2026, before any results)

### Question

Do returning production, roster talent and recruiting make better FBS starting points than
last season's rating regressed 10% toward the average? Starting points matter most in weeks
1–3, the model's worst stretch (average miss 13.6 points vs 12.6 from week 9 on).

### Data

CollegeFootballData, downloaded Nov 4, 2026 (`fetch-cfbd`). FBS only: CollegeFootballData has
no returning production for FCS, and FCS has only four seasons of full schedules to test on.
FCS starting points stay as they are.

| Input | What it is | Seasons |
|---|---|---|
| Returning production | Share of last season's offensive production (player PPA) and usage that returns; also the passing share (the quarterback) | 2014–2026 |
| Roster talent | 247Sports talent composite of the roster | 2015–2026 (missing seasons or teams count as average) |
| Recruiting | Average points of the last four recruiting classes | 2014–2026 |

All three are published before the season starts, so no in-season information leaks in.
Transfer portal data starts in 2021, too late for the development seasons; it is left for later.

### Method

For each FBS team with a rating last season, the starting point becomes the current starting
point plus a correction. The correction is a linear fit of (final rating − current starting
point) on that season's inputs, all centered on the FBS average for the season (talent and
recruiting also scaled to standard deviations). Inputs: returning production share, usage share,
passing share, returning production share × last season's rating (a strong team losing its
players should fall further), talent, recruiting. Corrections are re-centered to average zero
across FBS each season, so FBS as a whole does not move against FCS.

Coefficients for a development season are fitted on the other development seasons only
(leave one season out). Holdout and 2026 use coefficients fitted on all development seasons.

### Ideas

| Idea | Inputs |
|---|---|
| A. Returning production | the four returning-production terms |
| B. Talent and recruiting | talent, recruiting |
| C. Everything | all six |

A better starting point deserves more weight, so each idea is tried with the starting point
worth 2.5 (current), 4 and 6 games, and the best is picked on development seasons.

### Seasons, measure and adoption rule

As round 1, except development is 2014–2021 (returning production starts in 2014), so 8
seasons:

1. Development: average miss on all rated games improves by at least 2 standard errors.
2. Development: better in at least 6 of the 8 seasons.
3. Holdout 2023–2025: average miss on all Division I games not worse than the current model.

Also reported, not used to decide: weeks 1–3 only, FBS-vs-FBS only, and 2026 weeks 1–8. If more
than one idea passes, the one with the best development result is adopted (they overlap).

### Round 2a results (run Nov 4, 2026; `python -m cfbratings ablate --round 2a`)

Change in average miss versus the model before round 2a, in points (negative is better).

| Idea | Dev change by starting-point weight | Pick | Dev z | Dev seasons better | Holdout | 2026 so far | Passes |
|---|---|---:|---:|---:|---:|---:|---|
| A. Returning production | 2.5: −0.075, 4: −0.071, 6: +0.001 | 2.5 | −4.1 | 7/8 | −0.023 | −0.009 | yes |
| B. Talent and recruiting | 2.5: −0.006, 4: +0.010, 6: +0.099 | 2.5 | −1.3 | 5/8 | −0.014 | −0.028 | no |
| C. Everything | 2.5: −0.098, 4: −0.100, 6: −0.040 | 4 | −4.1 | 8/8 | −0.016 | −0.023 | yes |

Baseline average miss: holdout 12.446 (4,772 games); 2026 12.585 (975 games, through Oct 25).

**C is adopted** (A and C pass; C has the better development result, as the plan says).

Reported only, at each pick:

| Idea | Weeks 1–3, dev | Weeks 1–3, holdout | FBS vs FBS, dev | FBS vs FBS, holdout |
|---|---:|---:|---:|---:|
| A | −0.134 | −0.085 | −0.060 | −0.030 |
| B | −0.032 | −0.059 | −0.010 | −0.021 |
| C | −0.248 | −0.111 | −0.097 | −0.047 |

Fitted on 2014–2021 (C): a team returning 80% of its offensive production instead of 40% starts
about 2.8 points higher, and up to 1.5 more if its returning usage rises the same way;
returning production also scales how much of last season's rating carries over a little;
recruiting adds about 1 point per standard deviation; talent adds nothing once recruiting is in
(its coefficient is slightly negative; the two overlap). Corrections in 2026 range from
about −5 to +6 points (standard deviation 2.9).

**One change after seeing the holdout, flagged as such.** C's heavier starting-point weight (4
games) applied to FCS teams too, whose starting points the inputs do not touch. That made
FCS-vs-FCS games slightly worse (holdout +0.059, 2026 +0.029). Keeping FCS at 2.5 games:

| Version | Dev | Holdout | Holdout FCS vs FCS | 2026 |
|---|---:|---:|---:|---:|
| C as tested (4 games for everyone) | −0.100 (z −4.1, 8/8) | −0.016 | +0.059 | −0.023 |
| C, FCS starting points stay at 2.5 games | −0.114 (z −4.7, 8/8) | −0.042 | −0.003 | −0.047 |

The development seasons alone also prefer the second version, so it would have been picked had
it been in the plan. It was not, so the holdout is no longer a clean test of it; the 2026 games
still to come are. Adopted: FBS starting points get the corrections and count as 4 games; FCS
starting points are unchanged and count as 2.5 (`Params.prior_weight`, `fcs_prior_weight`,
`preseason_inputs`).

What the round says:

- Returning production is the input that matters; talent and recruiting add a little on top.
- The gain is concentrated where expected: early-season FBS games (weeks 1–3 average miss
  13.59 → 13.35 over 2014–2025).
- The effect is weaker in the holdout years than in development (2025 alone is flat or slightly
  worse). A likely
  reason is the transfer portal: returning production counts only players who stay, not the
  ones who arrive. Transfer data starts in 2021, so it can now be tested with 2021–2022 for
  fitting and 2023–2025 for checking.
- Each preseason needs that season's inputs: run `fetch-cfbd --season 2027` in August.

## Round 2b plan: transfer portal (written Nov 4, 2026, before any results)

### Question

Returning production counts the players who stay, not the ones who arrive. In the portal era
(and with NIL money behind it), teams can rebuild a roster in one offseason. Does adding who
transferred in and out improve FBS starting points beyond round 2a's correction?

### Data

CollegeFootballData transfer portal lists, seasons 2021–2026: each entry has the player's
origin, destination (if any), position and 247Sports stars. A season's list covers the window
before that season (mostly December through May).

- Entries dated after Aug 15 of the season are dropped (not known before the season), as are
  entries marked "Withdrawn" (the player stayed).
- Each transfer counts by stars: 5★ = 3, 4★ = 2, 3★ = 1, 2★ = 0.5, 1★ or unrated = 0.25.
- Per team and season: points arriving, points leaving, and the difference. NIL spending
  itself is not public; the portal and roster talent are the visible part of it.

### Method

The baseline is the current model (round 2a adopted). A second correction is fitted the same
way as round 2a, on (final rating − current starting point), for FBS teams with a rating last
season. Inputs are centered and scaled to standard deviations within FBS each season, and the
correction is re-centered to average zero.

Coefficients are fitted on 2021–2022, the only portal seasons before the check seasons (each of
2021 and 2022 uses coefficients fitted on the other when it feeds later seasons).

| Idea | Inputs |
|---|---|
| D. Net transfers | points arriving − points leaving |
| E. Arrivals and departures | points arriving, points leaving (separately) |
| F. Roster talent, portal era | 247 roster talent composite (it includes transfers), refitted on 2021–2022 |

### Check and adoption rule

The check seasons are 2023–2025; no coefficient sees them. An idea is adopted if, on all
Division I games in 2023–2025:

1. average miss improves by at least 2 standard errors of the paired difference, and
2. it is better in at least 2 of the 3 seasons.

If more than one passes, the one with the larger improvement is adopted. Reported, not used to
decide: 2026 so far, weeks 1–3 only, FBS vs FBS only, and the fitted coefficients.

### Round 2b results (run Nov 4, 2026; `python -m cfbratings ablate --round 2b`)

Change in average miss versus the current model (round 2a adopted), all Division I games.

| Idea | 2023–2025 | z | Seasons better | 2026 so far | Adopted |
|---|---:|---:|---:|---:|---|
| D. Net transfers | +0.000 | +0.2 | 2/3 | −0.000 | no |
| E. Arrivals and departures | −0.030 | −2.1 | 3/3 | −0.038 | **yes** |
| F. Roster talent, portal era | −0.000 | −0.1 | 1/3 | −0.002 | no |

Baseline average miss 2023–2025: 12.404 (4,772 games). 2026 includes games through Nov 4.

Reported only, for E: weeks 1–3 −0.147 (1,069 games), FBS vs FBS −0.045 (2,398 games), 2026
FBS vs FBS −0.098 (505 games). By season: 2023 −0.044, 2024 −0.018, 2025 −0.030, 2026 −0.038.

Fitted on 2021–2022: each standard deviation of transfer arrivals adds 1.2 points to a team's
starting point. A standard deviation was 4–5 transfer points in 2021–2022 and is 11 in 2026
(about eleven 3-star or five or six 4-star transfers); inputs are scaled within each season, so
the correction follows the portal's growth. Departures add 0.4 points per standard deviation:
returning production already charges a team for the players it lost, and teams that lose many
transfers tend to be better teams (correlation about 0.25 with last season's rating), likely
backups leaving deep rosters. The two fitted seasons agree (arrivals 1.31 and 1.02, departures 0.39 and 0.32). That
difference between arrivals and departures is why the single net number (D) fails. Re-fitting
roster talent (F) adds nothing.

In 2026 the transfer correction ranges from about −3 to +5 points (standard deviation 1.5):
Oklahoma State, LSU and Iowa State gain the most; the service academies, which take almost no
transfers, lose about 3.

Model with rounds 2a and 2b, walk-forward average miss:

| Games | Before 2a | After 2a | After 2a and 2b |
|---|---:|---:|---:|
| Weeks 1–3, 2014–2025 | 13.59 | 13.35 | 13.26 |
| Weeks 1–3, 2023–2025 | 13.10 | 12.92 | 12.78 |
| FBS vs FBS, 2023–2025 | 12.54 | 12.49 | 12.44 |
| FBS vs FBS, 2026 so far | 12.59 | 12.47 | 12.38 |
| FCS vs FCS, 2023–2025 | 12.31 | 12.31 | 12.31 |

Each August, `fetch-cfbd --season 2027` brings the new transfer lists along with the rest.

## Round 3 plan: game stats beyond the final score (written Nov 4, 2026, before any results)

### Question

The ratings are fitted on final margins. A margin mixes how well a team played with luck
(fumble bounces) and game situation (garbage-time scores). Do per-game efficiency stats and a
turnover-luck correction predict future games better than the score alone?

### Data

| Input | Source | Coverage |
|---|---|---|
| Fumbles lost, interceptions thrown | ESPN team box scores (sportsdataverse files on GitHub) | Games with an FBS team, 2014–2026 |
| EPA (CollegeFootballData "PPA") and success rate, garbage time removed | CollegeFootballData per-game advanced stats | FBS games, 2014–2026 |
| The same with garbage time kept | same | same |
| Havoc rate (tackles for loss, sacks, passes defended, forced fumbles per play) | CollegeFootballData per-game havoc | same |

Games without the stats (most FCS-vs-FCS games) keep their plain margin.

### Method

Each idea changes only what the model fits for a game: instead of the capped final margin, the
target becomes a blend. Everything else (starting points, cap of 45, home field) stays.

- **Turnover luck.** Target = margin − k × (fumbles-lost difference), from the home team's view:
  fumble recoveries are mostly luck. A second version charges all turnovers (fumbles lost and
  interceptions) at k. k tried: 2, 3, 4 points.
- **Efficiency blend.** For each game, an efficiency margin in points: a single number per game
  from the stats below, converted to points by a straight-line fit of final margin on it,
  fitted on 2014–2021. Target = (1 − w) × capped margin + w × capped efficiency margin.
  w tried: 0.25, 0.5, 0.75.
  - EPA margin: home offense total EPA − away offense total EPA, garbage time removed.
  - Success-rate margin: home offense success rate − away offense success rate, garbage time
    removed.
  - EPA margin with garbage time kept (does game situation matter?).
  - EPA and havoc: final margin fitted on EPA margin and havoc-rate margin together.

| Idea | Target |
|---|---|
| G1. Fumble luck | margin − k × fumbles-lost difference |
| G2. Turnover luck | margin − k × all-turnovers difference |
| G3. EPA blend | blend with EPA margin, garbage time removed |
| G4. Success-rate blend | blend with success-rate margin, garbage time removed |
| G5. EPA blend, garbage time kept | blend with EPA margin including garbage time |
| G6. EPA and havoc blend | blend with the EPA-plus-havoc margin |

### Seasons, measure and adoption rule

Baseline: the current model (rounds 2a and 2b adopted). Same rule as round 2a: development
2014–2021 (pick k or w by average miss on all rated games), adopted if it improves development
by at least 2 standard errors, in at least 6 of 8 seasons, and is not worse on all Division I
games in 2023–2025. If several pass, the best development result is adopted; then G1 or G2
(if passing) is checked combined with the adopted blend on development and holdout, and kept
only if the combination is better on both. Reported only: 2026 so far, weeks 9+ (where game
evidence dominates), FBS vs FBS.
