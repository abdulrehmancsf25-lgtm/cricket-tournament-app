"""Page registry for both existing Data-Entry modules and new Analytics modules."""

from dash import html
import dash_bootstrap_components as dbc

from components.form_components import DYNAMIC_DROPDOWNS, _options
from components.icons import DANGER, WHITE, icon
from config import LEGACY_ANALYTICS_ALIASES, PAGE_BY_KEY
from database.auth import can_access_route
from pages import (
    analytics_overview,
    analytics_pages,
    analytics_sql,
    awards,
    coaches,
    contracts,
    home,
    lineups,
    matches,
    officials,
    penalties,
    players,
    scorecards,
    seasons,
    teams,
    tournaments,
    users,
    venues,
)

_INPUT_MODULES = [
    tournaments, seasons, venues,
    teams, players, coaches, contracts,
    matches, officials, lineups, scorecards,
    awards, penalties, users,
]

# Collect every form spec (key, title, fields, checks) for callback setup.
PAGE_FORMS = []
for _module in _INPUT_MODULES:
    PAGE_FORMS.extend(getattr(_module, "FORMS", []))

# Static reference map for input page layouts.
PAGE_LAYOUTS = {"home": home.build_layout()}
for _module in _INPUT_MODULES:
    PAGE_LAYOUTS[_module.PAGE_KEY] = _module.layout

_DROPDOWN_LOADERS = dict(DYNAMIC_DROPDOWNS)


def _refresh_tree_dropdowns(component):
    """Refresh live MySQL dropdown options inside an existing Dash component tree."""
    cid = getattr(component, "id", None)
    if isinstance(cid, str) and cid in _DROPDOWN_LOADERS:
        component.options = _options(_DROPDOWN_LOADERS[cid])
    children = getattr(component, "children", None)
    if isinstance(children, (list, tuple)):
        for child in children:
            if child is not None:
                _refresh_tree_dropdowns(child)
    elif children is not None and hasattr(children, "children"):
        _refresh_tree_dropdowns(children)


def build_forbidden_page(pathname, role):
    """Render a clean 403 Access Restricted screen."""
    return html.Div(
        dbc.Card(
            dbc.CardBody(
                [
                    html.Div(
                        icon("lock", 26, WHITE),
                        className="page-head-icon mx-auto mb-3",
                        style={"background": "linear-gradient(135deg, #991B1B, #DC2626)"},
                    ),
                    html.H3("Access Restricted (403)", className="text-center mb-2"),
                    html.P(
                        "Your current role ({}) does not have permission to access '{}'."
                        .format(role, pathname),
                        className="text-center text-muted mb-4",
                    ),
                    html.Div(
                        dbc.Button("Return to Dashboard Overview", href="/", color="primary", className="btn-save"),
                        className="text-center",
                    ),
                ],
                className="py-5",
            ),
            className="form-card",
        ),
        className="page-inner",
    )


def get_authorized_page_layout(pathname, user):
    """Resolve ``pathname`` for ``user``, enforcing server-side RBAC."""
    if not user:
        return html.Div()

    norm_path = (pathname or "/").rstrip("/") or "/"
    norm_path = LEGACY_ANALYTICS_ALIASES.get(norm_path, norm_path)
    role = user.get("role", "viewer")

    if not can_access_route(role, norm_path):
        return build_forbidden_page(norm_path, role)

    # Match route to page metadata
    page_meta = next((p for p in PAGE_BY_KEY.values() if p["path"] == norm_path), None)
    if not page_meta:
        page_meta = PAGE_BY_KEY["analytics_overview"]

    key = page_meta["key"]

    if key == "analytics_overview":
        return analytics_overview.build_overview_layout(user)

    if key == "analytics_sql":
        return analytics_sql.build_sql_console_layout(user)

    if key.startswith("analytics_"):
        return analytics_pages.build_analytics_page(key, user)

    if key == "home":
        return home.build_layout(user)

    layout = PAGE_LAYOUTS.get(key)
    if layout is not None:
        _refresh_tree_dropdowns(layout)
        return layout

    return analytics_overview.build_overview_layout(user)
