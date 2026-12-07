"""CollegeFootballData downloads: key lookup, caching, quota protection. No network."""

import io
import json
import urllib.error

from cfbratings.sources import cfbd


def test_find_key_prefers_environment(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("OTHER=1\nCFBD_API_KEY='from-file'\n", encoding="utf-8")
    monkeypatch.delenv(cfbd.KEY_NAME, raising=False)
    assert cfbd.find_key(tmp_path) == "from-file"
    monkeypatch.setenv(cfbd.KEY_NAME, "from-env")
    assert cfbd.find_key(tmp_path) == "from-env"
    monkeypatch.delenv(cfbd.KEY_NAME)
    (tmp_path / ".env").unlink()
    assert cfbd.find_key(tmp_path) is None


def test_urls():
    assert cfbd.url_for(cfbd.ENDPOINTS["talent"], 2024) == f"{cfbd.API}/talent?year=2024"
    assert cfbd.url_for(cfbd.ENDPOINTS["lines"], 2024).endswith("/lines?seasonType=both&year=2024")
    assert cfbd.url_for(cfbd.ENDPOINTS["teams"], None) == f"{cfbd.API}/teams"


def test_download_caches_and_skips(tmp_path):
    calls = []

    def fake(url, headers):
        calls.append((url, headers["Authorization"]))
        return json.dumps([{"team": "A"}]).encode()

    made = cfbd.download(
        [2020, 2021], ["teams", "portal"], tmp_path, "k", fetch=fake, pause=0, log=lambda _: None
    )
    assert made == 2  # teams once; the portal starts in 2021
    assert all(auth == "Bearer k" for _, auth in calls)
    assert json.loads((tmp_path / "portal" / "2021.json").read_text()) == [{"team": "A"}]
    again = cfbd.download(
        [2020, 2021], ["teams", "portal"], tmp_path, "k", fetch=fake, pause=0, log=lambda _: None
    )
    assert again == 0 and len(calls) == 2


def test_download_stops_on_refusal_and_at_limit(tmp_path):
    def refuse(url, headers):
        raise urllib.error.HTTPError(url, 429, "quota", {}, io.BytesIO())

    lines = []
    made = cfbd.download(
        [2024, 2025], ["talent"], tmp_path, "k", fetch=refuse, pause=0, log=lines.append
    )
    assert made == 1 and "quota" in lines[-1]
    assert not (tmp_path / "talent").exists()

    ok = lambda url, headers: b"[]"  # noqa: E731
    made = cfbd.download(
        [2022, 2023, 2024], ["sp"], tmp_path, "k", fetch=ok, limit=2, pause=0, log=lines.append
    )
    assert made == 2 and "limit" in lines[-1]


def test_advanced_urls_keep_their_filters():
    url = cfbd.url_for(cfbd.ENDPOINTS["advanced"], 2024)
    assert (
        url == f"{cfbd.API}/stats/game/advanced?seasonType=both&excludeGarbageTime=true&year=2024"
    )
    assert "excludeGarbageTime" not in cfbd.url_for(cfbd.ENDPOINTS["advanced_all"], 2024)
