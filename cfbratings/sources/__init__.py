"""Data sources. Each returns normalized Game and Team records."""

from __future__ import annotations

import time
import urllib.error
import urllib.request

USER_AGENT = "cfb-ratings/0.1 (personal college football ratings)"


def http_get(
    url: str,
    *,
    retries: int = 3,
    timeout: float = 30.0,
    headers: dict[str, str] | None = None,
) -> bytes:
    """GET with a few polite retries. Raises the last error if every attempt fails.

    Client errors (4xx: bad key, quota used up, bad request) are raised at once.
    """
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if 400 <= error.code < 500 or attempt == retries - 1:
                raise
            time.sleep(2.0 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError):
            if attempt == retries - 1:
                raise
            time.sleep(2.0 * (attempt + 1))
    raise AssertionError("unreachable")
