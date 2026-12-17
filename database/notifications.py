"""Role-aware live notifications and date-calendar match lookups from MySQL."""

import datetime

from database.connection import get_connection


def fetch_notifications(user):
    """Fetch relevant system notifications from ``crickettournament`` for ``user``.

    Returns a list of dicts:
        ``{"title": str, "detail": str, "badge": str, "tone": str, "href": str}``
    """
    if not user:
        return []

    role = user.get("role", "viewer")
    user_id = user.get("user_id")
    items = []

    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        # 1. Live & upcoming matches (relevant to all roles)
        cursor.execute(
            "SELECT m.match_id, m.match_date, m.status, m.stage, "
            "t1.team_name AS home_team, t2.team_name AS away_team, v.venue_name "
            "FROM Matches m "
            "JOIN Teams t1 ON t1.team_id = m.home_team_id "
            "JOIN Teams t2 ON t2.team_id = m.away_team_id "
            "JOIN Venues v ON v.venue_id = m.venue_id "
            "WHERE m.status IN ('live', 'scheduled') "
            "ORDER BY FIELD(m.status, 'live', 'scheduled'), m.match_date ASC "
            "LIMIT 4"
        )
        now_dt = datetime.datetime.now()
        for row in cursor.fetchall():
            is_live = row["status"] == "live"
            is_future = row["match_date"] >= now_dt if row.get("match_date") else False
            badge = "LIVE" if is_live else ("UPCOMING" if is_future else "OVERDUE")
            tone = "danger" if is_live else ("primary" if is_future else "warning")
            items.append({
                "title": "{} vs {}".format(row["home_team"], row["away_team"]),
                "detail": "{} · {} · {}".format(
                    row["match_date"].strftime("%d %b %Y %H:%M"),
                    row["venue_name"],
                    row["stage"],
                ),
                "badge": badge,
                "tone": tone,
                "href": "/analytics/matches",
            })

        # 2. Official-specific assigned matches
        if role == "official" and user_id is not None:
            cursor.execute(
                "SELECT m.match_id, m.match_date, m.status, mo.official_role, "
                "t1.team_name AS home_team, t2.team_name AS away_team "
                "FROM MatchOfficials mo "
                "JOIN Matches m ON m.match_id = mo.match_id "
                "JOIN Teams t1 ON t1.team_id = m.home_team_id "
                "JOIN Teams t2 ON t2.team_id = m.away_team_id "
                "WHERE mo.user_id = %s "
                "ORDER BY m.match_date DESC LIMIT 4",
                (user_id,),
            )
            for row in cursor.fetchall():
                items.append({
                    "title": "Assigned ({}) · Match #{}".format(
                        row["official_role"].replace("_", " ").title(),
                        row["match_id"],
                    ),
                    "detail": "{} vs {} · {}".format(
                        row["home_team"],
                        row["away_team"],
                        row["match_date"].strftime("%d %b %Y"),
                    ),
                    "badge": row["status"].upper(),
                    "tone": "info",
                    "href": "/analytics/tournaments",
                })

        # 3. Pending team registrations (admin & organiser only)
        if role in ("admin", "organiser"):
            cursor.execute(
                "SELECT tr.registration_id, tm.team_name, t.tournament_name, "
                "s.season_label, tr.registered_on "
                "FROM TeamRegistrations tr "
                "JOIN Teams tm ON tm.team_id = tr.team_id "
                "JOIN Seasons s ON s.season_id = tr.season_id "
                "JOIN Tournaments t ON t.tournament_id = s.tournament_id "
                "WHERE tr.status = 'pending' "
                "ORDER BY tr.registered_on DESC LIMIT 4"
            )
            for row in cursor.fetchall():
                items.append({
                    "title": "Pending Registration: {}".format(row["team_name"]),
                    "detail": "{} ({}) · Applied {}".format(
                        row["tournament_name"],
                        row["season_label"],
                        row["registered_on"].strftime("%d %b %Y"),
                    ),
                    "badge": "PENDING",
                    "tone": "warning",
                    "href": "/analytics/teams",
                })

        # 4. Ongoing / upcoming seasons (admin, organiser, viewer)
        if role in ("admin", "organiser", "viewer"):
            cursor.execute(
                "SELECT s.season_id, t.tournament_name, s.season_label, s.status, s.end_date "
                "FROM Seasons s "
                "JOIN Tournaments t ON t.tournament_id = s.tournament_id "
                "WHERE s.status IN ('ongoing', 'upcoming') "
                "ORDER BY FIELD(s.status, 'ongoing', 'upcoming'), s.start_date ASC LIMIT 3"
            )
            for row in cursor.fetchall():
                items.append({
                    "title": "{} · {}".format(row["tournament_name"], row["season_label"]),
                    "detail": "Status: {} · Ends {}".format(
                        row["status"].title(),
                        row["end_date"].strftime("%d %b %Y"),
                    ),
                    "badge": row["status"].upper(),
                    "tone": "success" if row["status"] == "ongoing" else "secondary",
                    "href": "/analytics/tournaments",
                })

        # 5. Recent disciplinary penalties (admin & official only)
        if role in ("admin", "official"):
            cursor.execute(
                "SELECT pen.penalty_id, pen.penalty_type, pen.penalty_date, p.full_name "
                "FROM Penalties pen "
                "JOIN Players p ON p.player_id = pen.player_id "
                "ORDER BY pen.penalty_date DESC, pen.penalty_id DESC LIMIT 2"
            )
            for row in cursor.fetchall():
                items.append({
                    "title": "Disciplinary {}: {}".format(
                        row["penalty_type"].replace("_", " ").title(),
                        row["full_name"],
                    ),
                    "detail": "Logged on {}".format(row["penalty_date"].strftime("%d %b %Y")),
                    "badge": "DISCIPLINE",
                    "tone": "danger" if row["penalty_type"] in ("suspend", "ban", "fine") else "warning",
                    "href": "/analytics/tournaments",
                })

    except Exception:
        return []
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

    return items


