"""Cricket Tournament Management & Analytics System - Dash entry point.

Run:
    python app.py
Then open http://127.0.0.1:8050 in a browser.
"""

import datetime
import os
import secrets

from dash import Dash
from flask import request

from config import APP_TITLE
from database.migrations import ensure_migrations_applied
from layouts.main_layout import build_main_layout
from pages import PAGE_FORMS
from callbacks.analytics_callbacks import register_analytics_callbacks
from callbacks.auth_callbacks import register_auth_callbacks
from callbacks.custom_callbacks import register_custom_callbacks
from callbacks.dependent_callbacks import register_dependent_callbacks
from callbacks.form_callbacks import register_form_callbacks
from callbacks.router_callbacks import register_router_callbacks
from callbacks.scoring_callbacks import register_scoring_callbacks

dash_app= Dash(    # for vercel 
    __name__,
    title=APP_TITLE,
    external_stylesheets=[],
    suppress_callback_exceptions=True,
)

# Secure Flask server-side session configuration
server = dash_app.server
app = server
server.secret_key = os.getenv("CRICKET_SECRET_KEY") or secrets.token_hex(32)
server.config["SESSION_COOKIE_HTTPONLY"] = True
server.config["SESSION_COOKIE_SAMESITE"] = "Lax"
server.config["PERMANENT_SESSION_LIFETIME"] = datetime.timedelta(hours=8)

# Serve the cricket emblem logo as the browser tab icon.
dash_app.index_string = (
    "<!DOCTYPE html>\n"
    "<html>\n"
    "  <head>\n"
    "    {%metas%}\n"
    "    <title>{%title%}</title>\n"
    "    <link rel=\"icon\" type=\"image/svg+xml\" href=\"/assets/logo.svg\">\n"
    "    {%css%}\n"
    "  </head>\n"
    "  <body>\n"
    "    {%app_entry%}\n"
    "    <footer>\n"
    "      {%config%}\n"
    "      {%scripts%}\n"
    "      {%renderer%}\n"
    "    </footer>\n"
    "  </body>\n"
    "</html>"
)

# Apply additive, non-destructive schema migrations idempotently on startup
ensure_migrations_applied()

# Root layout callable (evaluated per request so Flask session is respected)
dash_app.layout = build_main_layout

# Register all modular callbacks
register_auth_callbacks(dash_app)
register_router_callbacks(dash_app)
register_analytics_callbacks(dash_app)
register_form_callbacks(dash_app, PAGE_FORMS)
register_custom_callbacks(dash_app)
register_dependent_callbacks(dash_app)
register_scoring_callbacks(dash_app)


@server.errorhandler(404)
def _spa_fallback(_error):
    """Serve the app shell for any SPA route refresh."""
    path = request.path or "/"
    if path.startswith(("/assets/", "/_dash-", "/favicon")):
        return "", 404
    return dash_app.index()


if __name__ == "__main__":
    dash_app.run(host="127.0.0.1", port=8050, debug=False)
