"""Admin-only General SQL Query Console inside the Analytics section.

Allows administrators to write and execute custom read-only SQL queries
(SELECT, WITH, SHOW, DESCRIBE, EXPLAIN), inspect tabular results, export CSV,
and open the database schema reference PDF in one click.
"""

from dash import dcc, html
import dash_bootstrap_components as dbc

from components.analytics_components import build_data_table, build_kpi_strip
from components.form_components import page_footer, page_header
from components.icons import BLUE, INK, WHITE, icon

SCHEMA_PDF_URL = "/assets/database_schema_reference.pdf"

SAMPLE_SQL_QUERIES = {
    "tables": "SHOW TABLES;",
    "players": (
        "SELECT player_id, full_name, nationality, playing_role, batting_style\n"
        "FROM Players\n"
        "ORDER BY full_name\n"
        "LIMIT 25;"
    ),
    "teams": (
        "SELECT team_id, team_name, category, city, founded_year, is_active\n"
        "FROM Teams\n"
        "ORDER BY team_name;"
    ),
    "matches": (
        "SELECT m.match_id, t1.team_name AS home_team, t2.team_name AS away_team,\n"
        "       m.match_date, m.stage, m.status, m.result_summary\n"
        "FROM Matches m\n"
        "JOIN Teams t1 ON t1.team_id = m.home_team_id\n"
        "JOIN Teams t2 ON t2.team_id = m.away_team_id\n"
        "ORDER BY m.match_date DESC\n"
        "LIMIT 20;"
    ),
    "standings": (
        "SELECT season_id, team_name, matches_played, wins, losses, points, net_run_rate, rank_position\n"
        "FROM vw_team_standings\n"
        "ORDER BY season_id, rank_position;"
    ),
}


def render_sql_ready_placeholder():
    """Initial prompt displayed before an admin clicks Execute SQL."""
    return dbc.Card(
        dbc.CardBody(
            [
                html.Div(
                    icon("database", 28, BLUE),
                    className="mb-2 d-flex justify-content-center",
                ),
                html.H6("Ready to Run Custom SQL", className="fw-bold text-dark mb-1"),
                html.P(
                    "Type a read-only SQL query above (or pick a quick starter template), "
                    "open the Schema PDF for table/column names, and click 'Execute SQL'.",
                    className="text-muted small mb-0",
                ),
            ],
            className="text-center py-5",
        ),
        className="form-card",
    )


def render_admin_sql_results(result):
    """Render KPI summary strip and sortable DataTable for an admin SQL result."""
    if result.get("error"):
        return dbc.Alert(
            [
                html.Div(
                    [icon("alert", 16, "#B42318"), html.Strong("SQL Execution Error")],
                    className="alert-line",
                ),
                html.Small(result["error"], className="alert-note"),
            ],
            color="danger",
            className="form-alert mt-0",
        )

    rows = result.get("rows", [])
    columns = result.get("columns", [])
    truncated = bool(result.get("truncated"))
    elapsed_ms = result.get("elapsed_ms", 0.0)
    stmt_type = result.get("statement_type") or "SQL"

    row_sub = "Showing first {} rows (truncated)".format(len(rows)) if truncated else "Complete result set"
    kpis = build_kpi_strip([
        {"label": "Statement", "value": stmt_type, "sub": "Read-Only Transaction", "tone": "navy"},
        {"label": "Rows Returned", "value": len(rows), "sub": row_sub, "tone": "blue"},
        {"label": "Columns", "value": len(columns), "sub": "Result fields", "tone": "green"},
        {"label": "Execution Time", "value": "{} ms".format(elapsed_ms), "sub": "Live MySQL", "tone": "amber"},
    ])

    children = [kpis]
    if truncated:
        children.append(
            dbc.Alert(
                "Result truncated to 500 rows for browser performance. Add a LIMIT clause or narrower WHERE filter to view specific rows.",
                color="info",
                className="py-2 px-3 small mb-3",
            )
        )

    children.append(
        dbc.Card(
            [
                html.Div(
                    [
                        html.Span(icon("layers", 16, BLUE), className="me-2"),
                        html.Strong("SQL Query Results"),
                        html.Span(" ({} rows)".format(len(rows)), className="text-muted ms-1 small"),
                    ],
                    className="analytics-subhead",
                ),
                dbc.CardBody(
                    build_data_table(rows, columns, "table-admin-sql"),
                    className="p-3",
                ),
            ],
            className="analytics-table-card",
        )
    )
    return html.Div(children)


