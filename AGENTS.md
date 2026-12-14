# Working on cfb-ratings

Start with [README](README.md), [vision](VISION.md) and [next change](PLAN.md).
The [roadmap](docs/roadmap.md) owns the publishing sequence. Check dated items
against tracked outputs, [experiment results](docs/experiments.md) and the CLI.

- Keep ESPN IDs as strings. Apply reviewed corrections through [config](config/).
  Leave source rows intact. Keep keys, raw downloads and local caches out of Git.
- The model uses a common FBS reference. Rank and compare rank movement inside
  each division. Keep the incomplete-schedule check in [cmd_rate](cfbratings/cli.py).
- A forecast can only see earlier periods. For model changes follow the recorded
  development and holdout split. State which optional inputs were available.
- Run `uv run --locked pytest` and `uv run --locked ruff check .` after setup.
  Use temporary paths for output tests. The weekly script fetches data and
  rewrites reports, so avoid it for offline verification.
- For viewing score changes, follow the [offline replay](README.md#week-10-viewing-guide).
  Run `uv run --locked python scripts/build_viewing.py` with the ANVL CLI. Check
  the independent fractions, error cases and saved output before using `--write`.
  Keep the pinned kickoff times and IDs separate from game results.