def fetch_calendar_overview(selected_date=None):
    """Fetch active season context and matches for the navbar calendar popover."""
    target_date = selected_date or datetime.date.today().isoformat()
    result = {
        "selected_date": target_date,
        "matches_on_date": [],
        "next_matches": [],
        "active_seasons": [],
    }
    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT m.match_id, m.match_date, m.status, m.stage, "
            "t1.team_name AS home_team, t2.team_name AS away_team, v.venue_name "
            "FROM Matches m "
            "JOIN Teams t1 ON t1.team_id = m.home_team_id "
            "JOIN Teams t2 ON t2.team_id = m.away_team_id "
            "JOIN Venues v ON v.venue_id = m.venue_id "
            "WHERE DATE(m.match_date) = %s "
            "ORDER BY m.match_date ASC",
            (target_date,),
        )
        result["matches_on_date"] = cursor.fetchall()

        cursor.execute(
            "SELECT m.match_id, m.match_date, m.status, "
            "t1.team_name AS home_team, t2.team_name AS away_team "
            "FROM Matches m "
            "JOIN Teams t1 ON t1.team_id = m.home_team_id "
            "JOIN Teams t2 ON t2.team_id = m.away_team_id "
            "ORDER BY m.match_date DESC LIMIT 3"
        )
        result["next_matches"] = cursor.fetchall()

        cursor.execute(
            "SELECT t.tournament_name, s.season_label, s.status, s.start_date, s.end_date "
            "FROM Seasons s "
            "JOIN Tournaments t ON t.tournament_id = s.tournament_id "
            "WHERE s.status IN ('ongoing', 'upcoming') "
            "ORDER BY s.start_date ASC LIMIT 3"
        )
        result["active_seasons"] = cursor.fetchall()
    except Exception:
        pass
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

    return result
