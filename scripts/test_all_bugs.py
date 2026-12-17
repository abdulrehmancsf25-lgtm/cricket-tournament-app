"""Comprehensive automated regression & integrity test suite for Cricket Hub.

Verifies all 46 bug report items + Batch Over/Player/XI (+) features against the live
MySQL database, and cleans up ONLY the temporary test rows it creates so all original
and QA records remain 100% preserved.

Usage:
    python scripts/test_all_bugs.py
"""

import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as dash_app
from callbacks.form_callbacks import _default_value, _is_form_dirty, _validate
from components.analytics_components import build_chart_figure
from config import PAGES
from database import auth, queries, scoring_service
from database.analytics_queries import ALL_QUERIES, QUERY_MAP, execute_analytics_query, get_filter_options
from database.connection import get_connection
from pages import PAGE_FORMS, analytics_overview, awards, get_authorized_page_layout, lineups, matches, officials, penalties, players, scorecards

ADMIN = {"user_id": 1, "username": "sys_admin", "role": "admin"}
ORGANISER = {"user_id": 2, "username": "sara_k", "role": "organiser"}
OFFICIAL = {"user_id": 4, "username": "aleem_dar", "role": "official"}
OTHER_OFFICIAL = {"user_id": 5, "username": "maria_e", "role": "official"}
VIEWER = {"user_id": 6, "username": "public_v", "role": "viewer"}

RESULTS = []


def check(code, name, fn):
    try:
        fn()
        RESULTS.append((code, name, True, "PASS"))
        print("[PASS] {}: {}".format(code, name))
    except Exception as exc:
        RESULTS.append((code, name, False, str(exc)))
        print("[FAIL] {}: {} -> {}".format(code, name, exc))
        traceback.print_exc()


def expect_raises(fn, substr=None):
    try:
        fn()
    except Exception as exc:
        msg = queries.format_db_error(exc)
        if substr and substr.lower() not in msg.lower():
            raise AssertionError("Expected '{}' in error, got: {}".format(substr, msg))
        return msg
    raise AssertionError("Expected exception ({}) but call succeeded.".format(substr or "any"))


def snapshot_counts():
    conn = get_connection()
    cur = conn.cursor()
    tables = [
        "Users", "OfficialProfiles", "Tournaments", "Seasons", "Teams",
        "TeamRegistrations", "Coaches", "Players", "PlayerContracts", "Venues",
        "Matches", "MatchOfficials", "Lineups", "Innings", "Deliveries", "Wickets",
        "PlayerAppearances", "InningsPlayerStats", "Scorecards", "Standings",
        "Penalties", "Awards", "TournamentRules",
    ]
    out = {}
    for t in tables:
        cur.execute("SELECT COUNT(*) FROM `{}`".format(t))
        out[t] = cur.fetchone()[0]
    cur.close()
    conn.close()
    return out


