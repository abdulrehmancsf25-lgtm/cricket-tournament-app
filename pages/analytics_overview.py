"""Clean, role-aware Dashboard Overview (landing page after sign-in)."""

from dash import dcc, html
import dash_bootstrap_components as dbc

from components.analytics_components import (
    build_chart_figure,
    build_data_table,
    build_kpi_strip,
)
from components.icons import BLUE, WHITE, icon
from config import ANALYTICS_PAGES
from database.analytics_queries import QUERY_MAP, execute_analytics_query
from database.auth import get_role_description, get_role_label
from database.connection import get_connection


def _fetch_overview_counts():
    """Fetch top-level entity counts directly from MySQL, separating upcoming vs overdue fixtures (Item 18)."""
    defaults = {
        "tournaments": 0, "seasons": 0, "teams": 0, "players": 0,
        "matches": 0, "completed": 0, "live": 0, "upcoming": 0, "overdue": 0,
    }
    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT "
            "(SELECT COUNT(*) FROM Tournaments) AS tournaments, "
            "(SELECT COUNT(*) FROM Seasons) AS seasons, "
            "(SELECT COUNT(*) FROM Teams WHERE is_active = 1) AS teams, "
            "(SELECT COUNT(*) FROM Players) AS players, "
            "(SELECT COUNT(*) FROM Matches) AS matches, "
            "(SELECT COUNT(*) FROM Matches WHERE status = 'completed') AS completed, "
            "(SELECT COUNT(*) FROM Matches WHERE status = 'live') AS live, "
            "(SELECT COUNT(*) FROM Matches WHERE status = 'scheduled' AND match_date >= NOW()) AS upcoming, "
            "(SELECT COUNT(*) FROM Matches WHERE status = 'scheduled' AND match_date < NOW()) AS overdue"
        )
        row = cursor.fetchone()
        return row or defaults
    except Exception:
        return defaults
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


def _fetch_scheduled_and_live_fixtures():
    """Fetch live, upcoming (future), and overdue scheduled fixtures with accurate schedule state."""
    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT m.match_id, DATE_FORMAT(m.match_date, '%Y-%m-%d %H:%i') AS match_date, "
            "CONCAT(t1.team_name, ' vs ', t2.team_name) AS fixture, "
            "v.venue_name AS venue, "
            "CASE "
            "  WHEN m.status = 'live' THEN 'Live' "
            "  WHEN m.match_date >= NOW() THEN 'Upcoming' "
            "  ELSE 'Overdue (Past Scheduled)' "
            "END AS schedule_state "
            "FROM Matches m "
            "JOIN Teams t1 ON t1.team_id = m.home_team_id "
            "JOIN Teams t2 ON t2.team_id = m.away_team_id "
            "JOIN Venues v ON v.venue_id = m.venue_id "
            "WHERE m.status IN ('live', 'scheduled') "
            "ORDER BY FIELD(m.status, 'live', 'scheduled'), (m.match_date < NOW()) ASC, m.match_date ASC "
            "LIMIT 10"
        )
        rows = cursor.fetchall()
        cols = ["match_id", "match_date", "fixture", "venue", "schedule_state"]
        return {"rows": rows, "columns": cols}
    except Exception:
        return {"rows": [], "columns": []}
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


