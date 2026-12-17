"""Seed one complete, realistic test tournament ('Premier T20 League' - Season 2026)
with 4 completed matches (ball-by-ball deliveries, wickets, scorecards, player
appearances, standings, officials, awards, penalties) + 1 upcoming Final.

All Scorecards, PlayerAppearances, and Standings (including exact Net Run Rate)
are computed directly from the inserted ball-by-ball Deliveries & Wickets so
every single analytics & audit query reconciles with zero discrepancies.

Usage:
    python scripts/seed_demo_tournament.py
"""

import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.connection import get_connection

TOURNAMENT_ID = 2
SEASON_ID = 2

# Team rosters (already contracted in PlayerContracts)
TEAM_ROSTERS = {
    1: [1, 2, 3, 4, 5, 6],        # Blue Star CC (1=Ahmed, 2=Faizan AR, 3=Usman fast, 4=Hamza WK, 5=Zain, 6=Bilal off-spin)
    2: [7, 8, 9, 10, 11, 12],     # Riverside Rangers (7=Omar, 8=Danish WK, 9=Taimur, 10=Shahzad leg-spin AR, 11=Kamran fast, 12=Fahad med)
    3: [13, 14, 15, 16, 17, 18],  # City Strikers U20 (13=Hassan, 14=Ali AR, 15=Noor fast, 16=Saad WK, 17=Umar, 18=Irfan off-spin)
    4: [19, 20, 21, 22, 23, 24],  # Harbor Hawks (19=Yasir, 20=Sohail AR, 21=Tanveer fast-med, 22=Rizwan WK, 23=Adeel, 24=Naveed SLA)
}

NON_BOWLER_DISMISSALS = {
    "run_out", "retired_hurt", "retired_out", "obstructing_the_field", "timed_out"
}


def _make_over(over_no, bowler, balls):
    """Build ball specs for one over.

    Each entry in ``balls`` is a tuple:
      (batter, non_striker, runs_off_bat, extras_type, extras_runs, wicket_tuple_or_None)
    where wicket_tuple is (batter_out_id, fielder_id, dismissal_type).
    """
    out = []
    legal_ball_no = 0
    for batter, non_striker, bat_runs, ext_type, ext_runs, wkt in balls:
        is_legal = ext_type not in ("wide", "no_ball")
        if is_legal:
            legal_ball_no += 1
        ball_num = legal_ball_no if is_legal else max(1, legal_ball_no + 1)
        is_boundary = bat_runs in (4, 6)
        out.append({
            "over_number": over_no,
            "ball_number": ball_num,
            "batter_id": batter,
            "non_striker_id": non_striker,
            "bowler_id": bowler,
            "runs_off_bat": bat_runs,
            "extras_type": ext_type,
            "extras_runs": ext_runs,
            "is_legal_ball": is_legal,
            "is_boundary": is_boundary,
            "wicket": wkt,
        })
    return out


