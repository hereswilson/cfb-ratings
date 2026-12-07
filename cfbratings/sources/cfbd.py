"""CollegeFootballData (CFBD): preseason inputs, betting lines and benchmark ratings.

Needs a free API key (https://collegefootballdata.com/key), kept out of the repo: either the
environment variable CFBD_API_KEY or a line ``CFBD_API_KEY=...`` in a ``.env`` file at the repo
root (``.env`` is in .gitignore). The free tier allows 1,000 requests a month; one season of
everything below is 9 requests, so 2014-2026 is about 115.

Responses are saved untouched under data/raw/cfbd/ and never re-downloaded unless asked. CFBD's
terms allow this private cache and publishing ratings built from it, but not sharing the raw
data, so data/raw/ stays out of git.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from cfbratings.sources import http_get

API = "https://api.collegefootballdata.com"
KEY_NAME = "CFBD_API_KEY"


@dataclass(frozen=True)
class Endpoint:
    name: str
    path: str
    per_season: bool = True
    first_season: int = 2000
    note: str = ""


ENDPOINTS = {
    e.name: e
    for e in (
        Endpoint("teams", "/teams", per_season=False, note="team IDs (ESPN's) and names"),
        Endpoint("returning", "/player/returning", first_season=2014, note="returning production"),
        Endpoint("talent", "/talent", first_season=2015, note="247 roster talent composite"),
        Endpoint("recruiting", "/recruiting/teams", note="recruiting class rankings"),
        Endpoint("portal", "/player/portal", first_season=2021, note="transfer portal entries"),
        Endpoint("lines", "/lines?seasonType=both", note="betting lines, several books"),
        Endpoint("sp", "/ratings/sp", note="SP+ ratings, for comparison"),
        Endpoint(
            "advanced",
            "/stats/game/advanced?seasonType=both&excludeGarbageTime=true",
            first_season=2014,
            note="per game: success rate, PPA (EPA), explosiveness; garbage time removed",
        ),
        Endpoint(
            "advanced_all",
            "/stats/game/advanced?seasonType=both",
            first_season=2014,
            note="the same, garbage time kept",
        ),
        Endpoint(
            "havoc",
            "/stats/game/havoc?seasonType=both",
            first_season=2014,
            note="per game: havoc rate (tackles for loss, sacks, passes defended, forced fumbles)",
        ),
    )
}
DEFAULT = tuple(ENDPOINTS)

Fetcher = Callable[[str, dict[str, str]], bytes]


def _http(url: str, headers: dict[str, str]) -> bytes:
    return http_get(url, headers=headers, timeout=60.0)


def find_key(root: Path) -> str | None:
    """The API key from the environment, else from ROOT/.env. Never printed or logged."""
    key = os.environ.get(KEY_NAME, "").strip()
    if key:
        return key
    env_file = root / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == KEY_NAME and value.strip():
                return value.strip().strip("\"'")
    return None


def cache_path(cache_dir: Path, endpoint: Endpoint, season: int | None) -> Path:
    return cache_dir / endpoint.name / (f"{season}.json" if season is not None else "all.json")


def url_for(endpoint: Endpoint, season: int | None) -> str:
    if season is None:
        return API + endpoint.path
    joiner = "&" if "?" in endpoint.path else "?"
    return f"{API}{endpoint.path}{joiner}year={season}"


def download(
    seasons: Iterable[int],
    names: Iterable[str],
    cache_dir: Path,
    key: str,
    *,
    fetch: Fetcher = _http,
    refresh: bool = False,
    limit: int = 200,
    pause: float = 0.5,
    log: Callable[[str], None] = print,
) -> int:
    """Download what is not cached yet. Returns the number of requests made.

    Stops after ``limit`` requests (to protect the monthly quota) and on the first refusal
    (bad key or quota used up), keeping everything already saved.
    """
    jobs: list[tuple[Endpoint, int | None]] = []
    for name in names:
        endpoint = ENDPOINTS[name]
        if endpoint.per_season:
            jobs += [(endpoint, s) for s in seasons if s >= endpoint.first_season]
        else:
            jobs.append((endpoint, None))
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}
    made = 0
    for endpoint, season in jobs:
        path = cache_path(cache_dir, endpoint, season)
        if path.exists() and not refresh:
            continue
        if made >= limit:
            log(f"Stopped at the {limit}-request limit; run again to continue.")
            break
        try:
            payload = json.loads(fetch(url_for(endpoint, season), headers))
        except urllib.error.HTTPError as error:
            reason = {
                401: "the key was refused; check CFBD_API_KEY",
                429: "the monthly quota is used up",
            }.get(error.code, f"HTTP {error.code}")
            log(f"{endpoint.name} {season or ''}: stopped, {reason}")
            return made + 1
        except (urllib.error.URLError, TimeoutError) as error:
            log(f"Could not reach {API} ({error}); nothing more downloaded.")
            return made
        made += 1
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload), encoding="utf-8")
        rows = len(payload) if isinstance(payload, list) else 1
        log(f"{endpoint.name} {season or 'all'}: {rows} rows")
        time.sleep(pause)
    return made
