"""Routing, RBAC enforcement, sidebar drawer, Analytics/Manage mode switch, and DB status."""

from dash import ALL, Input, Output, State, ctx, no_update

from components.icons import icon
from config import LEGACY_ANALYTICS_ALIASES, PAGE_BY_PATH, PAGES
from database.auth import can_access_route, get_current_user
from database.connection import check_connection
from pages import get_authorized_page_layout


def _resolve_canonical_path(pathname):
    norm = (pathname or "/").rstrip("/") or "/"
    return LEGACY_ANALYTICS_ALIASES.get(norm, norm)


def register_router_callbacks(app):
    """Register navigation, RBAC route protection, sidebar toggle, and DB health callbacks."""

    # 1. URL routing -> enforce session & RBAC, render page content, highlight nav link, update navbar title
    @app.callback(
        [
            Output("page-content", "children"),
            Output("navbar-title", "children"),
            Output("navbar-subtitle", "children"),
            Output({"type": "navlink-item", "key": ALL}, "className"),
        ],
        Input("url", "pathname"),
        State({"type": "navlink-item", "key": ALL}, "id"),
        prevent_initial_call=True,
    )
    def route(pathname, nav_ids):
        user = get_current_user()
        if not user:
            return no_update, no_update, no_update, [no_update] * len(nav_ids or [])

        norm_path = _resolve_canonical_path(pathname)
        role = user.get("role", "viewer")
        page_meta = PAGE_BY_PATH.get(norm_path) or PAGES[0]

        layout = get_authorized_page_layout(norm_path, user)

        if not can_access_route(role, norm_path):
            title = "Access Restricted"
            subtitle = "Insufficient permissions for {}".format(norm_path)
        else:
            title = page_meta["title"]
            subtitle = page_meta["desc"]

        link_classes = [
            "side-link active" if nid["key"] == page_meta["key"] else "side-link"
            for nid in (nav_ids or [])
        ]
        return layout, title, subtitle, link_classes

    # 1b. Refresh Dashboard Overview live when database writes occur (Item 44)
    @app.callback(
        Output("page-content", "children", allow_duplicate=True),
        Input("db-refresh-signal", "data"),
        State("url", "pathname"),
        prevent_initial_call=True,
    )
    def refresh_dashboard_on_db_write(_sig, pathname):
        user = get_current_user()
        if not user:
            return no_update
        norm_path = _resolve_canonical_path(pathname)
        if norm_path == "/":
            return get_authorized_page_layout(norm_path, user)
        return no_update

    # 2. Live database connection symbol in top navbar (green = connected, red = disconnected)
    @app.callback(
        [
            Output("navbar-db-status", "children"),
            Output("navbar-db-status", "className"),
            Output("navbar-db-status", "title"),
        ],
        [
            Input("url", "pathname"),
            Input("db-refresh-signal", "data"),
            Input("auth-signal", "data"),
        ],
    )
    def sync_database_state(_pathname, _signal, _auth):
        if not get_current_user():
            return no_update, no_update, no_update

        ok, detail = check_connection()
        if ok:
            return (
                icon("database", 18, "#16A34A", stroke_width=2.1),
                "topbar-db-icon connected",
                "Database connected",
            )
        return (
            icon("database", 18, "#DC2626", stroke_width=2.1),
            "topbar-db-icon offline",
            "Database disconnected: {}".format(detail),
        )

    # 3. Off-canvas sidebar hamburger toggle
    @app.callback(
        Output("sidebar-offcanvas", "is_open"),
        Input("navbar-toggler", "n_clicks"),
        State("sidebar-offcanvas", "is_open"),
        prevent_initial_call=True,
    )
    def toggle_sidebar(toggler_clicks, is_open):
        if not toggler_clicks:
            return no_update
        return not is_open

    # 4. Auto-close sidebar drawer on navigation
    app.clientside_callback(
        """
        function(pathname, is_open) {
            return false;
        }
        """,
        Output("sidebar-offcanvas", "is_open", allow_duplicate=True),
        Input("url", "pathname"),
        State("sidebar-offcanvas", "is_open"),
        prevent_initial_call=True,
    )

    # 5. Sidebar Analytics / Manage mode toggle (also auto-syncs when navigating to a Manage page)
    @app.callback(
        [
            Output("sidebar-panel-analytics", "style"),
            Output("sidebar-panel-manage", "style"),
            Output("sidebar-tab-analytics", "className"),
            Output("sidebar-tab-manage", "className"),
        ],
        [
            Input("sidebar-tab-analytics", "n_clicks"),
            Input("sidebar-tab-manage", "n_clicks"),
            Input("url", "pathname"),
        ],
        prevent_initial_call=True,
    )
    def switch_sidebar_mode(ana_clicks, man_clicks, pathname):
        trig = ctx.triggered_id
        if trig == "sidebar-tab-manage" and man_clicks:
            mode = "manage"
        elif trig == "sidebar-tab-analytics" and ana_clicks:
            mode = "analytics"
        elif trig == "url":
            norm = _resolve_canonical_path(pathname)
            page_meta = PAGE_BY_PATH.get(norm)
            mode = "manage" if (page_meta and page_meta.get("section") == "input") else "analytics"
        else:
            return no_update, no_update, no_update, no_update

        if mode == "manage":
            return (
                {"display": "none"},
                {"display": "block"},
                "side-mode-btn",
                "side-mode-btn active",
            )
        return (
            {"display": "block"},
            {"display": "none"},
            "side-mode-btn active",
            "side-mode-btn",
        )
