"""Authentication, session lifecycle, profile modal, calendar popover, and notification callbacks."""

from dash import Input, Output, State, callback_context, dcc, html, no_update
import dash_bootstrap_components as dbc

from components.icons import BLUE, INK, icon
from database.auth import (
    admin_change_user_password,
    authenticate_user,
    change_own_password,
    fetch_all_users,
    get_current_user,
    login_user_session,
    logout_user_session,
)
from database.notifications import fetch_calendar_overview, fetch_notifications
from layouts.main_layout import build_app_root


def register_auth_callbacks(app):
    """Register login, logout, session shell, profile modal, calendar, and notification callbacks."""

    # 1. Show / Hide password toggle on login page
    @app.callback(
        [
            Output("login-password", "type"),
            Output("login-toggle-pw", "children"),
        ],
        Input("login-toggle-pw", "n_clicks"),
        State("login-password", "type"),
        prevent_initial_call=True,
    )
    def toggle_password_visibility(_n_clicks, current_type):
        if current_type == "password":
            return "text", icon("eye-off", 16, BLUE)
        return "password", icon("eye", 16, INK)

    # 2. Authenticate against MySQL `users` table (supports username OR email)
    @app.callback(
        [
            Output("login-alert", "children"),
            Output("login-alert", "is_open"),
            Output("auth-signal", "data"),
            Output("url", "pathname", allow_duplicate=True),
        ],
        [
            Input("login-submit-btn", "n_clicks"),
            Input("login-identifier", "n_submit"),
            Input("login-password", "n_submit"),
        ],
        [
            State("login-identifier", "value"),
            State("login-password", "value"),
            State("auth-signal", "data"),
        ],
        prevent_initial_call=True,
    )
    def handle_login(btn_clicks, id_submit, pw_submit, identifier, password, signal):
        if not any([btn_clicks, id_submit, pw_submit]):
            return no_update, no_update, no_update, no_update

        user_info, err = authenticate_user(identifier, password)
        if err:
            return (
                html.Div([icon("alert", 15, "#B42318"), html.Span(err, className="ms-2")], className="d-flex align-items-center"),
                True,
                no_update,
                no_update,
            )

        login_user_session(user_info)
        return "", False, (signal or 0) + 1, "/"

    # 3. Logout button -> clear Flask server-side session and reset shell
    @app.callback(
        [
            Output("auth-signal", "data", allow_duplicate=True),
            Output("url", "pathname", allow_duplicate=True),
        ],
        Input("btn-logout", "n_clicks"),
        State("auth-signal", "data"),
        prevent_initial_call=True,
    )
    def handle_logout(n_clicks, signal):
        if not n_clicks:
            return no_update, no_update
        logout_user_session()
        return (signal or 0) + 1, "/"

    # 4. Rebuild app-root shell on login / logout
    @app.callback(
        Output("app-root", "children"),
        Input("auth-signal", "data"),
        State("url", "pathname"),
        prevent_initial_call=True,
    )
    def refresh_app_root(_signal, pathname):
        return build_app_root(pathname or "/")

    # 5. Profile & Permissions Modal toggle
    @app.callback(
        [
            Output("profile-modal", "is_open"),
            Output("self-pw-alert", "is_open", allow_duplicate=True),
            Output("self-pw-current", "value", allow_duplicate=True),
            Output("self-pw-new", "value", allow_duplicate=True),
            Output("self-pw-confirm", "value", allow_duplicate=True),
        ],
        [
            Input("btn-open-profile-modal", "n_clicks"),
            Input("btn-close-profile-modal", "n_clicks"),
        ],
        State("profile-modal", "is_open"),
        prevent_initial_call=True,
    )
    def toggle_profile_modal(open_clicks, close_clicks, is_open):
        if not callback_context.triggered:
            return no_update, no_update, no_update, no_update, no_update
        trig = callback_context.triggered[0]["prop_id"].split(".")[0]
        if trig == "btn-open-profile-modal" and open_clicks:
            return True, False, "", "", ""
        if trig == "btn-close-profile-modal" and close_clicks:
            return False, False, "", "", ""
        return is_open, no_update, no_update, no_update, no_update

    # 6. Navbar Date / Calendar lookup
    @app.callback(
        Output("navbar-calendar-results", "children"),
        [
            Input("navbar-calendar-date", "value"),
            Input("auth-signal", "data"),
        ],
    )
    def update_calendar_popover(selected_date, _auth):
        if not get_current_user():
            return html.Div()

        data = fetch_calendar_overview(selected_date)
        blocks = []

        if data["matches_on_date"]:
            blocks.append(html.Div("Matches on Selected Date:", className="small fw-bold text-dark mb-1"))
            for m in data["matches_on_date"]:
                blocks.append(
                    html.Div(
                        [
                            html.Div("{} vs {}".format(m["home_team"], m["away_team"]), className="fw-semibold small"),
                            html.Div("{} · {}".format(m["venue_name"], m["status"].title()), className="text-muted", style={"fontSize": "11px"}),
                        ],
                        className="calendar-match-item",
                    )
                )
        else:
            blocks.append(
                html.Div("No matches scheduled on {}.".format(data["selected_date"]), className="small text-muted mb-2")
            )

        if data["active_seasons"]:
            blocks.append(html.Div("Active / Upcoming Seasons:", className="small fw-bold text-dark mt-2 mb-1"))
            for s in data["active_seasons"]:
                blocks.append(
                    html.Div(
                        "{} ({}) · {}".format(s["tournament_name"], s["season_label"], s["status"].title()),
                        className="text-muted",
                        style={"fontSize": "11.5px"},
                    )
                )

        return html.Div(blocks)

    # 7. Navbar Notification Bell feed & count badge
    @app.callback(
        [
            Output("navbar-bell-badge", "children"),
            Output("navbar-bell-badge", "style"),
            Output("navbar-notif-list", "children"),
        ],
        [
            Input("url", "pathname"),
            Input("db-refresh-signal", "data"),
            Input("navbar-notif-refresh", "n_clicks"),
            Input("auth-signal", "data"),
        ],
    )
    def update_notifications(_pathname, _db_sig, _refresh, _auth):
        user = get_current_user()
        if not user:
            return "0", {"display": "none"}, html.Div()

        items = fetch_notifications(user)
        count = len(items)
        badge_style = {"display": "inline-flex"} if count > 0 else {"display": "none"}

        if not items:
            return "0", badge_style, html.Div(
                "No pending alerts or upcoming events.",
                className="text-muted small p-3 text-center",
            )

        rendered = []
        for item in items:
            rendered.append(
                dcc.Link(
                    [
                        html.Div(
                            [
                                html.Span(item["badge"], className="notif-badge notif-{}".format(item["tone"])),
                                html.Span(item["title"], className="notif-title"),
                            ],
                            className="d-flex align-items-center gap-2 mb-1",
                        ),
                        html.Div(item["detail"], className="notif-detail"),
                    ],
                    href=item["href"],
                    className="notif-item",
                )
            )
        return str(count), badge_style, html.Div(rendered)

    # 8. Self-service Change Password visibility toggle (Profile Modal)
    @app.callback(
        [
            Output("self-pw-current", "type"),
            Output("self-pw-new", "type"),
            Output("self-pw-confirm", "type"),
        ],
        Input("self-pw-show", "value"),
        prevent_initial_call=True,
    )
    def toggle_self_pw_visibility(show):
        t = "text" if show else "password"
        return t, t, t

    # 9. Self-service Change Password submission (all authenticated roles)
    @app.callback(
        [
            Output("self-pw-alert", "children"),
            Output("self-pw-alert", "color"),
            Output("self-pw-alert", "is_open"),
            Output("self-pw-current", "value"),
            Output("self-pw-new", "value"),
            Output("self-pw-confirm", "value"),
            Output("db-refresh-signal", "data", allow_duplicate=True),
        ],
        Input("btn-self-pw-submit", "n_clicks"),
        [
            State("self-pw-current", "value"),
            State("self-pw-new", "value"),
            State("self-pw-confirm", "value"),
            State("db-refresh-signal", "data"),
        ],
        prevent_initial_call=True,
    )
    def handle_self_change_password(n_clicks, current_pw, new_pw, confirm_pw, db_sig):
        if not n_clicks:
            return no_update, no_update, no_update, no_update, no_update, no_update, no_update

        user = get_current_user()
        if not user:
            return "You must be signed in.", "danger", True, no_update, no_update, no_update, no_update

        if not current_pw or not new_pw or not confirm_pw:
            return "Please fill in all three password fields.", "danger", True, no_update, no_update, no_update, no_update

        if new_pw != confirm_pw:
            return "New password and confirmation do not match.", "danger", True, no_update, no_update, no_update, no_update

        ok, msg = change_own_password(user, current_pw, new_pw)
        if not ok:
            return msg, "danger", True, no_update, no_update, no_update, no_update

        return msg, "success", True, "", "", "", (db_sig or 0) + 1

    # 10. Admin Users & Password Credentials Directory + User Selector Dropdown
    @app.callback(
        [
            Output("admin-users-table-wrap", "children"),
            Output("admin-reset-user-select", "options"),
        ],
        [
            Input("url", "pathname"),
            Input("db-refresh-signal", "data"),
            Input("admin-users-refresh-btn", "n_clicks"),
            Input("admin-pw-reveal-toggle", "value"),
            Input("admin-pw-reset-signal", "data"),
        ],
    )
    def refresh_admin_users_directory(pathname, _db_sig, _refresh, reveal_hashes, _reset_sig):
        norm = (pathname or "/").rstrip("/") or "/"
        if norm != "/users":
            return no_update, no_update

        user = get_current_user()
        if not user or user.get("role") != "admin":
            return dbc.Alert("Administrator privileges are required.", color="danger"), []

        rows, err = fetch_all_users(user)
        if err:
            return dbc.Alert(err, color="danger"), []

        dropdown_opts = [
            {
                "label": "{} ({}) — {} [{}]".format(
                    r["username"], r["role"], r["email"], r["status"]
                ),
                "value": r["user_id"],
            }
            for r in rows
        ]

        if not rows:
            return html.Div("No users found in MySQL `Users` table.", className="text-muted small"), dropdown_opts

        table_rows = []
        for r in rows:
            is_self = int(r["user_id"]) == int(user["user_id"])
            status_badge = dbc.Badge(
                r["status"],
                color="success" if r["is_active"] else "secondary",
                pill=True,
            )
            pw_text = r["password_hash"] if reveal_hashes else r["password_masked"]
            table_rows.append(
                html.Tr(
                    [
                        html.Td(str(r["user_id"]), className="fw-semibold"),
                        html.Td(
                            [
                                html.Span(r["username"], className="fw-semibold"),
                                dbc.Badge("You", color="primary", pill=True, className="ms-2") if is_self else None,
                            ]
                        ),
                        html.Td(r["email"], className="small"),
                        html.Td(html.Span(r["role_label"], className="role-pill")),
                        html.Td(status_badge),
                        html.Td(r["password_status"], className="small"),
                        html.Td(
                            html.Code(
                                pw_text,
                                style={
                                    "fontSize": "11.5px",
                                    "wordBreak": "break-all",
                                    "whiteSpace": "normal",
                                },
                            )
                        ),
                        html.Td(r["created_at"], className="small text-muted"),
                    ]
                )
            )

        table = html.Div(
            dbc.Table(
                [
                    html.Thead(
                        html.Tr(
                            [
                                html.Th("ID"),
                                html.Th("Username"),
                                html.Th("Email"),
                                html.Th("Role"),
                                html.Th("Status"),
                                html.Th("Password Type"),
                                html.Th("Stored Password Hash (MySQL)"),
                                html.Th("Created"),
                            ]
                        )
                    ),
                    html.Tbody(table_rows),
                ],
                bordered=True,
                hover=True,
                responsive=True,
                size="sm",
                className="mb-0 align-middle",
            ),
            className="table-responsive",
        )
        return table, dropdown_opts

    # 11. Admin Reset Password visibility toggle
    @app.callback(
        [
            Output("admin-reset-new-pw", "type"),
            Output("admin-reset-confirm-pw", "type"),
        ],
        Input("admin-reset-show-pw", "value"),
        prevent_initial_call=True,
    )
    def toggle_admin_reset_pw_visibility(show):
        t = "text" if show else "password"
        return t, t

    # 12. Admin Change / Reset Any User's Password (including own admin password)
    @app.callback(
        [
            Output("admin-reset-pw-alert", "children"),
            Output("admin-reset-pw-alert", "color"),
            Output("admin-reset-pw-alert", "is_open"),
            Output("admin-reset-new-pw", "value"),
            Output("admin-reset-confirm-pw", "value"),
            Output("admin-pw-reset-signal", "data"),
        ],
        Input("btn-admin-reset-pw", "n_clicks"),
        [
            State("admin-reset-user-select", "value"),
            State("admin-reset-new-pw", "value"),
            State("admin-reset-confirm-pw", "value"),
            State("admin-pw-reset-signal", "data"),
        ],
        prevent_initial_call=True,
    )
    def handle_admin_reset_password(n_clicks, target_user_id, new_pw, confirm_pw, sig):
        if not n_clicks:
            return no_update, no_update, no_update, no_update, no_update, no_update

        user = get_current_user()
        if not user or user.get("role") != "admin":
            return "Only administrators can reset user passwords.", "danger", True, no_update, no_update, no_update

        if target_user_id in (None, ""):
            return "Please select a user account first.", "danger", True, no_update, no_update, no_update

        if not new_pw or not confirm_pw:
            return "Please enter and confirm the new password.", "danger", True, no_update, no_update, no_update

        if new_pw != confirm_pw:
            return "New password and confirmation do not match.", "danger", True, no_update, no_update, no_update

        ok, msg = admin_change_user_password(user, target_user_id, new_pw)
        if not ok:
            return msg, "danger", True, no_update, no_update, no_update

        return msg, "success", True, "", "", (sig or 0) + 1
