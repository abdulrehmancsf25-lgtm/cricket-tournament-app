"""Central registry and secure execution engine for all 100 analytical SQL queries.

Exposes:
- ``ALL_QUERIES``: ordered list of 100 curated analytical query specs
- ``QUERY_MAP``: dict keyed by internal query ID
- ``PAGE_QUERIES``: dict mapping ``page_key`` -> list of query specs
- ``execute_analytics_query(query_id, raw_params, user)``: RBAC-enforced MySQL runner
- ``get_filter_options(options_key, context=None)``: cascading MySQL filter dropdown options
"""

import datetime
import re
import time
from decimal import Decimal

from database import queries as db_queries
from database.analytics_catalog_a import QUERIES_PART_1
from database.analytics_catalog_b import QUERIES_PART_2
from database.connection import get_connection

ALL_QUERIES = QUERIES_PART_1 + QUERIES_PART_2
QUERY_MAP = {q["id"]: q for q in ALL_QUERIES}

PAGE_QUERIES = {}
for _q in ALL_QUERIES:
    PAGE_QUERIES.setdefault(_q["page_key"], []).append(_q)

_INT_PARAMS = {
    "tournament_id", "season_id", "team_id", "team1_id", "team2_id",
    "opponent_id", "player_id", "venue_id", "match_id", "innings_id",
    "is_active", "min_balls", "min_wickets", "limit", "current_user_id",
}

_STATIC_OPTIONS = {
    "formats": [{"label": v, "value": v} for v in ["T10", "T20", "ODI", "Test", "Custom"]],
    "season_statuses": [{"label": v.title(), "value": v} for v in ["upcoming", "ongoing", "completed", "cancelled"]],
    "match_statuses": [{"label": v.title(), "value": v} for v in ["scheduled", "live", "completed", "abandoned", "postponed"]],
    "reg_statuses": [{"label": v.title(), "value": v} for v in ["approved", "pending", "rejected", "withdrawn"]],
    "penalty_types": [{"label": v.replace("_", " ").title(), "value": v} for v in ["warning", "fine", "run_penalty", "suspend", "ban"]],
    "official_roles": [{"label": v.replace("_", " ").title(), "value": v} for v in ["umpire", "leg_umpire", "third_umpire", "match_referee", "scorer"]],
    "official_scope": [
        {"label": "All Match Assignments", "value": "all"},
        {"label": "My Assigned Matches Only", "value": "mine"},
    ],
    "active_flags": [
        {"label": "Active Only", "value": 1},
        {"label": "Inactive Only", "value": 0},
    ],
    "limits": [{"label": "Top {}".format(n), "value": n} for n in (10, 15, 25, 50, 100)],
    "min_balls_opts": [
        {"label": "Any (1+ balls)", "value": 1},
        {"label": "6+ balls (1 over)", "value": 6},
        {"label": "12+ balls (2 overs)", "value": 12},
        {"label": "30+ balls (5 overs)", "value": 30},
        {"label": "60+ balls (10 overs)", "value": 60},
    ],
}


def get_filter_options(options_key, context=None):
    """Return Dash dropdown options for ``options_key``, optionally filtered by parent selections."""
    if options_key in _STATIC_OPTIONS:
        return _STATIC_OPTIONS[options_key]

    ctx = context or {}
    tid = ctx.get("tournament_id")
    sid = ctx.get("season_id")
    mid = ctx.get("match_id")
    team_id = ctx.get("team_id")

    if options_key == "seasons":
        return db_queries.fetch_seasons(tournament_id=tid)
    if options_key == "matches":
        return db_queries.fetch_matches(tournament_id=tid, season_id=sid)
    if options_key == "innings":
        return db_queries.fetch_innings(tournament_id=tid, season_id=sid, match_id=mid)
    if options_key == "all_teams":
        return db_queries.fetch_context_teams(tournament_id=tid, season_id=sid, match_id=mid)
    if options_key == "players":
        return db_queries.fetch_context_players(
            tournament_id=tid, season_id=sid, match_id=mid, team_id=team_id
        )

    loaders = {
        "tournaments": db_queries.fetch_tournaments,
        "all_teams": db_queries.fetch_all_teams,
        "players": db_queries.fetch_players,
        "venues": db_queries.fetch_venues,
        "cities": db_queries.fetch_distinct_cities,
        "categories": db_queries.fetch_distinct_categories,
        "groups": db_queries.fetch_distinct_groups,
        "nationalities": db_queries.fetch_distinct_nationalities,
        "playing_roles": db_queries.fetch_distinct_playing_roles,
        "batting_styles": db_queries.fetch_distinct_batting_styles,
        "bowling_styles": db_queries.fetch_distinct_bowling_styles,
        "pitch_types": db_queries.fetch_distinct_pitch_types,
        "stages": db_queries.fetch_distinct_stages,
        "awards": db_queries.fetch_distinct_awards,
    }
    loader = loaders.get(options_key)
    return loader() if loader else []