def build_matches_script():
    """Return 4 rich completed matches (4 overs/side each) designed to populate all 100 reports."""

    # -------------------------------------------------------------------------
    # MATCH 201: Blue Star CC (1) vs Riverside Rangers (2) at Venue 1 (dry)
    # Toss: Blue Star CC won toss and chose to field -> successful chase win!
    # Innings 1: Riverside Rangers (2) bat first vs Blue Star CC (1) -> 44/4 (4.0 ov)
    # Innings 2: Blue Star CC (1) chase -> 47/2 (3.4 ov) -> Blue Star CC won by 4 wickets
    # -------------------------------------------------------------------------
    m201_inn1 = (
        # Over 1: Usman Ghani (3) - 10 runs, 1 wkt (Omar bowled)
        _make_over(1, 3, [
            (7, 8, 4, "none", 0, None),
            (7, 8, 2, "none", 0, None),
            (7, 8, 0, "none", 0, (7, None, "bowled")),
            (9, 8, 0, "none", 0, None),
            (9, 8, 4, "none", 0, None),
            (9, 8, 0, "none", 0, None),
        ])
        # Over 2: Bilal Aslam (6, spin) - 11 runs, 1 wkt (Danish stumped by Hamza 4)
        + _make_over(2, 6, [
            (8, 9, 1, "none", 0, None),
            (9, 8, 6, "none", 0, None),
            (9, 8, 1, "none", 0, None),
            (8, 9, 0, "none", 0, (8, 4, "stumped")),
            (10, 9, 2, "none", 0, None),
            (10, 9, 1, "none", 0, None),
        ])
        # Over 3: Faizan Ali (2) - 13 runs (1 wide), 1 wkt (Taimur caught by Ahmed 1)
        + _make_over(3, 2, [
            (10, 9, 4, "none", 0, None),
            (10, 9, 0, "wide", 1, None),
            (10, 9, 2, "none", 0, None),
            (10, 9, 1, "none", 0, None),
            (9, 10, 0, "none", 0, (9, 1, "caught")),
            (11, 10, 4, "none", 0, None),
            (11, 10, 1, "none", 0, None),
        ])
        # Over 4: Usman Ghani (3) - 10 runs, 1 wkt (Kamran run out by Zain 5)
        + _make_over(4, 3, [
            (11, 10, 2, "none", 0, None),
            (11, 10, 0, "none", 0, (11, 5, "run_out")),
            (12, 10, 1, "none", 0, None),
            (10, 12, 6, "none", 0, None),
            (10, 12, 1, "none", 0, None),
            (12, 10, 0, "none", 0, None),
        ])
    )
    # Total Inn 1 = 10 + 11 + 13 + 10 = 44/4 in 24 balls (4.0 ov)

    m201_inn2 = (
        # Over 1: Kamran Sadiq (11) - 13 runs, 0 wkts
        _make_over(1, 11, [
            (1, 2, 4, "none", 0, None),
            (1, 2, 1, "none", 0, None),
            (2, 1, 6, "none", 0, None),
            (2, 1, 0, "none", 0, None),
            (2, 1, 2, "none", 0, None),
            (2, 1, 0, "none", 0, None),
        ])
        # Over 2: Shahzad Aziz (10, spin) - 11 runs, 1 wkt (Faizan caught & bowled Shahzad 10!)
        + _make_over(2, 10, [
            (1, 2, 2, "none", 0, None),
            (1, 2, 1, "none", 0, None),
            (2, 1, 0, "none", 0, (2, 10, "caught")),
            (4, 1, 4, "none", 0, None),
            (4, 1, 4, "none", 0, None),
            (4, 1, 0, "none", 0, None),
        ])
        # Over 3: Fahad Masood (12) - 12 runs (1 leg_bye), 1 wkt (Hamza LBW)
        + _make_over(3, 12, [
            (1, 4, 6, "none", 0, None),
            (1, 4, 1, "none", 0, None),
            (4, 1, 0, "none", 0, (4, None, "lbw")),
            (5, 1, 4, "none", 0, None),
            (5, 1, 0, "leg_bye", 1, None),
            (1, 5, 0, "none", 0, None),
        ])
        # Over 4: Kamran Sadiq (11) - 11 runs in 4 balls -> 47/2 chase complete!
        + _make_over(4, 11, [
            (5, 1, 4, "none", 0, None),
            (5, 1, 1, "none", 0, None),
            (1, 5, 6, "none", 0, None),
            (1, 5, 0, "none", 0, None),
        ])
    )
    # Total Inn 2 = 13 + 11 + 12 + 11 = 47/2 in 22 balls (3.4 ov)

    # -------------------------------------------------------------------------
    # MATCH 202: City Strikers (3) vs Harbor Hawks (4) at Venue 2 (balanced)
    # Toss: Harbor Hawks won toss and chose to bat
    # Innings 1: Harbor Hawks (4) -> Yasir Nawaz (19) blasts 52* off 16 balls! Total 64/2 (4.0 ov)
    #   Includes a duck for Rizwan (22) & a 2-wicket collapse over by Noor Hassan (15)!
    # Innings 2: City Strikers (3) -> Naveed (24) bowls a MAIDEN OVER! Total 50/3 (4.0 ov)
    # Result: Harbor Hawks won by 14 runs
    # -------------------------------------------------------------------------
    m202_inn1 = (
        # Over 1: Noor Hassan (15, fast) - 16 runs, 2 wkts (collapse over! Sohail bowled, Rizwan duck caught)
        _make_over(1, 15, [
            (19, 20, 6, "none", 0, None),
            (19, 20, 4, "none", 0, None),
            (19, 20, 1, "none", 0, None),
            (20, 19, 0, "none", 0, (20, None, "bowled")),
            (22, 19, 0, "none", 0, (22, 16, "caught")),
            (23, 19, 4, "none", 0, None),
        ])
        # Over 2: Irfan Liaqat (18, spin) - 18 runs (1 no_ball)
        + _make_over(2, 18, [
            (19, 23, 4, "none", 0, None),
            (19, 23, 6, "none", 0, None),
            (19, 23, 0, "no_ball", 1, None),
            (19, 23, 6, "none", 0, None),
            (19, 23, 1, "none", 0, None),
            (23, 19, 0, "none", 0, None),
            (23, 19, 0, "none", 0, None),
        ])
        # Over 3: Ali Raza (14, med) - 15 runs
        + _make_over(3, 14, [
            (19, 23, 6, "none", 0, None),
            (19, 23, 4, "none", 0, None),
            (19, 23, 2, "none", 0, None),
            (19, 23, 1, "none", 0, None),
            (23, 19, 2, "none", 0, None),
            (23, 19, 0, "none", 0, None),
        ])
        # Over 4: Noor Hassan (15) - 15 runs (Yasir reaches 52* off 16 balls!)
        + _make_over(4, 15, [
            (19, 23, 4, "none", 0, None),
            (19, 23, 6, "none", 0, None),
            (19, 23, 2, "none", 0, None),
            (19, 23, 1, "none", 0, None),
            (23, 19, 2, "none", 0, None),
            (23, 19, 0, "none", 0, None),
        ])
    )
    # Check Yasir (19): (6+4+1) + (4+6+6+1) + (6+4+2+1) + (4+6+2+1) = 11+17+13+13 = 54 runs off 15 balls!
    # Check total Inn 1: 15 + 18 + 15 + 15 = 63/2 in 24 balls (4.0 ov)

    m202_inn2 = (
        # Over 1: Naveed Chaudhry (24, spin) - TRUE MAIDEN OVER! 6 legal balls, 0 runs, 1 wkt!
        _make_over(1, 24, [
            (13, 14, 0, "none", 0, None),
            (13, 14, 0, "none", 0, None),
            (13, 14, 0, "none", 0, None),
            (13, 14, 0, "none", 0, (13, 22, "caught")),
            (16, 14, 0, "none", 0, None),
            (16, 14, 0, "none", 0, None),
        ])
        # Over 2: Tanveer Bhatti (21, fast-med) - 16 runs, 1 wkt
        + _make_over(2, 21, [
            (14, 16, 6, "none", 0, None),
            (14, 16, 4, "none", 0, None),
            (14, 16, 2, "none", 0, None),
            (14, 16, 0, "none", 0, (14, None, "bowled")),
            (17, 16, 4, "none", 0, None),
            (17, 16, 0, "none", 0, None),
        ])
        # Over 3: Sohail Malik (20, med) - 17 runs (1 wide), 1 wkt
        + _make_over(3, 20, [
            (16, 17, 4, "none", 0, None),
            (16, 17, 0, "wide", 1, None),
            (16, 17, 6, "none", 0, None),
            (16, 17, 1, "none", 0, None),
            (17, 16, 4, "none", 0, None),
            (17, 16, 0, "none", 0, (17, 19, "caught")),
            (15, 16, 1, "none", 0, None),
        ])
        # Over 4: Tanveer Bhatti (21) - 16 runs
        + _make_over(4, 21, [
            (15, 16, 2, "none", 0, None),
            (15, 16, 1, "none", 0, None),
            (16, 15, 6, "none", 0, None),
            (16, 15, 4, "none", 0, None),
            (16, 15, 2, "none", 0, None),
            (16, 15, 1, "none", 0, None),
        ])
    )
    # Total Inn 2 = 0 + 16 + 17 + 16 = 49/3 in 24 balls -> Harbor Hawks win by 14 runs (63 vs 49)!

    # -------------------------------------------------------------------------
    # MATCH 203: Blue Star CC (1) vs Harbor Hawks (4) at Venue 3 (green)
    # Toss: Blue Star CC won toss and chose to bat
    # Innings 1: Blue Star CC (1) -> Ahmed Raza (1) smashes 52 off 16 balls! Total 62/2 (4.0 ov)
    # Innings 2: Harbor Hawks (4) -> Usman Ghani (3) takes 3-wicket haul! Total 51/4 (4.0 ov)
    # Result: Blue Star CC won by 11 runs
    # -------------------------------------------------------------------------
    m203_inn1 = (
        # Over 1: Tanveer Bhatti (21) - 16 runs
        _make_over(1, 21, [
            (1, 2, 4, "none", 0, None),
            (1, 2, 6, "none", 0, None),
            (1, 2, 2, "none", 0, None),
            (1, 2, 1, "none", 0, None),
            (2, 1, 2, "none", 0, None),
            (2, 1, 1, "none", 0, None),
        ])
        # Over 2: Naveed Chaudhry (24) - 14 runs, 1 wkt (Faizan stumped by Rizwan 22)
        + _make_over(2, 24, [
            (2, 1, 0, "none", 0, (2, 22, "stumped")),
            (5, 1, 1, "none", 0, None),
            (1, 5, 6, "none", 0, None),
            (1, 5, 4, "none", 0, None),
            (1, 5, 2, "none", 0, None),
            (1, 5, 1, "none", 0, None),
        ])
        # Over 3: Sohail Malik (20) - 17 runs (1 bye)
        + _make_over(3, 20, [
            (1, 5, 6, "none", 0, None),
            (1, 5, 4, "none", 0, None),
            (1, 5, 4, "none", 0, None),
            (1, 5, 0, "bye", 1, None),
            (5, 1, 2, "none", 0, None),
            (5, 1, 0, "none", 0, None),
        ])
        # Over 4: Tanveer Bhatti (21) - 15 runs, 1 wkt (Ahmed caught after 52 off 16!)
        + _make_over(4, 21, [
            (1, 5, 6, "none", 0, None),
            (1, 5, 4, "none", 0, None),
            (1, 5, 2, "none", 0, None),
            (1, 5, 0, "none", 0, (1, 23, "caught")),
            (4, 5, 2, "none", 0, None),
            (4, 5, 1, "none", 0, None),
        ])
    )
    # Ahmed (1): (4+6+2+1) + (6+4+2+1) + (6+4+4+0) + (6+4+2+0) = 13+13+14+12 = 52 off 16 balls!
    # Total Inn 1 = 16 + 14 + 17 + 15 = 62/2 in 24 balls

    m203_inn2 = (
        # Over 1: Usman Ghani (3) - 10 runs, 2 wkts (collapse over! Yasir caught, Sohail bowled)
        _make_over(1, 3, [
            (19, 20, 4, "none", 0, None),
            (19, 20, 4, "none", 0, None),
            (19, 20, 0, "none", 0, (19, 4, "caught")),
            (20, 23, 0, "none", 0, (20, None, "bowled")),
            (22, 23, 1, "none", 0, None),
            (23, 22, 1, "none", 0, None),
        ])
        # Over 2: Bilal Aslam (6) - 14 runs
        + _make_over(2, 6, [
            (23, 22, 6, "none", 0, None),
            (23, 22, 2, "none", 0, None),
            (23, 22, 1, "none", 0, None),
            (22, 23, 4, "none", 0, None),
            (22, 23, 1, "none", 0, None),
            (23, 22, 0, "none", 0, None),
        ])
        # Over 3: Faizan Ali (2) - 15 runs (1 wide), 1 wkt (Rizwan caught)
        + _make_over(3, 2, [
            (22, 23, 4, "none", 0, None),
            (22, 23, 0, "wide", 1, None),
            (22, 23, 0, "none", 0, (22, 5, "caught")),
            (21, 23, 4, "none", 0, None),
            (21, 23, 2, "none", 0, None),
            (21, 23, 4, "none", 0, None),
            (21, 23, 0, "none", 0, None),
        ])
        # Over 4: Usman Ghani (3) - 12 runs, 1 wkt -> Usman finishes with 3/22!
        + _make_over(4, 3, [
            (23, 21, 6, "none", 0, None),
            (23, 21, 2, "none", 0, None),
            (23, 21, 0, "none", 0, (23, None, "lbw")),
            (24, 21, 2, "none", 0, None),
            (24, 21, 1, "none", 0, None),
            (21, 24, 1, "none", 0, None),
        ])
    )
    # Total Inn 2 = 10 + 14 + 15 + 12 = 51/4 in 24 balls -> Blue Star CC won by 11 runs!

    # -------------------------------------------------------------------------
    # MATCH 204: Riverside Rangers (2) vs City Strikers (3) at Venue 2 (balanced)
    # Toss: Riverside Rangers won toss and chose to field
    # Innings 1: City Strikers U20 (3) -> Hassan Javed (13) 34 & Ali Raza (14) 20 -> 58/2 (4.0 ov)
    # Innings 2: Riverside Rangers (2) -> 52/3 (4.0 ov) -> City Strikers won by 6 runs!
    # -------------------------------------------------------------------------
    m204_inn1 = (
        # Over 1: Kamran Sadiq (11) - 14 runs
        _make_over(1, 11, [
            (13, 14, 4, "none", 0, None),
            (13, 14, 6, "none", 0, None),
            (13, 14, 1, "none", 0, None),
            (14, 13, 2, "none", 0, None),
            (14, 13, 1, "none", 0, None),
            (13, 14, 0, "none", 0, None),
        ])
        # Over 2: Shahzad Aziz (10) - 15 runs, 1 wkt (Ali caught by Omar 7)
        + _make_over(2, 10, [
            (14, 13, 6, "none", 0, None),
            (14, 13, 4, "none", 0, None),
            (14, 13, 0, "none", 0, (14, 7, "caught")),
            (17, 13, 4, "none", 0, None),
            (17, 13, 1, "none", 0, None),
            (13, 17, 0, "none", 0, None),
        ])
        # Over 3: Fahad Masood (12) - 15 runs (1 no_ball)
        + _make_over(3, 12, [
            (17, 13, 2, "none", 0, None),
            (17, 13, 1, "none", 0, None),
            (13, 17, 6, "none", 0, None),
            (13, 17, 0, "no_ball", 1, None),
            (13, 17, 4, "none", 0, None),
            (13, 17, 1, "none", 0, None),
            (17, 13, 0, "none", 0, None),
        ])
        # Over 4: Kamran Sadiq (11) - 14 runs, 1 wkt (Hassan run out by Danish 8)
        + _make_over(4, 11, [
            (13, 17, 4, "none", 0, None),
            (13, 17, 6, "none", 0, None),
            (13, 17, 2, "none", 0, None),
            (13, 17, 0, "none", 0, (13, 8, "run_out")),
            (16, 17, 2, "none", 0, None),
            (16, 17, 0, "none", 0, None),
        ])
    )
    # Total Inn 1 = 14 + 15 + 15 + 14 = 58/2 in 24 balls

    m204_inn2 = (
        # Over 1: Noor Hassan (15) - 12 runs, 1 wkt (Omar bowled)
        _make_over(1, 15, [
            (7, 9, 4, "none", 0, None),
            (7, 9, 0, "none", 0, (7, None, "bowled")),
            (10, 9, 2, "none", 0, None),
            (10, 9, 4, "none", 0, None),
            (10, 9, 2, "none", 0, None),
            (10, 9, 0, "none", 0, None),
        ])
        # Over 2: Irfan Liaqat (18, spin) - 13 runs, 1 wkt (Taimur caught by Hassan 13)
        + _make_over(2, 18, [
            (9, 10, 6, "none", 0, None),
            (9, 10, 2, "none", 0, None),
            (9, 10, 0, "none", 0, (9, 13, "caught")),
            (8, 10, 4, "none", 0, None),
            (8, 10, 1, "none", 0, None),
            (10, 8, 0, "none", 0, None),
        ])
        # Over 3: Ali Raza (14, AR) - 13 runs, 1 wkt (Danish caught by Saad 16)
        + _make_over(3, 14, [
            (8, 10, 2, "none", 0, None),
            (8, 10, 0, "none", 0, (8, 16, "caught")),
            (11, 10, 1, "none", 0, None),
            (10, 11, 6, "none", 0, None),
            (10, 11, 4, "none", 0, None),
            (10, 11, 0, "none", 0, None),
        ])
        # Over 4: Noor Hassan (15) - 14 runs
        + _make_over(4, 15, [
            (11, 10, 2, "none", 0, None),
            (11, 10, 1, "none", 0, None),
            (10, 11, 6, "none", 0, None),
            (10, 11, 4, "none", 0, None),
            (10, 11, 1, "none", 0, None),
            (11, 10, 0, "none", 0, None),
        ])
    )
    # Total Inn 2 = 12 + 13 + 13 + 14 = 52/3 in 24 balls -> City Strikers won by 6 runs!

    return [
        {
            "match_id": 201, "venue_id": 1, "home": 1, "away": 2,
            "date": "2026-05-04 19:00:00", "stage": "League",
            "toss_winner": 1, "toss_decision": "field", "winner": 1,
            "result": "Blue Star CC won by 4 wickets",
            "innings": [
                {"innings_id": 11, "num": 1, "bat": 2, "bowl": 1, "balls": m201_inn1},
                {"innings_id": 12, "num": 2, "bat": 1, "bowl": 2, "balls": m201_inn2},
            ],
        },
        {
            "match_id": 202, "venue_id": 2, "home": 3, "away": 4,
            "date": "2026-05-07 19:00:00", "stage": "League",
            "toss_winner": 4, "toss_decision": "bat", "winner": 4,
            "result": "Harbor Hawks won by 14 runs",
            "innings": [
                {"innings_id": 13, "num": 1, "bat": 4, "bowl": 3, "balls": m202_inn1},
                {"innings_id": 14, "num": 2, "bat": 3, "bowl": 4, "balls": m202_inn2},
            ],
        },
        {
            "match_id": 203, "venue_id": 3, "home": 1, "away": 4,
            "date": "2026-05-10 19:00:00", "stage": "League",
            "toss_winner": 1, "toss_decision": "bat", "winner": 1,
            "result": "Blue Star CC won by 11 runs",
            "innings": [
                {"innings_id": 15, "num": 1, "bat": 1, "bowl": 4, "balls": m203_inn1},
                {"innings_id": 16, "num": 2, "bat": 4, "bowl": 1, "balls": m203_inn2},
            ],
        },
        {
            "match_id": 204, "venue_id": 2, "home": 2, "away": 3,
            "date": "2026-05-14 19:00:00", "stage": "League",
            "toss_winner": 2, "toss_decision": "field", "winner": 3,
            "result": "City Strikers won by 6 runs",
            "innings": [
                {"innings_id": 17, "num": 1, "bat": 3, "bowl": 2, "balls": m204_inn1},
                {"innings_id": 18, "num": 2, "bat": 2, "bowl": 3, "balls": m204_inn2},
            ],
        },
    ]


