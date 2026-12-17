"""Top navigation bar with live DB status, interactive Date/Calendar, Notifications, and User Profile."""

import datetime

from dash import dcc, html
import dash_bootstrap_components as dbc

from components.icons import BLUE, INFO, INK, WHITE, brand_mark, icon
from config import APP_NAME
from database.auth import get_role_description, get_role_label, user_initials


def build_navbar(user=None):
    """Sticky top bar rendered for the authenticated ``user``."""
    today = datetime.date.today()
    today_label = today.strftime("%a, %d %b %Y")
    today_iso = today.isoformat()

    username = (user or {}).get("username", "User")
    email = (user or {}).get("email", "")
    role = (user or {}).get("role", "viewer")
    created_at = (user or {}).get("created_at", "")
    initials = user_initials(username)
    role_label = get_role_label(role)

    return html.Header(
        className="topbar",
        children=[
            dbc.Button(
                icon("list", 18, INK),
                id="navbar-toggler",
                color="light",
                className="topbar-burger",
                n_clicks=0,
                title="Toggle navigation menu",
            ),
            dcc.Link(
                [
                    html.Span(brand_mark(30), className="topbar-brand"),
                    html.Span(APP_NAME, className="topbar-brand-name d-none d-md-inline ms-2"),
                ],
                href="/",
                className="d-inline-flex align-items-center text-decoration-none",
            ),
            html.Span(className="topbar-brand-divider d-none d-md-inline"),
            html.Div(
                [
                    html.H4(id="navbar-title", children="Analytics Overview Dashboard"),
                    html.P(
                        id="navbar-subtitle",
                        children="Live tournament KPIs, standings, leaders, and upcoming fixtures",
                        className="topbar-sub",
                    ),
                ],
                className="topbar-heading",
            ),
            html.Div(
                className="topbar-right",
                children=[
                    # Live database connection symbol (green = connected, red = disconnected)
                    html.Span(
                        icon("database", 18, "#94A3B8", stroke_width=2.1),
                        id="navbar-db-status",
                        className="topbar-db-icon",
                        title="Checking database connection...",
                    ),

                    # Interactive Date & Calendar button + Popover
                    dbc.Button(
                        [
                            icon("calendar", 15, INFO),
                            html.Span(today_label, id="navbar-date-text", className="d-none d-sm-inline"),
                        ],
                        id="navbar-date-btn",
                        color="light",
                        className="topbar-chip-btn",
                        n_clicks=0,
                        title="Open Match Calendar",
                    ),
                    dbc.Popover(
                        [
                            dbc.PopoverHeader(
                                [icon("calendar", 15, BLUE), html.Span("Match Calendar Lookup", className="ms-2")],
                                className="d-flex align-items-center fw-bold",
                            ),
                            dbc.PopoverBody(
                                [
                                    html.Div(
                                        "Today: {}".format(today.strftime("%A, %d %B %Y")),
                                        className="small fw-semibold text-primary mb-2",
                                    ),
                                    html.Label("Inspect Matches on Date", className="form-label mb-1"),
                                    dbc.Input(
                                        id="navbar-calendar-date",
                                        type="date",
                                        value=today_iso,
                                        size="sm",
                                        class_name="input-control mb-2",
                                    ),
                                    html.Div(id="navbar-calendar-results", className="calendar-popover-list"),
                                    dcc.Link(
                                        "Open Full Match Schedule ->",
                                        href="/analytics/matches",
                                        className="quick-open d-inline-block mt-2",
                                    ),
                                ],
                                className="navbar-popover-body",
                            ),
                        ],
                        target="navbar-date-btn",
                        id="navbar-date-popover",
                        trigger="legacy",
                        placement="bottom",
                    ),

                    # Interactive Notification Bell + Popover
                    dbc.Button(
                        [
                            icon("bell", 17, INK),
                            html.Span("0", id="navbar-bell-badge", className="bell-count-badge"),
                        ],
                        id="navbar-bell-btn",
                        color="light",
                        className="topbar-bell",
                        n_clicks=0,
                        title="System Notifications",
                    ),
                    dbc.Popover(
                        [
                            dbc.PopoverHeader(
                                [
                                    html.Span([icon("bell", 14, BLUE), html.Span("Notifications", className="ms-2")]),
                                    dbc.Button(
                                        icon("refresh", 13, INK),
                                        id="navbar-notif-refresh",
                                        color="link",
                                        size="sm",
                                        className="p-0 ms-auto",
                                        title="Refresh notifications",
                                    ),
                                ],
                                className="d-flex align-items-center fw-bold",
                            ),
                            dbc.PopoverBody(
                                html.Div(id="navbar-notif-list", className="notif-list"),
                                className="navbar-popover-body p-2",
                            ),
                        ],
                        target="navbar-bell-btn",
                        id="navbar-bell-popover",
                        trigger="legacy",
                        placement="bottom-end",
                    ),

                    # Dynamic Logged-In User Profile Button + Dropdown Popover
                    dbc.Button(
                        [
                            html.Span(initials, className="topbar-avatar"),
                            html.Div(
                                [
                                    html.Div(username, id="navbar-user-name", className="topbar-user-name"),
                                    html.Div(role_label, id="navbar-user-role", className="topbar-user-role"),
                                ],
                                className="d-none d-md-block text-start",
                            ),
                            html.Span(icon("chevron-down", 14, INK), className="d-none d-md-inline ms-1"),
                        ],
                        id="navbar-profile-btn",
                        color="link",
                        className="topbar-user text-decoration-none",
                        n_clicks=0,
                    ),
                    dbc.Popover(
                        [
                            dbc.PopoverBody(
                                [
                                    html.Div(
                                        [
                                            html.Div(initials, className="topbar-avatar me-2"),
                                            html.Div(
                                                [
                                                    html.Div(username, className="fw-bold text-dark"),
                                                    html.Div(email, className="small text-muted"),
                                                    html.Span(role_label, className="role-pill mt-1"),
                                                ]
                                            ),
                                        ],
                                        className="d-flex align-items-center pb-2 mb-2 border-bottom",
                                    ),
                                    dbc.Button(
                                        [icon("user", 14, BLUE), html.Span("My Profile & Change Password")],
                                        id="btn-open-profile-modal",
                                        color="light",
                                        className="w-100 justify-content-start mb-2 profile-menu-btn",
                                        n_clicks=0,
                                    ),
                                    dcc.Link(
                                        [icon("users", 14, BLUE), html.Span("Manage Users & Passwords")],
                                        href="/users",
                                        className="btn btn-light w-100 d-flex align-items-center gap-2 justify-content-start mb-2 profile-menu-btn text-decoration-none",
                                    ) if role == "admin" else None,
                                    dbc.Button(
                                        [icon("log-out", 14, WHITE), html.Span("Sign Out")],
                                        id="btn-logout",
                                        color="danger",
                                        className="w-100 justify-content-center",
                                        n_clicks=0,
                                    ),
                                ],
                                className="p-2",
                                style={"minWidth": "240px"},
                            ),
                        ],
                        target="navbar-profile-btn",
                        id="navbar-profile-popover",
                        trigger="legacy",
                        placement="bottom-end",
                    ),

                    # Profile & Permissions Modal
                    dbc.Modal(
                        [
                            dbc.ModalHeader(dbc.ModalTitle("Authenticated User Profile")),
                            dbc.ModalBody(
                                [
                                    html.Div(
                                        [
                                            html.Div(initials, className="player-badge", style={"width": "72px", "height": "72px", "fontSize": "22px", "margin": "0 auto 12px"}),
                                            html.H5(username, className="text-center mb-1"),
                                            html.P(email, className="text-center text-muted small mb-3"),
                                        ]
                                    ),
                                    dbc.ListGroup(
                                        [
                                            dbc.ListGroupItem([html.Strong("Assigned Role: "), html.Span(role_label, className="role-pill ms-1")]),
                                            dbc.ListGroupItem([html.Strong("Database Account Created: "), html.Span(created_at or "N/A")]),
                                            dbc.ListGroupItem([html.Strong("Permissions Scope: "), html.Span(get_role_description(role), className="small text-muted")]),
                                        ],
                                        flush=True,
                                    ),
                                    html.Hr(className="my-3"),
                                    html.Div(
                                        [
                                            html.Div(
                                                [icon("lock", 15, BLUE), html.Span("Change My Password", className="ms-2 fw-bold")],
                                                className="d-flex align-items-center mb-2",
                                            ),
                                            html.P(
                                                "Update your own login password. Your current password is required for verification.",
                                                className="small text-muted mb-3",
                                            ),
                                            html.Div(
                                                [
                                                    html.Label("Current Password", className="form-label small mb-1"),
                                                    dbc.Input(
                                                        id="self-pw-current",
                                                        type="password",
                                                        placeholder="Enter current password",
                                                        class_name="input-control",
                                                    ),
                                                ],
                                                className="mb-2",
                                            ),
                                            dbc.Row(
                                                [
                                                    dbc.Col(
                                                        [
                                                            html.Label("New Password", className="form-label small mb-1"),
                                                            dbc.Input(
                                                                id="self-pw-new",
                                                                type="password",
                                                                placeholder="Min 6 characters",
                                                                class_name="input-control",
                                                            ),
                                                        ],
                                                        sm=6,
                                                        class_name="mb-2",
                                                    ),
                                                    dbc.Col(
                                                        [
                                                            html.Label("Confirm New Password", className="form-label small mb-1"),
                                                            dbc.Input(
                                                                id="self-pw-confirm",
                                                                type="password",
                                                                placeholder="Re-enter new password",
                                                                class_name="input-control",
                                                            ),
                                                        ],
                                                        sm=6,
                                                        class_name="mb-2",
                                                    ),
                                                ]
                                            ),
                                            dbc.Switch(
                                                id="self-pw-show",
                                                label="Show password characters",
                                                value=False,
                                                className="small mb-2",
                                            ),
                                            dbc.Button(
                                                [icon("lock", 14, WHITE), html.Span("Update My Password")],
                                                id="btn-self-pw-submit",
                                                color="primary",
                                                className="btn-save w-100 justify-content-center mb-2",
                                                n_clicks=0,
                                            ),
                                            dbc.Alert(
                                                id="self-pw-alert",
                                                is_open=False,
                                                className="form-alert mb-0 mt-2",
                                            ),
                                        ]
                                    ),
                                ]
                            ),
                            dbc.ModalFooter(
                                dbc.Button("Close", id="btn-close-profile-modal", color="secondary", n_clicks=0)
                            ),
                        ],
                        id="profile-modal",
                        is_open=False,
                        centered=True,
                    ),
                ],
            ),
        ],
    )
