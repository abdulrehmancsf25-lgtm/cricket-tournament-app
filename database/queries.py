"""Data access layer for MySQL lookups, contextual dropdowns, record browsing, and full CRUD.

Every database call opens a connection via ``database.connection.get_connection()``
to the user's already-existing ``crickettournament`` MySQL database. It NEVER
drops, truncates, or recreates tables or records.

Provides:
- Global and context-aware dropdown lookup helpers (``fetch_*``)
- Record browsing & loading for edit mode (``list_records``, ``get_record``)
- Parameterized ``insert_record`` and ``update_record`` with Create / Update / Unchanged feedback
- Batch inserts for Players and Playing XI (``insert_players_batch``, ``insert_lineups_batch``)
- Official match assignment authorization checks (``check_official_match_access``)
"""

import datetime
import re
from decimal import Decimal

from database.auth import hash_password
from database.connection import get_connection
from database.migrations import ensure_migrations_applied, record_audit_event
from database.scoring_service import _reconcile_innings, balls_to_overs, overs_to_balls

_SAMPLE_COUNTRIES = [
    "Pakistan", "India", "Australia", "England", "South Africa",
    "New Zealand", "Sri Lanka", "Bangladesh", "Afghanistan",
    "Zimbabwe", "Ireland", "West Indies",
]
_SAMPLE_ROLES = ["admin", "organiser", "official", "viewer"]


_PERSON_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z\s'.-]*$")
_USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,40}$")
_EMAIL_RE = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+"
    r"@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*"
    r"\.[A-Za-z]{2,}$"
)
_PHONE_RE = re.compile(r"^\+?[\d(][0-9\-\s()]{5,24}$")
_DATE_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_HM_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?$")
_STRICT_UINT_RE = re.compile(r"^\d+$")
_STRICT_NUM_RE = re.compile(r"^-?(?:\d+\.?\d*|\.\d+)$")

_INDIVIDUAL_AWARD_TYPES = {
    "player of the match", "man of the match",
    "player of the series", "man of the series",
    "best batsman", "best bowler", "best fielder", "emerging player",
}
_TEAM_AWARD_TYPES = {"tournament champions", "runners-up"}


def _assert_person_name(value, label="Full Name", required=True):
    text = _clean_str(value)
    if not text:
        if required:
            raise ValueError("{} is required.".format(label))
        return None
    if any(ch.isdigit() for ch in text) or not _PERSON_NAME_RE.match(text) or sum(ch.isalpha() for ch in text) < 2:
        raise ValueError('{} must be a valid name using letters only (numeric values are not allowed).'.format(label))
    return text


def _assert_entity_name(value, label="Name", required=True, max_len=None):
    text = _clean_str(value)
    if not text:
        if required:
            raise ValueError("{} is required.".format(label))
        return None
    if not any(ch.isalpha() for ch in text):
        if any(ch.isdigit() for ch in text):
            raise ValueError('{} cannot be a purely numeric value (entered: "{}"). Include letters in the name.'.format(label, text))
        raise ValueError('{} must contain alphabetic letters (entered: "{}").'.format(label, text))
    if max_len is not None and len(text) > max_len:
        raise ValueError("{} must not exceed {} characters.".format(label, max_len))
    return text


def _assert_username(value, label="Username"):
    text = _clean_str(value)
    if not text:
        raise ValueError("{} is required.".format(label))
    if not any(ch.isalpha() for ch in text):
        raise ValueError('{} cannot be purely numeric (entered: "{}"). Include at least one letter.'.format(label, text))
    if not _USERNAME_RE.match(text):
        raise ValueError('{} must be 3–40 characters using only letters, digits, ".", "_", or "-".'.format(label))
    return text


def _assert_email(value, label="Email", required=True):
    text = _clean_str(value)
    if not text:
        if required:
            raise ValueError("{} is required.".format(label))
        return None
    local_part = text.split("@", 1)[0] if "@" in text else ""
    if not _EMAIL_RE.match(text) or ".." in text or local_part.startswith(".") or local_part.endswith("."):
        raise ValueError("{} must be a valid email address (e.g. name@domain.com).".format(label))
    return text


def _assert_phone(value, label="Phone", required=True):
    text = _clean_str(value)
    if not text:
        if required:
            raise ValueError("{} is required.".format(label))
        return None
    digits = [ch for ch in text if ch.isdigit()]
    if (
        not _PHONE_RE.match(text)
        or len(digits) < 7
        or len(digits) > 15
        or text.count("(") != text.count(")")
        or all(d == "0" for d in digits)
    ):
        raise ValueError("{} must be a valid phone number (7–15 digits, no letters, e.g. +92 300 1234567).".format(label))
    return text


def _assert_iso_date(value, label="Date", required=False, no_future=False):
    text = _clean_str(value)
    if not text:
        if required:
            raise ValueError("{} is required.".format(label))
        return None
    if not _DATE_ISO_RE.match(text):
        raise ValueError("{} must be a valid date in YYYY-MM-DD format.".format(label))
    try:
        parsed = datetime.date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError("{} must be a valid calendar date (YYYY-MM-DD).".format(label)) from exc
    if parsed.year < 1900 or parsed.year > 2100:
        raise ValueError("{} must have a realistic year between 1900 and 2100.".format(label))
    if no_future:
        today = datetime.date.today()
        if parsed > today:
            raise ValueError("{} cannot be later than today ({}).".format(label, today.isoformat()))
    return text


def _assert_non_future_dob(value, label="Date of Birth", required=False):
    return _assert_iso_date(value, label=label, required=required, no_future=True)


def _assert_date_order(start_d, end_d, start_lbl="Start Date", end_lbl="End Date"):
    if start_d and end_d and str(end_d) < str(start_d):
        raise ValueError("{} must be on or after {}.".format(end_lbl, start_lbl))


def _assert_age_experience(dob_str, exp_years, label="Experience (years)"):
    if not dob_str or exp_years is None:
        return
    try:
        dob = datetime.date.fromisoformat(str(dob_str))
    except ValueError:
        return
    today = datetime.date.today()
    age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    if int(exp_years) > age:
        raise ValueError("{} ({}) cannot exceed age ({} years based on Date of Birth).".format(label, exp_years, age))


def _assert_strict_int(value, label, lo=None, hi=None, required=False, default=None):
    if value in (None, "") or (isinstance(value, str) and not value.strip()):
        if required:
            raise ValueError("{} is required.".format(label))
        return default
    if isinstance(value, bool):
        raise ValueError("{} must be a valid whole number.".format(label))
    text = str(value).strip()
    if not _STRICT_UINT_RE.match(text):
        raise ValueError('{} must be a valid whole number using digits only (entered: "{}").'.format(label, text))
    num = int(text)
    if lo is not None and num < lo:
        raise ValueError("{} must be at least {} (entered: {}).".format(label, lo, num))
    if hi is not None and num > hi:
        raise ValueError("{} must not exceed {} (entered: {}).".format(label, hi, num))
    return num


def _assert_non_negative_decimal(value, label, required=False):
    if value in (None, "") or (isinstance(value, str) and not value.strip()):
        if required:
            raise ValueError("{} is required.".format(label))
        return None
    if isinstance(value, bool):
        raise ValueError("{} must be a valid numeric value.".format(label))
    text = str(value).strip()
    if not _STRICT_NUM_RE.match(text):
        raise ValueError('{} must be a valid numeric value (entered: "{}").'.format(label, text))
    num = float(text)
    if num < 0:
        raise ValueError("{} cannot be negative (entered: {}).".format(label, value))
    return round(num, 2)


def _to_int(v):
    if v in (None, "") or isinstance(v, bool):
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _to_float(v):
    if v in (None, "") or isinstance(v, bool):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _clean_str(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _clean_num(value, default=None):
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    return value


def _clean_bool(value):
    return 1 if value else 0


def _iso_date(val):
    if val is None:
        return ""
    if isinstance(val, datetime.datetime):
        return val.date().isoformat()
    if isinstance(val, datetime.date):
        return val.isoformat()
    return str(val)[:10]


def _iso_time(val):
    if val is None:
        return ""
    if isinstance(val, datetime.datetime):
        return val.strftime("%H:%M")
    return str(val)[11:16] if len(str(val)) >= 16 else ""


def _num_out(val):
    if val is None:
        return None
    if isinstance(val, Decimal):
        return float(val) if val % 1 != 0 else int(val)
    return val


def _query_options(sql, fallback_values=None, params=None):
    """Run a two-column (value, label) query against MySQL."""
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor()
        if params is not None:
            cursor.execute(sql, params)
        else:
            cursor.execute(sql)
        rows = cursor.fetchall()
        cursor.close()
        return [{"label": str(label), "value": row_id} for row_id, label in rows]
    except Exception:
        return []
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _query_distinct_values(sql):
    """Run a single-column DISTINCT query and return [{label, value}, ...]."""
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(sql)
        rows = [r[0] for r in cursor.fetchall() if r[0] is not None and str(r[0]).strip()]
        cursor.close()
        return [{"label": str(v), "value": v} for v in rows]
    except Exception:
        return []
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Standard & Contextual Lookup Functions
# ---------------------------------------------------------------------------

def fetch_countries():
    db_vals = _query_distinct_values(
        "SELECT DISTINCT country FROM Venues WHERE country IS NOT NULL ORDER BY country"
    )
    seen = {d["value"] for d in db_vals}
    for name in _SAMPLE_COUNTRIES:
        if name not in seen:
            db_vals.append({"label": name, "value": name})
    return db_vals


def fetch_venues():
    return _query_options(
        "SELECT venue_id, CONCAT(venue_name, COALESCE(CONCAT(', ', city), '')) AS label "
        "FROM Venues ORDER BY venue_name"
    )


def fetch_tournaments():
    return _query_options(
        "SELECT tournament_id, CONCAT(tournament_name, ' (', format, ')') AS label "
        "FROM Tournaments ORDER BY tournament_id ASC"
    )


def fetch_seasons(tournament_id=None):
    tid = _to_int(tournament_id)
    return _query_options(
        "SELECT s.season_id, CONCAT(t.tournament_name, ' - ', s.season_label, ' [', t.format, ']') AS label "
        "FROM Seasons s JOIN Tournaments t ON t.tournament_id = s.tournament_id "
        "WHERE (%s IS NULL OR s.tournament_id = %s) "
        "ORDER BY s.start_date DESC, s.season_id DESC",
        params=(tid, tid),
    )


def fetch_season_meta(season_id):
    """Return tournament format and date window for a season."""
    sid = _to_int(season_id)
    if not sid:
        return None
    conn = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT s.season_id, s.season_label, s.start_date, s.end_date, s.status, "
            "t.tournament_id, t.tournament_name, t.format "
            "FROM Seasons s JOIN Tournaments t ON t.tournament_id = s.tournament_id "
            "WHERE s.season_id = %s LIMIT 1",
            (sid,),
        )
        row = cur.fetchone()
        cur.close()
        return row
    except Exception:
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def fetch_teams():
    return _query_options(
        "SELECT team_id, CONCAT(team_name, ' (', category, ')') AS label "
        "FROM Teams WHERE is_active = 1 ORDER BY team_name"
    )


def fetch_all_teams():
    return _query_options(
        "SELECT team_id, team_name AS label FROM Teams ORDER BY team_name"
    )


def fetch_approved_teams_for_season(season_id, exclude_team_id=None):
    """Return teams with an approved TeamRegistration in ``season_id``."""
    sid = _to_int(season_id)
    excl = _to_int(exclude_team_id)
    if not sid:
        return fetch_teams()
    return _query_options(
        "SELECT t.team_id, CONCAT(t.team_name, ' (', t.category, ')') AS label "
        "FROM TeamRegistrations r "
        "JOIN Teams t ON t.team_id = r.team_id "
        "WHERE r.season_id = %s AND r.status = 'approved' AND t.is_active = 1 "
        "  AND (%s IS NULL OR t.team_id <> %s) "
        "ORDER BY t.team_name",
        params=(sid, excl, excl),
    )


def fetch_players():
    return _query_options(
        "SELECT player_id, full_name FROM Players ORDER BY full_name"
    )


def fetch_active_players():
    return _query_options(
        "SELECT player_id, full_name FROM Players WHERE is_active = 1 ORDER BY full_name"
    )


def fetch_officials():
    return _query_options(
        "SELECT user_id, CONCAT(username, ' (', role, ')') AS label "
        "FROM Users WHERE role = 'official' AND is_active = 1 ORDER BY username"
    )


def fetch_matches(tournament_id=None, season_id=None):
    tid = _to_int(tournament_id)
    sid = _to_int(season_id)
    return _query_options(
        "SELECT m.match_id, "
        "CONCAT('#', m.match_id, ' · ', t1.team_name, ' vs ', t2.team_name, "
        "' (', DATE_FORMAT(m.match_date, '%d %b %Y'), ' · ', UPPER(m.status), ')') AS label "
        "FROM Matches m "
        "JOIN Seasons s ON s.season_id = m.season_id "
        "JOIN Teams t1 ON t1.team_id = m.home_team_id "
        "JOIN Teams t2 ON t2.team_id = m.away_team_id "
        "WHERE (%s IS NULL OR s.tournament_id = %s) "
        "  AND (%s IS NULL OR m.season_id = %s) "
        "ORDER BY m.match_date DESC, m.match_id DESC",
        params=(tid, tid, sid, sid),
    )


def fetch_match_teams(match_id):
    """Return ONLY the 2 participating teams for ``match_id``."""
    mid = _to_int(match_id)
    if not mid:
        return []
    return _query_options(
        "SELECT t.team_id, CONCAT(t.team_name, ' (', IF(t.team_id = m.home_team_id, 'Home', 'Away'), ')') AS label "
        "FROM Matches m "
        "JOIN Teams t ON t.team_id IN (m.home_team_id, m.away_team_id) "
        "WHERE m.match_id = %s "
        "ORDER BY IF(t.team_id = m.home_team_id, 0, 1)",
        params=(mid,),
    )


def fetch_eligible_players_for_match_team(match_id, team_id, include_player_id=None):
    """Return active players contracted to ``team_id`` on ``match_id``'s date, marking XI status."""
    mid = _to_int(match_id)
    tid = _to_int(team_id)
    inc = _to_int(include_player_id)
    if not mid or not tid:
        return []
    conn = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT DATE(match_date) AS mdate FROM Matches WHERE match_id = %s LIMIT 1", (mid,))
        mrow = cur.fetchone()
        if not mrow:
            cur.close()
            return []
        mdate = mrow["mdate"]

        cur.execute(
            "SELECT DISTINCT p.player_id, p.full_name, p.playing_role, pc.jersey_number, "
            "l.batting_order, l.is_playing_xi, l.is_captain, l.is_wicket_keeper, "
            "EXISTS(SELECT 1 FROM Penalties pen "
            "       WHERE pen.player_id = p.player_id "
            "         AND pen.penalty_type IN ('suspend','ban') "
            "         AND pen.status IN ('pending','served') "
            "         AND (pen.suspension_end_date IS NULL OR pen.suspension_end_date >= %s) "
            "         AND pen.penalty_date <= %s AND pen.match_id <> %s) AS is_suspended "
            "FROM PlayerContracts pc "
            "JOIN Players p ON p.player_id = pc.player_id "
            "LEFT JOIN Lineups l ON l.match_id = %s AND l.team_id = %s AND l.player_id = p.player_id "
            "WHERE pc.team_id = %s "
            "  AND pc.start_date <= %s "
            "  AND (pc.end_date IS NULL OR pc.end_date >= %s) "
            "  AND (p.is_active = 1 OR p.player_id = %s) "
            "ORDER BY COALESCE(l.batting_order, 99), p.full_name",
            (mdate, mdate, mid, mid, tid, tid, mdate, mdate, inc or -1),
        )
        rows = cur.fetchall()
        cur.close()
        opts = []
        for r in rows:
            tags = []
            if r.get("jersey_number"):
                tags.append("#{}".format(r["jersey_number"]))
            if r.get("playing_role"):
                tags.append(r["playing_role"])
            if r.get("batting_order"):
                tags.append("In XI: #{}".format(r["batting_order"]))
            if r.get("is_captain"):
                tags.append("C")
            if r.get("is_wicket_keeper"):
                tags.append("WK")
            if r.get("is_suspended"):
                tags.append("SUSPENDED")
            suffix = " ({})".format(" · ".join(tags)) if tags else ""
            opts.append({"label": "{}{}".format(r["full_name"], suffix), "value": r["player_id"]})
        return opts
    except Exception:
        return []
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def fetch_match_lineup_players(match_id, team_id=None):
    """Return players appearing in ``Lineups`` for ``match_id`` (optionally filtered by ``team_id``)."""
    mid = _to_int(match_id)
    tid = _to_int(team_id)
    if not mid:
        return []
    return _query_options(
        "SELECT l.player_id, CONCAT(p.full_name, ' — ', t.team_name, "
        "COALESCE(CONCAT(' (#', l.batting_order, ')'), '')) AS label "
        "FROM Lineups l "
        "JOIN Players p ON p.player_id = l.player_id "
        "JOIN Teams t ON t.team_id = l.team_id "
        "WHERE l.match_id = %s AND (%s IS NULL OR l.team_id = %s) "
        "ORDER BY t.team_name, COALESCE(l.batting_order, 99), p.full_name",
        params=(mid, tid, tid),
    )


