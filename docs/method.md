# How the ratings work

Draft of the public methodology page.

## What a rating means

A rating is how many points per game a team is better or worse than an average FBS team on a
neutral field. A +14 team would be favoured by 14 over an average FBS team, and by 7 over a +7
team. FBS and FCS teams share one scale, linked by the games they play against each other.

The predicted margin of a game is the home team's rating minus the visitor's, plus home-field
advantage (2.5 points, none at neutral sites).

## How it is calculated

Every finished game between two Division I teams says one thing: the home team beat the visitor
by some margin. The ratings are the set of numbers that best explain all those margins at once,
after accounting for who played whom and where. Beating a strong team by 3 says more than beating
a weak one by 30.

Three adjustments:

1. **Starting point.** Each team starts the season at last season's final rating, pulled 10%
   back toward its division's average. FBS teams then get a preseason correction for how much
   of last season's offensive production returns and how well they have recruited (fitted on
   2014–2021), and for the transfers they brought in and lost (fitted on 2021–2022). Data from
   CollegeFootballData. FBS starting points count as about 4 games of
   evidence and FCS starting points as 2.5, so by midseason they carry little weight. Teams new
   to the data start at their division's average.
2. **Blowout cap.** Margins over 45 points count as 45.
3. **One scale.** Ratings are shifted so the average FBS team is exactly 0.

Offense and defense ratings are fitted the same way on points scored and allowed: offense is
points scored per game above an average FBS offense, defense is points prevented per game
compared with an average FBS defense. Scores are not capped there, so offense plus defense is
close to, but not exactly, the overall rating.

Games against Division II, III and NAIA teams count toward records but not ratings.

## How the settings were chosen

Every setting above was picked by a walk-forward test over 2013–2025: for each week, rate every
team using only earlier games, predict that week's games, and measure the misses. The settings
with the smallest average miss on FBS-vs-FBS games won. Nearby settings do almost as well, so
the results are not sensitive to the exact values.

| Setting | Value | Tested |
|---|---|---|
| Starting point worth (games) | 4 for FBS, 2.5 for FCS | 1–8 (2.5, 4, 6 with preseason inputs) |
| Preseason correction (FBS) | returning production, usage, recruiting, talent; transfers in and out | rounds 2a and 2b, [experiments.md](experiments.md) |
| Carry-over from last season | 90% | 40–100% |
| Blowout cap (points) | 45 | 17 to none |
| FCS average when FCS history is thin | −32 | −20 to −36 |
| Home-field advantage (points) | 2.5, nearly fixed | 2–3, free or fixed |

Results (2014–2025): FBS-vs-FBS games missed by 12.75 points on average, winner picked 72.9%
of the time (12.86 and 72.4% before the preseason corrections). FCS-vs-FCS games (2023–2025)
missed by 12.31 points, winner picked 73.7% of the time. Re-checked with full FCS data: the
other settings stay within 0.01 points of the best for both divisions.

## Known limits

- Full FCS schedules are in the data from 2022 on. Earlier seasons only include games involving
  an FBS team.
- FBS teams beat FCS teams by about 2.7 points more than predicted (2023–2025), probably because
  the blowout cap trims lopsided FBS-vs-FCS wins.
- The model only sees final scores, not how they happened (garbage time, turnovers, injuries).
- Divisions come from ESPN's FBS and FCS groupings. Edge cases can be fixed in
  `config/division_overrides.csv`.
