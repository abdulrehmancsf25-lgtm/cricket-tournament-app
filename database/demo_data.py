"""
Demo fallback data for dropdowns and the "Edit existing record" panel.

IMPORTANT: this is NOT invented data. Every row below is lifted from the
SAMPLE DATA section of your own cricket_tournament.sql script, so the UI can
be reviewed meaningfully while MySQL is not connected (config.DEMO_MODE=True).

The data layer (database/queries.py) uses these ONLY when demo mode is on or
the live query fails. Nothing here is ever written to the database, and no
form pretends a record was saved.
"""

# --------------------------------------------------------------- lookup lists
# (user_id, username, role)
USERS = [
    (1, "sys_admin", "admin"),
    (2, "sara_k", "organiser"),
    (3, "bilal_h", "organiser"),
    (4, "aleem_dar", "official"),
    (5, "maria_e", "official"),
    (6, "richard_k", "official"),
    (7, "kashif_r", "official"),
    (8, "public_v", "viewer"),
]

# (tournament_id, name, format)
TOURNAMENTS = [
    (1, "National T20 Cup", "T20"),
    (2, "City Premier League", "ODI"),
]

# (season_id, tournament_id, tournament_name, season_label, status)
SEASONS = [
    (1, 1, "National T20 Cup", "2026", "ongoing"),
    (2, 2, "City Premier League", "2026", "upcoming"),
]

# (team_id, name, category)
TEAMS = [
    (1, "Blue Star CC", "Senior"),
    (2, "Riverside Rangers", "Senior"),
    (3, "City Strikers", "Under-19"),
    (4, "Harbor Hawks", "Senior"),
    (5, "Desert Vipers", "Under-16"),
    (6, "Highland Lions", "Senior"),
]

# (player_id, full_name, playing_role)
PLAYERS = [
    (1, "Ahmed Raza", "batter"), (2, "Faizan Ali", "all-rounder"),
    (3, "Usman Ghani", "bowler"), (4, "Hamza Sheikh", "wicket-keeper"),
    (5, "Zain Abbas", "batter"), (6, "Bilal Aslam", "bowler"),
    (7, "Omar Farooq", "batter"), (8, "Danish Iqbal", "wicket-keeper"),
    (9, "Taimur Khan", "batter"), (10, "Shahzad Aziz", "all-rounder"),
    (11, "Kamran Sadiq", "bowler"), (12, "Fahad Masood", "bowler"),
    (13, "Hassan Javed", "batter"), (14, "Ali Raza", "all-rounder"),
    (15, "Noor Hassan", "bowler"), (16, "Saad Bin Zafar", "wicket-keeper"),
    (17, "Umar Amin", "batter"), (18, "Irfan Liaqat", "bowler"),
    (19, "Yasir Nawaz", "batter"), (20, "Sohail Malik", "all-rounder"),
    (21, "Tanveer Bhatti", "bowler"), (22, "Rizwan Qureshi", "wicket-keeper"),
    (23, "Adeel Sharif", "batter"), (24, "Naveed Chaudhry", "bowler"),
]

# player_id -> team_id (current contracts, end_date NULL in the sample data)
CONTRACTS = {p: t for p, t in [
    *[(p, 1) for p in range(1, 7)],
    *[(p, 2) for p in range(7, 13)],
    *[(p, 3) for p in range(13, 19)],
    *[(p, 4) for p in range(19, 25)],
]}

# (venue_id, name, city)
VENUES = [
    (1, "City Cricket Ground", "Lahore"),
    (2, "Riverside Arena", "Karachi"),
    (3, "Central Stadium", "Multan"),
]

# (match_id, home_team_id, away_team_id, date_label, stage)
MATCHES = [
    (101, 1, 2, "05 Mar 2026", "League"),
    (102, 3, 4, "07 Mar 2026", "League"),
    (103, 1, 3, "12 Mar 2026", "League"),
]

# (lineup_id, match_id, team_id, player_id)
LINEUPS = [
    *[(i, 101, 1, p) for i, p in zip(range(1, 7), range(1, 7))],
    *[(i, 101, 2, p) for i, p in zip(range(7, 13), range(7, 13))],
    *[(i, 102, 3, p) for i, p in zip(range(13, 19), range(13, 19))],
    *[(i, 102, 4, p) for i, p in zip(range(19, 25), range(19, 25))],
]

