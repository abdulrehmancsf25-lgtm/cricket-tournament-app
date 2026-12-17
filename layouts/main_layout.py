"""Root application shell: enforces authentication gate before rendering app shell."""

from dash import dcc, html

from database.auth import get_current_user
from layouts.navbar import build_navbar
from layouts.sidebar import build_sidebar
from pages import get_authorized_page_layout
from pages.login import build_login_layout


def build_authenticated_shell(user, pathname="/"):
    """Build the full application shell (sidebar + navbar + authorized page)."""
    return html.Div(
        [
            build_sidebar(user),
            html.Div(
                [
                    build_navbar(user),
                    html.Main(
                        html.Div(
                            get_authorized_page_layout(pathname, user),
                            id="page-content",
                            className="page-holder",
                        ),
                        className="page-wrap",
                    ),
                ],
                className="main-area",
            ),
        ],
        className="app-shell",
    )


def build_app_root(pathname="/"):
    """Return Login screen if unauthenticated, else authenticated app shell."""
    user = get_current_user()
    if not user:
        return build_login_layout()
    return build_authenticated_shell(user, pathname=pathname)


def build_main_layout():
    """Root Dash layout evaluated per request."""
    return html.Div(
        [
            dcc.Location(id="url", refresh=False),
            dcc.Store(id="auth-signal", data=0),
            dcc.Store(id="db-refresh-signal", data=0),
            html.Div(id="app-root", children=build_app_root()),
        ]
    )