def fetch_innings(tournament_id=None, season_id=None, match_id=None):
    """Innings dropdown options joined with Matches, Scorecards, and Teams."""
    tid = _to_int(tournament_id)
    sid = _to_int(season_id)
    mid_filter = _to_int(match_id)

    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT i.innings_id, i.match_id, i.innings_number, t.team_name, i.status, "
            "COALESCE(sc.total_runs, 0), COALESCE(sc.wickets_lost, 0), COALESCE(sc.balls_played, 0) "
            "FROM Innings i "
            "JOIN Matches m ON m.match_id = i.match_id "
            "JOIN Seasons s ON s.season_id = m.season_id "
            "JOIN Teams t ON t.team_id = i.batting_team_id "
            "LEFT JOIN Scorecards sc ON sc.innings_id = i.innings_id "
            "WHERE (%s IS NULL OR s.tournament_id = %s) "
            "  AND (%s IS NULL OR m.season_id = %s) "
            "  AND (%s IS NULL OR i.match_id = %s) "
            "ORDER BY i.innings_id DESC",
            (tid, tid, sid, sid, mid_filter, mid_filter),
        )
        rows = cursor.fetchall()
        cursor.close()
        return [
            {
                "label": "Match #{} · Inn {} - {} ({}/{} in {} ov) [{}]".format(
                    mid, inn_no, tname, runs, wkts, balls_to_overs(balls), status
                ),
                "value": inn_id,
            }
            for inn_id, mid, inn_no, tname, status, runs, wkts, balls in rows
        ]
    except Exception:
        return []
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def fetch_innings_players(innings_id, side="batting"):
    """Return eligible Playing XI players from the batting or bowling lineup for ``innings_id``."""
    iid = _to_int(innings_id)
    if not iid:
        return []
    team_col = "i.batting_team_id" if side == "batting" else "i.bowling_team_id"
    return _query_options(
        "SELECT l.player_id, CONCAT(p.full_name, COALESCE(CONCAT(' (#', l.batting_order, ')'), '')) AS label "
        "FROM Innings i "
        "JOIN Lineups l ON l.match_id = i.match_id AND l.team_id = " + team_col + " AND l.is_playing_xi = 1 "
        "JOIN Players p ON p.player_id = l.player_id "
        "WHERE i.innings_id = %s "
        "ORDER BY COALESCE(l.batting_order, 99), p.full_name",
        params=(iid,),
    )


def fetch_context_teams(tournament_id=None, season_id=None, match_id=None):
    """Context-aware team filter options for Analytics (Tournament -> Season -> Match -> Team)."""
    mid = _to_int(match_id)
    sid = _to_int(season_id)
    tid = _to_int(tournament_id)
    if mid:
        return fetch_match_teams(mid)
    if sid:
        return _query_options(
            "SELECT DISTINCT tm.team_id, tm.team_name AS label "
            "FROM Teams tm "
            "LEFT JOIN TeamRegistrations tr ON tr.team_id = tm.team_id AND tr.season_id = %s "
            "LEFT JOIN Matches m ON m.season_id = %s AND tm.team_id IN (m.home_team_id, m.away_team_id) "
            "WHERE tr.registration_id IS NOT NULL OR m.match_id IS NOT NULL "
            "ORDER BY tm.team_name",
            params=(sid, sid),
        )
    if tid:
        return _query_options(
            "SELECT DISTINCT tm.team_id, tm.team_name AS label "
            "FROM Teams tm "
            "JOIN TeamRegistrations tr ON tr.team_id = tm.team_id "
            "JOIN Seasons s ON s.season_id = tr.season_id "
            "WHERE s.tournament_id = %s "
            "ORDER BY tm.team_name",
            params=(tid,),
        )
    return fetch_all_teams()


def fetch_context_players(tournament_id=None, season_id=None, match_id=None, team_id=None):
    """Context-aware player filter options for Analytics (Tournament -> Season -> Match -> Team -> Player)."""
    mid = _to_int(match_id)
    sid = _to_int(season_id)
    tid = _to_int(tournament_id)
    tmid = _to_int(team_id)
    if mid:
        return fetch_match_lineup_players(mid, team_id=tmid)
    if sid or tid or tmid:
        return _query_options(
            "SELECT DISTINCT p.player_id, p.full_name AS label "
            "FROM Players p "
            "LEFT JOIN Lineups l ON l.player_id = p.player_id "
            "LEFT JOIN Matches m ON m.match_id = l.match_id "
            "LEFT JOIN Seasons s ON s.season_id = m.season_id "
            "LEFT JOIN PlayerContracts pc ON pc.player_id = p.player_id "
            "WHERE (%s IS NULL OR s.tournament_id = %s) "
            "  AND (%s IS NULL OR m.season_id = %s) "
            "  AND (%s IS NULL OR l.team_id = %s OR pc.team_id = %s) "
            "ORDER BY p.full_name",
            params=(tid, tid, sid, sid, tmid, tmid, tmid),
        )
    return fetch_players()


def fetch_season_players(season_id, match_id=None):
    """Return players who appeared in a lineup in ``season_id`` (and optionally ``match_id``)."""
    sid = _to_int(season_id)
    mid = _to_int(match_id)
    if mid:
        return fetch_match_lineup_players(mid)
    if not sid:
        return fetch_players()
    return _query_options(
        "SELECT DISTINCT p.player_id, p.full_name AS label "
        "FROM Lineups l "
        "JOIN Matches m ON m.match_id = l.match_id "
        "JOIN Players p ON p.player_id = l.player_id "
        "WHERE m.season_id = %s "
        "ORDER BY p.full_name",
        params=(sid,),
    )


def fetch_lineups_for_match(match_id):
    """Return detailed lineup readiness data for both teams of ``match_id`` (Item 06)."""
    mid = _to_int(match_id)
    if not mid:
        return None
    conn = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT m.match_id, m.match_date, m.status, m.home_team_id, m.away_team_id, "
            "th.team_name AS home_team, ta.team_name AS away_team, "
            "m.toss_winner_team_id, m.toss_decision, t.format "
            "FROM Matches m "
            "JOIN Teams th ON th.team_id = m.home_team_id "
            "JOIN Teams ta ON ta.team_id = m.away_team_id "
            "JOIN Seasons s ON s.season_id = m.season_id "
            "JOIN Tournaments t ON t.tournament_id = s.tournament_id "
            "WHERE m.match_id = %s LIMIT 1",
            (mid,),
        )
        match = cur.fetchone()
        if not match:
            cur.close()
            return None

        cur.execute(
            "SELECT l.lineup_id, l.team_id, l.player_id, l.is_playing_xi, l.batting_order, "
            "l.role_in_xi, l.is_captain, l.is_wicket_keeper, p.full_name, p.playing_role "
            "FROM Lineups l "
            "JOIN Players p ON p.player_id = l.player_id "
            "WHERE l.match_id = %s "
            "ORDER BY l.team_id, COALESCE(l.batting_order, 99), p.full_name",
            (mid,),
        )
        rows = cur.fetchall()
        cur.close()

        home_rows = [r for r in rows if r["team_id"] == match["home_team_id"]]
        away_rows = [r for r in rows if r["team_id"] == match["away_team_id"]]
        return {"match": match, "home": home_rows, "away": away_rows}
    except Exception:
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def fetch_roles():
    return [{"label": r, "value": r} for r in _SAMPLE_ROLES]


# ---------------------------------------------------------------------------
# Distinct filter options for Analytics screens
# ---------------------------------------------------------------------------

def fetch_distinct_cities():
    return _query_distinct_values(
        "SELECT DISTINCT city FROM Teams WHERE city IS NOT NULL "
        "UNION SELECT DISTINCT city FROM Venues WHERE city IS NOT NULL ORDER BY 1"
    )


def fetch_distinct_categories():
    return _query_distinct_values(
        "SELECT DISTINCT category FROM Teams WHERE category IS NOT NULL ORDER BY category"
    )


def fetch_distinct_groups():
    return _query_distinct_values(
        "SELECT DISTINCT group_name FROM TeamRegistrations WHERE group_name IS NOT NULL ORDER BY group_name"
    )


def fetch_distinct_nationalities():
    return _query_distinct_values(
        "SELECT DISTINCT nationality FROM Players WHERE nationality IS NOT NULL ORDER BY nationality"
    )


def fetch_distinct_playing_roles():
    return _query_distinct_values(
        "SELECT DISTINCT playing_role FROM Players WHERE playing_role IS NOT NULL ORDER BY playing_role"
    )


def fetch_distinct_batting_styles():
    return _query_distinct_values(
        "SELECT DISTINCT batting_style FROM Players WHERE batting_style IS NOT NULL ORDER BY batting_style"
    )


def fetch_distinct_bowling_styles():
    return _query_distinct_values(
        "SELECT DISTINCT bowling_style FROM Players WHERE bowling_style IS NOT NULL ORDER BY bowling_style"
    )


def fetch_distinct_pitch_types():
    return _query_distinct_values(
        "SELECT DISTINCT pitch_type FROM Venues WHERE pitch_type IS NOT NULL ORDER BY pitch_type"
    )


def fetch_distinct_stages():
    return _query_distinct_values(
        "SELECT DISTINCT stage FROM Matches WHERE stage IS NOT NULL ORDER BY stage"
    )


def fetch_distinct_awards():
    return _query_distinct_values(
        "SELECT DISTINCT award_name FROM Awards WHERE award_name IS NOT NULL ORDER BY award_name"
    )


# ---------------------------------------------------------------------------
# Official Match Authorization Check (Item 45)
# ---------------------------------------------------------------------------

def check_official_match_access(cursor, current_user, match_id):
    """Verify an official user is authorized to manage ``match_id``.

    Admin and organiser always pass. An official passes if:
    - They are explicitly assigned in ``MatchOfficials`` for this match, OR
    - No officials have been assigned to this match yet (allows managing new/unassigned matches).
    """
    if not current_user:
        raise PermissionError("Authentication is required.")
    role = current_user.get("role")
    if role in ("admin", "organiser"):
        return True
    if role != "official":
        raise PermissionError("Your role ({}) is not permitted to modify match records.".format(role))
    mid = _to_int(match_id)
    uid = _to_int(current_user.get("user_id"))
    if not mid or not uid:
        return True
    cursor.execute("SELECT user_id FROM MatchOfficials WHERE match_id = %s", (mid,))
    assigned = [r[0] for r in cursor.fetchall()]
    if assigned and uid not in assigned:
        raise PermissionError(
            "Access denied: Match #{} is assigned to other official(s). Ask an Admin or Organiser to assign you first.".format(mid)
        )
    return True


# ---------------------------------------------------------------------------
# Records Browser: list_records & get_record (Item 01)
# ---------------------------------------------------------------------------

def list_records(form_key, current_user=None):
    """Return searchable ``[{label, value}, ...]`` list of existing DB records for ``form_key``."""
    ensure_migrations_applied()
    queries_map = {
        "tournaments": (
            "SELECT tournament_id, CONCAT('#', tournament_id, ' · ', tournament_name, ' (', format, ' · ', status, ')') "
            "FROM Tournaments ORDER BY tournament_id DESC"
        ),
        "seasons": (
            "SELECT s.season_id, CONCAT('#', s.season_id, ' · ', t.tournament_name, ' - ', s.season_label, ' [', s.status, ']') "
            "FROM Seasons s JOIN Tournaments t ON t.tournament_id = s.tournament_id ORDER BY s.season_id DESC"
        ),
        "venues": (
            "SELECT venue_id, CONCAT('#', venue_id, ' · ', venue_name, COALESCE(CONCAT(', ', city), '')) "
            "FROM Venues ORDER BY venue_id DESC"
        ),
        "teams": (
            "SELECT team_id, CONCAT('#', team_id, ' · ', team_name, ' (', category, IF(is_active=1, '', ' · Inactive'), ')') "
            "FROM Teams ORDER BY team_id DESC"
        ),
        "team-registrations": (
            "SELECT r.registration_id, CONCAT('#', r.registration_id, ' · ', tm.team_name, ' -> ', t.tournament_name, ' ', s.season_label, ' [', r.status, ']') "
            "FROM TeamRegistrations r "
            "JOIN Teams tm ON tm.team_id = r.team_id "
            "JOIN Seasons s ON s.season_id = r.season_id "
            "JOIN Tournaments t ON t.tournament_id = s.tournament_id "
            "ORDER BY r.registration_id DESC"
        ),
        "players": (
            "SELECT player_id, CONCAT('#', player_id, ' · ', full_name, COALESCE(CONCAT(' (', playing_role, ')'), '')) "
            "FROM Players ORDER BY player_id DESC"
        ),
        "coaches": (
            "SELECT c.coach_id, CONCAT('#', c.coach_id, ' · ', c.full_name, ' — ', t.team_name, ' (', c.coach_role, ')') "
            "FROM Coaches c JOIN Teams t ON t.team_id = c.team_id ORDER BY c.coach_id DESC"
        ),
        "contracts": (
            "SELECT pc.contract_id, CONCAT('#', pc.contract_id, ' · ', p.full_name, ' @ ', t.team_name, ' (from ', pc.start_date, ')') "
            "FROM PlayerContracts pc JOIN Players p ON p.player_id = pc.player_id JOIN Teams t ON t.team_id = pc.team_id "
            "ORDER BY pc.contract_id DESC"
        ),
        "matches": (
            "SELECT m.match_id, CONCAT('#', m.match_id, ' · ', t1.team_name, ' vs ', t2.team_name, ' (', DATE_FORMAT(m.match_date, '%d %b %Y %H:%i'), ' · ', m.status, ')') "
            "FROM Matches m JOIN Teams t1 ON t1.team_id = m.home_team_id JOIN Teams t2 ON t2.team_id = m.away_team_id "
            "ORDER BY m.match_id DESC"
        ),
        "officials": (
            "SELECT u.user_id, CONCAT('#', u.user_id, ' · ', COALESCE(u.full_name, u.username), "
            "' (', COALESCE(op.official_type, 'Official'), ' · ', u.email, ')') "
            "FROM Users u LEFT JOIN OfficialProfiles op ON op.user_id = u.user_id "
            "WHERE u.role = 'official' ORDER BY u.user_id DESC"
        ),
        "match-officials": (
            "SELECT mo.match_official_id, CONCAT('#', mo.match_official_id, ' · Match #', mo.match_id, ' — ', u.username, ' (', mo.official_role, ')') "
            "FROM MatchOfficials mo JOIN Users u ON u.user_id = mo.user_id ORDER BY mo.match_official_id DESC"
        ),
        "lineups": (
            "SELECT l.lineup_id, CONCAT('#', l.lineup_id, ' · Match #', l.match_id, ' · ', t.team_name, ' — ', "
            "IF(l.is_playing_xi=1, CONCAT('#', COALESCE(l.batting_order, '-'), ' '), '[RESERVE] '), p.full_name, "
            "IF(l.is_captain=1, ' [C]', ''), IF(l.is_wicket_keeper=1, ' [WK]', '')) "
            "FROM Lineups l JOIN Teams t ON t.team_id = l.team_id JOIN Players p ON p.player_id = l.player_id "
            "ORDER BY l.match_id DESC, l.team_id, l.is_playing_xi DESC, COALESCE(l.batting_order, 99)"
        ),
        "scorecards": (
            "SELECT i.innings_id, CONCAT('InnID #', i.innings_id, ' · Match #', i.match_id, ' Inn ', i.innings_number, ' — ', t.team_name, ' (', COALESCE(sc.total_runs,0), '/', COALESCE(sc.wickets_lost,0), ') [', i.status, ']') "
            "FROM Innings i JOIN Teams t ON t.team_id = i.batting_team_id LEFT JOIN Scorecards sc ON sc.innings_id = i.innings_id "
            "ORDER BY i.innings_id DESC"
        ),
        "batting": (
            "SELECT ips.innings_stat_id, CONCAT('#', ips.innings_stat_id, ' · Match #', i.match_id, ' Inn ', i.innings_number, ' — ', p.full_name, ' (', ips.runs_scored, ' off ', ips.balls_faced, ')') "
            "FROM InningsPlayerStats ips "
            "JOIN Innings i ON i.innings_id = ips.innings_id "
            "JOIN Players p ON p.player_id = ips.player_id "
            "WHERE ips.runs_scored > 0 OR ips.balls_faced > 0 OR ips.batting_position IS NOT NULL OR ips.dismissal_type IS NOT NULL "
            "ORDER BY ips.innings_stat_id DESC"
        ),
        "bowling": (
            "SELECT ips.innings_stat_id, CONCAT('#', ips.innings_stat_id, ' · Match #', i.match_id, ' Inn ', i.innings_number, ' — ', p.full_name, ' (', ips.wickets_taken, '/', ips.runs_conceded, ')') "
            "FROM InningsPlayerStats ips "
            "JOIN Innings i ON i.innings_id = ips.innings_id "
            "JOIN Players p ON p.player_id = ips.player_id "
            "WHERE ips.balls_bowled > 0 OR ips.runs_conceded > 0 OR ips.wickets_taken > 0 "
            "ORDER BY ips.innings_stat_id DESC"
        ),
        "awards": (
            "SELECT a.award_id, CONCAT('#', a.award_id, ' · ', a.award_name, ' — ', COALESCE(p.full_name, t.team_name), ' (', a.awarded_on, ')') "
            "FROM Awards a LEFT JOIN Players p ON p.player_id = a.player_id LEFT JOIN Teams t ON t.team_id = a.team_id "
            "ORDER BY a.award_id DESC"
        ),
        "penalties": (
            "SELECT pen.penalty_id, CONCAT('#', pen.penalty_id, ' · Match #', pen.match_id, ' — ', p.full_name, ' [', pen.penalty_type, ' · ', pen.status, ']') "
            "FROM Penalties pen JOIN Players p ON p.player_id = pen.player_id "
            "ORDER BY pen.penalty_id DESC"
        ),
        "users": (
            "SELECT user_id, CONCAT('#', user_id, ' · ', username, ' (', role, ' · ', IF(is_active=1,'Active','Inactive'), ')') "
            "FROM Users ORDER BY user_id ASC"
        ),
    }
    sql = queries_map.get(form_key)
    if not sql:
        return []
    return _query_options(sql)