# (delivery_id, match_id, batting_team_id, over, ball, batter_id, bowler_id)
DELIVERIES = [
    (1, 101, 1, 1, 1, 1, 12), (2, 101, 1, 1, 2, 1, 12),
    (3, 101, 1, 1, 3, 2, 12), (4, 101, 1, 1, 4, 5, 12),
    (5, 101, 1, 1, 5, 5, 12), (6, 101, 1, 2, 1, 1, 11),
    (7, 101, 1, 2, 2, 1, 11), (8, 101, 1, 2, 3, 5, 11),
    (9, 101, 2, 1, 1, 7, 3), (10, 101, 2, 1, 2, 7, 3),
    (11, 101, 2, 1, 3, 9, 3), (12, 101, 2, 1, 4, 10, 3),
    (13, 101, 2, 2, 1, 9, 6), (14, 101, 2, 2, 2, 10, 6),
    (15, 101, 2, 2, 3, 11, 6), (16, 101, 2, 2, 4, 10, 6),
]

# ------------------------------------------------------------ simple lookups
def player_name(player_id):
    for pid, name, _role in PLAYERS:
        if pid == player_id:
            return name
    return f"Player #{player_id}"


def team_name(team_id):
    for tid, name, _cat in TEAMS:
        if tid == team_id:
            return name
    return f"Team #{team_id}"


def match_of(match_id):
    for mid, home, away, date_label, stage in MATCHES:
        if mid == match_id:
            return mid, home, away, date_label, stage
    return None


def delivery_of(delivery_id):
    for did, mid, tid, over, ball, batter, bowler in DELIVERIES:
        if did == delivery_id:
            return dict(delivery_id=did, match_id=mid, team_id=tid,
                        over=over, ball=ball, batter_id=batter, bowler_id=bowler)
    return None