def build_overview_layout(user):
    """Build the live, role-customized Overview Dashboard."""
    role = (user or {}).get("role", "viewer")
    username = (user or {}).get("username", "User")
    counts = _fetch_overview_counts()

    match_sub_parts = ["{} completed".format(counts["completed"])]
    if counts.get("live"):
        match_sub_parts.append("{} live".format(counts["live"]))
    match_sub_parts.append("{} upcoming".format(counts["upcoming"]))
    if counts.get("overdue"):
        match_sub_parts.append("{} overdue".format(counts["overdue"]))

    kpi_items = [
        {"label": "Tournaments", "value": counts["tournaments"], "sub": "Competitions", "tone": "navy"},
        {"label": "Seasons", "value": counts["seasons"], "sub": "Configured seasons", "tone": "blue"},
        {"label": "Active Teams", "value": counts["teams"], "sub": "Registered clubs", "tone": "green"},
        {"label": "Players", "value": counts["players"], "sub": "Squad pool", "tone": "blue"},
        {"label": "Matches", "value": counts["matches"], "sub": " · ".join(match_sub_parts), "tone": "amber"},
    ]

    # Live data blocks powered by our curated queries
    standings_res = execute_analytics_query("team_points_table", {}, user)
    bat_res = execute_analytics_query("bat_top_scorers", {"limit": 5}, user)
    bowl_res = execute_analytics_query("bowl_top_wickets", {"limit": 5}, user)
    recent_res = execute_analytics_query("mat_schedule_results", {"match_status": "completed"}, user)
    upcoming_res = _fetch_scheduled_and_live_fixtures()

    standings_fig = build_chart_figure(QUERY_MAP["team_points_table"], standings_res["rows"])
    bat_fig = build_chart_figure(QUERY_MAP["bat_top_scorers"], bat_res["rows"])
    bowl_fig = build_chart_figure(QUERY_MAP["bowl_top_wickets"], bowl_res["rows"])

    # Quick navigation cards to the 7 clean analytics categories
    cat_cards = []
    for p in ANALYTICS_PAGES:
        if p["key"] == "analytics_overview" or role not in p["roles"]:
            continue
        cat_cards.append(
            dcc.Link(
                [
                    html.Div(
                        [
                            html.Span(icon(p["icon"], 17, BLUE), className="quick-icon"),
                            html.Span(p["label"], className="quick-title"),
                        ],
                        className="quick-head",
                    ),
                    html.P(p["desc"], className="quick-desc"),
                    html.Span("Open reports", className="quick-open"),
                ],
                href=p["path"],
                className="quick-card",
            )
        )

    hero_actions = [
        dcc.Link(
            dbc.Button([icon("trending-up", 15, WHITE), html.Span("Batting Leaders")], color="primary", className="btn-save"),
            href="/analytics/batting",
        ),
        dcc.Link(
            dbc.Button([icon("flag", 15, BLUE), html.Span("Points Table")], color="light", className="btn-update"),
            href="/analytics/teams",
        ),
    ]
    if role in {"admin", "organiser", "official"}:
        hero_actions.append(
            dcc.Link(
                dbc.Button([icon("edit", 15, BLUE), html.Span("Data Entry Console")], color="light", className="btn-update"),
                href="/home",
            )
        )

    return html.Div(
        [
            html.Div(
                className="hero",
                children=[
                    html.Img(src="/assets/images/hero-cricket.svg", className="hero-art", alt="Cricket stadium"),
                    html.Span("{} · {}".format(get_role_label(role), username), className="hero-kicker"),
                    html.H1("Cricket Analytics Dashboard"),
                    html.P(get_role_description(role)),
                    html.Div(hero_actions, className="d-flex gap-2 flex-wrap mt-3"),
                ],
            ),
            build_kpi_strip(kpi_items),
            # Row 1: Top Run Scorers + Top Wicket Takers
            dbc.Row(
                [
                    dbc.Col(
                        dbc.Card(
                            [
                                html.Div(
                                    [
                                        icon("trending-up", 17, BLUE),
                                        html.Strong("Top Run Scorers", className="ms-2"),
                                        dcc.Link("All Batting Reports", href="/analytics/batting", className="ms-auto quick-open"),
                                    ],
                                    className="analytics-subhead",
                                ),
                                dbc.CardBody(
                                    dcc.Graph(figure=bat_fig, config={"displayModeBar": False})
                                    if bat_fig else html.Div("No batting data available yet.", className="text-muted small p-3"),
                                    className="p-2",
                                ),
                            ],
                            className="analytics-chart-card h-100",
                        ),
                        lg=6, md=12,
                    ),
                    dbc.Col(
                        dbc.Card(
                            [
                                html.Div(
                                    [
                                        icon("target", 17, BLUE),
                                        html.Strong("Top Wicket Takers", className="ms-2"),
                                        dcc.Link("All Bowling Reports", href="/analytics/bowling", className="ms-auto quick-open"),
                                    ],
                                    className="analytics-subhead",
                                ),
                                dbc.CardBody(
                                    dcc.Graph(figure=bowl_fig, config={"displayModeBar": False})
                                    if bowl_fig else html.Div("No bowling data available yet.", className="text-muted small p-3"),
                                    className="p-2",
                                ),
                            ],
                            className="analytics-chart-card h-100",
                        ),
                        lg=6, md=12,
                    ),
                ],
                class_name="g-4 mb-4",
            ),
            # Row 2: Points Table + Chart
            dbc.Row(
                [
                    dbc.Col(
                        dbc.Card(
                            [
                                html.Div(
                                    [
                                        icon("flag", 17, BLUE),
                                        html.Strong("Season Standings", className="ms-2"),
                                        dcc.Link("Teams & Standings", href="/analytics/teams", className="ms-auto quick-open"),
                                    ],
                                    className="analytics-subhead",
                                ),
                                dbc.CardBody(build_data_table(standings_res["rows"], standings_res["columns"], "ov-standings-tbl")),
                            ],
                            className="analytics-table-card h-100",
                        ),
                        lg=7, md=12,
                    ),
                    dbc.Col(
                        dbc.Card(
                            [
                                html.Div(
                                    [icon("bar-chart", 17, BLUE), html.Strong("Points & Wins", className="ms-2")],
                                    className="analytics-subhead",
                                ),
                                dbc.CardBody(
                                    dcc.Graph(figure=standings_fig, config={"displayModeBar": False})
                                    if standings_fig else html.Div("No standings data available yet.", className="text-muted small p-3"),
                                    className="p-2",
                                ),
                            ],
                            className="analytics-chart-card h-100",
                        ),
                        lg=5, md=12,
                    ),
                ],
                class_name="g-4 mb-4",
            ),
            # Row 3: Recent Results & Upcoming Fixtures
            dbc.Row(
                [
                    dbc.Col(
                        dbc.Card(
                            [
                                html.Div(
                                    [
                                        icon("check", 17, BLUE),
                                        html.Strong("Recent Match Results", className="ms-2"),
                                        dcc.Link("Matches & Venues", href="/analytics/matches", className="ms-auto quick-open"),
                                    ],
                                    className="analytics-subhead",
                                ),
                                dbc.CardBody(build_data_table(recent_res["rows"], recent_res["columns"], "ov-recent-tbl")),
                            ],
                            className="analytics-table-card h-100",
                        ),
                        lg=7, md=12,
                    ),
                    dbc.Col(
                        dbc.Card(
                            [
                                html.Div(
                                    [
                                        icon("calendar", 17, BLUE),
                                        html.Strong("Live, Upcoming & Overdue Fixtures", className="ms-2"),
                                        dcc.Link("Full Schedule", href="/analytics/matches", className="ms-auto quick-open"),
                                    ],
                                    className="analytics-subhead",
                                ),
                                dbc.CardBody(build_data_table(upcoming_res["rows"], upcoming_res["columns"], "ov-upcoming-tbl")),
                            ],
                            className="analytics-table-card h-100",
                        ),
                        lg=5, md=12,
                    ),
                ],
                class_name="g-4 mb-4",
            ),
            html.H3("Explore Reports by Category", className="home-section-title"),
            html.P(
                "100 live analytical reports organized into 7 simple categories.",
                className="home-section-sub",
            ),
            html.Div(cat_cards, className="quick-grid"),
        ],
        className="page-inner analytics-page-inner",
    )
