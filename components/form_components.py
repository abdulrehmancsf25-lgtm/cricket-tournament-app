"""Reusable, data-driven form building blocks shared by every input module.

Every input form in the application is described as a plain list of field
specs (see any file in ``pages/``) and rendered by the helpers below. This
guarantees a consistent look and consistent component IDs:

    input id      -> form-<form_key>-<field_id>
    record picker -> edit-select-<form_key>
    edit id store -> edit-id-<form_key>
    mode pill     -> mode-badge-<form_key>
    new mode btn  -> new-mode-<form_key>
    buttons       -> save-<form_key> / update-<form_key>
                     reset-<form_key> / cancel-<form_key>
    alert box     -> alert-<form_key>
"""

import datetime

from dash import dcc, html

import dash_bootstrap_components as dbc

from components.icons import BLUE, WHITE, INK, INFO, icon, brand_mark
from database.connection import DB_CONFIG

# Field types whose component exposes an `invalid` prop (red border).
INVALID_CAPABLE = {"text", "email", "password", "time", "date", "number", "textarea"}

# Registry of (component_id, loader_callable) for live MySQL dropdown refresh.
DYNAMIC_DROPDOWNS = []


def field_cid(form_key, field_id):
    """Component id for a form field."""
    return "form-{}-{}".format(form_key, field_id)


def _options(raw):
    """Normalise an options list (or callable) to Dash's {label, value} format."""
    if callable(raw):
        raw = raw()
    out = []
    for opt in raw:
        if isinstance(opt, dict):
            out.append(opt)
        else:
            out.append({"label": str(opt), "value": opt})
    return out


def _label(spec):
    children = [html.Span(spec["label"])]
    if spec.get("required"):
        children.append(html.Span("*", className="req-dot", title="Required field"))
    return html.Label(children, className="form-label")


def _control(form_key, spec):
    """Build the input control for one field spec."""
    cid = field_cid(form_key, spec["id"])
    ftype = spec["type"]
    placeholder = spec.get("placeholder", "")

    disabled = bool(spec.get("disabled", False))

    if ftype in ("text", "email", "password", "time", "date"):
        kwargs = {
            "id": cid,
            "type": ftype,
            "placeholder": placeholder,
            "value": spec.get("default", ""),
            "maxLength": spec.get("maxlength"),
            "disabled": disabled,
            "size": "md",
            "class_name": "input-control",
        }
        if ftype == "text" and spec.get("phone"):
            kwargs["class_name"] = "input-control phone-input"
            kwargs["inputMode"] = "tel"
        if ftype == "date" and (spec.get("no_future_date") or spec["id"] == "date_of_birth"):
            kwargs["max"] = datetime.date.today().isoformat()
        return dbc.Input(**kwargs)

    if ftype == "number":
        # Render numeric inputs as text with strict client-side & server-side
        # validation so browsers cannot accept scientific-notation 'e'/'E' or
        # silently convert malformed entries (like "e" or "abc") into empty/None.
        default_val = spec.get("default", None)
        str_default = "" if default_val is None else str(default_val)
        if spec.get("integer_only"):
            return dbc.Input(
                id=cid,
                type="text",
                inputMode="numeric",
                pattern="[0-9]*",
                placeholder=placeholder,
                value=str_default,
                disabled=disabled,
                size="md",
                class_name="input-control integer-only-input",
            )
        return dbc.Input(
            id=cid,
            type="text",
            inputMode="decimal",
            placeholder=placeholder,
            value=str_default,
            disabled=disabled,
            size="md",
            class_name="input-control decimal-only-input",
        )

    if ftype == "textarea":
        return dbc.Textarea(
            id=cid,
            placeholder=placeholder,
            value=spec.get("default", ""),
            rows=spec.get("rows", 3),
            maxLength=spec.get("maxlength"),
            disabled=disabled,
            size="md",
            class_name="input-control input-textarea",
        )

    if ftype == "select":
        raw_options = spec.get("fetch", spec["options"])
        if callable(raw_options):
            DYNAMIC_DROPDOWNS.append((cid, raw_options))
        clearable = spec.get("clearable", "default" not in spec)
        return dcc.Dropdown(
            id=cid,
            options=_options(raw_options),
            value=spec.get("default", None),
            placeholder=placeholder or "Select an option",
            clearable=clearable,
            searchable=True,
            disabled=disabled,
            className="form-dropdown",
        )

    if ftype == "radio":
        return dbc.RadioItems(
            id=cid,
            options=_options(spec["options"]),
            value=spec.get("default", None),
            inline=True,
            className="radio-group",
        )

    if ftype == "switch":
        return html.Div(
            dbc.Switch(
                id=cid,
                label=spec.get("switch_label", spec["label"]),
                value=bool(spec.get("default", False)),
                disabled=disabled,
                className="switch-field",
            ),
            className="switch-tile",
        )

    raise ValueError("Unknown field type: {}".format(ftype))