def get_record(form_key, record_id):
    """Load an existing record by PK and return a dict matching the form's field IDs."""
    ensure_migrations_applied()
    rid = _to_int(record_id)
    if not rid:
        return None
    conn = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        if form_key == "tournaments":
            cur.execute("SELECT * FROM Tournaments WHERE tournament_id = %s", (rid,))
            r = cur.fetchone()
            if not r:
                return None
            st_map = {"planned": "Planned", "ongoing": "Ongoing", "completed": "Completed", "cancelled": "Cancelled"}
            return {
                "tournament_name": r["tournament_name"],
                "host_country": r.get("host_country"),
                "format": r["format"],
                "status": st_map.get(r["status"], "Planned"),
                "start_date": _iso_date(r["start_date"]),
                "end_date": _iso_date(r["end_date"]),
                "description": r.get("description") or "",
            }

        if form_key == "seasons":
            cur.execute("SELECT * FROM Seasons WHERE season_id = %s", (rid,))
            r = cur.fetchone()
            if not r:
                return None
            st_map = {"upcoming": "Upcoming", "ongoing": "Ongoing", "completed": "Completed", "cancelled": "Cancelled"}
            return {
                "tournament": r["tournament_id"],
                "season_name": r["season_label"],
                "start_date": _iso_date(r["start_date"]),
                "end_date": _iso_date(r["end_date"]),
                "status": st_map.get(r["status"], "Upcoming"),
            }

        if form_key == "venues":
            cur.execute("SELECT * FROM Venues WHERE venue_id = %s", (rid,))
            r = cur.fetchone()
            if not r:
                return None
            pitch_rev = {
                "dry": "Batting Friendly", "green": "Green Top", "balanced": "Balanced",
                "dusty": "Dusty", "artificial": "Artificial", "other": "Other",
            }
            return {
                "venue_name": r["venue_name"],
                "city": r.get("city") or "",
                "country": r.get("country"),
                "status": "Active" if r.get("is_active", 1) else "Inactive",
                "capacity": _num_out(r.get("capacity")),
                "pitch_type": pitch_rev.get(r.get("pitch_type"), r.get("pitch_type")),
                "description": r.get("description") or "",
            }

        if form_key == "teams":
            cur.execute("SELECT * FROM Teams WHERE team_id = %s", (rid,))
            r = cur.fetchone()
            if not r:
                return None
            return {
                "team_name": r["team_name"],
                "category": r["category"],
                "founded_year": _num_out(r.get("founded_year")),
                "city": r.get("city") or "",
                "home_venue": r.get("home_venue_id"),
                "status": "Active" if r.get("is_active", 1) else "Inactive",
                "description": r.get("description") or "",
            }

        if form_key == "team-registrations":
            cur.execute("SELECT * FROM TeamRegistrations WHERE registration_id = %s", (rid,))
            r = cur.fetchone()
            if not r:
                return None
            return {
                "season": r["season_id"],
                "team": r["team_id"],
                "registered_on": _iso_date(r["registered_on"]),
                "status": (r["status"] or "approved").title(),
                "group_name": r.get("group_name") or "",
            }

        if form_key == "players":
            cur.execute("SELECT * FROM Players WHERE player_id = %s", (rid,))
            r = cur.fetchone()
            if not r:
                return None
            cur.execute(
                "SELECT team_id, jersey_number FROM PlayerContracts WHERE player_id = %s "
                "ORDER BY start_date DESC LIMIT 1",
                (rid,),
            )
            c = cur.fetchone() or {}
            role_rev = {
                "batter": "Batsman", "bowler": "Bowler",
                "all-rounder": "All-Rounder", "wicket-keeper": "Wicket-Keeper",
            }
            bat_rev = {"Right-hand bat": "Right-Handed", "Left-hand bat": "Left-Handed"}
            return {
                "full_name": r["full_name"],
                "date_of_birth": _iso_date(r.get("date_of_birth")),
                "country": r.get("nationality"),
                "team": c.get("team_id"),
                "player_role": role_rev.get(r.get("playing_role"), r.get("playing_role")),
                "batting_style": bat_rev.get(r.get("batting_style"), "Right-Handed"),
                "bowling_style": r.get("bowling_style") or "N/A",
                "jersey_number": _num_out(c.get("jersey_number")),
                "is_overseas": bool(r.get("is_overseas", False)),
                "status": r.get("availability_status") or ("Active" if r.get("is_active", 1) else "Unavailable"),
            }

        if form_key == "coaches":
            cur.execute("SELECT * FROM Coaches WHERE coach_id = %s", (rid,))
            r = cur.fetchone()
            if not r:
                return None
            return {
                "full_name": r["full_name"],
                "coach_role": (r.get("coach_role") or "Head Coach").title(),
                "team": r["team_id"],
                "country": r.get("nationality"),
                "date_of_birth": _iso_date(r.get("date_of_birth")),
                "experience_years": _num_out(r.get("experience_years")),
                "email": r.get("email") or "",
                "phone": r.get("phone") or "",
                "status": "Active" if r.get("is_active", 1) else "Inactive",
            }

        if form_key == "contracts":
            cur.execute("SELECT * FROM PlayerContracts WHERE contract_id = %s", (rid,))
            r = cur.fetchone()
            if not r:
                return None
            return {
                "player": r["player_id"],
                "team": r["team_id"],
                "contract_type": r.get("contract_type") or "Seasonal",
                "status": r.get("status") or "Active",
                "jersey_number": _num_out(r.get("jersey_number")),
                "start_date": _iso_date(r["start_date"]),
                "end_date": _iso_date(r.get("end_date")),
                "contract_value": _num_out(r.get("salary")),
            }

        if form_key == "matches":
            cur.execute("SELECT * FROM Matches WHERE match_id = %s", (rid,))
            r = cur.fetchone()
            if not r:
                return None
            st_rev = {
                "scheduled": "Scheduled", "live": "Live", "completed": "Completed",
                "abandoned": "Abandoned", "postponed": "Postponed",
            }
            rt_rev = {
                "yet_to_play": "Yet to Play", "runs": "Runs", "wickets": "Wickets",
                "tie": "Tie", "draw": "Draw", "no_result": "No Result",
                "abandoned": "Abandoned", "super_over": "Super Over",
            }
            toss_rev = {"bat": "Bat", "field": "Bowl"}
            return {
                "season": r["season_id"],
                "match_type": r.get("stage") or "League",
                "match_no": r.get("match_no") or "",
                "venue": r["venue_id"],
                "match_date": _iso_date(r["match_date"]),
                "start_time": _iso_time(r["match_date"]),
                "team_1": r["home_team_id"],
                "team_2": r["away_team_id"],
                "overs_limit": _num_out(r.get("overs_per_innings")),
                "status": st_rev.get(r["status"], "Scheduled"),
                "result_type": rt_rev.get(r.get("result_type"), "Yet to Play"),
                "toss_winner": r.get("toss_winner_team_id"),
                "toss_decision": toss_rev.get(r.get("toss_decision")) if r.get("toss_winner_team_id") else None,
                "winner_team": r.get("winner_team_id"),
                "notes": r.get("notes") if r.get("notes") is not None else (r.get("result_summary") or ""),
            }

        if form_key == "officials":
            cur.execute(
                "SELECT u.*, op.official_type, op.nationality, op.date_of_birth, op.experience_years "
                "FROM Users u LEFT JOIN OfficialProfiles op ON op.user_id = u.user_id "
                "WHERE u.user_id = %s AND u.role = 'official'",
                (rid,),
            )
            r = cur.fetchone()
            if not r:
                return None
            return {
                "full_name": r.get("full_name") or r["username"],
                "official_type": r.get("official_type") or "Umpire",
                "country": r.get("nationality"),
                "date_of_birth": _iso_date(r.get("date_of_birth")),
                "experience_years": _num_out(r.get("experience_years")),
                "contact_email": r.get("email") or "",
                "contact_phone": r.get("phone") or "",
                "status": "Active" if r.get("is_active", 1) else "Inactive",
            }

        if form_key == "match-officials":
            cur.execute("SELECT * FROM MatchOfficials WHERE match_official_id = %s", (rid,))
            r = cur.fetchone()
            if not r:
                return None
            role_rev = {
                "umpire": "On-Field Umpire 1", "leg_umpire": "On-Field Umpire 2",
                "third_umpire": "TV Umpire", "match_referee": "Match Referee", "scorer": "Scorer",
            }
            return {
                "match": r["match_id"],
                "official": r["user_id"],
                "assigned_role": role_rev.get(r["official_role"], "On-Field Umpire 1"),
            }

        if form_key == "lineups":
            cur.execute("SELECT * FROM Lineups WHERE lineup_id = %s", (rid,))
            r = cur.fetchone()
            if not r:
                return None
            return {
                "match": r["match_id"],
                "team": r["team_id"],
                "player": r["player_id"],
                "is_playing_xi": bool(r.get("is_playing_xi", True)),
                "batting_order": _num_out(r.get("batting_order")),
                "player_role": r.get("role_in_xi") or "Top Order",
                "is_captain": bool(r.get("is_captain", False)),
                "is_wicket_keeper": bool(r.get("is_wicket_keeper", False)),
            }

        if form_key == "scorecards":
            cur.execute(
                "SELECT i.*, sc.total_runs, sc.wickets_lost, sc.balls_played, sc.extras "
                "FROM Innings i LEFT JOIN Scorecards sc ON sc.innings_id = i.innings_id "
                "WHERE i.innings_id = %s",
                (rid,),
            )
            r = cur.fetchone()
            if not r:
                return None
            st_rev = {
                "not_started": "Not Started", "in_progress": "In Progress",
                "completed": "Completed", "declared": "Declared", "forfeited": "Forfeited",
            }
            return {
                "match": r["match_id"],
                "innings_no": int(r["innings_number"]),
                "batting_team": r["batting_team_id"],
                "innings_status": st_rev.get(r["status"], "Not Started"),
                "total_runs": _num_out(r.get("total_runs") or 0),
                "wickets_lost": _num_out(r.get("wickets_lost") or 0),
                "overs_played": float(balls_to_overs(r.get("balls_played") or 0)),
                "extras": _num_out(r.get("extras") or 0),
            }

        if form_key == "batting":
            cur.execute("SELECT * FROM InningsPlayerStats WHERE innings_stat_id = %s", (rid,))
            r = cur.fetchone()
            if not r:
                return None
            dism_rev = {
                "not_out": "Not Out", "bowled": "Bowled", "caught": "Caught", "lbw": "LBW",
                "run_out": "Run Out", "stumped": "Stumped", "hit_wicket": "Hit Wicket",
                "caught_and_bowled": "Caught & Bowled", "retired_hurt": "Retired Hurt",
                "retired_out": "Retired Out", "obstructing_the_field": "Obstructing the Field",
                "timed_out": "Timed Out",
            }
            return {
                "scorecard": r["innings_id"],
                "player": r["player_id"],
                "batting_position": _num_out(r.get("batting_position") or 1),
                "runs_scored": _num_out(r.get("runs_scored") or 0),
                "balls_faced": _num_out(r.get("balls_faced") or 0),
                "fours": _num_out(r.get("fours") or 0),
                "sixes": _num_out(r.get("sixes") or 0),
                "dismissal_type": dism_rev.get(r.get("dismissal_type"), "Not Out"),
            }

        if form_key == "bowling":
            cur.execute("SELECT * FROM InningsPlayerStats WHERE innings_stat_id = %s", (rid,))
            r = cur.fetchone()
            if not r:
                return None
            return {
                "scorecard": r["innings_id"],
                "player": r["player_id"],
                "overs_bowled": float(balls_to_overs(r.get("balls_bowled") or 0)),
                "maidens": _num_out(r.get("maidens") or 0),
                "runs_conceded": _num_out(r.get("runs_conceded") or 0),
                "wickets": _num_out(r.get("wickets_taken") or 0),
                "wides": _num_out(r.get("wides") or 0),
                "no_balls": _num_out(r.get("no_balls") or 0),
            }

        if form_key == "awards":
            cur.execute("SELECT * FROM Awards WHERE award_id = %s", (rid,))
            r = cur.fetchone()
            if not r:
                return None
            return {
                "award_type": r["award_name"],
                "player": r.get("player_id"),
                "team": r.get("team_id"),
                "award_date": _iso_date(r["awarded_on"]),
                "match": r.get("match_id"),
                "season": r["season_id"],
                "description": r.get("description") or "",
            }

        if form_key == "penalties":
            cur.execute("SELECT * FROM Penalties WHERE penalty_id = %s", (rid,))
            r = cur.fetchone()
            if not r:
                return None
            pt_rev = {
                "warning": "Warning", "fine": "Fine", "run_penalty": "Run Penalty",
                "suspend": "Suspension", "ban": "Ban",
            }
            return {
                "penalty_type": pt_rev.get(r["penalty_type"], "Warning"),
                "player": r["player_id"],
                "team": r.get("team_id"),
                "match": r["match_id"],
                "penalty_date": _iso_date(r["penalty_date"]),
                "status": (r.get("status") or "pending").title(),
                "fine_amount": _num_out(r.get("fine_amount")),
                "currency": r.get("currency") or "PKR",
                "runs_penalized": _num_out(r.get("runs_penalized")),
                "run_penalty_innings": r.get("run_penalty_innings_id"),
                "suspension_matches": _num_out(r.get("suspension_matches")),
                "suspension_start_date": _iso_date(r.get("suspension_start_date")),
                "suspension_end_date": _iso_date(r.get("suspension_end_date")),
                "reason": r.get("reason") or "",
            }

        if form_key == "users":
            cur.execute("SELECT * FROM Users WHERE user_id = %s", (rid,))
            r = cur.fetchone()
            if not r:
                return None
            return {
                "full_name": r.get("full_name") or r["username"],
                "username": r["username"],
                "phone": r.get("phone") or "",
                "email": r["email"],
                "role": r["role"],
                "password": "",
                "confirm_password": "",
                "status": "Active" if r.get("is_active", 1) else "Inactive",
            }

        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# FK Resolution & Normalization Helpers
# ---------------------------------------------------------------------------

_FK_LOOKUP_SQL = {
    "venue": "SELECT venue_id FROM Venues WHERE CONCAT(venue_name, COALESCE(CONCAT(', ', city), '')) = %s OR venue_name = %s LIMIT 1",
    "tournament": "SELECT tournament_id FROM Tournaments WHERE tournament_name = %s OR CONCAT(tournament_name, ' (', format, ')') = %s LIMIT 1",
    "season": "SELECT s.season_id FROM Seasons s JOIN Tournaments t ON t.tournament_id = s.tournament_id WHERE CONCAT(t.tournament_name, ' - ', s.season_label) = %s OR CONCAT(t.tournament_name, ' - ', s.season_label, ' [', t.format, ']') = %s OR s.season_label = %s LIMIT 1",
    "team": "SELECT team_id FROM Teams WHERE CONCAT(team_name, ' (', category, ')') = %s OR team_name = %s LIMIT 1",
    "player": "SELECT player_id FROM Players WHERE full_name = %s LIMIT 1",
    "official": "SELECT user_id FROM Users WHERE CONCAT(username, ' (', role, ')') = %s OR username = %s LIMIT 1",
}


def _resolve_fk(cursor, kind, value, label):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    text = str(value).strip()
    if text.isdigit():
        return int(text)

    sql = _FK_LOOKUP_SQL.get(kind)
    if sql:
        param_count = sql.count("%s")
        cursor.execute(sql, tuple([text] * param_count))
        row = cursor.fetchone()
        if row:
            return row[0]

    raise ValueError('Selected {} "{}" was not found in the MySQL database.'.format(label, text))


