# From the weekly table to a shareable graphic

The [roadmap](docs/roadmap.md) owns the publishing backlog. Its opening
checkpoint mentions week 8. Both [week 8](output/2026/through-week-08/ratings.csv)
and [week 9](output/2026/through-week-09/ratings.csv) are now tracked. The
[experiment log](docs/experiments.md) records the preseason changes and a
round 3 design. A CLI option alone says nothing about adoption.

The [viewing guide](README.md#week-10-viewing-guide) now supplies a reproducible
rating and matchup export for one archived week. This is separate from the
weekly CLI. Consumers can select Top 30 teams or choose games by kickoff
window without re-running the model. Check the [roadmap](docs/roadmap.md)
before duplicating a renderer or expanding to another week.

### ANVL feedback

The [upstream CLI examples](https://github.com/hereswilson/ANVL/tree/cddaf065ec26d5b67b2254a4d9956ffc0150da86/examples/basics/main_args#application-feedback-on-numeric-input)
record the decimal-input limitation and the request for repeated rows with
interpreter comparison. Keep integer tenths for exact margins. The current
builder invokes the CLI separately for each scored fixture. Before changing
that, compare both execution paths in both row orders, preserve row errors
and the unscored crossover, and check the saved bytes and total run time.

## Next change

Build a local HTML preview of one Top 25 using the rows already passed to
`markdown` in [report.py](cfbratings/report.py). Use the existing division and
coverage decision in [cli.py](cfbratings/cli.py). Include the season, cutoff,
division, neutral-field reference, record, rank movement and point change.
Use text and team abbreviations while branding and logo decisions remain open.

1. Add examples in [test_report.py](tests/test_report.py) with interleaved
   divisions, a long name, an ampersand, zero change and missing movement.
   Check escaped names, ordering, signed changes and the row limit by hand.
2. Run `uv run --locked pytest tests/test_report.py`, then the
   [full checks](AGENTS.md). Review a temporary preview against the saved
   [week 9 FCS table](output/2026/through-week-09/top25-fcs.md) at phone width.
   Confirm that a division with insufficient schedules produces no preview.
3. Keep existing CSV and Markdown bytes unchanged. Once readability is proven,
   consider PNG export. Publishing and scheduling are separate decisions.