def render_field(form_key, spec):
    """Render one field spec (or section divider) as a bootstrap column."""
    if spec.get("type") == "section":
        section_children = [
            html.Div(
                [
                    html.Span(className="section-accent"),
                    html.Span(spec["title"], className="section-title"),
                ],
                className="section-heading",
            )
        ]
        if spec.get("subtitle"):
            section_children.append(
                html.P(spec["subtitle"], className="section-sub")
            )
        return dbc.Col(
            html.Div(section_children, className="form-section"),
            width=12,
            class_name="form-section-col",
        )

    inner = [_label(spec), _control(form_key, spec)]
    if spec.get("help"):
        inner.append(html.Small(spec["help"], className="field-help"))

    if spec.get("wrap_id"):
        inner = html.Div(
            inner,
            id=spec["wrap_id"],
            className="field-wrap",
            style={"display": "none"} if spec.get("hidden") else None,
        )

    return dbc.Col(inner, lg=spec.get("col", 6), md=12, xs=12, class_name="form-col")


def _record_browser_bar(form_key):
    """Searchable Records Browser & Create/Edit Mode bar for every form (Item 01)."""
    from database import queries

    def _loader():
        return queries.list_records(form_key)

    picker_id = "edit-select-{}".format(form_key)
    if form_key != "roles":
        DYNAMIC_DROPDOWNS.append((picker_id, _loader))

    return html.Div(
        [
            dcc.Store(id="edit-id-{}".format(form_key), data=None),
            dcc.Store(id="reset-armed-{}".format(form_key), data=False),
            dbc.Row(
                [
                    dbc.Col(
                        [
                            html.Label(
                                [icon("search", 13, BLUE), html.Span(" Load Existing Record to Edit", className="ms-1")],
                                className="form-label mb-1",
                            ),
                            dcc.Dropdown(
                                id=picker_id,
                                options=_loader() if form_key != "roles" else [],
                                value=None,
                                placeholder="Search & select an existing record to edit (or leave blank to create new)...",
                                clearable=True,
                                searchable=True,
                                className="form-dropdown",
                            ),
                        ],
                        lg=8, md=12,
                    ),
                    dbc.Col(
                        [
                            html.Label("Form Mode", className="form-label mb-1"),
                            html.Div(
                                [
                                    dbc.Badge(
                                        "Create New",
                                        id="mode-badge-{}".format(form_key),
                                        color="success",
                                        className="px-3 py-2 fs-6",
                                    ),
                                    dbc.Button(
                                        [icon("plus", 14, BLUE), html.Span("New Record")],
                                        id="new-mode-{}".format(form_key),
                                        color="primary",
                                        outline=True,
                                        size="sm",
                                        className="ms-2",
                                        n_clicks=0,
                                    ),
                                ],
                                className="d-flex align-items-center flex-wrap gap-1",
                            ),
                        ],
                        lg=4, md=12,
                    ),
                ],
                class_name="g-2 align-items-end",
            ),
        ],
        className="p-3 mb-4 rounded border",
        style={"background": "#F6F9FF", "borderColor": "#D6E4FA"},
    )


