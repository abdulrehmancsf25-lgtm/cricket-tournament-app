"""
Reusable card components: page header, form card frame, home-page cards.
"""

from dash import dcc, html
import dash_bootstrap_components as dbc


def page_head(module):
    """Icon + title + subtitle + MySQL table chip above each form."""
    return html.Div(
        [
            html.Div(html.I(className=f"bi {module.icon}"), className="page-head-icon"),
            html.Div(
                [
                    html.H1(module.title),
                    html.P(module.subtitle, className="lead"),
                ]
            ),
            html.Div(
                [
                    html.Span(
                        [html.I(className="bi bi-database"), f"MySQL · {module.table}"],
                        className="table-chip",
                    ),
                ],
                className="page-head-right",
            ),
        ],
        className="page-head",
    )


def form_card(module, body):
    """White card frame: header (icon, titles, table chip, edit toggle) + body."""
    return dbc.Card(
        [
            html.Div(
                [
                    html.Div(html.I(className=f"bi {module.icon}"), className="card-icon"),
                    html.Div(
                        [html.H2(module.title), html.P(module.subtitle)],
                        className="card-titles",
                    ),
                    html.Div(
                        [
                            html.Span(
                                [html.I(className="bi bi-database"), module.table],
                                className="table-chip",
                            ),
                            dbc.Button(
                                [html.I(className="bi bi-pencil-square me-1"),
                                 "Edit existing record"],
                                id=f"btn-{module.id}-toggle-edit",
                                className="link-btn",
                                color="link",
                            ),
                        ],
                        className="card-head-right",
                    ),
                ],
                className="form-card-header",
            ),
            html.Div(body, className="form-card-body"),
        ],
        className="form-card",
    )


def module_card(module):
    """Navigation card on the home page."""
    return dcc.Link(
        [
            html.Div(html.I(className=f"bi {module.icon}"), className="module-card-icon"),
            html.H4(module.nav_label),
            html.P(module.card_desc),
            html.Span(
                [html.I(className="bi bi-database"), module.table],
                className="table-chip",
            ),
            html.Span(
                ["Open module ", html.I(className="bi bi-arrow-right")],
                className="open-link",
            ),
        ],
        href=module.path,
        className="module-card",
    )


def not_found(pathname):
    """Friendly 404 card."""
    return html.Div(
        [
            html.I(className="bi bi-compass"),
            html.H3("Page not found", className="mt-3"),
            html.P(f"No module is registered for: {pathname}", className="small-note"),
            dcc.Link(
                dbc.Button("Back to Dashboard Home", className="btn-crm-primary"),
                href="/", className="mt-2",
            ),
        ],
        className="notfound-card",
    )
