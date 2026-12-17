"""Automated validator for all 100 analytical SQL queries.

Runs two checks:
1. Static schema validation against the authoritative 20-table + 3-view schema.
2. Live MySQL execution of all 100 queries (overall + tournament/season/match filters).

Usage:
    python scripts/verify_all_queries.py
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.analytics_queries import ALL_QUERIES, execute_analytics_query
from database.connection import check_connection

SCHEMA = {
    "users": {"user_id", "username", "email", "password_hash", "role", "is_active", "created_at"},
    "officialprofiles": {"user_id", "official_type", "nationality", "date_of_birth"},
    "auditlog": {"audit_id", "entity_type", "entity_id", "action", "actor_user_id", "details", "created_at"},
    "tournaments": {"tournament_id", "created_by", "tournament_name", "host_country", "format", "start_date", "end_date", "status", "description", "is_archived"},
    "seasons": {"season_id", "tournament_id", "season_label", "start_date", "end_date", "status", "is_archived"},
    "teams": {"team_id", "team_name", "category", "is_active", "city", "home_venue_id", "founded_year", "description"},
    "teamregistrations": {"registration_id", "season_id", "team_id", "registered_on", "status", "group_name"},
    "coaches": {"coach_id", "team_id", "full_name", "coach_role", "nationality", "date_of_birth", "experience_years", "hired_on", "email", "phone", "is_active"},
    "players": {"player_id", "full_name", "date_of_birth", "nationality", "playing_role", "batting_style", "bowling_style", "is_active", "is_overseas", "availability_status"},
    "playercontracts": {"contract_id", "player_id", "team_id", "contract_type", "jersey_number", "start_date", "end_date", "salary", "status"},
    "venues": {"venue_id", "venue_name", "city", "city_norm", "country", "capacity", "pitch_type", "is_active", "description"},
    "matches": {"match_id", "season_id", "venue_id", "home_team_id", "away_team_id", "match_date", "stage", "match_no", "status", "result_type", "overs_per_innings", "result_summary", "notes", "toss_winner_team_id", "toss_decision", "winner_team_id", "is_super_over", "is_archived", "active_pair_key"},
    "matchofficials": {"match_official_id", "match_id", "user_id", "official_role"},
    "lineups": {"lineup_id", "match_id", "team_id", "player_id", "is_playing_xi", "batting_order", "role_in_xi", "is_captain", "is_wicket_keeper"},
    "innings": {"innings_id", "match_id", "innings_number", "batting_team_id", "bowling_team_id", "is_super_over", "status", "scoring_mode"},
    "deliveries": {"delivery_id", "innings_id", "delivery_number", "over_number", "ball_number", "batting_team_id", "batter_id", "non_striker_id", "bowler_id", "runs_off_bat", "extras_type", "extras_runs", "secondary_extras_type", "secondary_extras_runs", "is_legal_ball", "is_boundary", "is_free_hit", "commentary"},
    "wickets": {"wicket_id", "delivery_id", "batter_out_id", "fielder_id", "dismissal_type"},
    "playerappearances": {"appearance_id", "lineup_id", "runs_scored", "balls_faced", "fours", "sixes", "balls_bowled", "runs_conceded", "wickets_taken"},
    "inningsplayerstats": {"innings_stat_id", "innings_id", "player_id", "batting_position", "runs_scored", "balls_faced", "fours", "sixes", "dismissal_type", "balls_bowled", "maidens", "runs_conceded", "wickets_taken", "wides", "no_balls", "source_mode"},
    "scorecards": {"scorecard_id", "innings_id", "total_runs", "wickets_lost", "balls_played", "extras"},
    "standings": {"standing_id", "season_id", "team_id", "group_name", "matches_played", "wins", "losses", "ties", "draws", "no_results", "points", "net_run_rate", "rank_position", "group_rank"},
    "penalties": {"penalty_id", "match_id", "player_id", "team_id", "penalty_type", "penalty_date", "status", "reason", "fine_amount", "currency", "runs_penalized", "suspension_matches", "suspension_start_date", "suspension_end_date", "run_penalty_innings_id"},
    "awards": {"award_id", "season_id", "match_id", "player_id", "team_id", "award_name", "awarded_on", "description"},
    "tournamentrules": {"rule_id", "tournament_id", "win_points", "tie_points", "draw_points", "no_result_points", "max_overs_per_bowler", "require_full_xi", "allow_super_over"},
    "vw_top_bowlers": {"player_id", "full_name", "wickets"},
    "vw_player_batting_stats": {"player_id", "full_name", "runs", "balls_faced", "fours", "sixes"},
    "vw_team_standings": {"season_id", "team_id", "team_name", "group_name", "matches_played", "wins", "losses", "ties", "draws", "no_results", "points", "net_run_rate", "rank_position", "group_rank"},
}

ALIAS_RE = re.compile(r"\b(?:FROM|JOIN)\s+([A-Za-z_][A-Za-z0-9_]*)\s+(?:AS\s+)?([A-Za-z_][A-Za-z0-9_]*)\b", re.I)
COL_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)\b")
SQL_KEYWORDS = {"on", "where", "group", "order", "left", "right", "inner", "outer", "join", "cross", "set", "limit", "having", "union", "select", "and", "or", "when", "then", "else", "end"}


def run_static_check():
    issues = []
    for q in ALL_QUERIES:
        sql = q["sql"]
        sql_no_str = re.sub(r"'[^']*'", "''", sql)
        aliases = {}
        for tbl, al in ALIAS_RE.findall(sql_no_str):
            t_low, a_low = tbl.lower(), al.lower()
            if t_low in SCHEMA and a_low not in SQL_KEYWORDS:
                aliases[a_low] = t_low
        q_errs = []
        for al, col in COL_RE.findall(sql_no_str):
            a_low, c_low = al.lower(), col.lower()
            if a_low in aliases and c_low not in SCHEMA[aliases[a_low]]:
                q_errs.append("{}.{} (not in {})".format(al, col, aliases[a_low]))
            elif a_low in SCHEMA and c_low not in SCHEMA[a_low]:
                q_errs.append("{}.{} (not in {})".format(al, col, a_low))
        if "'retired'" in sql.lower():
            q_errs.append("obsolete ENUM 'retired'")
        if q_errs:
            issues.append((q["id"], q["page_key"], sorted(set(q_errs))))
    return issues


def run_live_check():
    ok, detail = check_connection()
    if not ok:
        print("[LIVE MYSQL] Skipped — MySQL unavailable: {}".format(detail))
        return None
    admin_user = {"user_id": 1, "username": "sys_admin", "role": "admin"}
    passed = 0
    failed = []
    for q in ALL_QUERIES:
        # 1. Overall (no filters)
        res = execute_analytics_query(q["id"], {}, admin_user)
        if res.get("error"):
            failed.append((q["id"], "overall: " + res["error"]))
            continue

        # 2. Filtered check (tournament -> season -> match where supported)
        fnames = {f["name"] for f in q.get("filters", [])}
        test_params = {}
        if "tournament_id" in fnames:
            test_params["tournament_id"] = 1
        if "season_id" in fnames:
            test_params["season_id"] = 1
        if "match_id" in fnames:
            test_params["match_id"] = 101
        if test_params:
            res_f = execute_analytics_query(q["id"], test_params, admin_user)
            if res_f.get("error"):
                failed.append((q["id"], "filtered: " + res_f["error"]))
                continue

        passed += 1
    print("[LIVE MYSQL] Executed {}/{} queries successfully (overall + filtered, {} failed).".format(passed, len(ALL_QUERIES), len(failed)))
    for qid, err in failed:
        print("  FAIL {}: {}".format(qid, err))
    return len(failed)


if __name__ == "__main__":
    print("Total unique queries registered: {}".format(len(ALL_QUERIES)))
    static_issues = run_static_check()
    print("[STATIC SCHEMA CHECK] {}/{} queries passed ({} with issues).".format(
        len(ALL_QUERIES) - len(static_issues), len(ALL_QUERIES), len(static_issues)
    ))
    for qid, pk, errs in static_issues:
        print("  ISSUE {} [{}]: {}".format(qid, pk, ", ".join(errs)))

    live_failures = run_live_check()
    if static_issues or (live_failures is not None and live_failures > 0):
        sys.exit(1)
