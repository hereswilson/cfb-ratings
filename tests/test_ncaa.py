"""Parsing NCAA schedule files (stats.ncaa.org via sportsdataverse)."""

from cfbratings.sources import ncaa

HEADER = (
    "team_id,team_name,date,opponent_id,opponent,result,outcome,team_score,opponent_score,"
    "contest_id,attendance,academic_year,espn_game_id,season\n"
)
ROWS = [
    # A hosts B; both list the game.
    "1,Alpha St. Hornets (8-4),09/06/2025,2,Beta,W 24-17,W,24,17,100,5000,2026,401,2025",
    "2,Beta Bison,09/06/2025,1,@ Alpha St.,L 17-24,L,17,24,100,5000,2026,401,2025",
    # B against a lower-division team, which has no schedule of its own.
    "2,Beta Bison,09/13/2025,,Tiny College,W 56-0,W,56,0,101,3000,2026,,2025",
    # Neutral site.
    "1,Alpha St. Hornets (8-4),09/20/2025,2,Beta @Dallas TX,L 10-13,L,10,13,102,,2026,,2025",
    # The same game under a second contest ID.
    "2,Beta Bison,09/20/2025,1,Alpha St. @Dallas TX,W 13-10,W,13,10,103,,2026,,2025",
    # Playoff decorations on the opponent name.
    "1,Alpha St. Hornets (8-4),12/06/2025,2,#2 Beta 2025 NCAA Division I Football Championship,"
    "W 31-30,W,31,30,104,,2026,,2025",
    # Canceled: no score.
    "1,Alpha St. Hornets (8-4),10/04/2025,2,@ Beta,Canceled,,,,,,2026,,2025",
    # Header row repeated inside the file (2013) and a result-only score.
    "1,Alpha St. Hornets,Date,,Opponent,Result,,,,,,2026,,2025",
    "1,Alpha St. Hornets,10/11/2025,2,Beta,W 7 - 3,,,,105,,2026,,2025",
]


def test_parse_csv():
    games = ncaa.parse_csv(HEADER + "\n".join(ROWS) + "\n", 2025)
    by_id = {g.contest_id: g for g in games}
    assert sorted(by_id) == ["100", "101", "102", "104", "105"]

    home_game = by_id["100"]
    assert (home_game.a_name, home_game.a_score, home_game.b_name, home_game.b_score) == (
        "Alpha St.",
        24,
        "Beta",
        17,
    )
    assert home_game.home == "a" and home_game.espn_game_id == "401"
    assert home_game.conflict == ""

    small = by_id["101"]
    assert small.b_name == "Tiny College" and not small.b_listed and small.home == "a"
    assert by_id["102"].home == "" and by_id["102"].b_name == "Beta"
    assert by_id["104"].b_name == "Beta" and by_id["104"].home == "a"
    assert (by_id["105"].a_score, by_id["105"].b_score) == (7, 3)


def test_conflicting_listings_are_marked():
    rows = [
        "1,Alpha St. Hornets,09/06/2025,2,Beta,W 24-17,W,24,17,100,,2026,,2025",
        "2,Beta Bison,09/06/2025,1,@ Alpha St.,L 16-24,L,16,24,100,,2026,,2025",
    ]
    (game,) = ncaa.parse_csv(HEADER + "\n".join(rows) + "\n", 2025)
    assert "16-24" in game.conflict