def _serialize_value(val):
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, datetime.datetime):
        return val.strftime("%Y-%m-%d %H:%M")
    if isinstance(val, datetime.date):
        return val.isoformat()
    if isinstance(val, datetime.timedelta):
        return str(val)
    if isinstance(val, (bytes, bytearray)):
        return val.decode("utf-8", errors="replace")
    return val


def _normalize_params(spec, raw_params, user):
    """Build complete, type-safe parameter dictionary for ``spec['sql']``."""
    params = {}
    raw = raw_params or {}

    for flt in spec.get("filters", []):
        name = flt["name"]
        val = raw.get(name, flt.get("default"))
        if val == "" or val is None:
            params[name] = None
        elif name in _INT_PARAMS:
            try:
                ival = int(val)
                if name == "limit":
                    ival = max(1, min(ival, 500))
                params[name] = ival
            except (TypeError, ValueError):
                params[name] = flt.get("default")
        else:
            params[name] = str(val).strip()

    # Ensure limit default if query uses %(limit)s without explicit filter
    if "%(limit)s" in spec["sql"] and "limit" not in params:
        params["limit"] = 50
    if "%(current_user_id)s" in spec["sql"]:
        params["current_user_id"] = int(user["user_id"]) if user else None

    return params


def get_queries_for_page(page_key, role):
    """Return authorized query specs for ``page_key`` and ``role``."""
    return [q for q in PAGE_QUERIES.get(page_key, []) if role in q["allowed_roles"]]


def execute_analytics_query(query_id, raw_params=None, user=None):
    """Validate authorization and execute ``query_id`` against MySQL.

    Returns ``{"rows": [...], "columns": [...], "error": None}`` on success,
    or ``{"rows": [], "columns": [], "error": "..."}`` on permission/DB failure.
    """
    spec = QUERY_MAP.get(query_id)
    if not spec:
        return {"rows": [], "columns": [], "error": "Unknown analytical query: {}".format(query_id)}

    if not user or user.get("role") not in spec["allowed_roles"]:
        return {
            "rows": [],
            "columns": [],
            "error": "Access denied: your role ({}) is not authorized to run {}.".format(
                (user or {}).get("role", "guest"), query_id
            ),
        }

    params = _normalize_params(spec, raw_params, user)
    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(spec["sql"], params)
        raw_rows = cursor.fetchall()
        columns = [desc[0] for desc in (cursor.description or [])]
        rows = [
            {k: _serialize_value(v) for k, v in row.items()}
            for row in raw_rows
        ]
        return {"rows": rows, "columns": columns, "error": None}
    except Exception as exc:
        return {"rows": [], "columns": [], "error": db_queries.format_db_error(exc)}
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Admin-Only General SQL Query Console (strictly read-only, single statement)
# ---------------------------------------------------------------------------

_ALLOWED_ADMIN_SQL_STARTS = {"SELECT", "WITH", "SHOW", "DESCRIBE", "DESC", "EXPLAIN"}
_FORBIDDEN_ADMIN_SQL_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|REPLACE|RENAME|"
    r"GRANT|REVOKE|CALL|LOAD|LOCK|UNLOCK|KILL|FLUSH|RESET|HANDLER|PREPARE|EXECUTE|DEALLOCATE)\b"
    r"|\bINTO\s+(OUTFILE|DUMPFILE)\b",
    re.IGNORECASE,
)


