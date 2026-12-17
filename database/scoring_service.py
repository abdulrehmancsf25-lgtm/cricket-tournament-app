"""Transactional cricket scoring & match lifecycle service for CricketTournament (MySQL 8.0+).

Supports all formats in the schema:
- T10 (10 overs/innings default)
- T20 (20 overs/innings default)
- ODI (50 overs/innings default)
- Test (unlimited overs; overs_per_innings must be NULL; up to 4 regulation innings)
- Custom (1..100 overs/innings via Matches.overs_per_innings)
- Super Over (1 over per innings, max 2 wickets; innings_number >= 5)

All multi-table writes run inside explicit MySQL transactions with row locks
and reconcile Scorecards, InningsPlayerStats, and PlayerAppearances atomically.
"""

import math
import re

from database.connection import get_connection
from database.migrations import ensure_migrations_applied, record_audit_event

STANDARD_FORMAT_OVERS = {
    "T10": 10,
    "T20": 20,
    "ODI": 50,
    "Test": None,
}

NON_BOWLER_DISMISSALS = {
    "run_out",
    "retired_hurt",
    "retired_out",
    "obstructing_the_field",
    "timed_out",
}

FIELDER_REQUIRED_DISMISSALS = {"caught", "run_out", "stumped"}
NON_STRIKER_ALLOWED_DISMISSALS = {
    "run_out", "retired_hurt", "retired_out", "obstructing_the_field", "timed_out"
}
FREE_HIT_BLOCKED_DISMISSALS = {"bowled", "caught", "lbw", "stumped", "hit_wicket"}
WIDE_BLOCKED_DISMISSALS = {"bowled", "lbw", "caught"}
NO_BALL_BLOCKED_DISMISSALS = {"bowled", "caught", "lbw", "stumped", "hit_wicket"}


def balls_to_overs(balls):
    """Convert legal-ball count to cricket overs notation (e.g. 17 -> '2.5')."""
    b = max(0, int(balls or 0))
    return "{}.{}".format(b // 6, b % 6)


def overs_to_balls(overs_value):
    """Convert cricket overs notation (e.g. '2.5' or 2.5) to legal-ball count (17).

    Rejects invalid ball counts >= 6 (such as 2.6 or 2.83), letters, and negative values.
    """
    if overs_value is None or str(overs_value).strip() == "":
        return 0
    if isinstance(overs_value, bool):
        raise ValueError("Invalid overs value. Use cricket notation like 19.2 (balls .0 to .5).")
    text = str(overs_value).strip()
    if text.startswith("-"):
        raise ValueError("Overs cannot be negative.")
    if not re.fullmatch(r"\d+(?:\.\d+)?", text):
        raise ValueError(
            "Invalid overs value '{}'. Use cricket notation like 19.2 (balls .0 to .5).".format(text)
        )
    if "." not in text:
        completed = int(text)
        return completed * 6
    parts = text.split(".")
    completed = int(parts[0])
    balls_str = parts[1]
    if len(balls_str) != 1 or int(balls_str) > 5:
        raise ValueError(
            "Invalid overs value '{}': balls after the decimal must be between 0 and 5.".format(text)
        )
    return completed * 6 + int(balls_str)


def effective_overs_limit(match_format, overs_per_innings=None, is_super_over=False):
    """Return the effective per-innings overs limit (int or None for unlimited)."""
    if is_super_over:
        return 1
    if match_format == "Test":
        return None
    if overs_per_innings is not None:
        return int(overs_per_innings)
    return STANDARD_FORMAT_OVERS.get(match_format)


def _check_match_auth(cursor, current_user, match_id):
    if current_user is None:
        return True
    role = current_user.get("role")
    if role in ("admin", "organiser"):
        return True
    if role != "official":
        raise PermissionError("Your role ({}) is not permitted to perform live scoring actions.".format(role))
    uid = current_user.get("user_id")
    cursor.execute("SELECT user_id FROM MatchOfficials WHERE match_id = %s", (int(match_id),))
    assigned = [r[0] for r in cursor.fetchall()]
    if assigned and uid not in assigned:
        raise PermissionError("Match #{} is assigned to other official(s).".format(match_id))
    return True


def get_match_scoring_context(match_id):
    """Load match details, format, effective overs, innings, scorecards, and lineups."""
    if not match_id:
        return None
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT m.match_id, m.season_id, m.home_team_id, m.away_team_id, "
            "m.match_date, m.stage, m.status, m.result_type, m.overs_per_innings, m.is_super_over, "
            "m.toss_winner_team_id, m.toss_decision, m.winner_team_id, m.result_summary, "
            "t.tournament_id, t.format AS tournament_format, t.tournament_name, s.season_label, "
            "th.team_name AS home_team, ta.team_name AS away_team "
            "FROM Matches m "
            "JOIN Seasons s ON s.season_id = m.season_id "
            "JOIN Tournaments t ON t.tournament_id = s.tournament_id "
            "JOIN Teams th ON th.team_id = m.home_team_id "
            "JOIN Teams ta ON ta.team_id = m.away_team_id "
            "WHERE m.match_id = %s LIMIT 1",
            (int(match_id),),
        )
        match = cursor.fetchone()
        if not match:
            return None

        match["effective_overs"] = effective_overs_limit(
            match["tournament_format"],
            match["overs_per_innings"],
            bool(match["is_super_over"]),
        )

        cursor.execute(
            "SELECT i.innings_id, i.innings_number, i.batting_team_id, i.bowling_team_id, "
            "i.is_super_over, i.status, i.scoring_mode, "
            "tb.team_name AS batting_team, tw.team_name AS bowling_team, "
            "COALESCE(sc.total_runs, 0) AS total_runs, "
            "COALESCE(sc.wickets_lost, 0) AS wickets_lost, "
            "COALESCE(sc.balls_played, 0) AS balls_played, "
            "COALESCE(sc.extras, 0) AS extras, "
            "(SELECT COUNT(*) FROM Deliveries d WHERE d.innings_id = i.innings_id) AS delivery_count "
            "FROM Innings i "
            "JOIN Teams tb ON tb.team_id = i.batting_team_id "
            "JOIN Teams tw ON tw.team_id = i.bowling_team_id "
            "LEFT JOIN Scorecards sc ON sc.innings_id = i.innings_id "
            "WHERE i.match_id = %s ORDER BY i.innings_number ASC",
            (int(match_id),),
        )
        innings = cursor.fetchall()
        for inn in innings:
            inn["overs_display"] = balls_to_overs(inn["balls_played"])
            inn["max_overs"] = effective_overs_limit(
                match["tournament_format"],
                match["overs_per_innings"],
                bool(inn["is_super_over"]),
            )

        cursor.execute(
            "SELECT l.lineup_id, l.team_id, l.player_id, l.is_playing_xi, l.batting_order, "
            "l.role_in_xi, l.is_captain, l.is_wicket_keeper, p.full_name, p.playing_role "
            "FROM Lineups l "
            "JOIN Players p ON p.player_id = l.player_id "
            "WHERE l.match_id = %s ORDER BY l.team_id, COALESCE(l.batting_order, 99), p.full_name",
            (int(match_id),),
        )
        lineups = cursor.fetchall()

        home_xi = sum(1 for l in lineups if l["team_id"] == match["home_team_id"] and l["is_playing_xi"])
        away_xi = sum(1 for l in lineups if l["team_id"] == match["away_team_id"] and l["is_playing_xi"])

        return {
            "match": match,
            "innings": innings,
            "lineups": lineups,
            "home_xi_count": home_xi,
            "away_xi_count": away_xi,
        }
    finally:
        cursor.close()
        conn.close()