def seed():
    conn = get_connection(bypass_backoff=True)
    cur = conn.cursor()
    try:
        # Clean previous seed for Tournament 2 if re-running
        cur.execute("DELETE FROM Penalties WHERE match_id IN (SELECT match_id FROM Matches WHERE season_id = %s)", (SEASON_ID,))
        cur.execute("DELETE FROM Awards WHERE season_id = %s", (SEASON_ID,))
        cur.execute("DELETE FROM Standings WHERE season_id = %s", (SEASON_ID,))
        cur.execute("DELETE FROM Wickets WHERE delivery_id IN (SELECT d.delivery_id FROM Deliveries d JOIN Innings i ON i.innings_id=d.innings_id JOIN Matches m ON m.match_id=i.match_id WHERE m.season_id = %s)", (SEASON_ID,))
        cur.execute("DELETE FROM Deliveries WHERE innings_id IN (SELECT i.innings_id FROM Innings i JOIN Matches m ON m.match_id=i.match_id WHERE m.season_id = %s)", (SEASON_ID,))
        cur.execute("DELETE FROM Scorecards WHERE innings_id IN (SELECT i.innings_id FROM Innings i JOIN Matches m ON m.match_id=i.match_id WHERE m.season_id = %s)", (SEASON_ID,))
        cur.execute("DELETE FROM Innings WHERE match_id IN (SELECT match_id FROM Matches WHERE season_id = %s)", (SEASON_ID,))
        cur.execute("DELETE FROM PlayerAppearances WHERE lineup_id IN (SELECT l.lineup_id FROM Lineups l JOIN Matches m ON m.match_id=l.match_id WHERE m.season_id = %s)", (SEASON_ID,))
        cur.execute("DELETE FROM Lineups WHERE match_id IN (SELECT match_id FROM Matches WHERE season_id = %s)", (SEASON_ID,))
        cur.execute("DELETE FROM MatchOfficials WHERE match_id IN (SELECT match_id FROM Matches WHERE season_id = %s)", (SEASON_ID,))
        cur.execute("DELETE FROM Matches WHERE season_id = %s", (SEASON_ID,))
        cur.execute("DELETE FROM TeamRegistrations WHERE season_id = %s", (SEASON_ID,))
        cur.execute("DELETE FROM Seasons WHERE season_id = %s", (SEASON_ID,))
        cur.execute("DELETE FROM Tournaments WHERE tournament_id = %s", (TOURNAMENT_ID,))

        # 1. Tournament & Season
        cur.execute(
            "INSERT INTO Tournaments(tournament_id, created_by, tournament_name, format, start_date, end_date, status) "
            "VALUES (%s, 2, 'Premier T20 League', 'T20', '2026-05-01', '2026-05-31', 'ongoing')",
            (TOURNAMENT_ID,),
        )
        cur.execute(
            "INSERT INTO Seasons(season_id, tournament_id, season_label, start_date, end_date, status) "
            "VALUES (%s, %s, '2026', '2026-05-01', '2026-05-31', 'ongoing')",
            (SEASON_ID, TOURNAMENT_ID),
        )

        # 2. Team Registrations (4 approved teams)
        for team_id, grp in [(1, "Group A"), (2, "Group A"), (3, "Group B"), (4, "Group B")]:
            cur.execute(
                "INSERT INTO TeamRegistrations(season_id, team_id, registered_on, status, group_name) "
                "VALUES (%s, %s, '2026-04-20', 'approved', %s)",
                (SEASON_ID, team_id, grp),
            )

        # 3. Completed Matches + Lineups + Officials + Deliveries + Wickets + Exact Scorecards & Appearances
        matches_script = build_matches_script()
        cur.execute("SELECT COALESCE(MAX(delivery_id), 0) FROM Deliveries")
        next_del_id = cur.fetchone()[0] + 1
        cur.execute("SELECT COALESCE(MAX(wicket_id), 0) FROM Wickets")
        next_wkt_id = cur.fetchone()[0] + 1

        team_stats = defaultdict(lambda: {
            "mp": 0, "w": 0, "l": 0, "runs_for": 0, "balls_for": 0,
            "runs_ag": 0, "balls_ag": 0,
        })

        for ms in matches_script:
            mid = ms["match_id"]
            cur.execute(
                "INSERT INTO Matches(match_id, season_id, venue_id, home_team_id, away_team_id, "
                "match_date, stage, status, overs_per_innings, result_summary, "
                "toss_winner_team_id, toss_decision, winner_team_id) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, 'completed', NULL, %s, %s, %s, %s)",
                (
                    mid, SEASON_ID, ms["venue_id"], ms["home"], ms["away"],
                    ms["date"], ms["stage"], ms["result"],
                    ms["toss_winner"], ms["toss_decision"], ms["winner"],
                ),
            )

            # Officials
            cur.execute(
                "INSERT INTO MatchOfficials(match_id, user_id, official_role) VALUES (%s, 4, 'umpire'), (%s, 5, 'third_umpire')",
                (mid, mid),
            )

            # Lineups (6 players per team)
            lineup_id_map = {}
            for tid in (ms["home"], ms["away"]):
                for order_idx, pid in enumerate(TEAM_ROSTERS[tid], 1):
                    cur.execute(
                        "INSERT INTO Lineups(match_id, team_id, player_id, is_playing_xi, batting_order) "
                        "VALUES (%s, %s, %s, TRUE, %s)",
                        (mid, tid, pid, order_idx),
                    )
                    lineup_id_map[pid] = cur.lastrowid

            # Track per-player match stats directly from deliveries
            app_stats = defaultdict(lambda: {
                "runs": 0, "bf": 0, "fours": 0, "sixes": 0,
                "bb": 0, "rc": 0, "wkts": 0,
            })

            for inn in ms["innings"]:
                iid = inn["innings_id"]
                cur.execute(
                    "INSERT INTO Innings(innings_id, match_id, innings_number, batting_team_id, bowling_team_id, status) "
                    "VALUES (%s, %s, %s, %s, %s, 'completed')",
                    (iid, mid, inn["num"], inn["bat"], inn["bowl"]),
                )

                total_runs = 0
                wickets_lost = 0
                balls_played = 0
                total_extras = 0

                for del_num, b in enumerate(inn["balls"], 1):
                    did = next_del_id
                    next_del_id += 1
                    cur.execute(
                        "INSERT INTO Deliveries(delivery_id, innings_id, delivery_number, over_number, ball_number, "
                        "batting_team_id, batter_id, non_striker_id, bowler_id, runs_off_bat, "
                        "extras_type, extras_runs, is_legal_ball, is_boundary, commentary) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                        (
                            did, iid, del_num, b["over_number"], b["ball_number"],
                            inn["bat"], b["batter_id"], b["non_striker_id"], b["bowler_id"],
                            b["runs_off_bat"], b["extras_type"], b["extras_runs"],
                            b["is_legal_ball"], b["is_boundary"],
                            f"Over {b['over_number']}.{b['ball_number']}",
                        ),
                    )

                    # Scorecard aggregates
                    total_runs += b["runs_off_bat"] + b["extras_runs"]
                    total_extras += b["extras_runs"]
                    if b["is_legal_ball"]:
                        balls_played += 1

                    # Batter aggregates (wides don't count as balls faced)
                    bat_s = app_stats[b["batter_id"]]
                    bat_s["runs"] += b["runs_off_bat"]
                    if b["extras_type"] != "wide":
                        bat_s["bf"] += 1
                    if b["runs_off_bat"] == 4:
                        bat_s["fours"] += 1
                    elif b["runs_off_bat"] == 6:
                        bat_s["sixes"] += 1

                    # Bowler aggregates
                    bowl_s = app_stats[b["bowler_id"]]
                    if b["is_legal_ball"]:
                        bowl_s["bb"] += 1
                    if b["extras_type"] not in ("bye", "leg_bye", "penalty"):
                        bowl_s["rc"] += b["runs_off_bat"] + b["extras_runs"]

                    # Wicket
                    if b["wicket"] is not None:
                        batter_out, fielder_id, dtype = b["wicket"]
                        wid = next_wkt_id
                        next_wkt_id += 1
                        cur.execute(
                            "INSERT INTO Wickets(wicket_id, delivery_id, batter_out_id, fielder_id, dismissal_type) "
                            "VALUES (%s, %s, %s, %s, %s)",
                            (wid, did, batter_out, fielder_id, dtype),
                        )
                        wickets_lost += 1
                        if dtype not in NON_BOWLER_DISMISSALS:
                            bowl_s["wkts"] += 1

                # Insert exact reconciled Scorecard
                cur.execute(
                    "INSERT INTO Scorecards(innings_id, total_runs, wickets_lost, balls_played, extras) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (iid, total_runs, wickets_lost, balls_played, total_extras),
                )

                # Update NRR accumulators
                team_stats[inn["bat"]]["runs_for"] += total_runs
                team_stats[inn["bat"]]["balls_for"] += balls_played
                team_stats[inn["bowl"]]["runs_ag"] += total_runs
                team_stats[inn["bowl"]]["balls_ag"] += balls_played

            # Insert PlayerAppearances for everyone who batted or bowled in this match
            for pid, st in app_stats.items():
                cur.execute(
                    "INSERT INTO PlayerAppearances(lineup_id, runs_scored, balls_faced, fours, sixes, "
                    "balls_bowled, runs_conceded, wickets_taken) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    (
                        lineup_id_map[pid], st["runs"], st["bf"], st["fours"], st["sixes"],
                        st["bb"], st["rc"], st["wkts"],
                    ),
                )

            # Update W/L counts
            for tid in (ms["home"], ms["away"]):
                team_stats[tid]["mp"] += 1
                if tid == ms["winner"]:
                    team_stats[tid]["w"] += 1
                else:
                    team_stats[tid]["l"] += 1

        # 4. Upcoming Final Match (205) so Upcoming Fixtures also shows a Premier T20 League game
        cur.execute(
            "INSERT INTO Matches(match_id, season_id, venue_id, home_team_id, away_team_id, "
            "match_date, stage, status, overs_per_innings) "
            "VALUES (205, %s, 1, 1, 4, '2026-05-22 19:00:00', 'Final', 'scheduled', NULL)",
            (SEASON_ID,),
        )
        cur.execute(
            "INSERT INTO MatchOfficials(match_id, user_id, official_role) VALUES (205, 4, 'umpire'), (205, 5, 'match_referee')"
        )

        # 5. Compute & insert exact Standings with exact NRR
        standing_rows = []
        for tid in (1, 2, 3, 4):
            ts = team_stats[tid]
            pts = ts["w"] * 2
            rr_for = (ts["runs_for"] * 6.0 / ts["balls_for"]) if ts["balls_for"] else 0.0
            rr_ag = (ts["runs_ag"] * 6.0 / ts["balls_ag"]) if ts["balls_ag"] else 0.0
            nrr = round(rr_for - rr_ag, 3)
            standing_rows.append((tid, ts["mp"], ts["w"], ts["l"], pts, nrr))

        standing_rows.sort(key=lambda r: (-r[4], -r[5], r[0]))
        for rank, (tid, mp, w, l, pts, nrr) in enumerate(standing_rows, 1):
            cur.execute(
                "INSERT INTO Standings(season_id, team_id, matches_played, wins, losses, ties, no_results, "
                "points, net_run_rate, rank_position) "
                "VALUES (%s, %s, %s, %s, %s, 0, 0, %s, %s, %s)",
                (SEASON_ID, tid, mp, w, l, pts, nrr, rank),
            )

        # 6. Awards & Penalties for Season 2
        cur.execute(
            "INSERT INTO Awards(season_id, player_id, team_id, award_name, awarded_on) VALUES "
            "(%s, 1, NULL, 'Player of the Match', '2026-05-10'), "
            "(%s, 19, NULL, 'Player of the Match', '2026-05-07'), "
            "(%s, 13, NULL, 'Emerging Player of the Match', '2026-05-14'), "
            "(%s, NULL, 1, 'Fair Play Award', '2026-05-14')",
            (SEASON_ID, SEASON_ID, SEASON_ID, SEASON_ID),
        )
        cur.execute(
            "INSERT INTO Penalties(match_id, player_id, penalty_type, penalty_date, reason, fine_amount, runs_penalized) VALUES "
            "(202, 15, 'warning', '2026-05-07', 'Running on the danger area of the pitch', NULL, NULL), "
            "(203, 21, 'fine', '2026-05-10', 'Slow over-rate infraction', 3500.00, NULL)"
        )

        conn.commit()
        print("Seeded Premier T20 League (tournament_id=2, season_id=2) successfully!")
        print("Standings:", standing_rows)
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    seed()