def _strip_sql_literals_and_comments(sql):
    """Remove SQL comments and quoted string/identifier literals for safe static inspection."""
    out = []
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < n else ""
        # Block comment /* ... */
        if ch == "/" and nxt == "*":
            end = sql.find("*/", i + 2)
            if end == -1:
                break
            out.append(" ")
            i = end + 2
            continue
        # Line comment -- ... or # ...
        if (ch == "-" and nxt == "-") or ch == "#":
            nl = sql.find("\n", i)
            if nl == -1:
                break
            out.append("\n")
            i = nl + 1
            continue
        # Quoted string or backtick identifier
        if ch in ("'", '"', "`"):
            quote = ch
            i += 1
            while i < n:
                if sql[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                if sql[i] == quote:
                    if i + 1 < n and sql[i + 1] == quote:
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            out.append(" ")
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def validate_admin_sql(raw_sql):
    """Validate that ``raw_sql`` is a single, read-only analytical SQL statement.

    Returns ``(cleaned_sql, statement_type, error_message)``.
    """
    text = (raw_sql or "").strip()
    if not text:
        return None, None, "Please enter a SQL query before executing."

    # Allow a single optional trailing semicolon
    cleaned = text.rstrip()
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].rstrip()
    if not cleaned:
        return None, None, "Please enter a SQL query before executing."

    sanitized = _strip_sql_literals_and_comments(cleaned).strip()
    if not sanitized:
        return None, None, "Query contains only comments. Please enter a SQL statement."

    if ";" in sanitized:
        return None, None, "Only a single SQL statement is allowed per execution (remove extra semicolons)."

    first_token = sanitized.split()[0].upper()
    if first_token not in _ALLOWED_ADMIN_SQL_STARTS:
        return None, None, (
            "Only read-only queries are permitted in the Analytics SQL Console "
            "(SELECT, WITH, SHOW, DESCRIBE, EXPLAIN). Found '{}'.".format(first_token)
        )

    forbidden = _FORBIDDEN_ADMIN_SQL_RE.search(sanitized)
    if forbidden:
        return None, None, (
            "Write or administrative SQL keyword '{}' is blocked in this read-only console.".format(
                forbidden.group(0).upper()
            )
        )

    return cleaned, first_token, None


def execute_admin_sql(raw_sql, user=None, max_rows=500):
    """Execute a validated read-only SQL query for authenticated administrators only."""
    if not user or user.get("role") != "admin":
        return {
            "rows": [],
            "columns": [],
            "row_count": 0,
            "truncated": False,
            "elapsed_ms": 0.0,
            "statement_type": None,
            "error": "Access denied: Administrator privileges are required to use the SQL Query Console.",
        }

    cleaned_sql, stmt_type, val_err = validate_admin_sql(raw_sql)
    if val_err:
        return {
            "rows": [],
            "columns": [],
            "row_count": 0,
            "truncated": False,
            "elapsed_ms": 0.0,
            "statement_type": stmt_type,
            "error": val_err,
        }

    conn = None
    cursor = None
    t0 = time.perf_counter()
    try:
        conn = get_connection(bypass_backoff=True)
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("START TRANSACTION READ ONLY")
        except Exception:
            pass
        cursor.execute(cleaned_sql)
        fetched = cursor.fetchmany(max_rows + 1)
        truncated = len(fetched) > max_rows
        if truncated:
            fetched = fetched[:max_rows]
        columns = [desc[0] for desc in (cursor.description or [])]
        rows = [
            {k: _serialize_value(v) for k, v in row.items()}
            for row in fetched
        ]
        # Drain any unread rows so connection closes cleanly
        try:
            cursor.fetchall()
        except Exception:
            pass
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return {
            "rows": rows,
            "columns": columns,
            "row_count": len(rows),
            "truncated": truncated,
            "elapsed_ms": elapsed_ms,
            "statement_type": stmt_type,
            "error": None,
        }
    except Exception as exc:
        return {
            "rows": [],
            "columns": [],
            "row_count": 0,
            "truncated": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "statement_type": stmt_type,
            "error": db_queries.format_db_error(exc),
        }
    finally:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