def _resolve_venue_city(cursor, venue_id):
    if not venue_id:
        return None
    cursor.execute("SELECT city FROM Venues WHERE venue_id = %s LIMIT 1", (venue_id,))
    row = cursor.fetchone()
    return row[0] if row else None


def _sync_player_appearance_from_innings_stats(cursor, match_id, player_id):
    """Aggregate regulation InningsPlayerStats across ``match_id`` into ``PlayerAppearances`` (Item 40: exclude Super Over)."""
    cursor.execute(
        "SELECT lineup_id FROM Lineups WHERE match_id = %s AND player_id = %s LIMIT 1",
        (match_id, player_id),
    )
    lu = cursor.fetchone()
    if not lu:
        return
    lineup_id = lu[0]
    cursor.execute(
        "SELECT COALESCE(SUM(ips.runs_scored), 0), COALESCE(SUM(ips.balls_faced), 0), "
        "COALESCE(SUM(ips.fours), 0), COALESCE(SUM(ips.sixes), 0), "
        "COALESCE(SUM(ips.balls_bowled), 0), COALESCE(SUM(ips.runs_conceded), 0), "
        "COALESCE(SUM(ips.wickets_taken), 0) "
        "FROM InningsPlayerStats ips "
        "JOIN Innings i ON i.innings_id = ips.innings_id "
        "WHERE i.match_id = %s AND i.is_super_over = 0 AND ips.player_id = %s",
        (match_id, player_id),
    )
    runs, bf, fours, sixes, bb, rc, wkts = cursor.fetchone()
    cursor.execute(
        "INSERT INTO PlayerAppearances "
        "(lineup_id, runs_scored, balls_faced, fours, sixes, balls_bowled, runs_conceded, wickets_taken) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
        "ON DUPLICATE KEY UPDATE "
        "runs_scored = VALUES(runs_scored), balls_faced = VALUES(balls_faced), "
        "fours = VALUES(fours), sixes = VALUES(sixes), "
        "balls_bowled = VALUES(balls_bowled), runs_conceded = VALUES(runs_conceded), "
        "wickets_taken = VALUES(wickets_taken)",
        (lineup_id, int(runs), int(bf), int(fours), int(sixes), int(bb), int(rc), int(wkts)),
    )


def _check_manual_innings_consistency(cursor, innings_id):
    """Cross-validate manual batting, bowling, and completed innings totals (Item 29)."""
    cursor.execute(
        "SELECT i.status, sc.total_runs, sc.wickets_lost, sc.balls_played, sc.extras "
        "FROM Innings i LEFT JOIN Scorecards sc ON sc.innings_id = i.innings_id "
        "WHERE i.innings_id = %s LIMIT 1",
        (innings_id,),
    )
    row = cursor.fetchone()
    if not row:
        return
    inn_status, sc_runs, sc_wkts, sc_balls, sc_extras = row
    sc_runs = int(sc_runs or 0)
    sc_wkts = int(sc_wkts or 0)
    sc_balls = int(sc_balls or 0)
    sc_extras = int(sc_extras or 0)

    # Only enforce upper-bound ceiling when the manual innings summary has already been marked completed/declared
    if inn_status not in ("completed", "declared"):
        return

    cursor.execute(
        "SELECT COALESCE(SUM(runs_scored), 0), "
        "COALESCE(SUM(CASE WHEN dismissal_type IS NOT NULL AND dismissal_type NOT IN ('not_out','retired_hurt') THEN 1 ELSE 0 END), 0), "
        "COALESCE(SUM(balls_bowled), 0), COALESCE(SUM(wickets_taken), 0) "
        "FROM InningsPlayerStats WHERE innings_id = %s AND source_mode = 'manual'",
        (innings_id,),
    )
    sum_bat_runs, cnt_dismissed, sum_bowl_balls, sum_bowl_wkts = [int(x or 0) for x in cursor.fetchone()]

    if sc_runs > 0 or sc_balls > 0 or sc_wkts > 0:
        if sum_bat_runs + sc_extras > sc_runs:
            raise ValueError(
                "Manual batting runs ({}) + innings extras ({}) exceed the completed innings total ({}). "
                "Update the Innings Summary total first or mark the innings In Progress.".format(
                    sum_bat_runs, sc_extras, sc_runs
                )
            )
        if cnt_dismissed > sc_wkts:
            raise ValueError(
                "Dismissed batters count ({}) exceeds the completed innings wickets lost ({}).".format(
                    cnt_dismissed, sc_wkts
                )
            )
        if sum_bowl_wkts > sc_wkts:
            raise ValueError(
                "Manual bowler wickets ({}) exceed the completed innings wickets lost ({}).".format(
                    sum_bowl_wkts, sc_wkts
                )
            )
        if sc_balls > 0 and sum_bowl_balls > sc_balls:
            raise ValueError(
                "Manual balls bowled ({} ov) exceed the completed innings overs played ({} ov).".format(
                    balls_to_overs(sum_bowl_balls), balls_to_overs(sc_balls)
                )
            )


def _reconcile_penalty_innings(cursor, innings_id, delta_runs=0):
    """Synchronize active run_penalty rows with target innings Scorecard (Item 41)."""
    if not innings_id:
        return
    cursor.execute("SELECT COUNT(*) FROM Deliveries WHERE innings_id = %s", (innings_id,))
    if cursor.fetchone()[0] > 0:
        _reconcile_innings(cursor, innings_id)
    elif delta_runs != 0:
        cursor.execute(
            "UPDATE Scorecards SET total_runs = GREATEST(0, CAST(total_runs AS SIGNED) + %s), "
            "extras = GREATEST(0, CAST(extras AS SIGNED) + %s) WHERE innings_id = %s",
            (int(delta_runs), int(delta_runs), int(innings_id)),
        )


def _normalize_match_payload(cursor, v):
    status_map = {
        "Scheduled": "scheduled", "Live": "live", "Completed": "completed",
        "Cancelled": "abandoned", "Abandoned": "abandoned", "Postponed": "postponed",
    }
    rt_map = {
        "Yet to Play": "yet_to_play", "Runs": "runs", "Wickets": "wickets",
        "Tie": "tie", "Draw": "draw", "No Result": "no_result",
        "Abandoned": "abandoned", "Super Over": "super_over",
    }
    toss_map = {"Bat": "bat", "Bowl": "field", "Field": "field"}

    season_id = _resolve_fk(cursor, "season", v.get("season"), "Season")
    venue_id = _resolve_fk(cursor, "venue", v.get("venue"), "Venue")
    team_1 = _resolve_fk(cursor, "team", v.get("team_1"), "Team 1")
    team_2 = _resolve_fk(cursor, "team", v.get("team_2"), "Team 2")
    if not season_id:
        raise ValueError("Season is required.")
    if not venue_id:
        raise ValueError("Venue is required.")
    if not team_1 or not team_2:
        raise ValueError("Both Team 1 and Team 2 are required.")
    if team_1 == team_2:
        raise ValueError("Team 1 and Team 2 must be different teams.")
    m_date = _assert_iso_date(v.get("match_date"), "Match Date", required=True)
    s_time = _clean_str(v.get("start_time")) or "18:30"
    if not _TIME_HM_RE.match(s_time):
        raise ValueError("Start Time must be a valid 24-hour time (HH:MM, e.g. 18:30).")
    dt_str = "{} {}:00".format(m_date, s_time) if len(s_time) == 5 else "{} {}".format(m_date, s_time)

    raw_status = _clean_str(v.get("status")) or "Scheduled"
    db_status = status_map.get(raw_status, raw_status.lower())
    if db_status not in ("scheduled", "live", "completed", "abandoned", "postponed"):
        db_status = "scheduled"

    raw_rt = _clean_str(v.get("result_type")) or "Yet to Play"
    db_rt = rt_map.get(raw_rt, raw_rt.lower())
    if db_rt not in ("yet_to_play", "runs", "wickets", "tie", "draw", "no_result", "abandoned", "super_over"):
        db_rt = "yet_to_play"
    if db_status == "abandoned":
        if db_rt not in ("abandoned", "no_result", "yet_to_play"):
            raise ValueError("Result Type must be 'Abandoned' or 'No Result' when Match Status is 'Abandoned'.")
        db_rt = "abandoned"
    elif db_status in ("scheduled", "live", "postponed") and db_rt != "yet_to_play":
        raise ValueError("Result Type must be 'Yet to Play' while Match Status is '{}'.".format(raw_status))

    toss_winner = _resolve_fk(cursor, "team", v.get("toss_winner"), "Toss Winner")
    raw_toss = _clean_str(v.get("toss_decision"))
    if toss_winner is not None and toss_winner not in (team_1, team_2):
        raise ValueError("Toss Winner must be either Team 1 or Team 2.")
    if toss_winner is not None and not raw_toss:
        raise ValueError("Toss Decision ('Bat' or 'Bowl') is required when a Toss Winner is selected.")
    if toss_winner is None and raw_toss:
        raise ValueError("Toss Winner must be selected before choosing a Toss Decision.")
    toss_decision = toss_map.get(raw_toss) if toss_winner is not None else None

    winner_team = _resolve_fk(cursor, "team", v.get("winner_team"), "Winner")
    if winner_team is not None and winner_team not in (team_1, team_2):
        raise ValueError("Winner must be either Team 1 or Team 2.")
    if db_status != "completed" and winner_team is not None:
        raise ValueError("Winner can only be selected when match status is 'Completed'.")
    if db_status == "completed":
        if db_rt in ("runs", "wickets", "super_over") and winner_team is None:
            raise ValueError("A Winner must be selected for a decisive completed match (Result Type: {}).".format(raw_rt))
        if db_rt in ("tie", "draw", "no_result", "abandoned") and winner_team is not None:
            raise ValueError("Winner must be left blank when Result Type is '{}'.".format(raw_rt))
        if db_rt == "yet_to_play":
            if winner_team is not None:
                db_rt = "runs"
            else:
                raise ValueError("Result Type cannot be 'Yet to Play' for a Completed match.")

    overs_raw = _clean_num(v.get("overs_limit"))
    overs_limit = _assert_strict_int(overs_raw, "Overs Per Innings", lo=1, hi=100, required=False)

    # Item 34: Validate standard-format overs ceilings & reduced-overs rules cleanly
    if season_id:
        cursor.execute(
            "SELECT t.format FROM Seasons s JOIN Tournaments t ON t.tournament_id = s.tournament_id WHERE s.season_id = %s",
            (season_id,),
        )
        s_fmt_row = cursor.fetchone()
        if s_fmt_row:
            s_fmt = s_fmt_row[0]
            if s_fmt == "Test" and overs_limit is not None:
                raise ValueError("Test matches use unlimited overs per innings; leave Overs Per Innings blank.")
            if s_fmt == "Custom" and overs_limit is None:
                raise ValueError("Custom-format matches require Overs Per Innings (1 to 100).")
            fmt_caps = {"T10": 10, "T20": 20, "ODI": 50}
            if s_fmt in fmt_caps and overs_limit is not None and overs_limit > fmt_caps[s_fmt]:
                raise ValueError(
                    "{} format allows at most {} overs per innings (enter 1–{} for reduced-overs weather conditions, or leave blank for default).".format(
                        s_fmt, fmt_caps[s_fmt], fmt_caps[s_fmt]
                    )
                )

    notes = _clean_str(v.get("notes"))
    match_no = _clean_str(v.get("match_no"))
    stage = _clean_str(v.get("match_type")) or "League"
    is_super_over = 1 if db_rt == "super_over" else 0

    return {
        "season_id": season_id, "venue_id": venue_id, "home_team_id": team_1,
        "away_team_id": team_2, "match_date": dt_str, "stage": stage,
        "match_no": match_no, "status": db_status, "result_type": db_rt,
        "overs_per_innings": overs_limit, "result_summary": notes, "notes": notes,
        "toss_winner_team_id": toss_winner, "toss_decision": toss_decision,
        "winner_team_id": winner_team, "is_super_over": is_super_over,
    }


def _normalize_penalty_payload(cursor, v):
    ptype_map = {
        "Warning": "warning", "Fine": "fine", "Run Penalty": "run_penalty",
        "Suspension": "suspend", "Ban": "ban", "Code of Conduct Breach": "warning",
    }
    raw_pt = _clean_str(v.get("penalty_type"))
    db_pt = ptype_map.get(raw_pt, "warning")

    match_id = _resolve_fk(cursor, "match", v.get("match"), "Match")
    player_id = _resolve_fk(cursor, "player", v.get("player"), "Player")
    team_id = _resolve_fk(cursor, "team", v.get("team"), "Team")
    if not match_id:
        raise ValueError("Match is required.")
    if not player_id:
        raise ValueError("Player is required.")
    penalty_date = _assert_iso_date(v.get("penalty_date"), "Penalty Date", required=True)
    reason = _clean_str(v.get("reason"))
    if not reason:
        raise ValueError("Reason is required.")
    status = (_clean_str(v.get("status")) or "pending").lower()
    if status not in ("pending", "served", "appealed", "waived"):
        status = "pending"

    fine_amount = None
    currency = (_clean_str(v.get("currency")) or "PKR").upper()[:10]
    runs_pen = None
    run_pen_innings_id = None
    susp_matches = None
    susp_start = None
    susp_end = None

    if db_pt == "fine":
        raw_fine = v.get("fine_amount")
        if raw_fine is None or (isinstance(raw_fine, str) and not raw_fine.strip()):
            raise ValueError("Fine Amount is required when Penalty Type is 'Fine'.")
        fnum = _assert_non_negative_decimal(raw_fine, "Fine Amount", required=True)
        if fnum == 0:
            raise ValueError("Fine Amount must be greater than 0 for a 'Fine' penalty.")
        fine_amount = fnum
    elif db_pt == "run_penalty":
        runs_pen = _assert_strict_int(v.get("runs_penalized"), "Runs Penalized", lo=1, hi=255, required=True)
        run_pen_innings_id = _to_int(v.get("run_penalty_innings"))
        if run_pen_innings_id and match_id:
            cursor.execute(
                "SELECT 1 FROM Innings WHERE innings_id = %s AND match_id = %s LIMIT 1",
                (run_pen_innings_id, match_id),
            )
            if not cursor.fetchone():
                raise ValueError("Selected Run-Penalty Innings does not belong to the selected Match.")
    elif db_pt in ("suspend", "ban"):
        susp_matches = _assert_strict_int(v.get("suspension_matches"), "Suspension (matches)", lo=1, hi=20, required=False)
        susp_start = _assert_iso_date(v.get("suspension_start_date"), "Suspension Start Date", required=False) or penalty_date
        susp_end = _assert_iso_date(v.get("suspension_end_date"), "Suspension End Date", required=False)
        if db_pt == "suspend" and susp_matches is None and not susp_end:
            raise ValueError("Provide Suspension (matches) or Suspension End Date for a Suspension penalty.")
        if susp_start and susp_end and susp_end < susp_start:
            raise ValueError("Suspension End Date must be on or after Suspension Start Date.")

    # Derive team_id from match lineup if omitted
    if team_id is None and match_id and player_id:
        cursor.execute(
            "SELECT team_id FROM Lineups WHERE match_id = %s AND player_id = %s LIMIT 1",
            (match_id, player_id),
        )
        lrow = cursor.fetchone()
        if lrow:
            team_id = lrow[0]

    return {
        "match_id": match_id, "player_id": player_id, "team_id": team_id,
        "penalty_type": db_pt, "penalty_date": penalty_date, "status": status,
        "reason": reason, "fine_amount": fine_amount, "currency": currency,
        "runs_penalized": runs_pen, "run_penalty_innings_id": run_pen_innings_id,
        "suspension_matches": susp_matches, "suspension_start_date": susp_start,
        "suspension_end_date": susp_end,
    }


# ---------------------------------------------------------------------------
# INSERT (Create New Record)
# ---------------------------------------------------------------------------