def get_innings_live_state(innings_id):
    """Derive dismissed batters, strike rotation, free-hit flag, current bowler, and target."""
    if not innings_id:
        return {}
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT i.innings_id, i.match_id, i.innings_number, i.batting_team_id, i.bowling_team_id, "
            "i.is_super_over, i.status, m.overs_per_innings, t.format "
            "FROM Innings i "
            "JOIN Matches m ON m.match_id = i.match_id "
            "JOIN Seasons s ON s.season_id = m.season_id "
            "JOIN Tournaments t ON t.tournament_id = s.tournament_id "
            "WHERE i.innings_id = %s",
            (int(innings_id),),
        )
        inn = cursor.fetchone()
        if not inn:
            return {}

        cursor.execute(
            "SELECT d.delivery_id, d.delivery_number, d.over_number, d.ball_number, "
            "d.batter_id, d.non_striker_id, d.bowler_id, d.runs_off_bat, "
            "d.extras_type, d.extras_runs, d.secondary_extras_type, d.secondary_extras_runs, "
            "d.is_legal_ball, d.is_boundary, d.is_free_hit, "
            "w.batter_out_id, w.dismissal_type "
            "FROM Deliveries d "
            "LEFT JOIN Wickets w ON w.delivery_id = d.delivery_id "
            "WHERE d.innings_id = %s ORDER BY d.delivery_number ASC",
            (int(innings_id),),
        )
        deliveries = cursor.fetchall()

        dismissed_ids = set()
        retired_hurt_ids = set()
        bowler_legal_balls = {}
        legal_count = 0
        last_over_bowler = None
        current_over_bowler = None
        is_free_hit_next = False
        striker = None
        non_striker = None

        for d in deliveries:
            bid = d["bowler_id"]
            if d["is_legal_ball"]:
                legal_count += 1
                bowler_legal_balls[bid] = bowler_legal_balls.get(bid, 0) + 1
            if d["dismissal_type"]:
                if d["dismissal_type"] == "retired_hurt":
                    retired_hurt_ids.add(d["batter_out_id"])
                else:
                    dismissed_ids.add(d["batter_out_id"])
                    retired_hurt_ids.discard(d["batter_out_id"])

            # Track strike rotation from this delivery
            cur_s = d["batter_id"]
            cur_ns = d["non_striker_id"]
            # Completed runs that swap strike:
            # bat runs + bye/leg_bye + secondary bye/leg_bye + (wide extras - 1)
            swap_runs = int(d["runs_off_bat"] or 0)
            if d["extras_type"] in ("bye", "leg_bye"):
                swap_runs += int(d["extras_runs"] or 0)
            elif d["extras_type"] == "wide" and int(d["extras_runs"] or 0) > 1:
                swap_runs += int(d["extras_runs"]) - 1
            if d.get("secondary_extras_type") in ("bye", "leg_bye"):
                swap_runs += int(d.get("secondary_extras_runs") or 0)

            if swap_runs % 2 == 1 and cur_ns:
                cur_s, cur_ns = cur_ns, cur_s

            # End-of-over strike rotation after 6th legal ball
            over_just_ended = bool(d["is_legal_ball"] and (legal_count % 6 == 0))
            if over_just_ended:
                last_over_bowler = bid
                current_over_bowler = None
                if cur_ns:
                    cur_s, cur_ns = cur_ns, cur_s
            else:
                current_over_bowler = bid

            # Clear out dismissed batter so UI prompts for next batter
            if d["dismissal_type"] and d["batter_out_id"]:
                if cur_s == d["batter_out_id"]:
                    cur_s = None
                if cur_ns == d["batter_out_id"]:
                    cur_ns = None

            striker, non_striker = cur_s, cur_ns
            # ICC rule: Free Hit carries over if the Free Hit delivery itself was illegal (wide or no-ball)
            is_free_hit_next = (d["extras_type"] == "no_ball") or (
                bool(d.get("is_free_hit")) and not bool(d["is_legal_ball"])
            )

        # Suggest opening pair if no deliveries yet
        if not deliveries:
            cursor.execute(
                "SELECT player_id FROM Lineups WHERE match_id = %s AND team_id = %s AND is_playing_xi = 1 "
                "ORDER BY COALESCE(batting_order, 99), lineup_id ASC LIMIT 2",
                (inn["match_id"], inn["batting_team_id"]),
            )
            openers = [r["player_id"] for r in cursor.fetchall()]
            if len(openers) >= 1:
                striker = openers[0]
            if len(openers) >= 2:
                non_striker = openers[1]

        # Compute target if chasing (2nd regulation innings in limited overs or 2nd super over)
        target_runs = None
        if (not inn["is_super_over"] and inn["format"] != "Test" and inn["innings_number"] == 2) or (
            inn["is_super_over"] and inn["innings_number"] % 2 == 0
        ):
            prev_no = inn["innings_number"] - 1
            cursor.execute(
                "SELECT sc.total_runs FROM Innings i JOIN Scorecards sc ON sc.innings_id = i.innings_id "
                "WHERE i.match_id = %s AND i.innings_number = %s LIMIT 1",
                (inn["match_id"], prev_no),
            )
            prow = cursor.fetchone()
            if prow is not None:
                target_runs = int(prow["total_runs"] or 0) + 1

        next_over = (legal_count // 6) + 1
        next_ball = (legal_count % 6) + 1

        return {
            "dismissed_ids": dismissed_ids,
            "retired_hurt_ids": retired_hurt_ids,
            "bowler_legal_balls": bowler_legal_balls,
            "legal_balls": legal_count,
            "next_over": next_over,
            "next_ball": next_ball,
            "is_free_hit_next": is_free_hit_next,
            "suggested_striker": striker,
            "suggested_non_striker": non_striker,
            "last_over_bowler": last_over_bowler,
            "current_over_bowler": current_over_bowler,
            "target_runs": target_runs,
        }
    finally:
        cursor.close()
        conn.close()


def get_innings_deliveries(innings_id):
    """Fetch all deliveries in chronological order for an innings (for earlier-event editing, Item 28)."""
    if not innings_id:
        return []
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT d.delivery_id, d.delivery_number, d.over_number, d.ball_number, "
            "d.batter_id, d.non_striker_id, d.bowler_id, "
            "pb.full_name AS batter, pw.full_name AS bowler, "
            "d.runs_off_bat, d.extras_type, d.extras_runs, "
            "d.secondary_extras_type, d.secondary_extras_runs, "
            "d.is_legal_ball, d.is_boundary, d.is_free_hit, d.commentary, "
            "w.wicket_id, w.dismissal_type, w.batter_out_id, w.fielder_id, "
            "po.full_name AS batter_out, pf.full_name AS fielder "
            "FROM Deliveries d "
            "JOIN Players pb ON pb.player_id = d.batter_id "
            "JOIN Players pw ON pw.player_id = d.bowler_id "
            "LEFT JOIN Wickets w ON w.delivery_id = d.delivery_id "
            "LEFT JOIN Players po ON po.player_id = w.batter_out_id "
            "LEFT JOIN Players pf ON pf.player_id = w.fielder_id "
            "WHERE d.innings_id = %s "
            "ORDER BY d.delivery_number ASC",
            (int(innings_id),),
        )
        return cursor.fetchall()
    finally:
        cursor.close()
        conn.close()


def get_recent_deliveries(innings_id, limit=18):
    """Fetch the most recent ball-by-ball deliveries for an innings."""
    if not innings_id:
        return []
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT d.delivery_id, d.delivery_number, d.over_number, d.ball_number, "
            "pb.full_name AS batter, pw.full_name AS bowler, "
            "d.runs_off_bat, d.extras_type, d.extras_runs, "
            "d.secondary_extras_type, d.secondary_extras_runs, "
            "d.is_legal_ball, d.is_boundary, d.is_free_hit, d.commentary, "
            "w.dismissal_type, po.full_name AS batter_out, pf.full_name AS fielder "
            "FROM Deliveries d "
            "JOIN Players pb ON pb.player_id = d.batter_id "
            "JOIN Players pw ON pw.player_id = d.bowler_id "
            "LEFT JOIN Wickets w ON w.delivery_id = d.delivery_id "
            "LEFT JOIN Players po ON po.player_id = w.batter_out_id "
            "LEFT JOIN Players pf ON pf.player_id = w.fielder_id "
            "WHERE d.innings_id = %s "
            "ORDER BY d.delivery_number DESC LIMIT %s",
            (int(innings_id), int(limit)),
        )
        return cursor.fetchall()
    finally:
        cursor.close()
        conn.close()


# ---------------------------------------------------------------------------
# Match Lifecycle: Start Match, Init Innings, Reopen Innings, Complete Match
# ---------------------------------------------------------------------------