# --------------------------------------------------------- demo form records
# One dict per editable record; '_id' is the primary key shown in the edit
# selector, '_label' is the selector text. All values come from the sample
# INSERT statements in cricket_tournament.sql.
DEMO_RECORDS = {
    "users": [
        {"_id": 2, "_label": "sara_k · organiser",
         "username": "sara_k", "email": "sara@cricketdb.example",
         "password": "", "password_confirm": "", "role": "organiser"},
        {"_id": 4, "_label": "aleem_dar · official",
         "username": "aleem_dar", "email": "aleem@cricketdb.example",
         "password": "", "password_confirm": "", "role": "official"},
    ],
    "tournaments": [
        {"_id": 1, "_label": "National T20 Cup · T20",
         "tournament_name": "National T20 Cup", "format": "T20",
         "created_by": 2, "start_date": "2026-03-01", "end_date": "2026-03-28"},
        {"_id": 2, "_label": "City Premier League · ODI",
         "tournament_name": "City Premier League", "format": "ODI",
         "created_by": 3, "start_date": "2026-06-05", "end_date": "2026-07-20"},
    ],
    "seasons": [
        {"_id": 1, "_label": "National T20 Cup — 2026 (ongoing)",
         "tournament_id": 1, "season_label": "2026", "status": "ongoing",
         "start_date": "2026-03-01", "end_date": "2026-03-28"},
        {"_id": 2, "_label": "City Premier League — 2026 (upcoming)",
         "tournament_id": 2, "season_label": "2026", "status": "upcoming",
         "start_date": "2026-06-05", "end_date": "2026-07-20"},
    ],
    "registrations": [
        {"_id": 1, "_label": "Blue Star CC → National T20 Cup 2026 · approved",
         "season_id": 1, "team_id": 1, "registered_on": "2026-02-10",
         "status": "approved", "group_name": "Group A"},
        {"_id": 5, "_label": "Harbor Hawks → City Premier League 2026 · pending",
         "season_id": 2, "team_id": 4, "registered_on": "2026-05-01",
         "status": "pending", "group_name": None},
    ],
    "teams": [
        {"_id": 1, "_label": "Blue Star CC · Senior",
         "team_name": "Blue Star CC", "category": "Senior", "is_active": True,
         "city": "Lahore", "founded_year": 1998},
        {"_id": 6, "_label": "Highland Lions · Senior (inactive)",
         "team_name": "Highland Lions", "category": "Senior", "is_active": False,
         "city": "Islamabad", "founded_year": 1969},
    ],
    "players": [
        {"_id": 1, "_label": "Ahmed Raza · batter",
         "full_name": "Ahmed Raza", "date_of_birth": "2001-03-14",
         "nationality": "Pakistani", "playing_role": "batter",
         "batting_style": "Right-hand bat", "bowling_style": None},
        {"_id": 10, "_label": "Shahzad Aziz · all-rounder",
         "full_name": "Shahzad Aziz", "date_of_birth": "1997-12-25",
         "nationality": "Pakistani", "playing_role": "all-rounder",
         "batting_style": "Right-hand bat", "bowling_style": "Right-arm leg-spin"},
    ],
    "coaches": [
        {"_id": 1, "_label": "Imran Baig — Blue Star CC (head coach)",
         "team_id": 1, "full_name": "Imran Baig", "coach_role": "head coach",
         "experience_years": 15, "hired_on": "2020-01-15"},
        {"_id": 2, "_label": "Nadeem Iqbal — Blue Star CC (bowling coach)",
         "team_id": 1, "full_name": "Nadeem Iqbal", "coach_role": "bowling coach",
         "experience_years": 9, "hired_on": "2022-04-01"},
    ],
    "contracts": [
        {"_id": 1, "_label": "Ahmed Raza → Blue Star CC · #7",
         "player_id": 1, "team_id": 1, "jersey_number": 7,
         "start_date": "2025-10-01", "end_date": None, "salary": 45000.00},
        {"_id": 10, "_label": "Shahzad Aziz → Riverside Rangers · #27",
         "player_id": 10, "team_id": 2, "jersey_number": 27,
         "start_date": "2025-10-03", "end_date": None, "salary": 55000.00},
    ],
    "venues": [
        {"_id": 1, "_label": "City Cricket Ground — Lahore",
         "venue_name": "City Cricket Ground", "city": "Lahore",
         "country": "Pakistan", "capacity": 15000, "pitch_type": "dry"},
        {"_id": 3, "_label": "Central Stadium — Multan",
         "venue_name": "Central Stadium", "city": "Multan",
         "country": "Pakistan", "capacity": 18000, "pitch_type": "green"},
    ],
    "matches": [
        {"_id": 101, "_label": "#101: Blue Star CC vs Riverside Rangers — 05 Mar 2026",
         "season_id": 1, "venue_id": 1, "home_team_id": 1, "away_team_id": 2,
         "match_date": "2026-03-05T18:30", "stage": "League",
         "status": "completed", "result_summary": "Blue Star CC won by 24 runs",
         "toss_winner_team_id": 1, "toss_decision": "field", "winner_team_id": 1},
        {"_id": 103, "_label": "#103: Blue Star CC vs City Strikers — 12 Mar 2026",
         "season_id": 1, "venue_id": 1, "home_team_id": 1, "away_team_id": 3,
         "match_date": "2026-03-12T18:30", "stage": "League",
         "status": "scheduled", "result_summary": None,
         "toss_winner_team_id": None, "toss_decision": None, "winner_team_id": None},
    ],
    "officials": [
        {"_id": 1, "_label": "aleem_dar as umpire — match #101",
         "match_id": 101, "user_id": 4, "official_role": "umpire"},
        {"_id": 7, "_label": "richard_k as match_referee — match #102",
         "match_id": 102, "user_id": 6, "official_role": "match_referee"},
    ],
    "lineups": [
        {"_id": 1, "_label": "Ahmed Raza — Blue Star CC · match #101",
         "match_id": 101, "team_id": 1, "player_id": 1,
         "is_playing_xi": True, "batting_order": 1},
        {"_id": 13, "_label": "Hassan Javed — City Strikers · match #102",
         "match_id": 102, "team_id": 3, "player_id": 13,
         "is_playing_xi": True, "batting_order": 1},
    ],
    "deliveries": [
        {"_id": 3, "_label": "Ov 1.3 — Faizan Ali b Fahad Masood · match #101",
         "match_id": 101, "team_id": 1, "batter_id": 2, "bowler_id": 12,
         "over_number": 1, "ball_number": 3, "runs_off_bat": 0,
         "extras_type": "none", "extras_runs": 0},
        {"_id": 6, "_label": "Ov 2.1 — Ahmed Raza b Kamran Sadiq · match #101",
         "match_id": 101, "team_id": 1, "batter_id": 1, "bowler_id": 11,
         "over_number": 2, "ball_number": 1, "runs_off_bat": 0,
         "extras_type": "wide", "extras_runs": 1},
    ],
    "wickets": [
        {"_id": 1, "_label": "bowled — Faizan Ali · delivery #3",
         "delivery_id": 3, "batter_out_id": 2, "fielder_id": None,
         "dismissal_type": "bowled"},
        {"_id": 2, "_label": "caught — Omar Farooq · delivery #10",
         "delivery_id": 10, "batter_out_id": 7, "fielder_id": 5,
         "dismissal_type": "caught"},
    ],
    "appearances": [
        {"_id": 3, "_label": "Usman Ghani — 0 runs / 1 wkts · lineup #3",
         "lineup_id": 3, "runs_scored": 0, "balls_faced": 0, "fours": 0,
         "sixes": 0, "overs_bowled": 1.0, "runs_conceded": 11,
         "wickets_taken": 1},
        {"_id": 10, "_label": "Shahzad Aziz — 12 runs / 0 wkts · lineup #10",
         "lineup_id": 10, "runs_scored": 12, "balls_faced": 3, "fours": 1,
         "sixes": 1, "overs_bowled": 0.0, "runs_conceded": 0,
         "wickets_taken": 0},
    ],
    "scorecards": [
        {"_id": 1, "_label": "#101: Blue Star CC — 165/6",
         "match_id": 101, "team_id": 1, "total_runs": 165,
         "wickets_lost": 6, "overs_played": 20.0, "extras": 12},
        {"_id": 4, "_label": "#102: Harbor Hawks — 153/5",
         "match_id": 102, "team_id": 4, "total_runs": 153,
         "wickets_lost": 5, "overs_played": 19.2, "extras": 6},
    ],
    "standings": [
        {"_id": 1, "_label": "Blue Star CC — National T20 Cup 2026 · 2 pts",
         "season_id": 1, "team_id": 1, "matches_played": 1, "wins": 1,
         "losses": 0, "ties": 0, "points": 2, "net_run_rate": 1.200,
         "rank_position": 1},
        {"_id": 3, "_label": "Riverside Rangers — National T20 Cup 2026 · 0 pts",
         "season_id": 1, "team_id": 2, "matches_played": 1, "wins": 0,
         "losses": 1, "ties": 0, "points": 0, "net_run_rate": -1.200,
         "rank_position": 3},
    ],
    "awards": [
        {"_id": 1, "_label": "Player of the Tournament — Shahzad Aziz",
         "season_id": 1, "winner_type": "player", "player_id": 10,
         "team_id": None, "award_name": "Player of the Tournament",
         "awarded_on": "2026-03-28"},
        {"_id": 2, "_label": "Fair Play Award — Blue Star CC",
         "season_id": 1, "winner_type": "team", "player_id": None,
         "team_id": 1, "award_name": "Fair Play Award",
         "awarded_on": "2026-03-28"},
    ],
    "penalties": [
        {"_id": 1, "_label": "warning — Kamran Sadiq · match #101",
         "match_id": 101, "player_id": 11, "penalty_type": "warning",
         "penalty_date": "2026-03-05",
         "reason": "Excessive appealing after the over"},
        {"_id": 2, "_label": "fine — Usman Ghani · match #101",
         "match_id": 101, "player_id": 3, "penalty_type": "fine",
         "penalty_date": "2026-03-05",
         "reason": "On-field argument with the umpire"},
    ],
}