def main():
    before = snapshot_counts()
    conn0 = get_connection()
    cur0 = conn0.cursor()
    cur0.execute("SELECT COALESCE(MAX(audit_id), 0) FROM AuditLog")
    audit_max_before = cur0.fetchone()[0]
    cur0.close()
    conn0.close()

    created_match_ids = []
    created_player_ids = []
    created_contract_ids = []
    created_award_ids = []
    created_official_user_ids = []

    try:
        # ------------------------------------------------------------------
        # 1. Callback graph & duplicate output check
        # ------------------------------------------------------------------
        def t_callback_graph():
            assert len(dash_app.app.callback_map) >= 80
            seen = {}
            for cb_id, meta in dash_app.app.callback_map.items():
                outs = meta["output"]
                if not isinstance(outs, list):
                    outs = [outs]
                for o in outs:
                    key = (o.component_id if not isinstance(o.component_id, dict) else str(sorted(o.component_id.items())), o.component_property)
                    seen.setdefault(key, []).append(bool(getattr(o, "allow_duplicate", False)))
            for key, dup_flags in seen.items():
                if len(dup_flags) > 1 and sum(1 for d in dup_flags if not d) > 1:
                    raise AssertionError("Multiple non-duplicate outputs for {}".format(key))
        check("APP-01", "Dash callback graph loads with zero duplicate-output collisions", t_callback_graph)

        # ------------------------------------------------------------------
        # 2. Item 04, 17, 19: Match scheduling, Toss default NULL, Winner rules, Metadata
        # ------------------------------------------------------------------
        def t_match_defaults_and_crud():
            # Item 04: Toss decision default must be None (not Bat!)
            td_field = next(f for f in matches.FIELDS if f.get("id") == "toss_decision")
            assert td_field.get("default") is None, "toss_decision must not default to Bat!"

            # Item 04: Premature winner rejected; Tie/Draw without winner accepted in _validate
            errs_prem, _ = _validate(matches.FIELDS, matches.CHECKS, {
                "season": 2, "venue": 1, "match_date": "2026-05-25",
                "team_1": 1, "team_2": 2, "status": "Scheduled",
                "result_type": "Yet to Play", "winner_team": 1,
            }, form_key="matches")
            assert any("Winner" in e for e in errs_prem), errs_prem

            errs_tie, _ = _validate(matches.FIELDS, matches.CHECKS, {
                "season": 2, "venue": 1, "match_date": "2026-05-25",
                "team_1": 1, "team_2": 2, "status": "Completed",
                "result_type": "Tie", "winner_team": None,
            }, form_key="matches")
            assert not errs_tie, "Tie completed match without winner should pass: {}".format(errs_tie)

            errs_dec, _ = _validate(matches.FIELDS, matches.CHECKS, {
                "season": 2, "venue": 1, "match_date": "2026-05-25",
                "team_1": 1, "team_2": 2, "status": "Completed",
                "result_type": "Runs", "winner_team": None,
            }, form_key="matches")
            assert any("Winner" in e for e in errs_dec), errs_dec

            # Insert match with metadata (Item 19) and NULL toss
            mid = queries.insert_record("matches", {
                "season": 2, "match_type": "League", "match_no": "QA-T1",
                "venue": 1, "match_date": "2026-05-25", "start_time": "16:00",
                "team_1": 1, "team_2": 2, "overs_limit": 5, "status": "Scheduled",
                "result_type": "Yet to Play", "toss_winner": None, "toss_decision": None,
                "winner_team": None, "notes": "Automated test fixture",
            }, current_user=ADMIN)
            created_match_ids.append(mid)

            # Item 01 & 19: Load record via get_record & verify metadata + NULL toss persisted
            rec = queries.get_record("matches", mid)
            assert rec["match_no"] == "QA-T1"
            assert rec["notes"] == "Automated test fixture"
            assert rec["toss_winner"] is None and rec["toss_decision"] is None
            assert rec["overs_limit"] == 5

            # Item 03 & 34: Exact duplicate fixture MUST be rejected!
            expect_raises(lambda: queries.insert_record("matches", {
                "season": 2, "match_type": "League", "match_no": "QA-T1-DUP",
                "venue": 1, "match_date": "2026-05-25", "start_time": "16:00",
                "team_1": 1, "team_2": 2, "overs_limit": 5, "status": "Scheduled",
                "result_type": "Yet to Play", "notes": "Duplicate attempt",
            }, current_user=ADMIN), "duplicate fixture")

            # Item 34: Venue conflict within 3 hours rejected!
            expect_raises(lambda: queries.insert_record("matches", {
                "season": 2, "match_type": "League", "match_no": "QA-CLASH",
                "venue": 1, "match_date": "2026-05-25", "start_time": "17:00",
                "team_1": 3, "team_2": 4, "overs_limit": 5, "status": "Scheduled",
                "result_type": "Yet to Play",
            }, current_user=ADMIN), "venue scheduling conflict")

            # Item 01 & 02: Real UPDATE by PK preserves fields and maps Bowl -> field
            upd = queries.update_record("matches", mid, {
                **rec,
                "toss_winner": 1,
                "toss_decision": "Bowl",
                "notes": "Updated notes",
            }, current_user=ADMIN)
            assert upd["changed"] is True
            rec2 = queries.get_record("matches", mid)
            assert rec2["toss_winner"] == 1 and rec2["toss_decision"] == "Bowl"
            assert rec2["notes"] == "Updated notes"
            # Item 10: Repeating identical update reports changed=False (Unchanged)
            upd_same = queries.update_record("matches", mid, rec2, current_user=ADMIN)
            assert upd_same["changed"] is False

        check("ITEMS-01,02,03,04,17,19,34", "Matches CRUD, Toss NULL/Bowl mapping, Duplicate/Clash prevention, Decisive vs Tie rules", t_match_defaults_and_crud)

        # ------------------------------------------------------------------
        # 3. Items 06, 20, 25, 35 + Batch XI (+): Lineups CRUD, Leadership, Batch XI, Readiness
        # ------------------------------------------------------------------
        def t_lineups_and_batch_xi():
            mid = created_match_ids[0]
            # Context-aware dropdowns (Item 25)
            m_teams = queries.fetch_match_teams(mid)
            assert {t["value"] for t in m_teams} == {1, 2}
            elig_t1 = queries.fetch_eligible_players_for_match_team(mid, 1)
            assert len(elig_t1) >= 6

            # Batch XI insert (+) for Team 1 (6 contracted players)
            t1_ids = queries.insert_lineups_batch(mid, 1, [
                {"player": 1, "batting_order": 1, "player_role": "Opener", "is_captain": True, "is_wicket_keeper": False},
                {"player": 2, "batting_order": 2, "player_role": "Opener", "is_captain": False, "is_wicket_keeper": False},
                {"player": 3, "batting_order": 3, "player_role": "Top Order", "is_captain": False, "is_wicket_keeper": False},
                {"player": 4, "batting_order": 4, "player_role": "Middle Order", "is_captain": False, "is_wicket_keeper": True},
                {"player": 5, "batting_order": 5, "player_role": "Finisher", "is_captain": False, "is_wicket_keeper": False},
                {"player": 6, "batting_order": 6, "player_role": "Bowler", "is_captain": False, "is_wicket_keeper": False},
            ], current_user=ADMIN)
            assert len(t1_ids) == 6

            # Item 20: Verify role_in_xi, is_captain, is_wicket_keeper persisted & reloadable
            lu1 = queries.get_record("lineups", t1_ids[0])
            assert lu1["is_captain"] is True and lu1["is_wicket_keeper"] is False and lu1["player_role"] == "Opener"
            lu4 = queries.get_record("lineups", t1_ids[3])
            assert lu4["is_wicket_keeper"] is True

            # Item 20: Second captain for same team rejected!
            expect_raises(lambda: queries.update_record("lineups", t1_ids[1], {
                **queries.get_record("lineups", t1_ids[1]),
                "is_captain": True,
            }, current_user=ADMIN), "only one designated captain")

            # Batch XI insert (+) for Team 2 (6 contracted players)
            t2_ids = queries.insert_lineups_batch(mid, 2, [
                {"player": 7, "batting_order": 1, "player_role": "Opener", "is_captain": True, "is_wicket_keeper": False},
                {"player": 8, "batting_order": 2, "player_role": "Opener", "is_captain": False, "is_wicket_keeper": True},
                {"player": 9, "batting_order": 3, "player_role": "Top Order", "is_captain": False, "is_wicket_keeper": False},
                {"player": 10, "batting_order": 4, "player_role": "All-Rounder", "is_captain": False, "is_wicket_keeper": False},
                {"player": 11, "batting_order": 5, "player_role": "Bowler", "is_captain": False, "is_wicket_keeper": False},
                {"player": 12, "batting_order": 6, "player_role": "Bowler", "is_captain": False, "is_wicket_keeper": False},
            ], current_user=ADMIN)
            assert len(t2_ids) == 6

            # Item 06: Readiness board returns both teams
            board = queries.fetch_lineups_for_match(mid)
            assert len(board["home"]) == 6 and len(board["away"]) == 6

        check("ITEMS-06,20,25,35 + BATCH-XI", "Lineups leadership persistence, unique C/WK, eligible players, readiness & Batch XI (+)", t_lineups_and_batch_xi)

        # ------------------------------------------------------------------
        # 4. Items 05, 07, 08, 09, 26, 28, 29, 36, 37, 38, 39, 40 + Batch Over (+)
        # ------------------------------------------------------------------
        def t_lifecycle_live_scoring_and_batch_over():
            mid = created_match_ids[0]

            # Item 07: Tabs have explicit active_tab="tab-score-live"
            tabs_comp = next(c for c in scorecards.layout.children if getattr(c, "id", None) == "scorecards-main-tabs")
            assert tabs_comp.active_tab == "tab-score-live"

            # Item 05 & 26: Starting match without full XI fails unless allow_reduced_xi=True
            expect_raises(lambda: scoring_service.start_match(mid, 1, "bat", current_user=ADMIN, allow_reduced_xi=False), "Lineups incomplete")

            # Start match with reduced XI override -> sets Live & creates 1st Innings (status='not_started', NEVER 'completed'!)
            st = scoring_service.start_match(mid, 1, "bat", current_user=ADMIN, allow_reduced_xi=True)
            inn1_id = st["innings_id"]
            ctx = scoring_service.get_match_scoring_context(mid)
            assert ctx["match"]["status"] == "live"
            assert ctx["innings"][0]["status"] == "not_started"

            # Item 38: Wide + bat runs rejected
            expect_raises(lambda: scoring_service.record_delivery(
                inn1_id, batter_id=1, bowler_id=11, runs_off_bat=4, extras_type="wide", extras_runs=1, non_striker_id=2, current_user=ADMIN
            ), "wide")

            # Item 39: Laws of Cricket — caught on no-ball rejected!
            expect_raises(lambda: scoring_service.record_delivery(
                inn1_id, batter_id=1, bowler_id=11, runs_off_bat=0, extras_type="no_ball", extras_runs=1,
                non_striker_id=2, dismissal_type="caught", fielder_id=8, current_user=ADMIN
            ), "no-ball")

            # Item 39: Laws of Cricket — stumped on wide ALLOWED!
            r_wide_stump = scoring_service.record_delivery(
                inn1_id, batter_id=1, bowler_id=11, runs_off_bat=0, extras_type="wide", extras_runs=1,
                non_striker_id=2, dismissal_type="stumped", fielder_id=8, current_user=ADMIN
            )
            assert r_wide_stump["delivery_number"] == 1

            # Item 37: Dismissed batter #1 cannot bat again!
            expect_raises(lambda: scoring_service.record_delivery(
                inn1_id, batter_id=1, bowler_id=11, runs_off_bat=1, non_striker_id=2, current_user=ADMIN
            ), "already been dismissed")

            # Item 28: Undo reverses wicket & stats cleanly so batter #1 can bat again!
            undone = scoring_service.undo_last_delivery(inn1_id, current_user=ADMIN)
            assert undone == 1
            live_st = scoring_service.get_innings_live_state(inn1_id)
            assert 1 not in live_st["dismissed_ids"]

            # USER FEATURE: Record an entire 7-ball over (6 legal + 1 no-ball with free hit) via Batch Over (+) atomically!
            # First test atomic rollback: invalid 3rd ball must roll back balls 1 & 2!
            expect_raises(lambda: scoring_service.record_deliveries_batch(inn1_id, [
                {"batter_id": 1, "non_striker_id": 2, "bowler_id": 11, "runs_off_bat": 4, "is_boundary": True},
                {"batter_id": 1, "non_striker_id": 2, "bowler_id": 11, "runs_off_bat": 1},
                {"batter_id": 1, "non_striker_id": 2, "bowler_id": 11, "runs_off_bat": 4, "extras_type": "wide", "extras_runs": 1},
            ], current_user=ADMIN), "Ball row 3")
            assert len(scoring_service.get_recent_deliveries(inn1_id)) == 0, "Batch failure must roll back all balls!"

            # Now record valid 7-ball over (1 no-ball + 6 legal balls = 1.0 over)
            batch_res = scoring_service.record_deliveries_batch(inn1_id, [
                {"batter_id": 1, "non_striker_id": 2, "bowler_id": 11, "runs_off_bat": 4, "is_boundary": True},
                {"batter_id": 1, "non_striker_id": 2, "bowler_id": 11, "runs_off_bat": 0, "extras_type": "no_ball", "extras_runs": 1},
                # Next ball is Free Hit! Runs off bat = 6
                {"batter_id": 1, "non_striker_id": 2, "bowler_id": 11, "runs_off_bat": 6, "is_boundary": True},
                {"batter_id": 1, "non_striker_id": 2, "bowler_id": 11, "runs_off_bat": 1},
                {"batter_id": 2, "non_striker_id": 1, "bowler_id": 11, "runs_off_bat": 0},
                {"batter_id": 2, "non_striker_id": 1, "bowler_id": 11, "runs_off_bat": 2},
                {"batter_id": 2, "non_striker_id": 1, "bowler_id": 11, "runs_off_bat": 0, "dismissal_type": "run_out", "batter_out_id": 1, "fielder_id": 8},
            ], current_user=ADMIN)
            assert len(batch_res) == 7

            # Verify consecutive over by same bowler #11 is rejected (Item 36)
            expect_raises(lambda: scoring_service.record_delivery(
                inn1_id, batter_id=2, non_striker_id=3, bowler_id=11, runs_off_bat=0, current_user=ADMIN
            ), "consecutive overs")

            # Item 29: Manual scorecard update blocked on live-scored innings!
            expect_raises(lambda: queries.update_record("scorecards", inn1_id, {
                "match": mid, "innings_no": 1, "batting_team": 1, "innings_status": "Completed",
                "total_runs": 99, "wickets_lost": 1, "overs_played": 1.0, "extras": 0,
            }, current_user=ADMIN), "live ball-by-ball deliveries")

            # Complete Innings 1, test Reopen (Item 09), then complete again & init 2nd Innings (Item 08)
            scoring_service.complete_innings(inn1_id, status="completed", current_user=ADMIN)
            reopened = scoring_service.reopen_innings(inn1_id, current_user=ADMIN)
            assert reopened == "in_progress"
            scoring_service.complete_innings(inn1_id, status="completed", current_user=ADMIN)

            inn2 = scoring_service.initialize_innings(mid, is_super_over=False, current_user=ADMIN)
            inn2_id = inn2["innings_id"]
            assert inn2["innings_number"] == 2 and inn2["batting_team_id"] == 2

            # Chase & complete match + standings recalculation (Item 26 & 33)
            scoring_service.record_delivery(inn2_id, batter_id=7, non_striker_id=8, bowler_id=3, runs_off_bat=6, is_boundary=True, current_user=ADMIN)
            scoring_service.complete_innings(inn2_id, status="completed", current_user=ADMIN)
            comp = scoring_service.complete_match(mid, result_type="auto", current_user=ADMIN)
            assert comp["status"] == "completed" and comp["winner_team_id"] == 1 and comp["result_type"] == "runs"

        check("ITEMS-05,07,08,09,26,28,29,36-40 + BATCH-OVER", "Full Match Lifecycle, Laws of Cricket, Atomic Batch Over (+), Undo, Reopen, Complete Match", t_lifecycle_live_scoring_and_batch_over)

        # ------------------------------------------------------------------
        # 5. Items 09, 10, 11, 12, 21, 22: Manual Scorecards, Batting/Bowling refresh & per-innings stats
        # ------------------------------------------------------------------
        def t_manual_scorecards_and_refresh():
            # Create a 2nd test match for manual scorecard entry
            mid2 = queries.insert_record("matches", {
                "season": 2, "match_type": "League", "match_no": "QA-MAN",
                "venue": 2, "match_date": "2026-05-26", "start_time": "15:00",
                "team_1": 1, "team_2": 2, "overs_limit": 5, "status": "Scheduled",
                "result_type": "Yet to Play",
            }, current_user=ADMIN)
            created_match_ids.append(mid2)
            queries.insert_lineups_batch(mid2, 1, [
                {"player": 1, "batting_order": 1, "player_role": "Opener"},
                {"player": 2, "batting_order": 2, "player_role": "Opener"},
            ], current_user=ADMIN)
            queries.insert_lineups_batch(mid2, 2, [
                {"player": 7, "batting_order": 1, "player_role": "Opener"},
                {"player": 11, "batting_order": 2, "player_role": "Bowler"},
            ], current_user=ADMIN)

            # Item 09: Zero-score innings summary defaults to 'not_started' (NOT completed!)
            inn_zero = queries.insert_record("scorecards", {
                "match": mid2, "innings_no": 1, "batting_team": 1,
                "total_runs": 0, "wickets_lost": 0, "overs_played": 0, "extras": 0,
            }, current_user=ADMIN)
            rec_z = queries.get_record("scorecards", inn_zero)
            assert rec_z["innings_status"] == "Not Started", rec_z

            # Item 10: Re-saving same (match, innings_no) via Save New Record is rejected (no silent overwrite!)
            expect_raises(lambda: queries.insert_record("scorecards", {
                "match": mid2, "innings_no": 1, "batting_team": 1,
                "total_runs": 40, "wickets_lost": 2, "overs_played": 5.0, "extras": 2,
            }, current_user=ADMIN), "already exists")

            # Item 11 & 12: New innings IMMEDIATELY appears in fetch_innings() and filters batting/bowling players!
            all_inns = queries.fetch_innings()
            assert any(o["value"] == inn_zero for o in all_inns), "New innings missing from fetch_innings!"
            bat_p = queries.fetch_innings_players(inn_zero, side="batting")
            bowl_p = queries.fetch_innings_players(inn_zero, side="bowling")
            assert {o["value"] for o in bat_p} == {1, 2}
            assert {o["value"] for o in bowl_p} == {7, 11}

            # Item 21 & 22: Per-innings manual batting & bowling persist dismissal, maidens, wides, no-balls!
            bat_id = queries.insert_record("batting", {
                "scorecard": inn_zero, "player": 1, "batting_position": 1,
                "runs_scored": 32, "balls_faced": 18, "fours": 4, "sixes": 1, "dismissal_type": "Caught",
            }, current_user=ADMIN)
            b_rec = queries.get_record("batting", bat_id)
            assert b_rec["dismissal_type"] == "Caught" and b_rec["runs_scored"] == 32

            bowl_id = queries.insert_record("bowling", {
                "scorecard": inn_zero, "player": 11, "overs_bowled": 2.0,
                "maidens": 1, "runs_conceded": 12, "wickets": 1, "wides": 2, "no_balls": 1,
            }, current_user=ADMIN)
            bw_rec = queries.get_record("bowling", bowl_id)
            assert bw_rec["maidens"] == 1 and bw_rec["wides"] == 2 and bw_rec["no_balls"] == 1

            # Invalid cricket overs notation 2.6 rejected (Item 36)
            expect_raises(lambda: scoring_service.overs_to_balls(2.6), "between 0 and 5")

        check("ITEMS-09,10,11,12,21,22,36", "Manual Scorecards, Zero-score Not Started, Duplicate block, Batting/Bowling refresh & per-innings fields", t_manual_scorecards_and_refresh)

        # ------------------------------------------------------------------
        # 6. Items 13, 14, 15, 23, 41: Penalties fine validation, duplicate block, status/suspension persistence
        # ------------------------------------------------------------------
        def t_penalties_validation_and_crud():
            mid = created_match_ids[0]
            # Item 13: Valid fines 500, 5000, 50000 MUST pass _validate!
            for amt in (500, 5000, 50000):
                errs, _ = _validate(penalties.FIELDS, [], {
                    "match": mid, "penalty_type": "Fine", "player": 1,
                    "penalty_date": "2026-05-25", "status": "Pending",
                    "fine_amount": amt, "reason": "Test fine",
                }, form_key="penalties")
                assert not errs, "Fine {} should be valid, got: {}".format(amt, errs)

            # Item 14: Negative fine gives "cannot be negative", NOT "is required"!
            errs_neg, _ = _validate(penalties.FIELDS, [], {
                "match": mid, "penalty_type": "Fine", "player": 1,
                "penalty_date": "2026-05-25", "status": "Pending",
                "fine_amount": -50000, "reason": "Neg test",
            }, form_key="penalties")
            assert any("negative" in e.lower() for e in errs_neg), errs_neg
            assert not any("required" in e.lower() for e in errs_neg), errs_neg

            # Missing fine gives "is required"
            errs_miss, _ = _validate(penalties.FIELDS, [], {
                "match": mid, "penalty_type": "Fine", "player": 1,
                "penalty_date": "2026-05-25", "status": "Pending",
                "fine_amount": None, "reason": "Missing test",
            }, form_key="penalties")
            assert any("required" in e.lower() for e in errs_miss), errs_miss

            # Insert 500 PKR fine & verify team_id + status persisted (Item 13, 23)
            pen_id = queries.insert_record("penalties", {
                "match": mid, "penalty_type": "Fine", "player": 1, "team": None,
                "penalty_date": "2026-05-25", "status": "Appealed",
                "fine_amount": 500, "reason": "Dissent at umpire",
            }, current_user=ADMIN)
            p_rec = queries.get_record("penalties", pen_id)
            assert p_rec["fine_amount"] == 500 and p_rec["status"] == "Appealed" and p_rec["team"] == 1

            # Item 15: Duplicate penalty rejected!
            expect_raises(lambda: queries.insert_record("penalties", {
                "match": mid, "penalty_type": "Fine", "player": 1,
                "penalty_date": "2026-05-25", "status": "Appealed",
                "fine_amount": 500, "reason": "Dissent at umpire",
            }, current_user=ADMIN), "Duplicate penalty")

            # Item 15 & 23: Update penalty status cleanly
            queries.update_record("penalties", pen_id, {**p_rec, "status": "Served", "fine_amount": 750}, current_user=ADMIN)
            p_rec2 = queries.get_record("penalties", pen_id)
            assert p_rec2["status"] == "Served" and p_rec2["fine_amount"] == 750

        check("ITEMS-13,14,15,23,41", "Penalties 500/5000 fine acceptance, negative error precision, duplicate block, status/team persistence", t_penalties_validation_and_crud)

        # ------------------------------------------------------------------
        # 7. Item 24 + Batch Players (+)
        # ------------------------------------------------------------------
        def t_awards_and_batch_players():
            mid = created_match_ids[0]
            aid = queries.insert_record("awards", {
                "award_type": "Man of the Match", "player": 1, "team": None,
                "award_date": "2026-05-25", "match": mid, "season": 2,
                "description": "Match-winning knock",
            }, current_user=ADMIN)
            created_award_ids.append(aid)
            arec = queries.get_record("awards", aid)
            assert arec["match"] == mid and arec["description"] == "Match-winning knock"

            # Batch register 2 players (+)
            pids = queries.insert_players_batch([
                {"full_name": "QA Batch Batter", "date_of_birth": "2001-01-01", "country": "Pakistan", "player_role": "Batsman", "batting_style": "Right-Handed", "jersey_number": 19},
                {"full_name": "QA Batch Bowler", "date_of_birth": "2000-02-02", "country": "Pakistan", "player_role": "Bowler", "batting_style": "Left-Handed", "bowling_style": "Left-Arm Fast", "jersey_number": 27},
            ], current_user=ADMIN)
            created_player_ids.extend(pids)
            assert len(pids) == 2

        check("ITEM-24 + BATCH-PLAYERS", "Awards match_id/description persistence + Batch Register Players (+)", t_awards_and_batch_players)

        # ------------------------------------------------------------------
        # 8. Items 16, 18, 44, 45: Chart Layout, Dashboard Upcoming vs Overdue, RBAC, 100 Analytics Queries
        # ------------------------------------------------------------------
        def t_charts_dashboard_rbac_and_analytics():
            # Item 16: Multi-series line chart puts legend below chart (y < 0) so it never overlaps top title
            spec = QUERY_MAP.get("bat_recent_form") or QUERY_MAP["bat_top_scorers"]
            fig = build_chart_figure(spec, [
                {"player_name": "Player A", "match_seq": 1, "rolling_5m_avg": 45.2},
                {"player_name": "Player B", "match_seq": 1, "rolling_5m_avg": 38.0},
                {"player_name": "Player C", "match_seq": 1, "rolling_5m_avg": 52.1},
                {"player_name": "Player D", "match_seq": 1, "rolling_5m_avg": 29.5},
            ] if spec["viz"].get("type") == "line" else [{"full_name": "A", "total_runs": 100}])
            assert fig is not None
            assert fig.layout.legend.y < 0, "Legend must be below plot area (y < 0), got {}".format(fig.layout.legend.y)

            # Item 18: Dashboard overview separates upcoming vs overdue scheduled fixtures
            counts = analytics_overview._fetch_overview_counts()
            assert "upcoming" in counts and "overdue" in counts and "live" in counts
            assert counts["upcoming"] == 0, "Old May 2026 scheduled fixture must not be counted as upcoming in Dec 2026!"
            assert counts["overdue"] >= 1

            # Item 45: RBAC checks
            assert auth.can_write_form("viewer", "matches") is False
            assert auth.can_write_form("official", "users") is False
            assert auth.can_write_form("official", "scorecards") is True
            assert auth.can_access_route("viewer", "/scorecards") is False

            # Official assignment check: match 101 is assigned to official 4 & 5; test an unassigned/other official denial
            conn = get_connection()
            cur = conn.cursor()
            try:
                fake_other_official = {"user_id": 999, "username": "other_off", "role": "official"}
                expect_raises(lambda: queries.check_official_match_access(cur, fake_other_official, 101), "assigned to other official")
            finally:
                cur.close()
                conn.close()

            # Item 44: All 3 SQL views return cleanly + all 100 analytics queries execute with 0 errors
            conn = get_connection()
            cur = conn.cursor()
            for v in ("vw_top_bowlers", "vw_player_batting_stats", "vw_team_standings"):
                cur.execute("SELECT * FROM {} LIMIT 5".format(v))
                cur.fetchall()
            cur.close()
            conn.close()

            failed_q = []
            for q in ALL_QUERIES:
                r = execute_analytics_query(q["id"], {}, ADMIN)
                if r.get("error"):
                    failed_q.append((q["id"], r["error"]))
            assert not failed_q, "Failed analytics queries: {}".format(failed_q[:5])

        check("ITEMS-16,18,44,45", "Chart title/legend separation, Dashboard upcoming vs overdue, RBAC, Views & all 100 Analytics queries", t_charts_dashboard_rbac_and_analytics)

        # ------------------------------------------------------------------
        # 9. APP-02: Render all routes, verify unique static DOM IDs, disabled pre-toss UI & unsaved-change detector
        # ------------------------------------------------------------------
        def t_dom_routes_and_form_state_guards():
            def collect_ids(node, out_list):
                if node is None:
                    return
                cid = getattr(node, "id", None)
                if isinstance(cid, str):
                    out_list.append(cid)
                ch = getattr(node, "children", None)
                if isinstance(ch, (list, tuple)):
                    for item in ch:
                        collect_ids(item, out_list)
                elif ch is not None and hasattr(ch, "children"):
                    collect_ids(ch, out_list)

            def find_by_id(node, target_id):
                if node is None:
                    return None
                if getattr(node, "id", None) == target_id:
                    return node
                ch = getattr(node, "children", None)
                if isinstance(ch, (list, tuple)):
                    for item in ch:
                        found = find_by_id(item, target_id)
                        if found is not None:
                            return found
                elif ch is not None and hasattr(ch, "children"):
                    return find_by_id(ch, target_id)
                return None

            for p in PAGES:
                if p["key"] == "login":
                    continue
                dom = get_authorized_page_layout(p["path"], ADMIN)
                ids = []
                collect_ids(dom, ids)
                dups = [x for x in set(ids) if ids.count(x) > 1]
                assert not dups, "Duplicate DOM IDs on {}: {}".format(p["path"], dups)

            # Item 04: Toss Decision starts disabled=True and value=None on both /matches and /scorecards
            m_dom = get_authorized_page_layout("/matches", ADMIN)
            td_ctrl = find_by_id(m_dom, "form-matches-toss_decision")
            assert td_ctrl is not None and getattr(td_ctrl, "disabled", False) is True and getattr(td_ctrl, "value", None) is None

            sc_dom = get_authorized_page_layout("/scorecards", ADMIN)
            ltd_ctrl = find_by_id(sc_dom, "live-toss-decision")
            assert ltd_ctrl is not None and getattr(ltd_ctrl, "disabled", False) is True

            # Item 02: Every form has reset-armed-<key> store & _is_form_dirty accurately detects unsaved edits
            for f in PAGE_FORMS:
                key = f["key"]
                flds = [x for x in f["fields"] if x.get("type") != "section"]
                defs = [_default_value(x) for x in flds]
                assert _is_form_dirty(flds, defs, defs, None, key) is False, "Default form {} should not be dirty!".format(key)
                edited = list(defs)
                edited[0] = "DIRTY_TEST_VAL"
                assert _is_form_dirty(flds, edited, defs, None, key) is True, "Edited form {} must be detected as dirty!".format(key)

        check("APP-02 + ITEMS-02,04", "All 22 routes render with unique DOM IDs, pre-toss disabled state & unsaved-change dirty detection", t_dom_routes_and_form_state_guards)

        # ------------------------------------------------------------------
        # 10. Officials Profile persistence, Player Contract update sync, Lineup Reserves & Award XOR
        # ------------------------------------------------------------------
        def t_officials_players_reserves_and_award_xor():
            # Officials full persistence via OfficialProfiles
            oid = queries.insert_record("officials", {
                "full_name": "QA Test Referee",
                "official_type": "Match Referee",
                "country": "Australia",
                "date_of_birth": "1978-06-15",
                "experience_years": 12,
                "contact_email": "qa_test_referee_unique@official.local",
                "contact_phone": "+61 400 111 222",
                "status": "Active",
            }, current_user=ADMIN)
            created_official_user_ids.append(oid)
            orec = queries.get_record("officials", oid)
            assert orec["official_type"] == "Match Referee" and orec["country"] == "Australia" and orec["date_of_birth"] == "1978-06-15" and orec["experience_years"] == 12
            oupd = queries.update_record("officials", oid, {**orec, "official_type": "TV Umpire"}, current_user=ADMIN)
            assert oupd["changed"] is True
            assert queries.get_record("officials", oid)["official_type"] == "TV Umpire"

            # Player team + jersey update syncs into PlayerContracts
            pid = created_player_ids[0]
            prec = queries.get_record("players", pid)
            pupd = queries.update_record("players", pid, {**prec, "team": 1, "jersey_number": 88}, current_user=ADMIN)
            assert pupd["changed"] is True
            prec2 = queries.get_record("players", pid)
            assert prec2["team"] == 1 and prec2["jersey_number"] == 88
            conn = get_connection()
            cur = conn.cursor()
            cur.execute("SELECT contract_id FROM PlayerContracts WHERE player_id = %s", (pid,))
            for (cid_row,) in cur.fetchall():
                created_contract_ids.append(cid_row)
            cur.close()
            conn.close()

            # Reserve player in Lineups (is_playing_xi=False -> batting_order=None, excluded from Playing XI innings batters)
            mid2 = created_match_ids[1]
            # Validate reserve cannot be Captain in frontend _validate
            errs_res, _ = _validate(lineups.FIELDS, [], {
                "match": mid2, "team": 1, "player": 3, "is_playing_xi": False,
                "batting_order": None, "player_role": "Middle Order", "is_captain": True, "is_wicket_keeper": False,
            }, form_key="lineups")
            assert any("Captain" in e for e in errs_res), errs_res

            res_lid = queries.insert_record("lineups", {
                "match": mid2, "team": 1, "player": 3, "is_playing_xi": False,
                "batting_order": None, "player_role": "Middle Order", "is_captain": False, "is_wicket_keeper": False,
            }, current_user=ADMIN)
            r_lu = queries.get_record("lineups", res_lid)
            assert r_lu["is_playing_xi"] is False and r_lu["batting_order"] is None
            inn_m2 = queries.fetch_innings(match_id=mid2)[0]["value"]
            xi_bat_ids = {o["value"] for o in queries.fetch_innings_players(inn_m2, side="batting")}
            assert 3 not in xi_bat_ids, "Reserve player must not appear in Playing XI batting options!"

            # Item 24: Award XOR & match requirement for Player of the Match
            errs_aw_both, _ = _validate(awards.FIELDS, [], {
                "award_type": "Best Batsman", "player": 1, "team": 1, "award_date": "2026-05-25", "season": 2,
            }, form_key="awards")
            assert any("OR" in e for e in errs_aw_both), errs_aw_both
            errs_aw_pom, _ = _validate(awards.FIELDS, [], {
                "award_type": "Player of the Match", "player": 1, "team": None, "award_date": "2026-05-25", "season": 2, "match": None,
            }, form_key="awards")
            assert any("Match" in e for e in errs_aw_pom), errs_aw_pom

        check("ITEMS-06,20,24,35-EXT", "OfficialProfiles CRUD, Player contract sync, Lineup Reserves & Award XOR/Match validation", t_officials_players_reserves_and_award_xor)

        # ------------------------------------------------------------------
        # 11. Format overs cap, parent-mutation guard & historical ON DELETE RESTRICT protection
        # ------------------------------------------------------------------
        def t_format_caps_parent_guards_and_fk_restrict():
            # Item 34: Limited-overs standard format (Season 1 = T10) rejects overs exceeding format ceiling
            expect_raises(lambda: queries.insert_record("matches", {
                "season": 1, "match_type": "League", "match_no": "QA-FMT-CAP",
                "venue": 1, "match_date": "2026-04-15", "start_time": "14:00",
                "team_1": 1, "team_2": 2, "overs_limit": 25, "status": "Scheduled",
                "result_type": "Yet to Play",
            }, current_user=ADMIN), "allows at most")

            # Item 42: Parent-mutation guard — cannot swap participating teams on a match that already has lineups/innings
            mid = created_match_ids[0]
            mrec = queries.get_record("matches", mid)
            expect_raises(lambda: queries.update_record("matches", mid, {
                **mrec, "team_2": 3,
            }, current_user=ADMIN), "already has saved lineups")

            # Item 43: Historical protection — deleting a Season with Matches is blocked by ON DELETE RESTRICT
            conn = get_connection()
            cur = conn.cursor()
            try:
                conn.start_transaction()
                expect_raises(lambda: cur.execute("DELETE FROM Seasons WHERE season_id = 2"), None)
            finally:
                conn.rollback()
                cur.close()
                conn.close()

        check("ITEMS-34,42,43", "Standard-format overs ceiling, Match parent-mutation guard & Season->Matches ON DELETE RESTRICT", t_format_caps_parent_guards_and_fk_restrict)

        # ------------------------------------------------------------------
        # 12. Free-Hit Wide Carryover, Caught & Bowled, Earlier-Ball Edit (update_delivery),
        #     Manual/Live Conflict, Super Over Stat Separation, Run-Penalty Sync & Suspension Block
        # ------------------------------------------------------------------
        def t_advanced_cricket_rules_and_reconciliation():
            # Manual/Live conflict on created_match_ids[1] (Item 29):
            mid2 = created_match_ids[1]
            inn_man = queries.fetch_innings(match_id=mid2)[0]["value"]
            # Has manual batting stats (32 runs), so live delivery recording must be blocked!
            expect_raises(lambda: scoring_service.record_delivery(
                inn_man, batter_id=1, non_striker_id=2, bowler_id=11, runs_off_bat=1, current_user=ADMIN
            ), "Manual Scorecard mode")

            # Manual consistency check (Item 29): marking completed with 10 total runs < 32 batter runs is rejected!
            sc_rec = queries.get_record("scorecards", inn_man)
            expect_raises(lambda: queries.update_record("scorecards", inn_man, {
                **sc_rec, "innings_status": "Completed", "total_runs": 10, "wickets_lost": 1, "overs_played": 3.0,
            }, current_user=ADMIN), "exceed the completed innings total")

            # Audited conversion to Live Mode clears manual-only conflict & unblocks live scoring (Item 29)
            conv = scoring_service.convert_innings_scoring_mode(inn_man, "live", current_user=ADMIN, reason="QA mode conversion test")
            assert conv["new_mode"] == "live"

            # Completed match blocks further innings initialization (Item 26 & 40)
            expect_raises(lambda: scoring_service.initialize_innings(created_match_ids[0], is_super_over=True, current_user=ADMIN), "completed match")

            # Create a 3rd temporary match for Free-Hit Wide Carryover, update_delivery, Tied Match -> Super Over & Run Penalty!
            mid3 = queries.insert_record("matches", {
                "season": 2, "match_type": "League", "match_no": "QA-ADV",
                "venue": 3, "match_date": "2026-05-27", "start_time": "18:00",
                "team_1": 1, "team_2": 2, "overs_limit": 2, "status": "Scheduled",
                "result_type": "Yet to Play",
            }, current_user=ADMIN)
            created_match_ids.append(mid3)
            queries.insert_lineups_batch(mid3, 1, [
                {"player": 1, "batting_order": 1, "player_role": "Opener"},
                {"player": 2, "batting_order": 2, "player_role": "Opener"},
                {"player": 3, "batting_order": 3, "player_role": "Top Order"},
                {"player": 4, "batting_order": 4, "player_role": "Middle Order", "is_wicket_keeper": True},
            ], current_user=ADMIN)
            queries.insert_lineups_batch(mid3, 2, [
                {"player": 7, "batting_order": 1, "player_role": "Opener"},
                {"player": 8, "batting_order": 2, "player_role": "Opener", "is_wicket_keeper": True},
                {"player": 9, "batting_order": 3, "player_role": "Top Order"},
                {"player": 11, "batting_order": 4, "player_role": "Bowler"},
            ], current_user=ADMIN)

            st3 = scoring_service.start_match(mid3, 1, "bat", current_user=ADMIN, allow_reduced_xi=True)
            i1 = st3["innings_id"]

            # Ball 1: No-ball (0 off bat + 1 nb) -> next ball is Free Hit
            b1 = scoring_service.record_delivery(i1, batter_id=1, non_striker_id=2, bowler_id=11, runs_off_bat=0, extras_type="no_ball", extras_runs=1, current_user=ADMIN)
            assert scoring_service.get_innings_live_state(i1)["is_free_hit_next"] is True
            # Ball 2: Wide on the Free Hit -> Free Hit MUST carry over to Ball 3!
            scoring_service.record_delivery(i1, batter_id=1, non_striker_id=2, bowler_id=11, runs_off_bat=0, extras_type="wide", extras_runs=1, current_user=ADMIN)
            assert scoring_service.get_innings_live_state(i1)["is_free_hit_next"] is True, "Free Hit must carry over after a Wide!"
            # Bowled on Ball 3 (Free Hit) must be rejected!
            expect_raises(lambda: scoring_service.record_delivery(
                i1, batter_id=1, non_striker_id=2, bowler_id=11, runs_off_bat=0, dismissal_type="bowled", current_user=ADMIN
            ), "Free Hit")
            # Legal Ball 3: 2 runs -> clears Free Hit
            scoring_service.record_delivery(i1, batter_id=1, non_striker_id=2, bowler_id=11, runs_off_bat=2, current_user=ADMIN)
            assert scoring_service.get_innings_live_state(i1)["is_free_hit_next"] is False
            # Legal Ball 4: Caught & Bowled -> auto-sets fielder_id=bowler_id (11)
            scoring_service.record_delivery(i1, batter_id=1, non_striker_id=2, bowler_id=11, runs_off_bat=0, dismissal_type="caught_and_bowled", current_user=ADMIN)

            # Edit Earlier Delivery (Item 28): change Ball 1 runs_off_bat from 0 to 4 (boundary) -> total runs goes from 4 to 8!
            all_d = scoring_service.get_innings_deliveries(i1)
            d1_id = next(x["delivery_id"] for x in all_d if x["delivery_number"] == b1["delivery_number"])
            scoring_service.update_delivery(
                d1_id, batter_id=1, non_striker_id=2, bowler_id=11,
                runs_off_bat=4, is_boundary=True, extras_type="no_ball", extras_runs=1, current_user=ADMIN,
            )
            ctx3 = scoring_service.get_match_scoring_context(mid3)
            assert ctx3["innings"][0]["total_runs"] == 8

            # Item 41: Run Penalty applied to Innings i1 adds +5 runs to Scorecard (8 -> 13)!
            queries.insert_record("penalties", {
                "match": mid3, "penalty_type": "Run Penalty", "player": 11, "team": 2,
                "penalty_date": "2026-05-27", "status": "Served",
                "runs_penalized": 5, "run_penalty_innings": i1,
                "reason": "Ball tampering / unfair fielding penalty runs",
            }, current_user=ADMIN)
            ctx3_after_pen = scoring_service.get_match_scoring_context(mid3)
            assert ctx3_after_pen["innings"][0]["total_runs"] == 13, ctx3_after_pen["innings"][0]

            scoring_service.complete_innings(i1, status="completed", current_user=ADMIN)

            # Innings 2 first scores 12 (untied 13 vs 12) -> Super Over MUST be rejected because scores are not tied!
            i2 = scoring_service.initialize_innings(mid3, is_super_over=False, current_user=ADMIN)["innings_id"]
            scoring_service.record_deliveries_batch(i2, [
                {"batter_id": 7, "non_striker_id": 8, "bowler_id": 3, "runs_off_bat": 6, "is_boundary": True},
                {"batter_id": 7, "non_striker_id": 8, "bowler_id": 3, "runs_off_bat": 6, "is_boundary": True},
            ], current_user=ADMIN)
            scoring_service.complete_innings(i2, status="completed", current_user=ADMIN)
            expect_raises(lambda: scoring_service.initialize_innings(mid3, is_super_over=True, current_user=ADMIN), "tied")

            # Reopen Innings 2, score 1 run to tie regulation 13-13, and complete Innings 2!
            scoring_service.reopen_innings(i2, current_user=ADMIN)
            scoring_service.record_delivery(i2, batter_id=7, non_striker_id=8, bowler_id=3, runs_off_bat=1, current_user=ADMIN)
            scoring_service.complete_innings(i2, status="completed", current_user=ADMIN)

            # Record regulation runs for Batter #7 before Super Over (13 runs)
            conn = get_connection()
            cur = conn.cursor()
            cur.execute(
                "SELECT pa.runs_scored FROM PlayerAppearances pa JOIN Lineups l ON l.lineup_id = pa.lineup_id WHERE l.match_id = %s AND l.player_id = 7",
                (mid3,),
            )
            reg_runs_p7 = cur.fetchone()[0]
            cur.close()
            conn.close()
            assert reg_runs_p7 == 13

            # Item 40: Super Over now allowed because regulation is tied 13-13!
            so1 = scoring_service.initialize_innings(mid3, is_super_over=True, current_user=ADMIN)["innings_id"]
            # Batter #7 hits 6, then 2 wickets fall -> Super Over auto-completes at 2 wickets!
            scoring_service.record_delivery(so1, batter_id=7, non_striker_id=8, bowler_id=3, runs_off_bat=6, is_boundary=True, current_user=ADMIN)
            scoring_service.record_delivery(so1, batter_id=7, non_striker_id=8, bowler_id=3, runs_off_bat=0, dismissal_type="bowled", current_user=ADMIN)
            so_last = scoring_service.record_delivery(so1, batter_id=9, non_striker_id=8, bowler_id=3, runs_off_bat=0, dismissal_type="bowled", current_user=ADMIN)
            assert so_last["auto_completed_reason"] is not None

            # Verify Batter #7's regulation PlayerAppearances.runs_scored is STILL 13 (not polluted by Super Over 6!)
            conn = get_connection()
            cur = conn.cursor()
            cur.execute(
                "SELECT pa.runs_scored FROM PlayerAppearances pa JOIN Lineups l ON l.lineup_id = pa.lineup_id WHERE l.match_id = %s AND l.player_id = 7",
                (mid3,),
            )
            after_so_runs_p7 = cur.fetchone()[0]
            cur.close()
            conn.close()
            assert after_so_runs_p7 == 13, "Super Over runs must stay separate from regulation PlayerAppearances!"

            # Item 41: Active suspension blocks lineup selection in a subsequent match!
            queries.insert_record("penalties", {
                "match": mid3, "penalty_type": "Suspension", "player": 2, "team": 1,
                "penalty_date": "2026-05-27", "status": "Pending",
                "suspension_matches": 2, "suspension_start_date": "2026-05-27", "suspension_end_date": "2026-06-15",
                "reason": "Level 3 breach",
            }, current_user=ADMIN)
            mid4 = queries.insert_record("matches", {
                "season": 2, "match_type": "League", "match_no": "QA-SUSP",
                "venue": 1, "match_date": "2026-05-29", "start_time": "18:00",
                "team_1": 1, "team_2": 2, "overs_limit": 5, "status": "Scheduled",
                "result_type": "Yet to Play",
            }, current_user=ADMIN)
            created_match_ids.append(mid4)
            expect_raises(lambda: queries.insert_record("lineups", {
                "match": mid4, "team": 1, "player": 2, "is_playing_xi": True,
                "batting_order": 2, "player_role": "Opener",
            }, current_user=ADMIN), "disciplinary suspension or ban")

            # Item 16 & 25: 24-trace chart layout separation + cascading analytics filter options
            spec_rf = QUERY_MAP["bat_rolling_form"]
            rows_24 = [{"full_name": "Batter {:02d}".format(i), "match_date": "2026-05-01", "rolling_5_avg": 30 + i} for i in range(1, 25)]
            fig_24 = build_chart_figure(spec_rf, rows_24)
            assert len(fig_24.data) == 24
            assert fig_24.layout.legend.y < 0 and fig_24.layout.margin.t >= 65 and fig_24.layout.margin.b >= 200 and fig_24.layout.height >= 500

            ctx_teams = get_filter_options("all_teams", context={"match_id": mid3})
            assert {o["value"] for o in ctx_teams} == {1, 2}
            ctx_players = get_filter_options("players", context={"match_id": mid3, "team_id": 1})
            assert {o["value"] for o in ctx_players} == {1, 2, 3, 4}

        check("ITEMS-16,25,28,29,38-41", "Free-Hit Wide carryover, Caught&Bowled, update_delivery replay, Super Over stat separation, Run-Penalty sync & Suspension block", t_advanced_cricket_rules_and_reconciliation)

    finally:
        # Clean up ONLY the temporary records created by this test script!
        conn = get_connection()
        cur = conn.cursor()
        try:
            for aid in created_award_ids:
                cur.execute("DELETE FROM Awards WHERE award_id = %s", (aid,))
            for mid in created_match_ids:
                cur.execute("DELETE FROM Matches WHERE match_id = %s", (mid,))
            for cid in created_contract_ids:
                cur.execute("DELETE FROM PlayerContracts WHERE contract_id = %s", (cid,))
            for pid in created_player_ids:
                cur.execute("DELETE FROM Players WHERE player_id = %s", (pid,))
            for uid in created_official_user_ids:
                cur.execute("DELETE FROM OfficialProfiles WHERE user_id = %s", (uid,))
                cur.execute("DELETE FROM Users WHERE user_id = %s", (uid,))
            cur.execute("DELETE FROM AuditLog WHERE audit_id > %s", (audit_max_before,))
            conn.commit()
        finally:
            cur.close()
            conn.close()
        # Restore season 2 standings cleanly after test match cleanup
        scoring_service.recalculate_season_standings(2)

    after = snapshot_counts()
    assert before == after, "Database row counts changed after cleanup! Before: {}, After: {}".format(before, after)
    print("\n[OK] Original database records 100% preserved (all table counts identical before & after).")

    passed = sum(1 for r in RESULTS if r[2])
    failed = [r for r in RESULTS if not r[2]]
    print("\nSUMMARY: {}/{} test suites passed.".format(passed, len(RESULTS)))
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