def build_sql_console_layout(user):
    """Build the Admin-Only General SQL Query Console workspace."""
    if not user or user.get("role") != "admin":
        return html.Div(
            [
                page_header(
                    "Access Restricted",
                    "Administrator privileges are required for the SQL Query Console",
                    "lock",
                    badge="Admin Only",
                ),
                dbc.Alert(
                    "Only administrators can access the General SQL Query Console.",
                    color="danger",
                ),
            ],
            className="page-inner",
        )

    sample_chips = [
        dbc.Button(
            label,
            id={"type": "admin-sql-sample", "key": key},
            color="light",
            size="sm",
            className="border text-dark small",
            n_clicks=0,
        )
        for key, label in [
            ("tables", "Show Tables"),
            ("players", "Players"),
            ("teams", "Teams"),
            ("matches", "Recent Matches"),
            ("standings", "Standings View"),
        ]
    ]

    return html.Div(
        [
            page_header(
                "General SQL Query Console",
                "Write custom read-only SQL queries directly against the cricket database",
                "database",
                badge="Admin Only",
            ),
            dbc.Card(
                [
                    html.Div(
                        [
                            html.Span(icon("database", 18, BLUE), className="form-icon"),
                            html.Div(
                                [
                                    html.H5("Custom SQL Editor", className="form-card-title"),
                                    html.P(
                                        "Supports SELECT, WITH (CTE), SHOW, DESCRIBE, and EXPLAIN statements. "
                                        "Open the Database Schema PDF to inspect table and column names.",
                                        className="form-subtitle",
                                    ),
                                ],
                                style={"flex": "1", "minWidth": 0},
                            ),
                            html.A(
                                [icon("file-text", 15, BLUE), html.Span("View Schema (PDF)")],
                                id="btn-admin-sql-schema-pdf",
                                href=SCHEMA_PDF_URL,
                                target="_blank",
                                rel="noopener noreferrer",
                                className="btn btn-outline-primary btn-update d-inline-flex align-items-center gap-2 text-decoration-none",
                                title="Open Database Schema Reference PDF in a new tab",
                            ),
                        ],
                        className="form-card-header",
                    ),
                    dbc.CardBody(
                        [
                            html.Div(
                                [
                                    html.Span("Quick templates:", className="small text-muted fw-semibold me-1"),
                                    *sample_chips,
                                ],
                                className="d-flex flex-wrap align-items-center gap-2 mb-3",
                            ),
                            html.Label("SQL Query", className="form-label"),
                            dbc.Textarea(
                                id="admin-sql-input",
                                value="",
                                placeholder="Example:\nSELECT p.full_name, SUM(pa.runs_scored) AS total_runs\nFROM PlayerAppearances pa\nJOIN Lineups l ON l.lineup_id = pa.lineup_id\nJOIN Players p ON p.player_id = l.player_id\nGROUP BY p.player_id, p.full_name\nORDER BY total_runs DESC\nLIMIT 10;",
                                rows=7,
                                spellCheck=False,
                                class_name="input-control",
                                style={
                                    "fontFamily": "Consolas, 'Courier New', monospace",
                                    "fontSize": "13px",
                                    "lineHeight": "1.5",
                                    "backgroundColor": "#F8FAFE",
                                    "color": "#0F172A",
                                },
                            ),
                            html.Div(
                                [
                                    dbc.Button(
                                        [icon("filter", 14, WHITE), html.Span("Execute SQL")],
                                        id="btn-admin-sql-run",
                                        color="primary",
                                        className="btn-save",
                                        n_clicks=0,
                                    ),
                                    dbc.Button(
                                        [icon("refresh", 14, INK), html.Span("Clear")],
                                        id="btn-admin-sql-clear",
                                        color="secondary",
                                        outline=True,
                                        className="btn-reset",
                                        n_clicks=0,
                                    ),
                                    dbc.Button(
                                        [icon("download", 14, BLUE), html.Span("Export CSV")],
                                        id="btn-admin-sql-export",
                                        color="primary",
                                        outline=True,
                                        className="btn-update",
                                        n_clicks=0,
                                    ),
                                    html.Span(
                                        [icon("shield", 14, BLUE), html.Span(" Read-only mode · Max 500 rows", className="ms-1")],
                                        className="small text-muted ms-auto d-inline-flex align-items-center",
                                    ),
                                ],
                                className="d-flex flex-wrap align-items-center gap-2 mt-3",
                            ),
                        ],
                        className="form-card-body",
                    ),
                ],
                className="form-card mb-4",
            ),
            dcc.Download(id="admin-sql-download"),
            dcc.Loading(
                html.Div(
                    id="admin-sql-output",
                    children=render_sql_ready_placeholder(),
                ),
                type="dot",
                color=BLUE,
            ),
            page_footer(),
        ],
        className="page-inner analytics-page-inner",
    )
