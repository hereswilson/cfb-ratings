from pathlib import Path

from cfbratings.sources import sportsdataverse

FIXTURE = Path(__file__).parent / "fixtures" / "sportsdataverse_sample.csv"


def test_parses_schedule_file():
    games, teams = sportsdataverse.parse_csv(FIXTURE.read_text(encoding="utf-8"))
    assert len(games) == 5
    usc = games[0]
    assert (usc.home_name, usc.home_score, usc.away_name, usc.away_score) == (
        "USC Trojans",
        42,
        "San José State Spartans",
        26,
    )
    assert usc.completed and not usc.neutral and usc.source == "sportsdataverse"
    assert games[1].neutral  # TCU vs North Carolina in Dublin
    assert teams["30"].name == "USC Trojans" and teams["30"].abbreviation == "USC"