def start_match(match_id, toss_winner_team_id, toss_decision, current_user=None, allow_reduced_xi=False):
    """Record toss, validate lineups, set match to Live, and initialize 1st innings atomically."""
    mid = int(match_id)
    tw = int(toss_winner_team_id) if toss_winner_team_id else None
    raw_td = (toss_decision or "").strip().lower()
    td_map = {"bat": "bat", "bowl": "field", "field": "field"}
    db_td = td_map.get(raw_td)

    if not tw or not db_td:
        raise ValueError("Both Toss Winner and Toss Decision ('Bat' or 'Bowl') are required to start a match.")

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        _check_match_auth(cursor, current_user, mid)
        cursor.execute(
            "SELECT m.match_id, m.home_team_id, m.away_team_id, m.status, "
            "th.team_name AS home_team, ta.team_name AS away_team, "
            "COALESCE(tr.require_full_xi, 1) AS require_full_xi "
            "FROM Matches m "
            "JOIN Teams th ON th.team_id = m.home_team_id "
            "JOIN Teams ta ON ta.team_id = m.away_team_id "
            "JOIN Seasons s ON s.season_id = m.season_id "
            "LEFT JOIN TournamentRules tr ON tr.tournament_id = s.tournament_id "
            "WHERE m.match_id = %s FOR UPDATE",
            (mid,),
        )
        m = cursor.fetchone()
        if not m:
            raise ValueError("Match #{} not found.".format(mid))
        if m["status"] in ("completed", "abandoned"):
            raise ValueError("Match #{} is already {} and cannot be started.".format(mid, m["status"]))
        if tw not in (m["home_team_id"], m["away_team_id"]):
            raise ValueError("Toss winner must be one of the two participating teams.")

        cursor.execute(
            "SELECT team_id, COUNT(*) AS cnt FROM Lineups "
            "WHERE match_id = %s AND is_playing_xi = 1 GROUP BY team_id",
            (mid,),
        )
        counts = {r["team_id"]: int(r["cnt"]) for r in cursor.fetchall()}
        home_cnt = counts.get(m["home_team_id"], 0)
        away_cnt = counts.get(m["away_team_id"], 0)

        min_required = 2 if allow_reduced_xi else (11 if m["require_full_xi"] else 2)
        if home_cnt < min_required or away_cnt < min_required:
            raise ValueError(
                "Lineups incomplete: {} has {}/{} players, {} has {}/{} players. "
                "Complete both Playing XIs first (or check 'Allow reduced XI' for exhibition/demo matches).".format(
                    m["home_team"], home_cnt, min_required, m["away_team"], away_cnt, min_required
                )
            )

        cursor.execute(
            "UPDATE Matches SET toss_winner_team_id = %s, toss_decision = %s, status = 'live' "
            "WHERE match_id = %s",
            (tw, db_td, mid),
        )

        # Determine 1st innings batting & bowling teams from toss
        other_team = m["away_team_id"] if tw == m["home_team_id"] else m["home_team_id"]
        bat_first = tw if db_td == "bat" else other_team
        bowl_first = other_team if db_td == "bat" else tw

        cursor.execute("SELECT innings_id FROM Innings WHERE match_id = %s AND innings_number = 1", (mid,))
        inn1 = cursor.fetchone()
        if inn1:
            innings_id = inn1["innings_id"]
        else:
            cursor.execute(
                "INSERT INTO Innings (match_id, innings_number, batting_team_id, bowling_team_id, is_super_over, status, scoring_mode) "
                "VALUES (%s, 1, %s, %s, 0, 'not_started', 'live')",
                (mid, bat_first, bowl_first),
            )
            innings_id = cursor.lastrowid
            cursor.execute(
                "INSERT IGNORE INTO Scorecards (innings_id, total_runs, wickets_lost, balls_played, extras) "
                "VALUES (%s, 0, 0, 0, 0)",
                (innings_id,),
            )

        conn.commit()
        return {"match_id": mid, "innings_id": innings_id, "batting_team_id": bat_first, "bowling_team_id": bowl_first}
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def initialize_innings(
    match_id,
    innings_number=None,
    batting_team_id=None,
    is_super_over=False,
    follow_on=False,
    current_user=None,
):
    """Initialize the next live innings for a match (never marks it completed)."""
    ensure_migrations_applied()
    mid = int(match_id)
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        _check_match_auth(cursor, current_user, mid)
        cursor.execute(
            "SELECT m.match_id, m.home_team_id, m.away_team_id, m.status, "
            "m.toss_winner_team_id, m.toss_decision, t.format, "
            "COALESCE(tr.allow_super_over, 1) AS allow_super_over "
            "FROM Matches m JOIN Seasons s ON s.season_id = m.season_id "
            "JOIN Tournaments t ON t.tournament_id = s.tournament_id "
            "LEFT JOIN TournamentRules tr ON tr.tournament_id = t.tournament_id "
            "WHERE m.match_id = %s FOR UPDATE",
            (mid,),
        )
        m = cursor.fetchone()
        if not m:
            raise ValueError("Match #{} not found.".format(mid))
        if m["status"] in ("completed", "abandoned"):
            raise ValueError("Cannot initialize innings on a {} match.".format(m["status"]))

        # Verify both sides have at least 2 players in lineups
        cursor.execute(
            "SELECT team_id, COUNT(*) AS cnt FROM Lineups WHERE match_id = %s AND is_playing_xi = 1 GROUP BY team_id",
            (mid,),
        )
        counts = {r["team_id"]: int(r["cnt"]) for r in cursor.fetchall()}
        if counts.get(m["home_team_id"], 0) < 2 or counts.get(m["away_team_id"], 0) < 2:
            raise ValueError("Both teams must have players entered in Playing XI before initializing an innings.")

        cursor.execute(
            "SELECT i.innings_id, i.innings_number, i.batting_team_id, i.bowling_team_id, "
            "i.is_super_over, i.status, COALESCE(sc.total_runs, 0) AS total_runs "
            "FROM Innings i LEFT JOIN Scorecards sc ON sc.innings_id = i.innings_id "
            "WHERE i.match_id = %s ORDER BY i.innings_number ASC",
            (mid,),
        )
        existing = cursor.fetchall()

        if is_super_over:
            if m["format"] == "Test":
                raise ValueError("Super Over tie-breakers are not permitted in Test matches.")
            if not m["allow_super_over"]:
                raise ValueError("Super Overs are disabled by tournament rules for this competition.")
            reg = [r for r in existing if not r["is_super_over"]]
            if len(reg) < 2 or any(r["status"] not in ("completed", "declared", "forfeited") for r in reg[:2]):
                raise ValueError("Both regulation innings must be completed before initializing a Super Over.")
            if int(reg[0]["total_runs"]) != int(reg[1]["total_runs"]):
                raise ValueError(
                    "Super Over requires tied regulation innings scores (currently {} vs {}).".format(
                        reg[0]["total_runs"], reg[1]["total_runs"]
                    )
                )
            so_rows = [r for r in existing if r["is_super_over"]]
            if len(so_rows) >= 2 and len(so_rows) % 2 == 0:
                if any(r["status"] != "completed" for r in so_rows[-2:]) or int(so_rows[-2]["total_runs"]) != int(so_rows[-1]["total_runs"]):
                    raise ValueError("Another Super Over pair can only be initialized if the previous Super Over was also tied.")
            so_nums = [r["innings_number"] for r in so_rows]
            next_no = (max(so_nums) + 1) if so_nums else 5
            if innings_number is not None:
                next_no = max(5, int(innings_number))
        else:
            reg = [r for r in existing if not r["is_super_over"]]
            max_reg = 4 if m["format"] == "Test" else 2
            if innings_number is None:
                next_no = (max(r["innings_number"] for r in reg) + 1) if reg else 1
            else:
                next_no = int(innings_number)
            if next_no > max_reg:
                raise ValueError(
                    "{} format allows at most {} regulation innings (use Super Over for tie-breakers).".format(
                        m["format"], max_reg
                    )
                )

        if any(r["innings_number"] == next_no for r in existing):
            raise ValueError("Innings #{} already exists for Match #{}.".format(next_no, mid))

        # Determine batting team if not explicitly specified
        if batting_team_id is not None:
            bat_tid = int(batting_team_id)
        elif follow_on and m["format"] == "Test" and next_no == 3 and len(existing) >= 2:
            # Test follow-on: team that batted in 2nd innings bats again in 3rd innings
            bat_tid = existing[-1]["batting_team_id"]
        elif existing:
            prev = existing[-1]
            # Swap sides from previous innings by default (in Super Over 1, team that batted 2nd bats first per ICC standard)
            if is_super_over and len([r for r in existing if r["is_super_over"]]) == 0:
                bat_tid = prev["batting_team_id"]
            else:
                bat_tid = prev["bowling_team_id"]
        elif m["toss_winner_team_id"] and m["toss_decision"]:
            other = m["away_team_id"] if m["toss_winner_team_id"] == m["home_team_id"] else m["home_team_id"]
            bat_tid = m["toss_winner_team_id"] if m["toss_decision"] == "bat" else other
        else:
            bat_tid = m["home_team_id"]

        # Toss alignment check on 1st regulation innings
        if not is_super_over and next_no == 1 and m["toss_winner_team_id"] and m["toss_decision"]:
            other = m["away_team_id"] if m["toss_winner_team_id"] == m["home_team_id"] else m["home_team_id"]
            expected_bat1 = m["toss_winner_team_id"] if m["toss_decision"] == "bat" else other
            if bat_tid != expected_bat1:
                raise ValueError("1st Innings batting team must align with the recorded match toss decision.")

        if bat_tid == m["home_team_id"]:
            bowl_tid = m["away_team_id"]
        elif bat_tid == m["away_team_id"]:
            bowl_tid = m["home_team_id"]
        else:
            raise ValueError("Selected batting team does not participate in Match #{}.".format(mid))

        cursor.execute(
            "INSERT INTO Innings (match_id, innings_number, batting_team_id, bowling_team_id, is_super_over, status, scoring_mode) "
            "VALUES (%s, %s, %s, %s, %s, 'not_started', 'live')",
            (mid, next_no, bat_tid, bowl_tid, 1 if is_super_over else 0),
        )
        innings_id = cursor.lastrowid
        cursor.execute(
            "INSERT IGNORE INTO Scorecards (innings_id, total_runs, wickets_lost, balls_played, extras) "
            "VALUES (%s, 0, 0, 0, 0)",
            (innings_id,),
        )
        if m["status"] == "scheduled":
            cursor.execute("UPDATE Matches SET status = 'live' WHERE match_id = %s", (mid,))
        if is_super_over:
            cursor.execute("UPDATE Matches SET is_super_over = 1 WHERE match_id = %s", (mid,))
        conn.commit()
        return {"innings_id": innings_id, "innings_number": next_no, "batting_team_id": bat_tid, "bowling_team_id": bowl_tid}
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def reopen_innings(innings_id, current_user=None):
    """Reopen a completed/declared innings so live scoring can resume or be corrected."""
    iid = int(innings_id)
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT innings_id, match_id, status FROM Innings WHERE innings_id = %s FOR UPDATE", (iid,))
        inn = cursor.fetchone()
        if not inn:
            raise ValueError("Innings #{} not found.".format(iid))
        _check_match_auth(cursor, current_user, inn["match_id"])

        cursor.execute("SELECT COUNT(*) AS cnt FROM Deliveries WHERE innings_id = %s", (iid,))
        del_cnt = cursor.fetchone()["cnt"]
        new_status = "in_progress" if del_cnt > 0 else "not_started"
        cursor.execute(
            "UPDATE Innings SET status = %s, scoring_mode = 'live' WHERE innings_id = %s",
            (new_status, iid),
        )
        cursor.execute(
            "UPDATE Matches SET status = 'live', winner_team_id = NULL WHERE match_id = %s AND status = 'completed'",
            (inn["match_id"],),
        )
        record_audit_event(
            cursor, "Innings", iid, "reopen_innings",
            actor_user_id=(current_user or {}).get("user_id"),
            details="Reopened from {} to {}".format(inn["status"], new_status),
        )
        conn.commit()
        return new_status
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def complete_match(match_id, result_type=None, winner_team_id=None, result_summary=None, current_user=None):
    """Finalize a match cleanly with structured result_type and recalculate season standings."""
    mid = int(match_id)
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        _check_match_auth(cursor, current_user, mid)
        cursor.execute(
            "SELECT m.match_id, m.season_id, m.home_team_id, m.away_team_id, m.status, m.is_super_over, "
            "th.team_name AS home_team, ta.team_name AS away_team, t.format "
            "FROM Matches m "
            "JOIN Teams th ON th.team_id = m.home_team_id "
            "JOIN Teams ta ON ta.team_id = m.away_team_id "
            "JOIN Seasons s ON s.season_id = m.season_id "
            "JOIN Tournaments t ON t.tournament_id = s.tournament_id "
            "WHERE m.match_id = %s FOR UPDATE",
            (mid,),
        )
        m = cursor.fetchone()
        if not m:
            raise ValueError("Match #{} not found.".format(mid))

        cursor.execute(
            "SELECT i.innings_id, i.innings_number, i.batting_team_id, i.bowling_team_id, "
            "i.is_super_over, i.status, tb.team_name AS batting_team, "
            "COALESCE(sc.total_runs, 0) AS total_runs, COALESCE(sc.wickets_lost, 0) AS wickets_lost "
            "FROM Innings i "
            "JOIN Teams tb ON tb.team_id = i.batting_team_id "
            "LEFT JOIN Scorecards sc ON sc.innings_id = i.innings_id "
            "WHERE i.match_id = %s ORDER BY i.innings_number ASC",
            (mid,),
        )
        innings = cursor.fetchall()
        reg_inn = [i for i in innings if not i["is_super_over"]]
        so_inn = [i for i in innings if i["is_super_over"]]

        rt = (result_type or "").strip().lower()
        winner = int(winner_team_id) if winner_team_id else None
        summary = (result_summary or "").strip() or None

        # Auto-derive outcome from innings scorecards when not explicitly supplied
        if not rt or rt == "auto":
            if len(so_inn) >= 2:
                s1, s2 = so_inn[-2], so_inn[-1]
                if s1["total_runs"] > s2["total_runs"]:
                    winner, rt = s1["batting_team_id"], "super_over"
                    summary = summary or "{} won via Super Over".format(s1["batting_team"])
                elif s2["total_runs"] > s1["total_runs"]:
                    winner, rt = s2["batting_team_id"], "super_over"
                    summary = summary or "{} won via Super Over".format(s2["batting_team"])
                else:
                    winner, rt = None, "tie"
                    summary = summary or "Match tied after Super Over"
            elif m["format"] == "Test":
                totals = {m["home_team_id"]: 0, m["away_team_id"]: 0}
                for i in reg_inn:
                    totals[i["batting_team_id"]] += int(i["total_runs"])
                if len(reg_inn) < 2:
                    raise ValueError("Cannot auto-complete a match before innings have been played (choose Draw / No Result / Abandoned explicitly if needed).")
                if totals[m["home_team_id"]] == totals[m["away_team_id"]]:
                    winner, rt = None, "draw"
                    summary = summary or "Match drawn"
                else:
                    # In Test cricket, decisive only if final batting side is all out or target chased
                    last = reg_inn[-1]
                    if last["status"] in ("completed", "declared", "forfeited"):
                        if totals[m["home_team_id"]] > totals[m["away_team_id"]]:
                            winner, rt = m["home_team_id"], "runs"
                            summary = summary or "{} won by {} runs".format(m["home_team"], totals[m["home_team_id"]] - totals[m["away_team_id"]])
                        else:
                            winner, rt = m["away_team_id"], "wickets"
                            summary = summary or "{} won by {} wickets".format(m["away_team"], max(1, 10 - int(last["wickets_lost"])))
                    else:
                        winner, rt = None, "draw"
                        summary = summary or "Match drawn"
            else:
                if len(reg_inn) < 2:
                    raise ValueError("Both regulation innings are required to auto-complete a limited-overs match (or choose No Result / Abandoned).")
                i1, i2 = reg_inn[0], reg_inn[1]
                r1, r2 = int(i1["total_runs"]), int(i2["total_runs"])
                if r1 > r2:
                    winner, rt = i1["batting_team_id"], "runs"
                    summary = summary or "{} won by {} runs".format(i1["batting_team"], r1 - r2)
                elif r2 > r1:
                    winner, rt = i2["batting_team_id"], "wickets"
                    summary = summary or "{} won by {} wickets".format(i2["batting_team"], max(1, 10 - int(i2["wickets_lost"])))
                else:
                    winner, rt = None, "tie"
                    summary = summary or "Match tied"

        if rt in ("tie", "draw", "no_result", "abandoned"):
            winner = None
        elif rt in ("runs", "wickets", "super_over") and winner is None:
            raise ValueError("A winner team is required for result type '{}'.".format(rt))

        db_status = "abandoned" if rt == "abandoned" else "completed"

        # Complete any still-open innings when match finishes
        cursor.execute(
            "UPDATE Innings SET status = 'completed' WHERE match_id = %s AND status IN ('not_started','in_progress')",
            (mid,),
        )
        cursor.execute(
            "UPDATE Matches SET status = %s, result_type = %s, winner_team_id = %s, "
            "result_summary = COALESCE(%s, result_summary), is_super_over = %s WHERE match_id = %s",
            (db_status, rt, winner, summary, 1 if rt == "super_over" or bool(so_inn) else 0, mid),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()

    # Atomically recalculate season standings right after match completion
    recalculate_season_standings(m["season_id"])
    return {"match_id": mid, "status": db_status, "result_type": rt, "winner_team_id": winner, "result_summary": summary}


# ---------------------------------------------------------------------------
# Transactional Reconciliation (Scorecards + InningsPlayerStats + PlayerAppearances)
# ---------------------------------------------------------------------------

def _reconcile_innings(cursor, innings_id):
    """Recompute Scorecards, InningsPlayerStats, and PlayerAppearances from Deliveries + Wickets."""
    cursor.execute(
        "SELECT match_id, batting_team_id, bowling_team_id FROM Innings WHERE innings_id = %s",
        (innings_id,),
    )
    inn = cursor.fetchone()
    if not inn:
        return
    match_id, batting_team_id, bowling_team_id = inn

    # 1. Reconcile Scorecards (including secondary extras!)
    cursor.execute(
        "SELECT "
        "COALESCE(SUM(d.runs_off_bat + d.extras_runs + d.secondary_extras_runs), 0) AS total_runs, "
        "COALESCE(SUM(CASE WHEN d.is_legal_ball = 1 THEN 1 ELSE 0 END), 0) AS balls_played, "
        "COALESCE(SUM(d.extras_runs + d.secondary_extras_runs), 0) AS extras, "
        "COALESCE((SELECT COUNT(*) FROM Wickets w JOIN Deliveries d2 ON d2.delivery_id = w.delivery_id "
        "          WHERE d2.innings_id = %s AND w.dismissal_type <> 'retired_hurt'), 0) AS wickets_lost "
        "FROM Deliveries d WHERE d.innings_id = %s",
        (innings_id, innings_id),
    )
    total_runs, balls_played, extras, wickets_lost = cursor.fetchone()
    wickets_lost = min(10, int(wickets_lost or 0))

    # Add any active run_penalty tied specifically to this innings
    cursor.execute(
        "SELECT COALESCE(SUM(runs_penalized), 0) FROM Penalties "
        "WHERE run_penalty_innings_id = %s AND penalty_type = 'run_penalty' AND status <> 'waived'",
        (innings_id,),
    )
    pen_runs = int(cursor.fetchone()[0] or 0)
    total_runs = int(total_runs) + pen_runs
    extras = int(extras) + pen_runs

    cursor.execute(
        "INSERT INTO Scorecards (innings_id, total_runs, wickets_lost, balls_played, extras) "
        "VALUES (%s, %s, %s, %s, %s) "
        "ON DUPLICATE KEY UPDATE "
        "total_runs = VALUES(total_runs), wickets_lost = VALUES(wickets_lost), "
        "balls_played = VALUES(balls_played), extras = VALUES(extras)",
        (innings_id, total_runs, wickets_lost, int(balls_played), extras),
    )

    # 2. Reconcile per-innings InningsPlayerStats for this innings
    cursor.execute(
        "SELECT l.lineup_id, l.player_id, l.team_id, l.batting_order "
        "FROM Lineups l WHERE l.match_id = %s",
        (match_id,),
    )
    lineups = cursor.fetchall()

    # Pre-compute maidens per bowler in this innings (6 legal balls in an over with 0 bowler-charged runs)
    cursor.execute(
        "SELECT bowler_id, over_number, "
        "SUM(CASE WHEN is_legal_ball = 1 THEN 1 ELSE 0 END) AS legal_b, "
        "SUM(CASE WHEN extras_type IN ('bye','leg_bye','penalty') THEN runs_off_bat ELSE runs_off_bat + extras_runs END) AS bowler_runs "
        "FROM Deliveries WHERE innings_id = %s GROUP BY bowler_id, over_number",
        (innings_id,),
    )
    maidens_map = {}
    for b_id, _ov, lb, br in cursor.fetchall():
        if int(lb or 0) == 6 and int(br or 0) == 0:
            maidens_map[b_id] = maidens_map.get(b_id, 0) + 1

    for lineup_id, player_id, team_id, bat_order in lineups:
        # Per-innings batting stats
        cursor.execute(
            "SELECT "
            "COALESCE(SUM(d.runs_off_bat), 0), "
            "COALESCE(SUM(CASE WHEN d.extras_type <> 'wide' THEN 1 ELSE 0 END), 0), "
            "COALESCE(SUM(CASE WHEN d.runs_off_bat = 4 AND d.is_boundary = 1 THEN 1 ELSE 0 END), 0), "
            "COALESCE(SUM(CASE WHEN d.runs_off_bat = 6 AND d.is_boundary = 1 THEN 1 ELSE 0 END), 0) "
            "FROM Deliveries d WHERE d.innings_id = %s AND d.batter_id = %s",
            (innings_id, player_id),
        )
        i_bat_runs, i_bat_balls, i_fours, i_sixes = cursor.fetchone()

        cursor.execute(
            "SELECT w.dismissal_type FROM Wickets w "
            "JOIN Deliveries d ON d.delivery_id = w.delivery_id "
            "WHERE d.innings_id = %s AND w.batter_out_id = %s "
            "ORDER BY w.wicket_id DESC LIMIT 1",
            (innings_id, player_id),
        )
        drow = cursor.fetchone()
        i_dism = drow[0] if drow else ("not_out" if i_bat_balls > 0 else None)

        # Per-innings bowling stats
        cursor.execute(
            "SELECT "
            "COALESCE(SUM(CASE WHEN d.is_legal_ball = 1 THEN 1 ELSE 0 END), 0), "
            "COALESCE(SUM(CASE WHEN d.extras_type IN ('bye','leg_bye','penalty') "
            "                  THEN d.runs_off_bat ELSE d.runs_off_bat + d.extras_runs END), 0), "
            "COALESCE(SUM(CASE WHEN d.extras_type = 'wide' THEN 1 ELSE 0 END), 0), "
            "COALESCE(SUM(CASE WHEN d.extras_type = 'no_ball' THEN 1 ELSE 0 END), 0) "
            "FROM Deliveries d WHERE d.innings_id = %s AND d.bowler_id = %s",
            (innings_id, player_id),
        )
        i_bowl_balls, i_runs_conc, i_wides, i_noballs = cursor.fetchone()

        cursor.execute(
            "SELECT COUNT(*) FROM Wickets w JOIN Deliveries d ON d.delivery_id = w.delivery_id "
            "WHERE d.innings_id = %s AND d.bowler_id = %s "
            "AND w.dismissal_type NOT IN ('run_out','retired_hurt','retired_out','obstructing_the_field','timed_out')",
            (innings_id, player_id),
        )
        i_wkts = cursor.fetchone()[0]
        i_maidens = maidens_map.get(player_id, 0)

        if any([i_bat_runs, i_bat_balls, i_bowl_balls, i_runs_conc, i_wkts, i_wides, i_noballs, i_dism]):
            cursor.execute(
                "INSERT INTO InningsPlayerStats "
                "(innings_id, player_id, batting_position, runs_scored, balls_faced, fours, sixes, dismissal_type, "
                " balls_bowled, maidens, runs_conceded, wickets_taken, wides, no_balls, source_mode) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'live') "
                "ON DUPLICATE KEY UPDATE "
                "batting_position = VALUES(batting_position), runs_scored = VALUES(runs_scored), "
                "balls_faced = VALUES(balls_faced), fours = VALUES(fours), sixes = VALUES(sixes), "
                "dismissal_type = VALUES(dismissal_type), balls_bowled = VALUES(balls_bowled), "
                "maidens = VALUES(maidens), runs_conceded = VALUES(runs_conceded), "
                "wickets_taken = VALUES(wickets_taken), wides = VALUES(wides), "
                "no_balls = VALUES(no_balls), source_mode = 'live'",
                (
                    innings_id, player_id, bat_order,
                    int(i_bat_runs), int(i_bat_balls), int(i_fours), int(i_sixes), i_dism,
                    int(i_bowl_balls), int(i_maidens), int(i_runs_conc), int(i_wkts),
                    int(i_wides), int(i_noballs),
                ),
            )
        else:
            cursor.execute(
                "DELETE FROM InningsPlayerStats WHERE innings_id = %s AND player_id = %s AND source_mode = 'live'",
                (innings_id, player_id),
            )

        # 3. Reconcile match-level PlayerAppearances across REGULATION innings only (Item 40: keep Super Over separate)
        cursor.execute(
            "SELECT "
            "COALESCE(SUM(d.runs_off_bat), 0), "
            "COALESCE(SUM(CASE WHEN d.extras_type <> 'wide' THEN 1 ELSE 0 END), 0), "
            "COALESCE(SUM(CASE WHEN d.runs_off_bat = 4 AND d.is_boundary = 1 THEN 1 ELSE 0 END), 0), "
            "COALESCE(SUM(CASE WHEN d.runs_off_bat = 6 AND d.is_boundary = 1 THEN 1 ELSE 0 END), 0) "
            "FROM Deliveries d JOIN Innings i ON i.innings_id = d.innings_id "
            "WHERE i.match_id = %s AND i.is_super_over = 0 AND d.batter_id = %s",
            (match_id, player_id),
        )
        bat_runs, bat_balls, fours, sixes = cursor.fetchone()

        cursor.execute(
            "SELECT "
            "COALESCE(SUM(CASE WHEN d.is_legal_ball = 1 THEN 1 ELSE 0 END), 0), "
            "COALESCE(SUM(CASE WHEN d.extras_type IN ('bye','leg_bye','penalty') "
            "                  THEN d.runs_off_bat ELSE d.runs_off_bat + d.extras_runs END), 0) "
            "FROM Deliveries d JOIN Innings i ON i.innings_id = d.innings_id "
            "WHERE i.match_id = %s AND i.is_super_over = 0 AND d.bowler_id = %s",
            (match_id, player_id),
        )
        bowl_balls, runs_conceded = cursor.fetchone()

        cursor.execute(
            "SELECT COUNT(*) "
            "FROM Wickets w "
            "JOIN Deliveries d ON d.delivery_id = w.delivery_id "
            "JOIN Innings i ON i.innings_id = d.innings_id "
            "WHERE i.match_id = %s AND i.is_super_over = 0 AND d.bowler_id = %s "
            "AND w.dismissal_type NOT IN ('run_out','retired_hurt','retired_out','obstructing_the_field','timed_out')",
            (match_id, player_id),
        )
        wickets_taken = cursor.fetchone()[0]

        if any([bat_runs, bat_balls, bowl_balls, runs_conceded, wickets_taken]):
            cursor.execute(
                "INSERT INTO PlayerAppearances "
                "(lineup_id, runs_scored, balls_faced, fours, sixes, balls_bowled, runs_conceded, wickets_taken) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
                "ON DUPLICATE KEY UPDATE "
                "runs_scored = VALUES(runs_scored), balls_faced = VALUES(balls_faced), "
                "fours = VALUES(fours), sixes = VALUES(sixes), "
                "balls_bowled = VALUES(balls_bowled), runs_conceded = VALUES(runs_conceded), "
                "wickets_taken = VALUES(wickets_taken)",
                (
                    lineup_id,
                    int(bat_runs), int(bat_balls), int(fours), int(sixes),
                    int(bowl_balls), int(runs_conceded), int(wickets_taken),
                ),
            )
        else:
            # If Undo removed the player's only delivery, zero out or remove stale appearance
            cursor.execute(
                "UPDATE PlayerAppearances SET runs_scored=0, balls_faced=0, fours=0, sixes=0, "
                "balls_bowled=0, runs_conceded=0, wickets_taken=0 WHERE lineup_id = %s",
                (lineup_id,),
            )


def _insert_one_delivery_tx(
    cursor,
    innings_id,
    batter_id,
    bowler_id,
    runs_off_bat=0,
    extras_type="none",
    extras_runs=0,
    secondary_extras_type="none",
    secondary_extras_runs=0,
    non_striker_id=None,
    is_boundary=None,
    dismissal_type=None,
    batter_out_id=None,
    fielder_id=None,
    commentary=None,
    current_user=None,
):
    """Core transactional single-delivery insert helper (caller manages commit/rollback)."""
    innings_id = int(innings_id)
    batter_id = int(batter_id)
    bowler_id = int(bowler_id)
    non_striker_id = int(non_striker_id) if non_striker_id else None
    runs_off_bat = int(runs_off_bat or 0)
    extras_type = (extras_type or "none").strip().lower()
    extras_runs = int(extras_runs or 0)
    secondary_extras_type = (secondary_extras_type or "none").strip().lower()
    secondary_extras_runs = int(secondary_extras_runs or 0)

    if runs_off_bat < 0 or extras_runs < 0 or secondary_extras_runs < 0:
        raise ValueError("Runs and extras cannot be negative.")
    if extras_type == "none":
        extras_runs = 0
    elif extras_runs <= 0:
        raise ValueError("Extras runs must be greater than 0 when extras type is '{}'.".format(extras_type))
    if extras_type == "wide" and runs_off_bat > 0:
        raise ValueError("Runs off the bat cannot be scored on a wide delivery (enter total wide runs in Extras Runs).")
    if extras_type in ("bye", "leg_bye") and runs_off_bat > 0:
        raise ValueError("Runs off the bat cannot be combined with bye or leg-bye extras.")
    if secondary_extras_type == "none":
        secondary_extras_runs = 0
    elif secondary_extras_runs <= 0:
        raise ValueError("Secondary extras runs must be > 0 when secondary extras type is selected.")
    if secondary_extras_type != "none" and extras_type != "no_ball":
        raise ValueError("Secondary extras (byes/leg-byes) are only combined with a No-Ball primary extra.")

    is_legal_ball = 0 if extras_type in ("wide", "no_ball") else 1
    if is_boundary is None:
        is_boundary = 1 if runs_off_bat in (4, 6) else 0
    else:
        is_boundary = 1 if is_boundary else 0
        if is_boundary and runs_off_bat not in (4, 6):
            raise ValueError("Boundary flag can only be set when Runs Off Bat is 4 or 6.")

    # Lock innings row to serialize concurrent delivery writes
    cursor.execute(
        "SELECT i.match_id, i.innings_number, i.batting_team_id, i.bowling_team_id, "
        "i.is_super_over, i.status, i.scoring_mode, m.overs_per_innings, t.format, tr.max_overs_per_bowler "
        "FROM Innings i "
        "JOIN Matches m ON m.match_id = i.match_id "
        "JOIN Seasons s ON s.season_id = m.season_id "
        "JOIN Tournaments t ON t.tournament_id = s.tournament_id "
        "LEFT JOIN TournamentRules tr ON tr.tournament_id = t.tournament_id "
        "WHERE i.innings_id = %s FOR UPDATE",
        (innings_id,),
    )
    row = cursor.fetchone()
    if not row:
        raise ValueError("Innings #{} not found.".format(innings_id))

    match_id, inn_no, batting_team_id, bowling_team_id, is_super_over, status, scoring_mode, match_overs, fmt, rule_max_bowler = row
    _check_match_auth(cursor, current_user, match_id)

    # Item 29: Prevent silent replacement of manual scorecard/player totals with live ball-by-ball deliveries
    cursor.execute("SELECT COUNT(*) FROM Deliveries WHERE innings_id = %s", (innings_id,))
    has_del = cursor.fetchone()[0] > 0
    if not has_del:
        cursor.execute(
            "SELECT COUNT(*) FROM InningsPlayerStats WHERE innings_id = %s AND source_mode = 'manual'",
            (innings_id,),
        )
        man_ips = cursor.fetchone()[0]
        sc_has_vals = False
        if scoring_mode == "manual":
            cursor.execute(
                "SELECT COALESCE(total_runs, 0), COALESCE(wickets_lost, 0), COALESCE(balls_played, 0), COALESCE(extras, 0) "
                "FROM Scorecards WHERE innings_id = %s LIMIT 1",
                (innings_id,),
            )
            sc_has_vals = any(cursor.fetchone() or (0, 0, 0, 0))
        if sc_has_vals or man_ips > 0:
            raise ValueError(
                "Innings #{} is in Manual Scorecard mode with saved manual figures. "
                "Use 'Convert to Live Mode' first to prevent silently overwriting manual totals.".format(innings_id)
            )
        if scoring_mode != "live":
            cursor.execute("UPDATE Innings SET scoring_mode = 'live' WHERE innings_id = %s", (innings_id,))

    if status in ("completed", "declared", "forfeited"):
        raise ValueError(
            "Innings #{} is already {}. Use 'Reopen Innings' if you need to resume or correct live scoring.".format(
                innings_id, status
            )
        )

    # Check whether batters are already dismissed in this innings
    cursor.execute(
        "SELECT w.batter_out_id FROM Wickets w JOIN Deliveries d ON d.delivery_id = w.delivery_id "
        "WHERE d.innings_id = %s AND w.dismissal_type <> 'retired_hurt'",
        (innings_id,),
    )
    dismissed = {r[0] for r in cursor.fetchall()}
    if batter_id in dismissed:
        raise ValueError("Selected striker has already been dismissed in this innings.")
    if non_striker_id and non_striker_id in dismissed:
        raise ValueError("Selected non-striker has already been dismissed in this innings.")

    # Compute next delivery_number, (over_number, ball_number), free-hit & bowler checks
    cursor.execute(
        "SELECT COALESCE(MAX(delivery_number), 0), "
        "COALESCE(SUM(CASE WHEN is_legal_ball = 1 THEN 1 ELSE 0 END), 0) "
        "FROM Deliveries WHERE innings_id = %s",
        (innings_id,),
    )
    max_del, legal_so_far = cursor.fetchone()
    next_delivery_number = int(max_del) + 1
    legal_so_far = int(legal_so_far)
    over_number = (legal_so_far // 6) + 1
    ball_number = (legal_so_far % 6) + 1

    max_overs = effective_overs_limit(fmt, match_overs, bool(is_super_over))
    if max_overs is not None and over_number > max_overs:
        raise ValueError("Innings has already reached the configured limit of {} overs.".format(max_overs))

    # Free-hit determination (previous delivery was a no-ball OR an illegal ball on an active free hit)
    is_free_hit = 0
    if max_del > 0 and fmt != "Test":
        cursor.execute(
            "SELECT extras_type, is_free_hit, is_legal_ball FROM Deliveries WHERE innings_id = %s AND delivery_number = %s",
            (innings_id, max_del),
        )
        prev_ext = cursor.fetchone()
        if prev_ext and (prev_ext[0] == "no_ball" or (bool(prev_ext[1]) and not bool(prev_ext[2]))):
            is_free_hit = 1

    # Bowler quota & consecutive-over checks
    cursor.execute(
        "SELECT COUNT(*) FROM Lineups WHERE match_id = %s AND team_id = %s AND is_playing_xi = 1",
        (match_id, bowling_team_id),
    )
    bowling_xi_size = int(cursor.fetchone()[0] or 0)

    # Check same bowler bowling inside current incomplete over vs consecutive overs
    if ball_number == 1 and over_number > 1 and bowling_xi_size >= 2:
        cursor.execute(
            "SELECT bowler_id FROM Deliveries WHERE innings_id = %s AND over_number = %s ORDER BY delivery_number DESC LIMIT 1",
            (innings_id, over_number - 1),
        )
        prev_ov = cursor.fetchone()
        if prev_ov and prev_ov[0] == bowler_id:
            raise ValueError("The same bowler cannot bowl two consecutive overs.")
    elif ball_number > 1:
        cursor.execute(
            "SELECT bowler_id FROM Deliveries WHERE innings_id = %s AND over_number = %s ORDER BY delivery_number DESC LIMIT 1",
            (innings_id, over_number),
        )
        cur_ov = cursor.fetchone()
        if cur_ov and cur_ov[0] != bowler_id:
            raise ValueError("Over {} is already in progress with another bowler; finish the over with the same bowler.".format(over_number))

    # Format bowler quota in limited-overs matches with >= 5 overs and >= 5 bowling players
    if max_overs is not None and max_overs >= 5 and bowling_xi_size >= 5:
        quota_overs = int(rule_max_bowler) if rule_max_bowler else max(1, math.ceil(max_overs / 5.0))
        cursor.execute(
            "SELECT COALESCE(SUM(CASE WHEN is_legal_ball = 1 THEN 1 ELSE 0 END), 0) "
            "FROM Deliveries WHERE innings_id = %s AND bowler_id = %s",
            (innings_id, bowler_id),
        )
        b_legal = int(cursor.fetchone()[0] or 0)
        if b_legal >= quota_overs * 6:
            raise ValueError("This bowler has already completed their quota of {} overs.".format(quota_overs))

    # Validate dismissal rules before inserting delivery
    dism = (dismissal_type or "").strip().lower()
    if dism == "none":
        dism = ""
    if dism == "caught_and_bowled":
        dism = "caught"
        fielder_id = bowler_id
    if dism:
        out_pid = int(batter_out_id) if batter_out_id else batter_id
        fld_pid = int(fielder_id) if fielder_id else None
        if dism in FIELDER_REQUIRED_DISMISSALS and fld_pid is None:
            raise ValueError("A fielder is required for '{}' dismissal.".format(dism))
        if dism not in FIELDER_REQUIRED_DISMISSALS:
            fld_pid = None
        if dism not in NON_STRIKER_ALLOWED_DISMISSALS and out_pid != batter_id:
            raise ValueError("For '{}', the dismissed batter must be the striker.".format(dism))
        if dism == "run_out" and out_pid not in (batter_id, non_striker_id):
            raise ValueError("For run-out, the dismissed batter must be either the striker or the non-striker.")
        if extras_type == "wide" and dism in WIDE_BLOCKED_DISMISSALS:
            raise ValueError("Dismissal '{}' is not valid on a wide ball (Stumped, Hit Wicket, and Run Out are allowed).".format(dism))
        if extras_type == "no_ball" and dism in NO_BALL_BLOCKED_DISMISSALS:
            raise ValueError("Dismissal '{}' is not valid on a no-ball (only Run Out / Obstructing the Field are allowed).".format(dism))
        if is_free_hit and dism in FREE_HIT_BLOCKED_DISMISSALS:
            raise ValueError("Free Hit delivery: '{}' is not valid (only Run Out / Obstructing the Field are allowed).".format(dism))
    else:
        out_pid = None
        fld_pid = None

    cursor.execute(
        "INSERT INTO Deliveries "
        "(innings_id, delivery_number, over_number, ball_number, batting_team_id, "
        "batter_id, non_striker_id, bowler_id, runs_off_bat, extras_type, extras_runs, "
        "secondary_extras_type, secondary_extras_runs, is_legal_ball, is_boundary, is_free_hit, commentary) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            innings_id, next_delivery_number, over_number, ball_number, batting_team_id,
            batter_id, non_striker_id, bowler_id, runs_off_bat, extras_type, extras_runs,
            secondary_extras_type, secondary_extras_runs, is_legal_ball, is_boundary, is_free_hit,
            (commentary or "").strip() or None,
        ),
    )
    delivery_id = cursor.lastrowid

    if dism:
        cursor.execute(
            "INSERT INTO Wickets (delivery_id, batter_out_id, fielder_id, dismissal_type) "
            "VALUES (%s, %s, %s, %s)",
            (delivery_id, out_pid, fld_pid, dism),
        )

    # Mark innings in_progress and match live
    if status == "not_started":
        cursor.execute("UPDATE Innings SET status = 'in_progress', scoring_mode = 'live' WHERE innings_id = %s", (innings_id,))
    cursor.execute(
        "UPDATE Matches SET status = 'live' WHERE match_id = %s AND status = 'scheduled'",
        (match_id,),
    )

    _reconcile_innings(cursor, innings_id)

    # Check natural innings completion conditions (all out / overs finished / target chased)
    cursor.execute("SELECT total_runs, wickets_lost, balls_played FROM Scorecards WHERE innings_id = %s", (innings_id,))
    sc_runs, sc_wkts, sc_balls = cursor.fetchone()
    cursor.execute(
        "SELECT COUNT(*) FROM Lineups WHERE match_id = %s AND team_id = %s AND is_playing_xi = 1",
        (match_id, batting_team_id),
    )
    bat_xi_cnt = int(cursor.fetchone()[0] or 11)
    max_wkts = 2 if is_super_over else max(1, min(10, bat_xi_cnt - 1))

    auto_completed_reason = None
    if int(sc_wkts) >= max_wkts:
        auto_completed_reason = "All out ({} wickets)".format(sc_wkts)
    elif max_overs is not None and int(sc_balls) >= max_overs * 6:
        auto_completed_reason = "Completed {} overs".format(max_overs)
    elif (not is_super_over and fmt != "Test" and inn_no == 2) or (is_super_over and inn_no % 2 == 0):
        cursor.execute(
            "SELECT sc.total_runs FROM Innings i JOIN Scorecards sc ON sc.innings_id = i.innings_id "
            "WHERE i.match_id = %s AND i.innings_number = %s LIMIT 1",
            (match_id, inn_no - 1),
        )
        prow = cursor.fetchone()
        if prow is not None and int(sc_runs) > int(prow[0]):
            auto_completed_reason = "Target chased ({} > {})".format(sc_runs, prow[0])

    if auto_completed_reason:
        cursor.execute("UPDATE Innings SET status = 'completed' WHERE innings_id = %s", (innings_id,))

    return {
        "delivery_id": delivery_id,
        "delivery_number": next_delivery_number,
        "over_ball": "{}.{}".format(over_number - 1, ball_number) if is_legal_ball else "{}.{}+".format(over_number - 1, ball_number),
        "auto_completed_reason": auto_completed_reason,
    }


def record_delivery(
    innings_id,
    batter_id,
    bowler_id,
    runs_off_bat=0,
    extras_type="none",
    extras_runs=0,
    non_striker_id=None,
    is_boundary=None,
    dismissal_type=None,
    batter_out_id=None,
    fielder_id=None,
    commentary=None,
    secondary_extras_type="none",
    secondary_extras_runs=0,
    current_user=None,
):
    """Transactionally record one ball delivery (and optional wicket) and reconcile stats."""
    conn = get_connection()
    cursor = conn.cursor()
    try:
        res = _insert_one_delivery_tx(
            cursor=cursor,
            innings_id=innings_id,
            batter_id=batter_id,
            bowler_id=bowler_id,
            runs_off_bat=runs_off_bat,
            extras_type=extras_type,
            extras_runs=extras_runs,
            secondary_extras_type=secondary_extras_type,
            secondary_extras_runs=secondary_extras_runs,
            non_striker_id=non_striker_id,
            is_boundary=is_boundary,
            dismissal_type=dismissal_type,
            batter_out_id=batter_out_id,
            fielder_id=fielder_id,
            commentary=commentary,
            current_user=current_user,
        )
        conn.commit()
        return res
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def record_deliveries_batch(innings_id, balls, current_user=None):
    """Atomically record a batch of deliveries (e.g., an entire 6+ ball over) in ONE transaction."""
    if not balls:
        raise ValueError("Enter at least one delivery row before saving the over.")
    conn = get_connection()
    cursor = conn.cursor()
    results = []
    try:
        for idx, b in enumerate(balls, start=1):
            if not b.get("batter_id") or not b.get("bowler_id"):
                raise ValueError("Ball row {}: both Striker and Bowler are required.".format(idx))
            try:
                res = _insert_one_delivery_tx(
                    cursor=cursor,
                    innings_id=innings_id,
                    batter_id=b["batter_id"],
                    bowler_id=b["bowler_id"],
                    runs_off_bat=b.get("runs_off_bat", 0),
                    extras_type=b.get("extras_type", "none"),
                    extras_runs=b.get("extras_runs", 0),
                    secondary_extras_type=b.get("secondary_extras_type", "none"),
                    secondary_extras_runs=b.get("secondary_extras_runs", 0),
                    non_striker_id=b.get("non_striker_id"),
                    is_boundary=b.get("is_boundary"),
                    dismissal_type=b.get("dismissal_type"),
                    batter_out_id=b.get("batter_out_id"),
                    fielder_id=b.get("fielder_id"),
                    commentary=b.get("commentary"),
                    current_user=current_user,
                )
                results.append(res)
            except Exception as exc:
                raise ValueError("Ball row {}: {}".format(idx, str(exc))) from exc
        conn.commit()
        return results
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def undo_last_delivery(innings_id, current_user=None):
    """Delete the latest delivery in an innings, revert completion if needed, and reconcile all stats."""
    innings_id = int(innings_id)
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT match_id, status FROM Innings WHERE innings_id = %s FOR UPDATE", (innings_id,))
        irow = cursor.fetchone()
        if not irow:
            raise ValueError("Innings #{} not found.".format(innings_id))
        match_id, inn_status = irow
        _check_match_auth(cursor, current_user, match_id)

        cursor.execute(
            "SELECT delivery_id, delivery_number FROM Deliveries "
            "WHERE innings_id = %s ORDER BY delivery_number DESC LIMIT 1 FOR UPDATE",
            (innings_id,),
        )
        row = cursor.fetchone()
        if not row:
            raise ValueError("No deliveries found to undo for this innings.")
        delivery_id, del_num = row
        cursor.execute("DELETE FROM Deliveries WHERE delivery_id = %s", (delivery_id,))

        cursor.execute("SELECT COUNT(*) FROM Deliveries WHERE innings_id = %s", (innings_id,))
        remaining = int(cursor.fetchone()[0] or 0)
        new_st = "not_started" if remaining == 0 else "in_progress"
        if inn_status == "completed" or remaining == 0:
            cursor.execute("UPDATE Innings SET status = %s WHERE innings_id = %s", (new_st, innings_id))

        _reconcile_innings(cursor, innings_id)
        record_audit_event(
            cursor, "Innings", innings_id, "undo_delivery",
            actor_user_id=(current_user or {}).get("user_id"),
            details="Undid delivery #{} (ID {})".format(del_num, delivery_id),
        )
        conn.commit()
        return del_num
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def update_delivery(
    delivery_id,
    batter_id,
    bowler_id,
    runs_off_bat=0,
    extras_type="none",
    extras_runs=0,
    secondary_extras_type="none",
    secondary_extras_runs=0,
    non_striker_id=None,
    is_boundary=None,
    dismissal_type=None,
    batter_out_id=None,
    fielder_id=None,
    commentary=None,
    current_user=None,
):
    """Authorized correction of any earlier recorded delivery with full chronological replay & reconciliation (Item 28)."""
    ensure_migrations_applied()
    did = int(delivery_id)
    batter_id = int(batter_id)
    bowler_id = int(bowler_id)
    non_striker_id = int(non_striker_id) if non_striker_id else None
    runs_off_bat = int(runs_off_bat or 0)
    extras_type = (extras_type or "none").strip().lower()
    extras_runs = int(extras_runs or 0)
    secondary_extras_type = (secondary_extras_type or "none").strip().lower()
    secondary_extras_runs = int(secondary_extras_runs or 0)

    if runs_off_bat < 0 or extras_runs < 0 or secondary_extras_runs < 0:
        raise ValueError("Runs and extras cannot be negative.")
    if extras_type == "none":
        extras_runs = 0
    elif extras_runs <= 0:
        raise ValueError("Extras runs must be greater than 0 when extras type is '{}'.".format(extras_type))
    if extras_type == "wide" and runs_off_bat > 0:
        raise ValueError("Runs off the bat cannot be scored on a wide delivery.")
    if extras_type in ("bye", "leg_bye") and runs_off_bat > 0:
        raise ValueError("Runs off the bat cannot be combined with bye or leg-bye extras.")
    if secondary_extras_type == "none":
        secondary_extras_runs = 0
    elif secondary_extras_runs <= 0 or extras_type != "no_ball":
        raise ValueError("Secondary extras require runs > 0 and can only combine with a No-Ball primary extra.")

    is_legal_ball = 0 if extras_type in ("wide", "no_ball") else 1
    if is_boundary is None:
        is_boundary = 1 if runs_off_bat in (4, 6) else 0
    else:
        is_boundary = 1 if is_boundary else 0
        if is_boundary and runs_off_bat not in (4, 6):
            raise ValueError("Boundary flag can only be set when Runs Off Bat is 4 or 6.")

    dism = (dismissal_type or "").strip().lower()
    if dism == "none":
        dism = ""
    if dism == "caught_and_bowled":
        dism = "caught"
        fielder_id = bowler_id

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT innings_id, delivery_number FROM Deliveries WHERE delivery_id = %s FOR UPDATE", (did,))
        drow = cursor.fetchone()
        if not drow:
            raise ValueError("Delivery #{} not found.".format(did))
        innings_id, del_num = int(drow[0]), int(drow[1])

        cursor.execute(
            "SELECT i.match_id, i.innings_number, i.batting_team_id, i.bowling_team_id, "
            "i.is_super_over, i.status, m.overs_per_innings, t.format, tr.max_overs_per_bowler "
            "FROM Innings i "
            "JOIN Matches m ON m.match_id = i.match_id "
            "JOIN Seasons s ON s.season_id = m.season_id "
            "JOIN Tournaments t ON t.tournament_id = s.tournament_id "
            "LEFT JOIN TournamentRules tr ON tr.tournament_id = t.tournament_id "
            "WHERE i.innings_id = %s FOR UPDATE",
            (innings_id,),
        )
        irow = cursor.fetchone()
        if not irow:
            raise ValueError("Parent innings #{} not found.".format(innings_id))
        match_id, inn_no, batting_team_id, bowling_team_id, is_super_over, inn_status, match_overs, fmt, rule_max_bowler = irow
        _check_match_auth(cursor, current_user, match_id)

        if dism:
            out_pid = int(batter_out_id) if batter_out_id else batter_id
            fld_pid = int(fielder_id) if fielder_id else None
            if dism in FIELDER_REQUIRED_DISMISSALS and fld_pid is None:
                raise ValueError("A fielder is required for '{}' dismissal.".format(dism))
            if dism not in FIELDER_REQUIRED_DISMISSALS:
                fld_pid = None
            if dism not in NON_STRIKER_ALLOWED_DISMISSALS and out_pid != batter_id:
                raise ValueError("For '{}', the dismissed batter must be the striker.".format(dism))
            if dism == "run_out" and out_pid not in (batter_id, non_striker_id):
                raise ValueError("For run-out, the dismissed batter must be either the striker or the non-striker.")
        else:
            out_pid = None
            fld_pid = None

        # 1. Update core fields on this delivery first (keep current over/ball temporarily; sequence replay fixes all)
        cursor.execute(
            "UPDATE Deliveries SET batter_id=%s, non_striker_id=%s, bowler_id=%s, runs_off_bat=%s, "
            "extras_type=%s, extras_runs=%s, secondary_extras_type=%s, secondary_extras_runs=%s, "
            "is_legal_ball=%s, is_boundary=%s, commentary=%s WHERE delivery_id=%s",
            (
                batter_id, non_striker_id, bowler_id, runs_off_bat,
                extras_type, extras_runs, secondary_extras_type, secondary_extras_runs,
                is_legal_ball, is_boundary, (commentary or "").strip() or None, did,
            ),
        )

        # 2. Replay chronological sequence across all deliveries in the innings to recompute
        #    (over_number, ball_number, is_free_hit) and verify cricket invariants end-to-end!
        max_overs = effective_overs_limit(fmt, match_overs, bool(is_super_over))
        cursor.execute(
            "SELECT COUNT(*) FROM Lineups WHERE match_id = %s AND team_id = %s AND is_playing_xi = 1",
            (match_id, bowling_team_id),
        )
        bowling_xi_size = int(cursor.fetchone()[0] or 0)
        quota_overs = (
            (int(rule_max_bowler) if rule_max_bowler else max(1, math.ceil(max_overs / 5.0)))
            if (max_overs is not None and max_overs >= 5 and bowling_xi_size >= 5)
            else None
        )

        # Temporarily remove existing wicket on target delivery before sequence check, then re-apply cleanly
        cursor.execute("DELETE FROM Wickets WHERE delivery_id = %s", (did,))

        cursor.execute(
            "SELECT d.delivery_id, d.delivery_number, d.batter_id, d.non_striker_id, d.bowler_id, "
            "d.extras_type, d.is_legal_ball, w.dismissal_type, w.batter_out_id "
            "FROM Deliveries d LEFT JOIN Wickets w ON w.delivery_id = d.delivery_id "
            "WHERE d.innings_id = %s ORDER BY d.delivery_number ASC",
            (innings_id,),
        )
        seq_rows = cursor.fetchall()

        legal_cnt = 0
        free_hit_flag = 0
        seen_dismissed = set()
        bowler_legal = {}
        over_bowlers = {}

        for s_did, s_dno, s_bat, s_ns, s_bowl, s_ext, s_legal, s_wdism, s_wout in seq_rows:
            ov_no = (legal_cnt // 6) + 1
            b_no = (legal_cnt % 6) + 1
            if max_overs is not None and ov_no > max_overs:
                raise ValueError(
                    "Editing delivery #{} causes delivery #{} to exceed the {} overs limit.".format(
                        del_num, s_dno, max_overs
                    )
                )
            if s_bat in seen_dismissed or (s_ns and s_ns in seen_dismissed):
                raise ValueError(
                    "Sequence conflict at delivery #{}: a batter appears after already being dismissed earlier in the innings.".format(s_dno)
                )

            if ov_no in over_bowlers and over_bowlers[ov_no] != s_bowl:
                raise ValueError(
                    "Sequence conflict in Over {}: multiple bowlers assigned inside the same incomplete over.".format(ov_no)
                )
            over_bowlers[ov_no] = s_bowl
            if b_no == 1 and ov_no > 1 and bowling_xi_size >= 2 and over_bowlers.get(ov_no - 1) == s_bowl:
                raise ValueError(
                    "Sequence conflict at Over {}: same bowler cannot bowl two consecutive overs.".format(ov_no)
                )

            cur_fh = free_hit_flag if fmt != "Test" else 0
            cursor.execute(
                "UPDATE Deliveries SET over_number=%s, ball_number=%s, is_free_hit=%s WHERE delivery_id=%s",
                (ov_no, b_no, cur_fh, s_did),
            )

            eff_dism = dism if int(s_did) == did else (s_wdism or "")
            eff_out = out_pid if int(s_did) == did else s_wout
            if eff_dism:
                if s_ext == "wide" and eff_dism in WIDE_BLOCKED_DISMISSALS:
                    raise ValueError("Delivery #{}: '{}' is not valid on a wide ball.".format(s_dno, eff_dism))
                if s_ext == "no_ball" and eff_dism in NO_BALL_BLOCKED_DISMISSALS:
                    raise ValueError("Delivery #{}: '{}' is not valid on a no-ball.".format(s_dno, eff_dism))
                if cur_fh and eff_dism in FREE_HIT_BLOCKED_DISMISSALS:
                    raise ValueError("Delivery #{}: '{}' is not valid on a Free Hit.".format(s_dno, eff_dism))
                if eff_dism != "retired_hurt":
                    if eff_out in seen_dismissed:
                        raise ValueError("Batter #{} is dismissed more than once in this innings.".format(eff_out))
                    seen_dismissed.add(eff_out)

            if s_legal:
                legal_cnt += 1
                bowler_legal[s_bowl] = bowler_legal.get(s_bowl, 0) + 1
                if quota_overs is not None and bowler_legal[s_bowl] > quota_overs * 6:
                    raise ValueError(
                        "Editing delivery #{} causes bowler to exceed the {}-over quota.".format(del_num, quota_overs)
                    )

            free_hit_flag = 1 if (s_ext == "no_ball" or (cur_fh and not s_legal)) else 0

        if dism:
            cursor.execute(
                "INSERT INTO Wickets (delivery_id, batter_out_id, fielder_id, dismissal_type) VALUES (%s, %s, %s, %s)",
                (did, out_pid, fld_pid, dism),
            )

        _reconcile_innings(cursor, innings_id)

        # Re-check natural completion state after edit
        cursor.execute("SELECT total_runs, wickets_lost, balls_played FROM Scorecards WHERE innings_id = %s", (innings_id,))
        sc_runs, sc_wkts, sc_balls = cursor.fetchone()
        cursor.execute(
            "SELECT COUNT(*) FROM Lineups WHERE match_id = %s AND team_id = %s AND is_playing_xi = 1",
            (match_id, batting_team_id),
        )
        bat_xi_cnt = int(cursor.fetchone()[0] or 11)
        max_wkts = 2 if is_super_over else max(1, min(10, bat_xi_cnt - 1))

        naturally_complete = (
            int(sc_wkts) >= max_wkts
            or (max_overs is not None and int(sc_balls) >= max_overs * 6)
        )
        if not naturally_complete and ((not is_super_over and fmt != "Test" and inn_no == 2) or (is_super_over and inn_no % 2 == 0)):
            cursor.execute(
                "SELECT sc.total_runs FROM Innings i JOIN Scorecards sc ON sc.innings_id = i.innings_id "
                "WHERE i.match_id = %s AND i.innings_number = %s LIMIT 1",
                (match_id, inn_no - 1),
            )
            prow = cursor.fetchone()
            if prow is not None and int(sc_runs) > int(prow[0]):
                naturally_complete = True

        if naturally_complete and inn_status in ("not_started", "in_progress"):
            cursor.execute("UPDATE Innings SET status = 'completed' WHERE innings_id = %s", (innings_id,))
        elif not naturally_complete and inn_status == "completed":
            cursor.execute("UPDATE Innings SET status = 'in_progress' WHERE innings_id = %s", (innings_id,))

        record_audit_event(
            cursor, "Deliveries", did, "update_delivery",
            actor_user_id=(current_user or {}).get("user_id"),
            details="Corrected delivery #{} in Innings #{}".format(del_num, innings_id),
        )
        conn.commit()
        return {"delivery_id": did, "delivery_number": del_num, "innings_id": innings_id}
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def convert_innings_scoring_mode(innings_id, target_mode, clear_conflicting_data=False, current_user=None, reason=None):
    """Explicit, audited conversion between 'live' and 'manual' scoring modes for an innings (Item 29)."""
    ensure_migrations_applied()
    iid = int(innings_id)
    mode = (target_mode or "").strip().lower()
    if mode not in ("live", "manual"):
        raise ValueError("Target scoring mode must be 'live' or 'manual'.")

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT match_id, scoring_mode, status FROM Innings WHERE innings_id = %s FOR UPDATE",
            (iid,),
        )
        row = cursor.fetchone()
        if not row:
            raise ValueError("Innings #{} not found.".format(iid))
        match_id, old_mode, cur_status = row
        _check_match_auth(cursor, current_user, match_id)

        cursor.execute("SELECT COUNT(*) FROM Deliveries WHERE innings_id = %s", (iid,))
        del_cnt = int(cursor.fetchone()[0] or 0)

        if mode == "manual":
            if del_cnt > 0 and not clear_conflicting_data:
                raise ValueError(
                    "Innings #{} has {} recorded live deliveries. Confirm 'Clear conflicting data' if you want to discard deliveries and switch to Manual Scorecard mode.".format(
                        iid, del_cnt
                    )
                )
            if del_cnt > 0 and clear_conflicting_data:
                cursor.execute("DELETE FROM Deliveries WHERE innings_id = %s", (iid,))
            cursor.execute("UPDATE Innings SET scoring_mode = 'manual' WHERE innings_id = %s", (iid,))
        else:
            # Converting manual -> live: remove manual-only InningsPlayerStats and reconcile cleanly from Deliveries
            cursor.execute("DELETE FROM InningsPlayerStats WHERE innings_id = %s AND source_mode = 'manual'", (iid,))
            new_st = "in_progress" if del_cnt > 0 else ("not_started" if cur_status == "completed" else cur_status)
            cursor.execute("UPDATE Innings SET scoring_mode = 'live', status = %s WHERE innings_id = %s", (new_st, iid))
            _reconcile_innings(cursor, iid)

        note_suffix = " · {}".format(str(reason).strip()) if reason else ""
        record_audit_event(
            cursor, "Innings", iid, "convert_scoring_mode",
            actor_user_id=(current_user or {}).get("user_id"),
            details="Converted scoring_mode from {} to {} (clear_conflicting={}){}".format(
                old_mode, mode, bool(clear_conflicting_data), note_suffix
            ),
        )
        conn.commit()
        return {"innings_id": iid, "old_mode": old_mode, "new_mode": mode}
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def complete_innings(innings_id, status="completed", current_user=None):
    """Mark an innings as completed, declared, or forfeited (declarations/forfeitures restricted to Test cricket)."""
    if status not in ("completed", "declared", "forfeited"):
        raise ValueError("Invalid innings completion status: {}".format(status))
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT i.match_id, t.format FROM Innings i "
            "JOIN Matches m ON m.match_id = i.match_id "
            "JOIN Seasons s ON s.season_id = m.season_id "
            "JOIN Tournaments t ON t.tournament_id = s.tournament_id "
            "WHERE i.innings_id = %s FOR UPDATE",
            (int(innings_id),),
        )
        row = cursor.fetchone()
        if not row:
            raise ValueError("Innings #{} not found.".format(innings_id))
        match_id, fmt = row
        _check_match_auth(cursor, current_user, match_id)
        if status in ("declared", "forfeited") and fmt != "Test":
            raise ValueError("Innings '{}' is only permitted in Test matches (current format: {}).".format(status, fmt))
        cursor.execute("UPDATE Innings SET status = %s WHERE innings_id = %s", (status, int(innings_id)))
        record_audit_event(
            cursor, "Innings", int(innings_id), "complete_innings",
            actor_user_id=(current_user or {}).get("user_id"),
            details="Marked innings {}".format(status),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def recalculate_season_standings(season_id, win_pts=None, tie_pts=None, draw_pts=None, nr_pts=None):
    """Recalculate Standings for a season from completed/abandoned Matches & Scorecards.

    - Reads TournamentRules when configured (defaults: win=2, tie=1, draw=1, nr=1).
    - Tracks wins, losses, ties, draws, and no_results accurately (Item 33).
    - Computes season NRR using aggregate runs and official all-out full-overs rules.
    - Assigns DENSE_RANK tied ranks overall (rank_position) AND per group (group_name, group_rank) (Items 33 & 44).
    """
    ensure_migrations_applied()
    season_id = int(season_id)
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT t.format, tr.win_points, tr.tie_points, tr.draw_points, tr.no_result_points "
            "FROM Seasons s JOIN Tournaments t ON t.tournament_id = s.tournament_id "
            "LEFT JOIN TournamentRules tr ON tr.tournament_id = t.tournament_id "
            "WHERE s.season_id = %s LIMIT 1",
            (season_id,),
        )
        smeta = cursor.fetchone() or {}
        fmt = smeta.get("format", "T20")
        w_pts = win_pts if win_pts is not None else int(smeta.get("win_points") if smeta.get("win_points") is not None else 2)
        t_pts = tie_pts if tie_pts is not None else int(smeta.get("tie_points") if smeta.get("tie_points") is not None else 1)
        d_pts = draw_pts if draw_pts is not None else int(smeta.get("draw_points") if smeta.get("draw_points") is not None else 1)
        n_pts = nr_pts if nr_pts is not None else int(smeta.get("no_result_points") if smeta.get("no_result_points") is not None else 1)

        cursor.execute(
            "SELECT team_id, group_name FROM TeamRegistrations WHERE season_id = %s AND status = 'approved'",
            (season_id,),
        )
        reg_rows = cursor.fetchall()
        if not reg_rows:
            return 0

        team_groups = {r["team_id"]: r.get("group_name") for r in reg_rows}
        stats = {
            r["team_id"]: {
                "played": 0, "wins": 0, "losses": 0, "ties": 0, "draws": 0, "nr": 0,
                "runs_for": 0, "balls_for": 0, "runs_against": 0, "balls_against": 0,
            }
            for r in reg_rows
        }

        cursor.execute(
            "SELECT match_id, home_team_id, away_team_id, status, result_type, winner_team_id, result_summary "
            "FROM Matches WHERE season_id = %s AND status IN ('completed', 'abandoned')",
            (season_id,),
        )
        matches = cursor.fetchall()
        for m in matches:
            ht, at = m["home_team_id"], m["away_team_id"]
            if ht not in stats or at not in stats:
                continue
            stats[ht]["played"] += 1
            stats[at]["played"] += 1

            rt = (m.get("result_type") or "").lower()
            if m["status"] == "abandoned" or rt in ("abandoned", "no_result"):
                stats[ht]["nr"] += 1
                stats[at]["nr"] += 1
            elif m["winner_team_id"] == ht:
                stats[ht]["wins"] += 1
                stats[at]["losses"] += 1
            elif m["winner_team_id"] == at:
                stats[at]["wins"] += 1
                stats[ht]["losses"] += 1
            else:
                summary = (m.get("result_summary") or "").lower()
                if rt == "tie" or "tie" in summary:
                    stats[ht]["ties"] += 1
                    stats[at]["ties"] += 1
                elif rt == "draw" or "draw" in summary:
                    stats[ht]["draws"] += 1
                    stats[at]["draws"] += 1
                else:
                    stats[ht]["nr"] += 1
                    stats[at]["nr"] += 1

        # Aggregate runs & balls from regulation Scorecards for NRR
        # Official ICC NRR rule: if a team is bowled all out (10 wickets) in a limited-overs match,
        # they are charged the full overs quota (accounting for reduced overs via m.overs_per_innings) for NRR denominator.
        cursor.execute(
            "SELECT i.batting_team_id, i.bowling_team_id, sc.total_runs, sc.wickets_lost, sc.balls_played, "
            "m.overs_per_innings "
            "FROM Innings i "
            "JOIN Matches m ON m.match_id = i.match_id "
            "JOIN Scorecards sc ON sc.innings_id = i.innings_id "
            "WHERE m.season_id = %s AND m.status = 'completed' AND i.is_super_over = 0",
            (season_id,),
        )
        for r in cursor.fetchall():
            bt, bw = r["batting_team_id"], r["bowling_team_id"]
            runs = int(r["total_runs"] or 0)
            balls = int(r["balls_played"] or 0)
            wkts = int(r["wickets_lost"] or 0)
            max_ov = effective_overs_limit(fmt, r.get("overs_per_innings"), False)
            eff_balls = (max_ov * 6) if (max_ov is not None and wkts >= 10 and balls > 0) else balls

            if bt in stats:
                stats[bt]["runs_for"] += runs
                stats[bt]["balls_for"] += eff_balls
            if bw in stats:
                stats[bw]["runs_against"] += runs
                stats[bw]["balls_against"] += eff_balls

        ranked = []
        for tid, st in stats.items():
            pts = st["wins"] * w_pts + st["ties"] * t_pts + st["draws"] * d_pts + st["nr"] * n_pts
            rf_rate = (st["runs_for"] / (st["balls_for"] / 6.0)) if st["balls_for"] > 0 else 0.0
            ra_rate = (st["runs_against"] / (st["balls_against"] / 6.0)) if st["balls_against"] > 0 else 0.0
            nrr = round(rf_rate - ra_rate, 3) if (st["balls_for"] > 0 or st["balls_against"] > 0) else None
            sort_key = (pts, nrr if nrr is not None else -999.0, st["wins"])
            ranked.append((tid, st, pts, nrr, sort_key))

        ranked.sort(key=lambda item: (item[4], -item[0]), reverse=True)

        # Assign DENSE_RANK for tied overall rank_position AND per-group group_rank
        overall_rank = 0
        prev_key = None
        group_state = {}  # gname -> [cur_rank, prev_key]

        # Remove stale standings rows for teams no longer approved in this season
        approved_csv = ",".join(str(int(t)) for t in team_groups.keys())
        cursor.execute(
            "DELETE FROM Standings WHERE season_id = %s AND team_id NOT IN ({})".format(approved_csv),
            (season_id,),
        )

        for tid, st, pts, nrr, skey in ranked:
            if skey != prev_key:
                overall_rank += 1
                prev_key = skey
            gname = team_groups.get(tid)
            grank = None
            if gname:
                g_cur, g_prev = group_state.get(gname, (0, None))
                if skey != g_prev:
                    g_cur += 1
                group_state[gname] = (g_cur, skey)
                grank = g_cur

            cursor.execute(
                "INSERT INTO Standings "
                "(season_id, team_id, group_name, matches_played, wins, losses, ties, draws, no_results, points, net_run_rate, rank_position, group_rank) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON DUPLICATE KEY UPDATE "
                "group_name = VALUES(group_name), matches_played = VALUES(matches_played), "
                "wins = VALUES(wins), losses = VALUES(losses), ties = VALUES(ties), draws = VALUES(draws), "
                "no_results = VALUES(no_results), points = VALUES(points), "
                "net_run_rate = VALUES(net_run_rate), rank_position = VALUES(rank_position), group_rank = VALUES(group_rank)",
                (season_id, tid, gname, st["played"], st["wins"], st["losses"], st["ties"], st["draws"], st["nr"], pts, nrr, overall_rank, grank),
            )
        conn.commit()
        return len(ranked)
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()
