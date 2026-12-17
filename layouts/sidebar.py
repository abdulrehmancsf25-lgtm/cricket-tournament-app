"""Clean dark-navy navigation drawer with a simple Analytics / Manage switcher (zero nested dropdowns)."""

from dash import dcc, html
import dash_bootstrap_components as dbc

from components.icons import MUTED, brand_mark, icon
from config import ANALYTICS_PAGES, APP_NAME, INPUT_PAGES, VERSION
from database.auth import get_role_label


def _build_link(page):
    return dcc.Link(
        [
            html.Span(icon(page["icon"], 16, MUTED), className="side-link-ic"),
            html.Span(page["label"]),
        ],
        href=page["path"],
        id={"type": "navlink-item", "key": page["key"]},
        className="side-link",
        refresh=False,
    )


def build_sidebar(user=None):
    """Off-canvas role-aware navigation drawer without cluttered dropdown menus."""
    role = (user or {}).get("role", "viewer")
    username = (user or {}).get("username", "User")

    analytics_links = [
        _build_link(p) for p in ANALYTICS_PAGES if role in p.get("roles", set())
    ]

    # Build flat grouped Manage Data links (static section headers, no accordion toggles)
    input_blocks = []
    seen_groups = []
    for p in INPUT_PAGES:
        if role in p.get("roles", set()) and p["group"] not in seen_groups:
            seen_groups.append(p["group"])

    for gname in seen_groups:
        g_links = [
            _build_link(p)
            for p in INPUT_PAGES
            if p["group"] == gname and role in p.get("roles", set())
        ]
        if g_links:
            input_blocks.append(html.Div(gname, className="nav-section-label"))
            input_blocks.extend(g_links)

    has_manage = bool(input_blocks)

    mode_switcher = html.Div(
        [
            html.Button(
                [icon("bar-chart", 14, "#FFFFFF"), html.Span("Analytics")],
                id="sidebar-tab-analytics",
                className="side-mode-btn active",
                n_clicks=0,
            ),
            html.Button(
                [icon("edit", 14, "#A9BEE0"), html.Span("Manage")],
                id="sidebar-tab-manage",
                className="side-mode-btn",
                n_clicks=0,
            ),
        ],
        className="side-mode-switch",
        style={"display": "grid"} if has_manage else {"display": "none"},
    )

    nav_sections = [
        html.Div(
            [
                html.Div("Reports & Insights", className="nav-section-label mt-1"),
                *analytics_links,
            ],
            id="sidebar-panel-analytics",
            style={"display": "block"},
        ),
        html.Div(
            input_blocks,
            id="sidebar-panel-manage",
            style={"display": "none"},
        ),
    ]

    panel = html.Div(
        [
            html.Div(
                className="brand-row",
                children=[
                    html.Span(brand_mark(36), className="brand-mark"),
                    html.Div(
                        [
                            html.Div(APP_NAME, className="brand-title"),
                            html.Div(
                                "{} · {}".format(username, get_role_label(role)),
                                className="brand-sub",
                            ),
                        ]
                    ),
                ],
            ),
            mode_switcher,
            html.Nav(className="side-nav", children=nav_sections),
            html.Div(
                className="side-foot",
                children=[
                    html.Div("Cricket Hub · v{}".format(VERSION), className="side-foot-title"),
                    html.Div("100 Live Reports", className="side-foot-sub"),
                ],
            ),
        ],
        className="side-panel-inner",
    )

    return dbc.Offcanvas(
        panel,
        id="sidebar-offcanvas",
        className="sidebar-offcanvas",
        is_open=False,
        close_button=True,
        scrollable=True,
        backdrop=True,
    )