def insert_record(form_key, values, current_user=None):
    """Insert a new validated form record into MySQL. Returns the new record ID."""
    ensure_migrations_applied()
    conn = get_connection()
    cursor = None
    try:
        cursor = conn.cursor()
        uid = (current_user or {}).get("user_id") or 1
        v = values or {}

        if form_key == "tournaments":
            t_name = _assert_entity_name(v.get("tournament_name"), "Tournament Name", required=True, max_len=100)
            host_country = _clean_str(v.get("host_country"))
            if not host_country:
                raise ValueError("Host Country is required.")
            start_d = _assert_iso_date(v.get("start_date"), "Start Date", required=True)
            end_d = _assert_iso_date(v.get("end_date"), "End Date", required=True)
            _assert_date_order(start_d, end_d, "Start Date", "End Date")
            fmt = _clean_str(v.get("format")) or "T20"
            if fmt not in ("T10", "T20", "ODI", "Test", "Custom"):
                fmt = "Custom"
            status_map = {"Upcoming": "planned", "Planned": "planned", "Ongoing": "ongoing", "Completed": "completed", "Cancelled": "cancelled"}
            db_status = status_map.get(_clean_str(v.get("status")) or "Planned", "planned")
            cursor.execute(
                "INSERT INTO Tournaments (created_by, tournament_name, host_country, format, start_date, end_date, status, description) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (uid, t_name, host_country, fmt,
                 start_d, end_d, db_status, _clean_str(v.get("description"))),
            )
            new_id = cursor.lastrowid

        elif form_key == "seasons":
            tourn_id = _resolve_fk(cursor, "tournament", v.get("tournament"), "Tournament")
            if not tourn_id:
                raise ValueError("Tournament is required.")
            s_name = _assert_entity_name(v.get("season_name"), "Season Name", required=True, max_len=20)
            start_d = _assert_iso_date(v.get("start_date"), "Start Date", required=True)
            end_d = _assert_iso_date(v.get("end_date"), "End Date", required=True)
            _assert_date_order(start_d, end_d, "Start Date", "End Date")
            status = (_clean_str(v.get("status")) or "upcoming").lower()
            if status not in ("upcoming", "ongoing", "completed", "cancelled"):
                status = "upcoming"
            cursor.execute(
                "INSERT INTO Seasons (tournament_id, season_label, start_date, end_date, status) VALUES (%s, %s, %s, %s, %s)",
                (tourn_id, s_name, start_d, end_d, status),
            )
            new_id = cursor.lastrowid

        elif form_key == "venues":
            v_name = _assert_entity_name(v.get("venue_name"), "Venue Name", required=True, max_len=100)
            v_city = _assert_person_name(v.get("city"), "City", required=True)
            v_country = _clean_str(v.get("country"))
            if not v_country:
                raise ValueError("Country is required.")
            cap = _assert_strict_int(v.get("capacity"), "Capacity", lo=100, hi=150000, required=False)
            pitch_map = {
                "Dry": "dry", "Green": "green", "Green Top": "green", "Balanced": "balanced",
                "Dusty": "dusty", "Artificial": "artificial", "Batting Friendly": "dry",
                "Bowling Friendly": "green", "Other": "other",
            }
            raw_pitch = _clean_str(v.get("pitch_type"))
            db_pitch = pitch_map.get(raw_pitch, (raw_pitch or "").lower() or None)
            if db_pitch not in ("dry", "green", "balanced", "dusty", "artificial", "other", None):
                db_pitch = "other"
            is_active = 1 if (_clean_str(v.get("status")) or "Active") == "Active" else 0
            cursor.execute(
                "INSERT INTO Venues (venue_name, city, country, capacity, pitch_type, is_active, description) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (v_name, v_city, v_country, cap, db_pitch, is_active, _clean_str(v.get("description"))),
            )
            new_id = cursor.lastrowid

        elif form_key == "teams":
            team_name = _assert_entity_name(v.get("team_name"), "Team Name", required=True, max_len=100)
            home_vid = _resolve_fk(cursor, "venue", v.get("home_venue"), "Home Venue")
            raw_city = _assert_person_name(v.get("city"), "City", required=False)
            city = raw_city or _resolve_venue_city(cursor, home_vid)
            category = _clean_str(v.get("category")) or "Senior"
            is_active = 1 if (_clean_str(v.get("status")) or "Active") == "Active" else 0
            founded_year = _assert_strict_int(
                v.get("founded_year"), "Founded Year", lo=1901, hi=datetime.date.today().year, required=False
            )
            cursor.execute(
                "INSERT INTO Teams (team_name, category, is_active, city, home_venue_id, founded_year, description) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (team_name, category, is_active, city, home_vid,
                 founded_year, _clean_str(v.get("description"))),
            )
            new_id = cursor.lastrowid

        elif form_key == "team-registrations":
            season_id = _resolve_fk(cursor, "season", v.get("season"), "Season")
            team_id = _resolve_fk(cursor, "team", v.get("team"), "Team")
            if not season_id:
                raise ValueError("Season is required.")
            if not team_id:
                raise ValueError("Team is required.")
            reg_on = _assert_iso_date(v.get("registered_on"), "Registration Date", required=True)
            grp = _assert_entity_name(v.get("group_name"), "Group Name", required=False, max_len=30)
            status = (_clean_str(v.get("status")) or "approved").lower()
            if status not in ("pending", "approved", "rejected", "withdrawn"):
                status = "pending"
            cursor.execute(
                "INSERT INTO TeamRegistrations (season_id, team_id, registered_on, status, group_name) "
                "VALUES (%s, %s, %s, %s, %s)",
                (season_id, team_id, reg_on, status, grp),
            )
            new_id = cursor.lastrowid

        elif form_key == "players":
            full_name = _assert_person_name(v.get("full_name"), "Full Name")
            dob = _assert_non_future_dob(v.get("date_of_birth"), "Date of Birth", required=True)
            country = _clean_str(v.get("country"))
            if not country:
                raise ValueError("Country is required.")
            raw_role = _clean_str(v.get("player_role"))
            if not raw_role:
                raise ValueError("Player Role is required.")
            jersey_num = _assert_strict_int(v.get("jersey_number"), "Jersey Number", lo=1, hi=99, required=True)
            role_map = {"Batsman": "batter", "Bowler": "bowler", "All-Rounder": "all-rounder", "Wicket-Keeper": "wicket-keeper"}
            bat_map = {"Right-Handed": "Right-hand bat", "Left-Handed": "Left-hand bat"}
            raw_bat = _clean_str(v.get("batting_style"))
            raw_bowl = _clean_str(v.get("bowling_style"))
            avail = _clean_str(v.get("status")) or "Active"
            is_active = 1 if avail in ("Active", "Injured") else 0
            cursor.execute(
                "INSERT INTO Players (full_name, date_of_birth, nationality, playing_role, batting_style, bowling_style, is_active, is_overseas, availability_status) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (full_name, dob, country,
                 role_map.get(raw_role, (raw_role or "").lower() or None),
                 bat_map.get(raw_bat, raw_bat), None if raw_bowl in (None, "N/A") else raw_bowl,
                 is_active, _clean_bool(v.get("is_overseas")), avail),
            )
            new_id = cursor.lastrowid
            team_id = _resolve_fk(cursor, "team", v.get("team"), "Team")
            if team_id is not None:
                cursor.execute(
                    "INSERT INTO PlayerContracts (player_id, team_id, contract_type, jersey_number, start_date, status) "
                    "VALUES (%s, %s, 'Seasonal', %s, CURDATE(), 'Active')",
                    (new_id, team_id, jersey_num),
                )

        elif form_key == "coaches":
            full_name = _assert_person_name(v.get("full_name"), "Full Name")
            raw_role = _clean_str(v.get("coach_role"))
            if not raw_role:
                raise ValueError("Coaching Role is required.")
            team_id = _resolve_fk(cursor, "team", v.get("team"), "Team")
            if not team_id:
                raise ValueError("Team is required.")
            dob = _assert_non_future_dob(v.get("date_of_birth"), "Date of Birth", required=True)
            exp_years = _assert_strict_int(v.get("experience_years"), "Experience (years)", lo=0, hi=50, required=True)
            _assert_age_experience(dob, exp_years, "Experience (years)")
            email = _assert_email(v.get("email"), "Email", required=True)
            phone = _assert_phone(v.get("phone"), "Phone", required=True)
            is_active = 1 if (_clean_str(v.get("status")) or "Active") == "Active" else 0
            cursor.execute(
                "INSERT INTO Coaches (team_id, full_name, coach_role, nationality, date_of_birth, experience_years, hired_on, email, phone, is_active) "
                "VALUES (%s, %s, %s, %s, %s, %s, CURDATE(), %s, %s, %s)",
                (team_id, full_name, raw_role.lower(), _clean_str(v.get("country")),
                 dob, exp_years, email, phone, is_active),
            )
            new_id = cursor.lastrowid

        elif form_key == "contracts":
            player_id = _resolve_fk(cursor, "player", v.get("player"), "Player")
            team_id = _resolve_fk(cursor, "team", v.get("team"), "Team")
            if not player_id:
                raise ValueError("Player is required.")
            if not team_id:
                raise ValueError("Team is required.")
            ctype = _clean_str(v.get("contract_type"))
            if not ctype:
                raise ValueError("Contract Type is required.")
            start_d = _assert_iso_date(v.get("start_date"), "Start Date", required=True)
            end_d = _assert_iso_date(v.get("end_date"), "End Date", required=False)
            _assert_date_order(start_d, end_d, "Start Date", "End Date")
            cursor.execute("SELECT date_of_birth FROM Players WHERE player_id = %s LIMIT 1", (player_id,))
            p_dob_row = cursor.fetchone()
            if p_dob_row and p_dob_row[0] and start_d < _iso_date(p_dob_row[0]):
                raise ValueError("Contract Start Date ({}) cannot be before the player's Date of Birth ({}).".format(start_d, _iso_date(p_dob_row[0])))
            jersey_num = _assert_strict_int(v.get("jersey_number"), "Jersey Number", lo=1, hi=99, required=False)
            c_val = _assert_non_negative_decimal(v.get("contract_value"), "Contract Value", required=False)
            cursor.execute(
                "INSERT INTO PlayerContracts (player_id, team_id, contract_type, jersey_number, start_date, end_date, salary, status) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (player_id, team_id, ctype, jersey_num, start_d, end_d, c_val,
                 _clean_str(v.get("status")) or "Active"),
            )
            new_id = cursor.lastrowid

        elif form_key == "matches":
            p = _normalize_match_payload(cursor, v)
            # Item 03 & 27: Serialize concurrent fixture inserts on the parent season row
            if p["season_id"]:
                cursor.execute("SELECT season_id FROM Seasons WHERE season_id = %s FOR UPDATE", (p["season_id"],))
                cursor.fetchall()
            cursor.execute(
                "INSERT INTO Matches "
                "(season_id, venue_id, home_team_id, away_team_id, match_date, stage, match_no, "
                "status, result_type, overs_per_innings, result_summary, notes, toss_winner_team_id, "
                "toss_decision, winner_team_id, is_super_over) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (p["season_id"], p["venue_id"], p["home_team_id"], p["away_team_id"],
                 p["match_date"], p["stage"], p["match_no"], p["status"], p["result_type"],
                 p["overs_per_innings"], p["result_summary"], p["notes"],
                 p["toss_winner_team_id"], p["toss_decision"], p["winner_team_id"], p["is_super_over"]),
            )
            new_id = cursor.lastrowid
            # If an official created this match, assign them so they retain match management access
            if current_user and current_user.get("role") == "official" and current_user.get("user_id"):
                cursor.execute(
                    "INSERT IGNORE INTO MatchOfficials (match_id, user_id, official_role) VALUES (%s, %s, 'scorer')",
                    (new_id, int(current_user["user_id"])),
                )

        elif form_key == "officials":
            full_name = _assert_person_name(v.get("full_name"), "Full Name")
            off_type = _clean_str(v.get("official_type"))
            if not off_type:
                raise ValueError("Official Type is required.")
            dob = _assert_non_future_dob(v.get("date_of_birth"), "Date of Birth", required=True)
            exp_years = _assert_strict_int(v.get("experience_years"), "Experience (years)", lo=0, hi=60, required=True)
            _assert_age_experience(dob, exp_years, "Experience (years)")
            email = _assert_email(v.get("contact_email"), "Email", required=True)
            phone = _assert_phone(v.get("contact_phone"), "Phone", required=True)
            base_uname = "".join(ch if ch.isalnum() else "_" for ch in full_name.lower()).strip("_")[:40] or "official"
            uname = base_uname
            suffix = 2
            while True:
                cursor.execute("SELECT 1 FROM Users WHERE username = %s LIMIT 1", (uname,))
                if not cursor.fetchone():
                    break
                uname = "{}_{}".format(base_uname[:36], suffix)
                suffix += 1
            is_active = 1 if (_clean_str(v.get("status")) or "Active") == "Active" else 0
            cursor.execute(
                "INSERT INTO Users (username, full_name, email, phone, password_hash, role, is_active) "
                "VALUES (%s, %s, %s, %s, %s, 'official', %s)",
                (uname, full_name, email, phone, hash_password("OfficialPass#2026"), is_active),
            )
            new_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO OfficialProfiles (user_id, official_type, nationality, date_of_birth, experience_years) "
                "VALUES (%s, %s, %s, %s, %s) "
                "ON DUPLICATE KEY UPDATE official_type=VALUES(official_type), nationality=VALUES(nationality), "
                "date_of_birth=VALUES(date_of_birth), experience_years=VALUES(experience_years)",
                (new_id, off_type, _clean_str(v.get("country")), dob, exp_years),
            )

        elif form_key == "match-officials":
            role_map = {
                "On-Field Umpire 1": "umpire", "On-Field Umpire 2": "leg_umpire",
                "TV Umpire": "third_umpire", "Match Referee": "match_referee", "Scorer": "scorer",
            }
            m_id = _resolve_fk(cursor, "match", v.get("match"), "Match")
            o_id = _resolve_fk(cursor, "official", v.get("official"), "Official")
            raw_ar = _clean_str(v.get("assigned_role"))
            if not m_id:
                raise ValueError("Match is required.")
            if not o_id:
                raise ValueError("Official is required.")
            if not raw_ar or raw_ar not in role_map:
                raise ValueError("Assigned Role is required.")
            cursor.execute(
                "INSERT INTO MatchOfficials (match_id, user_id, official_role) VALUES (%s, %s, %s)",
                (m_id, o_id, role_map[raw_ar]),
            )
            new_id = cursor.lastrowid

        elif form_key == "lineups":
            match_id = _resolve_fk(cursor, "match", v.get("match"), "Match")
            team_id = _resolve_fk(cursor, "team", v.get("team"), "Team")
            player_id = _resolve_fk(cursor, "player", v.get("player"), "Player")
            if not match_id or not team_id or not player_id:
                raise ValueError("Match, Team, and Player are all required.")
            check_official_match_access(cursor, current_user, match_id)
            is_xi = 1 if v.get("is_playing_xi", True) else 0
            bat_ord = _assert_strict_int(v.get("batting_order"), "Batting Order", lo=1, hi=11, required=bool(is_xi)) if is_xi else None
            cursor.execute(
                "INSERT INTO Lineups (match_id, team_id, player_id, is_playing_xi, batting_order, role_in_xi, is_captain, is_wicket_keeper) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (match_id,
                 team_id,
                 player_id,
                 is_xi,
                 bat_ord,
                 _clean_str(v.get("player_role")),
                 _clean_bool(v.get("is_captain")) if is_xi else 0,
                 _clean_bool(v.get("is_wicket_keeper")) if is_xi else 0),
            )
            new_id = cursor.lastrowid

        elif form_key == "scorecards":
            match_id = _resolve_fk(cursor, "match", v.get("match"), "Match")
            if not match_id:
                raise ValueError("Match is required.")
            check_official_match_access(cursor, current_user, match_id)
            batting_team_id = _resolve_fk(cursor, "team", v.get("batting_team"), "Batting Team")
            if not batting_team_id:
                raise ValueError("Batting Team is required.")
            innings_no = _assert_strict_int(v.get("innings_no"), "Innings", lo=1, hi=20, required=False, default=1)
            balls_played = overs_to_balls(v.get("overs_played"))
            total_runs = _assert_strict_int(v.get("total_runs"), "Total Runs", lo=0, required=True)
            wickets_lost = _assert_strict_int(v.get("wickets_lost"), "Wickets Lost", lo=0, hi=10, required=False, default=0)
            extras = _assert_strict_int(v.get("extras"), "Extras", lo=0, required=False, default=0)

            if total_runs < extras:
                raise ValueError("Total Runs ({}) cannot be less than Extras ({}).".format(total_runs, extras))

            cursor.execute("SELECT home_team_id, away_team_id FROM Matches WHERE match_id = %s LIMIT 1", (match_id,))
            m_row = cursor.fetchone()
            if not m_row:
                raise ValueError("Selected match was not found.")
            home_tid, away_tid = m_row
            if batting_team_id == home_tid:
                bowling_team_id = away_tid
            elif batting_team_id == away_tid:
                bowling_team_id = home_tid
            else:
                raise ValueError("Batting team must be one of the two teams participating in the selected match.")

            # Item 10: Do NOT silently overwrite an existing innings on Save Record!
            cursor.execute(
                "SELECT innings_id FROM Innings WHERE match_id = %s AND innings_number = %s LIMIT 1",
                (match_id, innings_no),
            )
            existing_inn = cursor.fetchone()
            if existing_inn:
                raise ValueError(
                    "Innings #{} for Match #{} already exists (Innings ID #{}). "
                    "Load it from 'Load Existing Record to Edit' above and use Update Record instead.".format(
                        innings_no, match_id, existing_inn[0]
                    )
                )

            # Item 09: Never mark a zero-score initialized innings as completed automatically!
            st_map = {
                "Not Started": "not_started", "In Progress": "in_progress",
                "Completed": "completed", "Declared": "declared", "Forfeited": "forfeited",
            }
            raw_st = _clean_str(v.get("innings_status"))
            if raw_st and raw_st in st_map:
                inn_status = st_map[raw_st]
            elif total_runs == 0 and wickets_lost == 0 and balls_played == 0 and extras == 0:
                inn_status = "not_started"
            else:
                inn_status = "completed"

            scoring_mode = "live" if inn_status in ("not_started", "in_progress") and balls_played == 0 and total_runs == 0 else "manual"
            is_so = 1 if innings_no >= 5 else 0
            cursor.execute(
                "INSERT INTO Innings (match_id, innings_number, batting_team_id, bowling_team_id, is_super_over, status, scoring_mode) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (match_id, innings_no, batting_team_id, bowling_team_id, is_so, inn_status, scoring_mode),
            )
            innings_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO Scorecards (innings_id, total_runs, wickets_lost, balls_played, extras) "
                "VALUES (%s, %s, %s, %s, %s)",
                (innings_id, total_runs, wickets_lost, balls_played, extras),
            )
            new_id = innings_id

        elif form_key in ("batting", "bowling"):
            innings_id = _to_int(v.get("scorecard"))
            player_id = _resolve_fk(cursor, "player", v.get("player"), "Player")
            cursor.execute(
                "SELECT match_id, batting_team_id, bowling_team_id, scoring_mode FROM Innings WHERE innings_id = %s LIMIT 1",
                (innings_id,),
            )
            inn_row = cursor.fetchone()
            if not inn_row:
                raise ValueError("Selected innings was not found.")
            match_id, batting_team_id, bowling_team_id, _mode = inn_row
            check_official_match_access(cursor, current_user, match_id)

            # Item 29: Do not allow manual batting/bowling insert to conflict with live-scored deliveries
            cursor.execute("SELECT COUNT(*) FROM Deliveries WHERE innings_id = %s", (innings_id,))
            if cursor.fetchone()[0] > 0:
                raise ValueError(
                    "Innings #{} is scored via Live Ball-by-Ball Deliveries. "
                    "Use Live Scoring / Undo Last Ball to modify stats so ball-by-ball and summary figures stay synchronized.".format(innings_id)
                )

            target_team_id = batting_team_id if form_key == "batting" else bowling_team_id
            cursor.execute(
                "SELECT lineup_id, team_id FROM Lineups WHERE match_id = %s AND player_id = %s LIMIT 1",
                (match_id, player_id),
            )
            lu_row = cursor.fetchone()
            if not lu_row:
                raise ValueError("Selected player is not in the match lineup. Add them to Playing XI first.")
            if lu_row[1] != target_team_id:
                side_lbl = "batting" if form_key == "batting" else "bowling"
                raise ValueError("Selected player does not belong to the {} team for this innings.".format(side_lbl))

            cursor.execute(
                "SELECT innings_stat_id FROM InningsPlayerStats WHERE innings_id = %s AND player_id = %s LIMIT 1",
                (innings_id, player_id),
            )
            existing_ips = cursor.fetchone()

            if form_key == "batting":
                runs = _assert_strict_int(v.get("runs_scored"), "Runs Scored", lo=0, required=True)
                balls_provided = v.get("balls_faced") not in (None, "") and str(v.get("balls_faced")).strip() != ""
                balls = _assert_strict_int(v.get("balls_faced"), "Balls Faced", lo=0, required=False, default=0)
                fours = _assert_strict_int(v.get("fours"), "Fours", lo=0, required=False, default=0)
                sixes = _assert_strict_int(v.get("sixes"), "Sixes", lo=0, required=False, default=0)
                bat_pos = _assert_strict_int(v.get("batting_position"), "Batting Position", lo=1, hi=11, required=False)
                dism_map = {
                    "Not Out": "not_out", "Bowled": "bowled", "Caught": "caught", "LBW": "lbw",
                    "Run Out": "run_out", "Stumped": "stumped", "Hit Wicket": "hit_wicket",
                    "Caught & Bowled": "caught_and_bowled", "Retired Hurt": "retired_hurt",
                    "Retired Out": "retired_out", "Obstructing the Field": "obstructing_the_field",
                    "Timed Out": "timed_out",
                }
                dism = dism_map.get(_clean_str(v.get("dismissal_type")) or "Not Out", "not_out")
                if runs < (fours * 4) + (sixes * 6):
                    raise ValueError(
                        "Runs scored ({}) cannot be less than boundary runs ({} fours + {} sixes = {}).".format(
                            runs, fours, sixes, fours * 4 + sixes * 6
                        )
                    )
                if balls_provided:
                    if (fours + sixes) > balls:
                        raise ValueError("Total boundaries ({}) cannot exceed Balls Faced ({}).".format(fours + sixes, balls))
                    if runs > 0 and balls == 0:
                        raise ValueError("Balls Faced must be greater than 0 when Runs Scored is {}.".format(runs))
                if existing_ips:
                    raise ValueError(
                        "Batting figures for this player in Innings #{} already exist (ID #{}). "
                        "Load the record from 'Load Existing Record to Edit' to update it.".format(innings_id, existing_ips[0])
                    )
                cursor.execute(
                    "INSERT INTO InningsPlayerStats "
                    "(innings_id, player_id, batting_position, runs_scored, balls_faced, fours, sixes, dismissal_type, source_mode) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'manual')",
                    (innings_id, player_id, bat_pos, runs, balls, fours, sixes, dism),
                )
                new_id = cursor.lastrowid
            else:
                if v.get("overs_bowled") in (None, "") or str(v.get("overs_bowled")).strip() == "":
                    raise ValueError("Overs Bowled is required.")
                balls_bowled = overs_to_balls(v.get("overs_bowled"))
                maidens = _assert_strict_int(v.get("maidens"), "Maidens", lo=0, hi=100, required=False, default=0)
                runs_provided = v.get("runs_conceded") not in (None, "") and str(v.get("runs_conceded")).strip() != ""
                runs_conceded = _assert_strict_int(v.get("runs_conceded"), "Runs Conceded", lo=0, required=False, default=0)
                wickets = _assert_strict_int(v.get("wickets"), "Wickets", lo=0, hi=10, required=False, default=0)
                wides = _assert_strict_int(v.get("wides"), "Wides", lo=0, required=False, default=0)
                no_balls = _assert_strict_int(v.get("no_balls"), "No Balls", lo=0, required=False, default=0)
                if maidens > (balls_bowled // 6):
                    raise ValueError("Maidens ({}) cannot exceed completed overs bowled ({}).".format(maidens, balls_bowled // 6))
                if runs_provided and runs_conceded < (wides + no_balls):
                    raise ValueError("Runs Conceded ({}) cannot be less than wides + no-balls ({}).".format(runs_conceded, wides + no_balls))
                if balls_bowled > 0 and (balls_bowled % 6) == 0 and maidens == (balls_bowled // 6) and runs_conceded > 0:
                    raise ValueError("Runs Conceded must be 0 when every bowled over is a maiden.")
                if wickets > 0 and (balls_bowled + wides + no_balls) == 0:
                    raise ValueError("Overs Bowled must be greater than 0 when wickets taken is {}.".format(wickets))
                if existing_ips:
                    raise ValueError(
                        "Bowling figures for this player in Innings #{} already exist (ID #{}). "
                        "Load the record from 'Load Existing Record to Edit' to update it.".format(innings_id, existing_ips[0])
                    )
                cursor.execute(
                    "INSERT INTO InningsPlayerStats "
                    "(innings_id, player_id, balls_bowled, maidens, runs_conceded, wickets_taken, wides, no_balls, source_mode) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'manual')",
                    (innings_id, player_id, balls_bowled, maidens, runs_conceded, wickets, wides, no_balls),
                )
                new_id = cursor.lastrowid

            _check_manual_innings_consistency(cursor, innings_id)
            cursor.execute("UPDATE Innings SET scoring_mode = 'manual' WHERE innings_id = %s", (innings_id,))
            _sync_player_appearance_from_innings_stats(cursor, match_id, player_id)

        elif form_key == "awards":
            award_type = _clean_str(v.get("award_type"))
            if not award_type:
                raise ValueError("Award Type is required.")
            season_id = _resolve_fk(cursor, "season", v.get("season"), "Season")
            if not season_id:
                raise ValueError("Season is required.")
            award_date = _assert_iso_date(v.get("award_date"), "Award Date", required=True)
            player_id = _resolve_fk(cursor, "player", v.get("player"), "Player")
            team_id = _resolve_fk(cursor, "team", v.get("team"), "Team")
            match_id = _resolve_fk(cursor, "match", v.get("match"), "Match")
            if player_id is not None and team_id is not None:
                raise ValueError("Select either a Player OR a Team for an award, not both.")
            if player_id is None and team_id is None:
                raise ValueError("Select either a Player or a Team to receive the award.")
            at_low = award_type.lower()
            if at_low in _INDIVIDUAL_AWARD_TYPES and player_id is None:
                raise ValueError('"{}" is an individual award and must be assigned to a Player.'.format(award_type))
            if at_low in _TEAM_AWARD_TYPES and team_id is None:
                raise ValueError('"{}" is a team award and must be assigned to a Team.'.format(award_type))
            if at_low in ("player of the match", "man of the match") and not match_id:
                raise ValueError('Match is required for "{}".'.format(award_type))
            cursor.execute(
                "INSERT INTO Awards (season_id, match_id, player_id, team_id, award_name, awarded_on, description) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (season_id, match_id, player_id, team_id, award_type, award_date, _clean_str(v.get("description"))),
            )
            new_id = cursor.lastrowid

        elif form_key == "penalties":
            p = _normalize_penalty_payload(cursor, v)
            check_official_match_access(cursor, current_user, p["match_id"])
            # Item 15: Prevent identical duplicate penalty submission
            cursor.execute(
                "SELECT penalty_id FROM Penalties "
                "WHERE match_id = %s AND player_id = %s AND penalty_type = %s "
                "  AND penalty_date = %s AND LOWER(TRIM(COALESCE(reason, ''))) = LOWER(TRIM(COALESCE(%s, ''))) "
                "LIMIT 1",
                (p["match_id"], p["player_id"], p["penalty_type"], p["penalty_date"], p["reason"]),
            )
            dup = cursor.fetchone()
            if dup:
                raise ValueError(
                    "Duplicate penalty rejected: an identical penalty incident already exists (ID #{}). "
                    "Load it from 'Load Existing Record to Edit' if you want to modify it.".format(dup[0])
                )
            cursor.execute(
                "INSERT INTO Penalties "
                "(match_id, player_id, team_id, penalty_type, penalty_date, status, reason, "
                " fine_amount, currency, runs_penalized, suspension_matches, "
                " suspension_start_date, suspension_end_date, run_penalty_innings_id) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (p["match_id"], p["player_id"], p["team_id"], p["penalty_type"], p["penalty_date"],
                 p["status"], p["reason"], p["fine_amount"], p["currency"],
                 p["runs_penalized"], p["suspension_matches"],
                 p["suspension_start_date"], p["suspension_end_date"], p["run_penalty_innings_id"]),
            )
            new_id = cursor.lastrowid
            if p["penalty_type"] == "run_penalty" and p["run_penalty_innings_id"] and p["status"] != "waived":
                _reconcile_penalty_innings(cursor, p["run_penalty_innings_id"], delta_runs=int(p["runs_penalized"] or 0))
            record_audit_event(
                cursor, "Penalties", new_id, "insert_penalty",
                actor_user_id=(current_user or {}).get("user_id"),
                details="Created {} penalty for player #{} in match #{}".format(p["penalty_type"], p["player_id"], p["match_id"]),
            )

        elif form_key == "users":
            full_name = _assert_person_name(v.get("full_name"), "Full Name", required=True)
            username = _assert_username(v.get("username"), "Username")
            email = _assert_email(v.get("email"), "Email", required=True)
            phone = _assert_phone(v.get("phone"), "Phone", required=False)
            raw_role = _clean_str(v.get("role"))
            if not raw_role or raw_role.lower() not in ("admin", "organiser", "official", "viewer"):
                raise ValueError("Role is required (admin, organiser, official, or viewer).")
            role_val = raw_role.lower()
            pw = str(v.get("password") or "")
            if len(pw) < 6:
                raise ValueError("Password must be at least 6 characters long.")
            is_active = 1 if (_clean_str(v.get("status")) or "Active") == "Active" else 0
            cursor.execute(
                "INSERT INTO Users (username, full_name, email, phone, password_hash, role, is_active) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (username, full_name, email, phone, hash_password(pw), role_val, is_active),
            )
            new_id = cursor.lastrowid

        elif form_key == "roles":
            raise ValueError(
                "Roles in crickettournament are fixed ENUM values ('admin', 'organiser', 'official', 'viewer')."
            )
        else:
            raise ValueError("Unsupported form key: {}".format(form_key))

        conn.commit()
        return new_id
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        try:
            conn.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# UPDATE (Real Update by Stable PK — Items 01, 02, 10)
# ---------------------------------------------------------------------------

def update_record(form_key, record_id, values, current_user=None):
    """Update an existing record by PK. Returns ``{"id": rid, "changed": bool}``."""
    ensure_migrations_applied()
    rid = _to_int(record_id)
    if not rid:
        raise ValueError("No record is currently loaded for editing. Select a record from the Records Browser first.")

    conn = get_connection()
    cursor = None
    try:
        cursor = conn.cursor()
        v = values or {}

        if form_key == "tournaments":
            t_name = _assert_entity_name(v.get("tournament_name"), "Tournament Name", required=True, max_len=100)
            host_country = _clean_str(v.get("host_country"))
            if not host_country:
                raise ValueError("Host Country is required.")
            start_d = _assert_iso_date(v.get("start_date"), "Start Date", required=True)
            end_d = _assert_iso_date(v.get("end_date"), "End Date", required=True)
            _assert_date_order(start_d, end_d, "Start Date", "End Date")
            fmt = _clean_str(v.get("format")) or "T20"
            status_map = {"Upcoming": "planned", "Planned": "planned", "Ongoing": "ongoing", "Completed": "completed", "Cancelled": "cancelled"}
            db_status = status_map.get(_clean_str(v.get("status")) or "Planned", "planned")
            cursor.execute(
                "UPDATE Tournaments SET tournament_name=%s, host_country=%s, format=%s, start_date=%s, end_date=%s, status=%s, description=%s "
                "WHERE tournament_id=%s",
                (t_name, host_country, fmt, start_d, end_d, db_status,
                 _clean_str(v.get("description")), rid),
            )

        elif form_key == "seasons":
            tourn_id = _resolve_fk(cursor, "tournament", v.get("tournament"), "Tournament")
            if not tourn_id:
                raise ValueError("Tournament is required.")
            s_name = _assert_entity_name(v.get("season_name"), "Season Name", required=True, max_len=20)
            start_d = _assert_iso_date(v.get("start_date"), "Start Date", required=True)
            end_d = _assert_iso_date(v.get("end_date"), "End Date", required=True)
            _assert_date_order(start_d, end_d, "Start Date", "End Date")
            status = (_clean_str(v.get("status")) or "upcoming").lower()
            cursor.execute(
                "UPDATE Seasons SET tournament_id=%s, season_label=%s, start_date=%s, end_date=%s, status=%s WHERE season_id=%s",
                (tourn_id, s_name, start_d, end_d, status, rid),
            )

        elif form_key == "venues":
            v_name = _assert_entity_name(v.get("venue_name"), "Venue Name", required=True, max_len=100)
            v_city = _assert_person_name(v.get("city"), "City", required=True)
            v_country = _clean_str(v.get("country"))
            if not v_country:
                raise ValueError("Country is required.")
            cap = _assert_strict_int(v.get("capacity"), "Capacity", lo=100, hi=150000, required=False)
            pitch_map = {
                "Dry": "dry", "Green": "green", "Green Top": "green", "Balanced": "balanced",
                "Dusty": "dusty", "Artificial": "artificial", "Batting Friendly": "dry",
                "Bowling Friendly": "green", "Other": "other",
            }
            raw_pitch = _clean_str(v.get("pitch_type"))
            db_pitch = pitch_map.get(raw_pitch, (raw_pitch or "").lower() or None)
            is_active = 1 if (_clean_str(v.get("status")) or "Active") == "Active" else 0
            cursor.execute(
                "UPDATE Venues SET venue_name=%s, city=%s, country=%s, capacity=%s, pitch_type=%s, is_active=%s, description=%s WHERE venue_id=%s",
                (v_name, v_city, v_country, cap, db_pitch, is_active, _clean_str(v.get("description")), rid),
            )

        elif form_key == "teams":
            team_name = _assert_entity_name(v.get("team_name"), "Team Name", required=True, max_len=100)
            home_vid = _resolve_fk(cursor, "venue", v.get("home_venue"), "Home Venue")
            raw_city = _assert_person_name(v.get("city"), "City", required=False)
            city = raw_city or _resolve_venue_city(cursor, home_vid)
            is_active = 1 if (_clean_str(v.get("status")) or "Active") == "Active" else 0
            founded_year = _assert_strict_int(
                v.get("founded_year"), "Founded Year", lo=1901, hi=datetime.date.today().year, required=False
            )
            cursor.execute(
                "UPDATE Teams SET team_name=%s, category=%s, is_active=%s, city=%s, home_venue_id=%s, founded_year=%s, description=%s WHERE team_id=%s",
                (team_name, _clean_str(v.get("category")) or "Senior", is_active,
                 city, home_vid, founded_year, _clean_str(v.get("description")), rid),
            )

        elif form_key == "team-registrations":
            season_id = _resolve_fk(cursor, "season", v.get("season"), "Season")
            team_id = _resolve_fk(cursor, "team", v.get("team"), "Team")
            if not season_id:
                raise ValueError("Season is required.")
            if not team_id:
                raise ValueError("Team is required.")
            reg_on = _assert_iso_date(v.get("registered_on"), "Registration Date", required=True)
            grp = _assert_entity_name(v.get("group_name"), "Group Name", required=False, max_len=30)
            status = (_clean_str(v.get("status")) or "approved").lower()
            cursor.execute(
                "UPDATE TeamRegistrations SET season_id=%s, team_id=%s, registered_on=%s, status=%s, group_name=%s "
                "WHERE registration_id=%s",
                (season_id, team_id, reg_on, status, grp, rid),
            )

        elif form_key == "players":
            full_name = _assert_person_name(v.get("full_name"), "Full Name")
            dob = _assert_non_future_dob(v.get("date_of_birth"), "Date of Birth", required=True)
            country = _clean_str(v.get("country"))
            if not country:
                raise ValueError("Country is required.")
            raw_role = _clean_str(v.get("player_role"))
            if not raw_role:
                raise ValueError("Player Role is required.")
            jersey = _assert_strict_int(v.get("jersey_number"), "Jersey Number", lo=1, hi=99, required=True)
            role_map = {"Batsman": "batter", "Bowler": "bowler", "All-Rounder": "all-rounder", "Wicket-Keeper": "wicket-keeper"}
            bat_map = {"Right-Handed": "Right-hand bat", "Left-Handed": "Left-hand bat"}
            raw_bat = _clean_str(v.get("batting_style"))
            raw_bowl = _clean_str(v.get("bowling_style"))
            avail = _clean_str(v.get("status")) or "Active"
            is_active = 1 if avail in ("Active", "Injured") else 0
            cursor.execute(
                "UPDATE Players SET full_name=%s, date_of_birth=%s, nationality=%s, playing_role=%s, "
                "batting_style=%s, bowling_style=%s, is_active=%s, is_overseas=%s, availability_status=%s "
                "WHERE player_id=%s",
                (full_name, dob, country,
                 role_map.get(raw_role, (raw_role or "").lower() or None),
                 bat_map.get(raw_bat, raw_bat), None if raw_bowl in (None, "N/A") else raw_bowl,
                 is_active, _clean_bool(v.get("is_overseas")), avail, rid),
            )
            changed_p = cursor.rowcount
            changed_c = 0
            if "team" in v or "jersey_number" in v:
                team_id = _resolve_fk(cursor, "team", v.get("team"), "Team")
                cursor.execute(
                    "SELECT contract_id, team_id, jersey_number FROM PlayerContracts "
                    "WHERE player_id = %s AND COALESCE(status, 'Active') = 'Active' "
                    "ORDER BY start_date DESC LIMIT 1",
                    (rid,),
                )
                cur_c = cursor.fetchone()
                if cur_c and team_id is not None:
                    cursor.execute(
                        "UPDATE PlayerContracts SET team_id=%s, jersey_number=%s WHERE contract_id=%s",
                        (team_id, jersey, cur_c[0]),
                    )
                    changed_c = cursor.rowcount
                elif not cur_c and team_id is not None:
                    cursor.execute(
                        "INSERT INTO PlayerContracts (player_id, team_id, contract_type, jersey_number, start_date, status) "
                        "VALUES (%s, %s, 'Seasonal', %s, CURDATE(), 'Active')",
                        (rid, team_id, jersey),
                    )
                    changed_c = cursor.rowcount
            conn.commit()
            return {"id": rid, "changed": (changed_p > 0) or (changed_c > 0)}

        elif form_key == "coaches":
            full_name = _assert_person_name(v.get("full_name"), "Full Name")
            raw_role = _clean_str(v.get("coach_role"))
            if not raw_role:
                raise ValueError("Coaching Role is required.")
            team_id = _resolve_fk(cursor, "team", v.get("team"), "Team")
            if not team_id:
                raise ValueError("Team is required.")
            dob = _assert_non_future_dob(v.get("date_of_birth"), "Date of Birth", required=True)
            exp_years = _assert_strict_int(v.get("experience_years"), "Experience (years)", lo=0, hi=50, required=True)
            _assert_age_experience(dob, exp_years, "Experience (years)")
            email = _assert_email(v.get("email"), "Email", required=True)
            phone = _assert_phone(v.get("phone"), "Phone", required=True)
            is_active = 1 if (_clean_str(v.get("status")) or "Active") == "Active" else 0
            cursor.execute(
                "UPDATE Coaches SET team_id=%s, full_name=%s, coach_role=%s, nationality=%s, date_of_birth=%s, "
                "experience_years=%s, email=%s, phone=%s, is_active=%s WHERE coach_id=%s",
                (team_id, full_name, raw_role.lower(), _clean_str(v.get("country")),
                 dob, exp_years, email, phone, is_active, rid),
            )

        elif form_key == "contracts":
            player_id = _resolve_fk(cursor, "player", v.get("player"), "Player")
            team_id = _resolve_fk(cursor, "team", v.get("team"), "Team")
            if not player_id:
                raise ValueError("Player is required.")
            if not team_id:
                raise ValueError("Team is required.")
            ctype = _clean_str(v.get("contract_type"))
            if not ctype:
                raise ValueError("Contract Type is required.")
            start_d = _assert_iso_date(v.get("start_date"), "Start Date", required=True)
            end_d = _assert_iso_date(v.get("end_date"), "End Date", required=False)
            _assert_date_order(start_d, end_d, "Start Date", "End Date")
            cursor.execute("SELECT date_of_birth FROM Players WHERE player_id = %s LIMIT 1", (player_id,))
            p_dob_row = cursor.fetchone()
            if p_dob_row and p_dob_row[0] and start_d < _iso_date(p_dob_row[0]):
                raise ValueError("Contract Start Date ({}) cannot be before the player's Date of Birth ({}).".format(start_d, _iso_date(p_dob_row[0])))
            jersey_num = _assert_strict_int(v.get("jersey_number"), "Jersey Number", lo=1, hi=99, required=False)
            c_val = _assert_non_negative_decimal(v.get("contract_value"), "Contract Value", required=False)
            cursor.execute(
                "UPDATE PlayerContracts SET player_id=%s, team_id=%s, contract_type=%s, jersey_number=%s, "
                "start_date=%s, end_date=%s, salary=%s, status=%s WHERE contract_id=%s",
                (player_id, team_id, ctype, jersey_num, start_d, end_d, c_val,
                 _clean_str(v.get("status")) or "Active", rid),
            )

        elif form_key == "matches":
            check_official_match_access(cursor, current_user, rid)
            p = _normalize_match_payload(cursor, v)
            if p["season_id"]:
                cursor.execute("SELECT season_id FROM Seasons WHERE season_id = %s FOR UPDATE", (p["season_id"],))
                cursor.fetchall()
            cursor.execute(
                "UPDATE Matches SET season_id=%s, venue_id=%s, home_team_id=%s, away_team_id=%s, "
                "match_date=%s, stage=%s, match_no=%s, status=%s, result_type=%s, overs_per_innings=%s, "
                "result_summary=COALESCE(%s, result_summary), notes=%s, toss_winner_team_id=%s, "
                "toss_decision=%s, winner_team_id=%s, is_super_over=%s WHERE match_id=%s",
                (p["season_id"], p["venue_id"], p["home_team_id"], p["away_team_id"],
                 p["match_date"], p["stage"], p["match_no"], p["status"], p["result_type"],
                 p["overs_per_innings"], p["result_summary"], p["notes"],
                 p["toss_winner_team_id"], p["toss_decision"], p["winner_team_id"], p["is_super_over"], rid),
            )
            changed = cursor.rowcount > 0
            if changed:
                record_audit_event(
                    cursor, "Matches", rid, "update_match",
                    actor_user_id=(current_user or {}).get("user_id"),
                    details="Updated match #{} (status={}, result_type={})".format(rid, p["status"], p["result_type"]),
                )
            conn.commit()
            return {"id": rid, "changed": changed}

        elif form_key == "officials":
            full_name = _assert_person_name(v.get("full_name"), "Full Name")
            off_type = _clean_str(v.get("official_type"))
            if not off_type:
                raise ValueError("Official Type is required.")
            dob = _assert_non_future_dob(v.get("date_of_birth"), "Date of Birth", required=True)
            exp_years = _assert_strict_int(v.get("experience_years"), "Experience (years)", lo=0, hi=60, required=True)
            _assert_age_experience(dob, exp_years, "Experience (years)")
            email = _assert_email(v.get("contact_email"), "Email", required=True)
            phone = _assert_phone(v.get("contact_phone"), "Phone", required=True)
            is_active = 1 if (_clean_str(v.get("status")) or "Active") == "Active" else 0
            cursor.execute(
                "UPDATE Users SET full_name=%s, email=%s, phone=%s, is_active=%s WHERE user_id=%s AND role='official'",
                (full_name, email, phone, is_active, rid),
            )
            changed_u = cursor.rowcount
            cursor.execute(
                "INSERT INTO OfficialProfiles (user_id, official_type, nationality, date_of_birth, experience_years) "
                "VALUES (%s, %s, %s, %s, %s) "
                "ON DUPLICATE KEY UPDATE official_type=VALUES(official_type), nationality=VALUES(nationality), "
                "date_of_birth=VALUES(date_of_birth), experience_years=VALUES(experience_years)",
                (rid, off_type, _clean_str(v.get("country")), dob, exp_years),
            )
            changed_op = cursor.rowcount
            conn.commit()
            return {"id": rid, "changed": (changed_u > 0) or (changed_op > 0)}

        elif form_key == "match-officials":
            role_map = {
                "On-Field Umpire 1": "umpire", "On-Field Umpire 2": "leg_umpire",
                "TV Umpire": "third_umpire", "Match Referee": "match_referee", "Scorer": "scorer",
            }
            m_id = _resolve_fk(cursor, "match", v.get("match"), "Match")
            o_id = _resolve_fk(cursor, "official", v.get("official"), "Official")
            raw_ar = _clean_str(v.get("assigned_role"))
            if not m_id or not o_id or not raw_ar or raw_ar not in role_map:
                raise ValueError("Match, Official, and Assigned Role are all required.")
            cursor.execute(
                "UPDATE MatchOfficials SET match_id=%s, user_id=%s, official_role=%s WHERE match_official_id=%s",
                (m_id, o_id, role_map[raw_ar], rid),
            )

        elif form_key == "lineups":
            match_id = _resolve_fk(cursor, "match", v.get("match"), "Match")
            team_id = _resolve_fk(cursor, "team", v.get("team"), "Team")
            player_id = _resolve_fk(cursor, "player", v.get("player"), "Player")
            if not match_id or not team_id or not player_id:
                raise ValueError("Match, Team, and Player are all required.")
            check_official_match_access(cursor, current_user, match_id)
            is_xi = 1 if v.get("is_playing_xi", True) else 0
            bat_ord = _assert_strict_int(v.get("batting_order"), "Batting Order", lo=1, hi=11, required=bool(is_xi)) if is_xi else None
            cursor.execute(
                "UPDATE Lineups SET match_id=%s, team_id=%s, player_id=%s, is_playing_xi=%s, batting_order=%s, "
                "role_in_xi=%s, is_captain=%s, is_wicket_keeper=%s WHERE lineup_id=%s",
                (match_id,
                 team_id,
                 player_id,
                 is_xi,
                 bat_ord,
                 _clean_str(v.get("player_role")),
                 _clean_bool(v.get("is_captain")) if is_xi else 0,
                 _clean_bool(v.get("is_wicket_keeper")) if is_xi else 0, rid),
            )

        elif form_key == "scorecards":
            cursor.execute("SELECT match_id FROM Innings WHERE innings_id = %s", (rid,))
            irow = cursor.fetchone()
            if not irow:
                raise ValueError("Innings #{} not found.".format(rid))
            match_id = _resolve_fk(cursor, "match", v.get("match"), "Match") or irow[0]
            check_official_match_access(cursor, current_user, match_id)

            cursor.execute("SELECT COUNT(*) FROM Deliveries WHERE innings_id = %s", (rid,))
            if cursor.fetchone()[0] > 0:
                raise ValueError(
                    "Innings #{} has live ball-by-ball deliveries. Manual scorecard edits are blocked to preserve integrity; "
                    "use Live Ball-by-Ball Scoring (or Reopen / Undo Last Ball) instead.".format(rid)
                )

            batting_team_id = _resolve_fk(cursor, "team", v.get("batting_team"), "Batting Team")
            if not batting_team_id:
                raise ValueError("Batting Team is required.")
            innings_no = _assert_strict_int(v.get("innings_no"), "Innings", lo=1, hi=20, required=False, default=1)
            balls_played = overs_to_balls(v.get("overs_played"))
            total_runs = _assert_strict_int(v.get("total_runs"), "Total Runs", lo=0, required=True)
            wickets_lost = _assert_strict_int(v.get("wickets_lost"), "Wickets Lost", lo=0, hi=10, required=False, default=0)
            extras = _assert_strict_int(v.get("extras"), "Extras", lo=0, required=False, default=0)
            if total_runs < extras:
                raise ValueError("Total Runs ({}) cannot be less than Extras ({}).".format(total_runs, extras))

            cursor.execute("SELECT home_team_id, away_team_id FROM Matches WHERE match_id = %s", (match_id,))
            home_tid, away_tid = cursor.fetchone()
            if batting_team_id == home_tid:
                bowling_team_id = away_tid
            elif batting_team_id == away_tid:
                bowling_team_id = home_tid
            else:
                raise ValueError("Batting team must participate in the selected match.")

            st_map = {
                "Not Started": "not_started", "In Progress": "in_progress",
                "Completed": "completed", "Declared": "declared", "Forfeited": "forfeited",
            }
            inn_status = st_map.get(_clean_str(v.get("innings_status")) or "Not Started", "not_started")
            next_mode = "live" if inn_status in ("not_started", "in_progress") and balls_played == 0 and total_runs == 0 and wickets_lost == 0 and extras == 0 else "manual"
            cursor.execute(
                "UPDATE Innings SET match_id=%s, innings_number=%s, batting_team_id=%s, bowling_team_id=%s, "
                "is_super_over=%s, status=%s, scoring_mode=%s WHERE innings_id=%s",
                (match_id, innings_no, batting_team_id, bowling_team_id, 1 if innings_no >= 5 else 0, inn_status, next_mode, rid),
            )
            changed_inn = cursor.rowcount
            cursor.execute(
                "INSERT INTO Scorecards (innings_id, total_runs, wickets_lost, balls_played, extras) "
                "VALUES (%s, %s, %s, %s, %s) "
                "ON DUPLICATE KEY UPDATE total_runs=VALUES(total_runs), wickets_lost=VALUES(wickets_lost), "
                "balls_played=VALUES(balls_played), extras=VALUES(extras)",
                (rid, total_runs, wickets_lost, balls_played, extras),
            )
            changed = (changed_inn > 0) or (cursor.rowcount > 0)
            _check_manual_innings_consistency(cursor, rid)
            if changed:
                record_audit_event(
                    cursor, "Innings", rid, "update_manual_scorecard",
                    actor_user_id=(current_user or {}).get("user_id"),
                    details="Updated manual scorecard for Innings #{}: {}/{} ({} balls)".format(rid, total_runs, wickets_lost, balls_played),
                )
            conn.commit()
            return {"id": rid, "changed": changed}

        elif form_key in ("batting", "bowling"):
            cursor.execute("SELECT innings_id, player_id FROM InningsPlayerStats WHERE innings_stat_id = %s", (rid,))
            erow = cursor.fetchone()
            if not erow:
                raise ValueError("Performance record #{} not found.".format(rid))
            innings_id = _to_int(v.get("scorecard")) or erow[0]
            player_id = _resolve_fk(cursor, "player", v.get("player"), "Player") or erow[1]

            cursor.execute("SELECT match_id FROM Innings WHERE innings_id = %s", (innings_id,))
            mrow = cursor.fetchone()
            if not mrow:
                raise ValueError("Innings #{} not found.".format(innings_id))
            match_id = mrow[0]
            check_official_match_access(cursor, current_user, match_id)

            cursor.execute("SELECT COUNT(*) FROM Deliveries WHERE innings_id = %s", (innings_id,))
            if cursor.fetchone()[0] > 0:
                raise ValueError("Innings #{} is scored live via Deliveries; edit via Live Scoring instead.".format(innings_id))

            if form_key == "batting":
                runs = _assert_strict_int(v.get("runs_scored"), "Runs Scored", lo=0, required=True)
                balls_provided = v.get("balls_faced") not in (None, "") and str(v.get("balls_faced")).strip() != ""
                balls = _assert_strict_int(v.get("balls_faced"), "Balls Faced", lo=0, required=False, default=0)
                fours = _assert_strict_int(v.get("fours"), "Fours", lo=0, required=False, default=0)
                sixes = _assert_strict_int(v.get("sixes"), "Sixes", lo=0, required=False, default=0)
                bat_pos = _assert_strict_int(v.get("batting_position"), "Batting Position", lo=1, hi=11, required=False)
                if runs < (fours * 4) + (sixes * 6):
                    raise ValueError("Runs scored cannot be less than boundary runs.")
                if balls_provided:
                    if (fours + sixes) > balls:
                        raise ValueError("Total boundaries ({}) cannot exceed Balls Faced ({}).".format(fours + sixes, balls))
                    if runs > 0 and balls == 0:
                        raise ValueError("Balls Faced must be greater than 0 when Runs Scored is {}.".format(runs))
                dism_map = {
                    "Not Out": "not_out", "Bowled": "bowled", "Caught": "caught", "LBW": "lbw",
                    "Run Out": "run_out", "Stumped": "stumped", "Hit Wicket": "hit_wicket",
                    "Caught & Bowled": "caught_and_bowled", "Retired Hurt": "retired_hurt",
                    "Retired Out": "retired_out", "Obstructing the Field": "obstructing_the_field",
                    "Timed Out": "timed_out",
                }
                dism = dism_map.get(_clean_str(v.get("dismissal_type")) or "Not Out", "not_out")
                cursor.execute(
                    "UPDATE InningsPlayerStats SET innings_id=%s, player_id=%s, batting_position=%s, "
                    "runs_scored=%s, balls_faced=%s, fours=%s, sixes=%s, dismissal_type=%s WHERE innings_stat_id=%s",
                    (innings_id, player_id, bat_pos, runs, balls, fours, sixes, dism, rid),
                )
            else:
                if v.get("overs_bowled") in (None, "") or str(v.get("overs_bowled")).strip() == "":
                    raise ValueError("Overs Bowled is required.")
                balls_bowled = overs_to_balls(v.get("overs_bowled"))
                maidens = _assert_strict_int(v.get("maidens"), "Maidens", lo=0, hi=100, required=False, default=0)
                runs_provided = v.get("runs_conceded") not in (None, "") and str(v.get("runs_conceded")).strip() != ""
                runs_conceded = _assert_strict_int(v.get("runs_conceded"), "Runs Conceded", lo=0, required=False, default=0)
                wickets = _assert_strict_int(v.get("wickets"), "Wickets", lo=0, hi=10, required=False, default=0)
                wides = _assert_strict_int(v.get("wides"), "Wides", lo=0, required=False, default=0)
                no_balls = _assert_strict_int(v.get("no_balls"), "No Balls", lo=0, required=False, default=0)
                if maidens > (balls_bowled // 6):
                    raise ValueError("Maidens cannot exceed completed overs bowled.")
                if runs_provided and runs_conceded < (wides + no_balls):
                    raise ValueError("Runs Conceded ({}) cannot be less than wides + no-balls ({}).".format(runs_conceded, wides + no_balls))
                if balls_bowled > 0 and (balls_bowled % 6) == 0 and maidens == (balls_bowled // 6) and runs_conceded > 0:
                    raise ValueError("Runs Conceded must be 0 when every bowled over is a maiden.")
                if wickets > 0 and (balls_bowled + wides + no_balls) == 0:
                    raise ValueError("Overs Bowled must be greater than 0 when wickets taken is {}.".format(wickets))
                cursor.execute(
                    "UPDATE InningsPlayerStats SET innings_id=%s, player_id=%s, balls_bowled=%s, "
                    "maidens=%s, runs_conceded=%s, wickets_taken=%s, wides=%s, no_balls=%s WHERE innings_stat_id=%s",
                    (innings_id, player_id, balls_bowled, maidens, runs_conceded, wickets, wides, no_balls, rid),
                )
            changed = cursor.rowcount > 0
            _check_manual_innings_consistency(cursor, innings_id)
            cursor.execute("UPDATE Innings SET scoring_mode = 'manual' WHERE innings_id = %s", (innings_id,))
            _sync_player_appearance_from_innings_stats(cursor, match_id, player_id)
            if changed:
                record_audit_event(
                    cursor, "InningsPlayerStats", rid, "update_manual_{}".format(form_key),
                    actor_user_id=(current_user or {}).get("user_id"),
                    details="Updated manual {} stats for player #{} in Innings #{}".format(form_key, player_id, innings_id),
                )
            conn.commit()
            return {"id": rid, "changed": changed}

        elif form_key == "awards":
            award_type = _clean_str(v.get("award_type"))
            if not award_type:
                raise ValueError("Award Type is required.")
            season_id = _resolve_fk(cursor, "season", v.get("season"), "Season")
            if not season_id:
                raise ValueError("Season is required.")
            award_date = _assert_iso_date(v.get("award_date"), "Award Date", required=True)
            player_id = _resolve_fk(cursor, "player", v.get("player"), "Player")
            team_id = _resolve_fk(cursor, "team", v.get("team"), "Team")
            match_id = _resolve_fk(cursor, "match", v.get("match"), "Match")
            if player_id is not None and team_id is not None:
                raise ValueError("Select either a Player OR a Team for an award, not both.")
            if player_id is None and team_id is None:
                raise ValueError("Select either a Player or a Team to receive the award.")
            at_low = award_type.lower()
            if at_low in _INDIVIDUAL_AWARD_TYPES and player_id is None:
                raise ValueError('"{}" is an individual award and must be assigned to a Player.'.format(award_type))
            if at_low in _TEAM_AWARD_TYPES and team_id is None:
                raise ValueError('"{}" is a team award and must be assigned to a Team.'.format(award_type))
            if at_low in ("player of the match", "man of the match") and not match_id:
                raise ValueError('Match is required for "{}".'.format(award_type))
            cursor.execute(
                "UPDATE Awards SET season_id=%s, match_id=%s, player_id=%s, team_id=%s, award_name=%s, awarded_on=%s, description=%s "
                "WHERE award_id=%s",
                (season_id, match_id, player_id, team_id, award_type, award_date, _clean_str(v.get("description")), rid),
            )

        elif form_key == "penalties":
            p = _normalize_penalty_payload(cursor, v)
            check_official_match_access(cursor, current_user, p["match_id"])
            cursor.execute(
                "SELECT penalty_type, status, COALESCE(runs_penalized, 0), run_penalty_innings_id "
                "FROM Penalties WHERE penalty_id = %s FOR UPDATE",
                (rid,),
            )
            old_pen = cursor.fetchone()
            old_eff_runs = (
                int(old_pen[2])
                if old_pen and old_pen[0] == "run_penalty" and old_pen[1] != "waived" and old_pen[3]
                else 0
            )
            old_inn_id = old_pen[3] if old_pen else None

            cursor.execute(
                "UPDATE Penalties SET match_id=%s, player_id=%s, team_id=%s, penalty_type=%s, penalty_date=%s, "
                "status=%s, reason=%s, fine_amount=%s, currency=%s, runs_penalized=%s, "
                "suspension_matches=%s, suspension_start_date=%s, suspension_end_date=%s, "
                "run_penalty_innings_id=%s WHERE penalty_id=%s",
                (p["match_id"], p["player_id"], p["team_id"], p["penalty_type"], p["penalty_date"],
                 p["status"], p["reason"], p["fine_amount"], p["currency"],
                 p["runs_penalized"], p["suspension_matches"],
                 p["suspension_start_date"], p["suspension_end_date"], p["run_penalty_innings_id"], rid),
            )
            changed = cursor.rowcount > 0
            new_eff_runs = (
                int(p["runs_penalized"] or 0)
                if p["penalty_type"] == "run_penalty" and p["status"] != "waived" and p["run_penalty_innings_id"]
                else 0
            )
            new_inn_id = p["run_penalty_innings_id"]
            if old_inn_id and old_inn_id == new_inn_id:
                _reconcile_penalty_innings(cursor, new_inn_id, delta_runs=(new_eff_runs - old_eff_runs))
            else:
                if old_inn_id and old_eff_runs:
                    _reconcile_penalty_innings(cursor, old_inn_id, delta_runs=-old_eff_runs)
                if new_inn_id and new_eff_runs:
                    _reconcile_penalty_innings(cursor, new_inn_id, delta_runs=new_eff_runs)

            if changed:
                record_audit_event(
                    cursor, "Penalties", rid, "update_penalty",
                    actor_user_id=(current_user or {}).get("user_id"),
                    details="Updated penalty #{} (type={}, status={})".format(rid, p["penalty_type"], p["status"]),
                )
            conn.commit()
            return {"id": rid, "changed": changed}

        elif form_key == "users":
            full_name = _assert_person_name(v.get("full_name"), "Full Name", required=True)
            username = _assert_username(v.get("username"), "Username")
            email = _assert_email(v.get("email"), "Email", required=True)
            phone = _assert_phone(v.get("phone"), "Phone", required=False)
            raw_role = _clean_str(v.get("role"))
            if not raw_role or raw_role.lower() not in ("admin", "organiser", "official", "viewer"):
                raise ValueError("Role is required (admin, organiser, official, or viewer).")
            role_val = raw_role.lower()
            is_active = 1 if (_clean_str(v.get("status")) or "Active") == "Active" else 0
            pw = _clean_str(v.get("password"))
            if pw:
                if len(pw) < 6:
                    raise ValueError("Password must be at least 6 characters long.")
                cursor.execute(
                    "UPDATE Users SET username=%s, full_name=%s, email=%s, phone=%s, role=%s, is_active=%s, password_hash=%s WHERE user_id=%s",
                    (username, full_name, email, phone, role_val, is_active, hash_password(pw), rid),
                )
            else:
                cursor.execute(
                    "UPDATE Users SET username=%s, full_name=%s, email=%s, phone=%s, role=%s, is_active=%s WHERE user_id=%s",
                    (username, full_name, email, phone, role_val, is_active, rid),
                )
        else:
            raise ValueError("Updating '{}' records is not supported.".format(form_key))

        changed = cursor.rowcount > 0
        conn.commit()
        return {"id": rid, "changed": changed}
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        try:
            conn.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Batch Inserts for Players (+) and Playing XI (+)
# ---------------------------------------------------------------------------

def insert_players_batch(rows, current_user=None):
    """Transactionally register multiple players (and optional team contracts) on one page."""
    if not rows:
        raise ValueError("Add at least one player row before saving.")
    conn = get_connection()
    cursor = conn.cursor()
    created_ids = []
    role_map = {"Batsman": "batter", "Bowler": "bowler", "All-Rounder": "all-rounder", "Wicket-Keeper": "wicket-keeper"}
    bat_map = {"Right-Handed": "Right-hand bat", "Left-Handed": "Left-hand bat"}
    try:
        for idx, r in enumerate(rows, start=1):
            name = _assert_person_name(r.get("full_name"), "Row {} Full Name".format(idx))
            dob = _assert_non_future_dob(r.get("date_of_birth"), "Row {} Date of Birth".format(idx), required=True)
            jersey = _assert_strict_int(r.get("jersey_number"), "Row {} Jersey Number".format(idx), lo=1, hi=99, required=True)
            country = _clean_str(r.get("country"))
            if not country:
                raise ValueError("Row {} Country is required.".format(idx))
            raw_role = _clean_str(r.get("player_role"))
            if not raw_role:
                raise ValueError("Row {} Player Role is required.".format(idx))
            raw_bat = _clean_str(r.get("batting_style")) or "Right-Handed"
            raw_bowl = _clean_str(r.get("bowling_style"))
            cursor.execute(
                "INSERT INTO Players (full_name, date_of_birth, nationality, playing_role, batting_style, bowling_style, is_active) "
                "VALUES (%s, %s, %s, %s, %s, %s, 1)",
                (name, dob, country, role_map.get(raw_role, "batter"),
                 bat_map.get(raw_bat, "Right-hand bat"),
                 None if raw_bowl in (None, "N/A") else raw_bowl),
            )
            pid = cursor.lastrowid
            created_ids.append(pid)
            team_id = _resolve_fk(cursor, "team", r.get("team"), "Team")
            if team_id is not None:
                cursor.execute(
                    "INSERT INTO PlayerContracts (player_id, team_id, contract_type, jersey_number, start_date, status) "
                    "VALUES (%s, %s, 'Seasonal', %s, CURDATE(), 'Active')",
                    (pid, team_id, jersey),
                )
        conn.commit()
        return created_ids
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def insert_lineups_batch(match_id, team_id, rows, current_user=None):
    """Transactionally add multiple players into a match team Playing XI."""
    mid = _to_int(match_id)
    tid = _to_int(team_id)
    if not mid or not tid:
        raise ValueError("Select both Match and Team before saving the batch lineup.")
    valid_rows = [r for r in (rows or []) if _to_int(r.get("player"))]
    if not valid_rows:
        raise ValueError("Select at least one player in the batch rows.")

    conn = get_connection()
    cursor = conn.cursor()
    created_ids = []
    try:
        check_official_match_access(cursor, current_user, mid)
        seen_players = set()
        seen_orders = set()
        captains = 0
        keepers = 0
        for idx, r in enumerate(valid_rows, start=1):
            pid = _to_int(r.get("player"))
            order = _assert_strict_int(r.get("batting_order"), "Row {} Batting Order".format(idx), lo=1, hi=11, required=True)
            if pid in seen_players:
                raise ValueError("Row {}: duplicate player selected in the same batch.".format(idx))
            seen_players.add(pid)
            if order in seen_orders:
                raise ValueError("Row {}: duplicate Batting Order #{} in the same batch.".format(idx, order))
            seen_orders.add(order)
            if r.get("is_captain"):
                captains += 1
            if r.get("is_wicket_keeper"):
                keepers += 1
        if captains > 1:
            raise ValueError("A team can only have one designated Captain per match.")
        if keepers > 1:
            raise ValueError("A team can only have one designated Wicket-Keeper per match.")

        for r in valid_rows:
            cursor.execute(
                "INSERT INTO Lineups (match_id, team_id, player_id, is_playing_xi, batting_order, role_in_xi, is_captain, is_wicket_keeper) "
                "VALUES (%s, %s, %s, 1, %s, %s, %s, %s)",
                (mid, tid, _to_int(r.get("player")), _to_int(r.get("batting_order")),
                 _clean_str(r.get("player_role")) or "Top Order",
                 _clean_bool(r.get("is_captain")), _clean_bool(r.get("is_wicket_keeper"))),
            )
            created_ids.append(cursor.lastrowid)
        conn.commit()
        return created_ids
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


# ---------------------------------------------------------------------------
# User-Safe Database Error Formatter (Item 45)
# ---------------------------------------------------------------------------

def format_db_error(exc):
    """Translate MySQL/Python exceptions into clear, safe user-facing messages (never raw SQL)."""
    if isinstance(exc, (ValueError, PermissionError)):
        return str(exc)
    errno = getattr(exc, "errno", None)
    msg = getattr(exc, "msg", None) or str(exc)
    if errno == 1644:
        return msg
    if errno == 1062:
        if "uq_matches_active_fixture" in msg:
            return "Duplicate fixture: these two teams are already scheduled at this exact date and time."
        if "uq_venue_name_city_norm" in msg or "uq_venue_name_city" in msg:
            return "A venue with that name and city already exists."
        if "uq_lineup_batting_order" in msg:
            return "That batting order position is already occupied for this team in this match."
        if "uq_lineup_match_team_player" in msg:
            return "This player is already in the lineup for this match."
        if "uq_match_innings" in msg:
            return "An innings with that innings number already exists for this match."
        if "uq_registration_season_team" in msg:
            return "This team is already registered for the selected season."
        if "uq_users_username" in msg:
            return "That username is already taken."
        if "uq_users_email" in msg:
            return "That email address is already registered."
        if "uq_tournaments_name" in msg:
            return "A tournament with that name already exists."
        return "Duplicate record: this entry already exists in the database."
    if errno == 1452:
        return "Invalid reference: one of the selected related records does not exist."
    if errno == 1451:
        return "Cannot modify or remove this record because dependent match or tournament records reference it."
    if errno == 3819:
        if "chk_appearance_boundaries" in msg or "chk_ips_boundaries" in msg:
            return "Runs scored cannot be less than boundary runs (4 x fours + 6 x sixes)."
        if "chk_scorecard_runs" in msg:
            return "Total runs cannot be less than extras."
        if "chk_scorecard_wickets" in msg:
            return "Wickets lost must be between 0 and 10."
        if "chk_penalty_fine" in msg:
            return "Fine amount cannot be negative."
        if "chk_penalty_runs" in msg:
            return "Runs penalized must be greater than 0."
        if "chk_match_overs_positive" in msg:
            return "Overs per innings must be between 1 and 100."
        return "Data validation rule violated. Please review your input values."
    if errno in (2003, 2005, 1045):
        return "Cannot connect to the MySQL server. Ensure MySQL is running and connection settings are valid."
    if "SELECT " in msg.upper() or "INSERT " in msg.upper() or "UPDATE " in msg.upper():
        return "Database operation failed due to a constraint or data validation error."
    return msg