def _action_buttons(form_key):
    """Save / Update / Reset / Cancel action row."""
    return html.Div(
        className="form-actions-bar",
        children=[
            html.Div(
                className="form-actions",
                children=[
                    dbc.Button(
                        [icon("save", 15, WHITE), html.Span("Save New Record")],
                        id="save-{}".format(form_key),
                        color="primary",
                        className="btn-save",
                        n_clicks=0,
                    ),
                    dbc.Button(
                        [icon("edit", 15, BLUE), html.Span("Update Loaded Record")],
                        id="update-{}".format(form_key),
                        color="primary",
                        outline=True,
                        className="btn-update",
                        n_clicks=0,
                    ),
                    dbc.Button(
                        [icon("refresh", 15, INK), html.Span("Reset")],
                        id="reset-{}".format(form_key),
                        color="secondary",
                        outline=True,
                        className="btn-reset",
                        n_clicks=0,
                    ),
                    dbc.Button(
                        [icon("x", 15, INK), html.Span("Cancel")],
                        id="cancel-{}".format(form_key),
                        color="secondary",
                        className="btn-cancel",
                        n_clicks=0,
                    ),
                    html.Span(
                        [html.Span("*", className="req"), " Required field"],
                        className="req-note",
                    ),
                ],
            ),
        ],
    )


def build_form(form_key, title, subtitle, fields, icon_name="edit"):
    """Build a complete form card with integrated Records Browser and Create/Edit modes."""
    required_count = sum(
        1 for f in fields if f.get("type") != "section" and f.get("required")
    )
    header_children = [
        html.Span(icon(icon_name, 20, BLUE), className="form-icon"),
        html.Div(
            [
                html.H5(title, className="form-card-title"),
                html.P(subtitle, className="form-subtitle"),
            ],
            style={"flex": "1", "minWidth": 0},
        ),
    ]
    if required_count:
        header_children.append(
            html.Span(
                "{} required".format(required_count),
                className="form-req-pill",
            )
        )
    header_children.append(
        html.Span(
            brand_mark(28),
            className="form-header-emblem",
        )
    )

    body_children = []
    if form_key != "roles":
        body_children.append(_record_browser_bar(form_key))
    else:
        # Keep hidden placeholder IDs so generic callback factory stays uniform
        body_children.append(
            html.Div(
                [
                    dcc.Store(id="edit-id-{}".format(form_key), data=None),
                    dcc.Store(id="reset-armed-{}".format(form_key), data=False),
                    dcc.Dropdown(id="edit-select-{}".format(form_key), options=[], value=None),
                    dbc.Badge("Create New", id="mode-badge-{}".format(form_key)),
                    dbc.Button("New", id="new-mode-{}".format(form_key), n_clicks=0),
                ],
                style={"display": "none"},
            )
        )

    body_children.extend([
        dbc.Row(
            [render_field(form_key, f) for f in fields],
            class_name="g-3 g-lg-4",
        ),
        _action_buttons(form_key),
        dbc.Alert(
            id="alert-{}".format(form_key),
            is_open=False,
            className="form-alert",
        ),
    ])

    card = dbc.Card(
        [
            html.Div(
                className="form-card-header",
                children=header_children,
            ),
            dbc.CardBody(
                body_children,
                className="form-card-body",
            ),
        ],
        className="form-card",
    )
    return card


def page_header(title, subtitle, icon_name, badge=None):
    """Standard page header with icon tile, title and optional badge."""
    children = [
        html.Span(icon(icon_name, 22, WHITE), className="page-head-icon"),
        html.Div(
            [
                html.H2(title),
                html.P(subtitle, className="page-head-sub"),
            ]
        ),
    ]
    if badge:
        children.append(html.Span(badge, className="page-badge"))
    return html.Div(className="page-head", children=children)


def info_banner(text):
    """Soft blue informational strip shown above a form."""
    return html.Div(
        [
            html.Span(icon("info", 15, INFO), className="info-banner-ic"),
            html.Span(text),
        ],
        className="info-banner",
    )


def page_footer():
    """Subtle footer below the form showing the configured MySQL target."""
    return html.Div(
        className="page-footer",
        children=[
            html.Div(
                [
                    icon("database", 14, "#43597E"),
                    html.Span(
                        "MySQL Target: {} ({})".format(
                            DB_CONFIG["database"], DB_CONFIG["host"]
                        )
                    ),
                ],
                className="page-footer-status",
            ),
            html.Span(
                "Connects directly to your existing MySQL database to create and edit records safely.",
                className="page-footer-note",
            ),
        ],
    )
