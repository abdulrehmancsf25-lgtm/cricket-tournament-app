"""Player input module - single registration with auto-badge AND multi-row Batch Registration (+)."""

from dash import dcc, html

import dash_bootstrap_components as dbc

from components.form_components import build_form, page_header, info_banner, page_footer
from components.icons import BLUE, INK, WHITE, brand_mark, icon
from database import queries

PAGE_KEY = "players"

FIELDS = [
    {
        "type": "section",
        "title": "Personal Details",
        "subtitle": "Player name, date of birth, nationality and current squad",
    },
    {
        "id": "full_name", "label": "Full Name", "type": "text",
        "required": True, "name_only": True, "maxlength": 100, "col": 6,
        "placeholder": "e.g. Babar Azam",
    },
    {
        "id": "date_of_birth", "label": "Date of Birth", "type": "date",
        "required": True, "no_future_date": True, "col": 6,
    },
    {
        "id": "country", "label": "Country", "type": "select", "required": True,
        "col": 6, "options": queries.fetch_countries,
        "placeholder": "Select nationality",
    },
    {
        "id": "team", "label": "Team (Optional Initial Contract)", "type": "select", "col": 6,
        "options": queries.fetch_teams,
        "placeholder": "Select team (leave empty if unassigned)",
    },
    {
        "type": "section",
        "title": "Playing Profile",
        "subtitle": "Primary role, batting & bowling styles and jersey details",
    },
    {
        "id": "player_role", "label": "Player Role", "type": "select",
        "required": True, "col": 6,
        "options": ["Batsman", "Bowler", "All-Rounder", "Wicket-Keeper"],
        "placeholder": "Select primary role",
    },
    {
        "id": "batting_style", "label": "Batting Style", "type": "radio",
        "col": 6, "options": ["Right-Handed", "Left-Handed"],
        "default": "Right-Handed",
    },
    {
        "id": "bowling_style", "label": "Bowling Style", "type": "select",
        "col": 6,
        "options": ["N/A", "Right-Arm Fast", "Right-Arm Medium",
                    "Right-Arm Spin", "Left-Arm Fast", "Left-Arm Medium",
                    "Left-Arm Spin"],
        "default": "N/A", "placeholder": "Select bowling style",
    },
    {
        "id": "jersey_number", "label": "Jersey Number", "type": "number",
        "required": True, "col": 3, "min": 1, "max": 99, "integer_only": True,
        "placeholder": "e.g. 56",
    },
    {
        "id": "is_overseas", "label": "Overseas Player", "type": "switch",
        "col": 3, "switch_label": "Overseas",
    },
    {
        "id": "status", "label": "Availability Status", "type": "select", "col": 6,
        "options": ["Active", "Injured", "Retired", "Unavailable"],
        "default": "Active", "placeholder": "Select status",
    },
]

FORMS = [
    {"key": "players", "record": "Player",
     "title": "Add / Edit Player", "fields": FIELDS},
]


def _build_batch_players_tab():
    """Multi-row Batch Player Registration panel with '+ Add Player Row' button."""
    return dbc.Card(
        dbc.CardBody(
            [
                dcc.Store(id="player-batch-row-count", data=3),
                html.Div(
                    [
                        html.Span(icon("users", 20, BLUE), className="form-icon"),
                        html.Div(
                            [
                                html.H5("Batch Register Players (+)", className="form-card-title"),
                                html.P(
                                    "Add multiple players on the same page using '+ Add Player Row' and save them all atomically.",
                                    className="form-subtitle",
                                ),
                            ]
                        ),
                    ],
                    className="d-flex align-items-center gap-3 mb-3",
                ),
                html.Div(
                    [
                        dbc.Button(
                            [icon("plus", 14, WHITE), html.Span(" Add Player Row (+)")],
                            id="btn-player-add-row", color="success", size="sm", n_clicks=0,
                        ),
                        dbc.Button(
                            [icon("minus", 14, INK), html.Span(" Remove Last Row")],
                            id="btn-player-remove-row", color="secondary", outline=True, size="sm", n_clicks=0,
                        ),
                        dbc.Button(
                            [icon("save", 14, WHITE), html.Span(" Save All Players")],
                            id="btn-player-save-batch", color="primary", size="sm", n_clicks=0,
                        ),
                    ],
                    className="d-flex flex-wrap gap-2 mb-3",
                ),
                dbc.Alert(id="player-batch-alert", is_open=False, className="form-alert mb-3"),
                html.Div(id="player-batch-rows-container"),
            ]
        ),
        className="form-card",
    )


layout = html.Div(
    [
        page_header(
            "Player Registration",
            "Register or edit players individually, or batch-add a whole squad with (+)", "user",
            badge="Input Module",
        ),
        info_banner(
            "A player badge is generated automatically from the player's name — use the Batch Add (+) tab "
            "to register multiple squad players on one page."
        ),
        dbc.Tabs(
            [
                dbc.Tab(
                    dbc.Row(
                        [
                            dbc.Col(
                                build_form(
                                    "players", "Add / Edit Player",
                                    "Personal details, squad and playing profile",
                                    FIELDS, "user",
                                ),
                                lg=8, md=12, class_name="mb-4 mb-lg-0",
                            ),
                            dbc.Col(
                                dbc.Card(
                                    dbc.CardBody(
                                        [
                                            html.Span(brand_mark(30), className="badge-mini-icon"),
                                            html.Div(
                                                id="player-badge-initials",
                                                className="player-badge",
                                                children=brand_mark(48, plain=True),
                                            ),
                                            html.H6(
                                                "Player Badge",
                                                id="player-preview-name",
                                                className="badge-title",
                                            ),
                                            html.Div(
                                                [
                                                    html.Span(
                                                        "Role Unassigned",
                                                        id="player-preview-role",
                                                        className="preview-pill",
                                                    ),
                                                    html.Span(
                                                        "#--",
                                                        id="player-preview-jersey",
                                                        className="preview-pill preview-pill-jersey",
                                                    ),
                                                ],
                                                className="player-preview-pills",
                                            ),
                                            html.P(
                                                "Generated automatically from the player's initials, role and jersey number as you type.",
                                                className="badge-caption",
                                            ),
                                        ],
                                        className="badge-card",
                                    ),
                                    className="form-card badge-preview-card",
                                ),
                                lg=4, md=12,
                            ),
                        ],
                        class_name="g-4",
                    ),
                    label="Single Player Form & Edit",
                    tab_id="tab-players-single",
                ),
                dbc.Tab(
                    _build_batch_players_tab(),
                    label="Batch Add Players (+)",
                    tab_id="tab-players-batch",
                ),
            ],
            id="players-main-tabs",
            active_tab="tab-players-single",
            className="form-tabs",
        ),
        page_footer(),
    ],
    className="page-inner",
)
