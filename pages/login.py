"""Dedicated authentication login page."""

from dash import dcc, html
import dash_bootstrap_components as dbc

from components.icons import BLUE, INK, WHITE, brand_mark, icon
from config import APP_NAME, VERSION
from database.connection import check_connection


def build_login_layout():
    """Render the responsive full-screen login interface."""
    ok, detail = check_connection()
    db_icon_color = "#22C55E" if ok else "#EF4444"
    db_icon_cls = "login-db-indicator connected" if ok else "login-db-indicator offline"
    db_tooltip = (
        "Database connected"
        if ok else "Database disconnected ({})".format(detail)
    )

    return html.Div(
        className="login-shell",
        children=[
            html.Div(
                className="login-card-wrap",
                children=[
                    # Left brand panel
                    html.Div(
                        className="login-brand-panel",
                        children=[
                            html.Div(
                                [
                                    brand_mark(46),
                                    html.Div(
                                        [
                                            html.Div(APP_NAME, className="login-brand-name"),
                                            html.Div("Cricket Management Platform", className="login-brand-tag"),
                                        ]
                                    ),
                                ],
                                className="login-brand-row",
                            ),
                            html.H2(
                                "Cricket Tournament Management & Insights",
                                className="login-hero-title",
                            ),
                            html.P(
                                "Manage tournaments, teams, player rosters, match schedules, "
                                "and live scorecards while tracking performance across every season.",
                                className="login-hero-desc",
                            ),
                            html.Div(
                                [
                                    html.Div(
                                        [icon("trophy", 16, "#8CC0FF"), html.Span("Complete Tournament, Season & Match Scheduling")],
                                        className="login-feature-item",
                                    ),
                                    html.Div(
                                        [icon("bar-chart", 16, "#8CC0FF"), html.Span("In-Depth Batting, Bowling & Team Performance Tracking")],
                                        className="login-feature-item",
                                    ),
                                    html.Div(
                                        [icon("shield", 16, "#8CC0FF"), html.Span("Tailored Access for Admins, Organisers, Officials & Viewers")],
                                        className="login-feature-item",
                                    ),
                                ],
                                className="login-feature-list",
                            ),
                            html.Div(
                                icon("database", 20, db_icon_color, stroke_width=2.1),
                                className=db_icon_cls,
                                title=db_tooltip,
                                **{"aria-label": db_tooltip},
                            ),
                        ],
                    ),
                    # Right sign-in form panel
                    html.Div(
                        className="login-form-panel",
                        children=[
                            html.Div(
                                [
                                    html.Span(icon("lock", 20, BLUE), className="form-icon"),
                                    html.Div(
                                        [
                                            html.H3("Sign In", className="login-form-title"),
                                            html.P(
                                                "Use your username or email address to continue.",
                                                className="login-form-sub",
                                            ),
                                        ]
                                    ),
                                ],
                                className="d-flex align-items-center gap-3 mb-4",
                            ),
                            html.Div(
                                [
                                    html.Label("Username or Email", className="form-label"),
                                    dbc.Input(
                                        id="login-identifier",
                                        type="text",
                                        placeholder="Enter username or email",
                                        autoFocus=True,
                                        n_submit=0,
                                        class_name="input-control",
                                    ),
                                ],
                                className="mb-3",
                            ),
                            html.Div(
                                [
                                    html.Label("Password", className="form-label"),
                                    dbc.InputGroup(
                                        [
                                            dbc.Input(
                                                id="login-password",
                                                type="password",
                                                placeholder="Enter your password",
                                                n_submit=0,
                                                class_name="input-control",
                                            ),
                                            dbc.Button(
                                                icon("eye", 16, INK),
                                                id="login-toggle-pw",
                                                color="light",
                                                className="login-eye-btn",
                                                n_clicks=0,
                                                title="Show or hide password",
                                            ),
                                        ],
                                    ),
                                ],
                                className="mb-4",
                            ),
                            dcc.Loading(
                                html.Div(
                                    [
                                        dbc.Button(
                                            [icon("lock", 15, WHITE), html.Span("Sign In to Dashboard")],
                                            id="login-submit-btn",
                                            color="primary",
                                            className="btn-save w-100 justify-content-center",
                                            n_clicks=0,
                                        ),
                                        dbc.Alert(
                                            id="login-alert",
                                            is_open=False,
                                            color="danger",
                                            className="form-alert mt-3",
                                        ),
                                    ]
                                ),
                                type="dot",
                                color=BLUE,
                            ),
                            html.Div(
                                "{} · Secure Sign-In · v{}".format(APP_NAME, VERSION),
                                className="login-footer-note",
                            ),
                        ],
                    ),
                ],
            )
        ],
    )
