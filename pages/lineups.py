"""Playing XI / lineup input module with Readiness Review Board and Quick XI Batch Builder (+).

Covers:
- Single Player Entry & Edit (with Records Browser + Captain/WK/Role persistence)
- Quick XI Batch Builder (+ Add Player / Fill 11 Slots) to enter a whole XI on one page
- Live Match Lineup Readiness Board showing both teams' XIs, occupied/missing slots, and 1-click edit
"""

from dash import dcc, html
import dash_bootstrap_components as dbc

from components.form_components import DYNAMIC_DROPDOWNS, build_form, page_header, info_banner, page_footer
from components.icons import BLUE, INK, WHITE, icon
from database import queries

PAGE_KEY = "lineups"

FIELDS = [
    {
        "type": "section",
        "title": "Match & Squad Selection",
        "subtitle": "Select Match -> Participating Team -> Eligible Contracted Player",
    },
    {
        "id": "match", "label": "Match", "type": "select", "required": True,
        "col": 6, "options": queries.fetch_matches,
        "placeholder": "Select match",
    },
    {
        "id": "team", "label": "Team", "type": "select", "required": True,
        "col": 6, "options": queries.fetch_teams,
        "placeholder": "Select participating team",
    },
    {
        "id": "player", "label": "Player", "type": "select", "required": True,
        "col": 6, "options": queries.fetch_players,
        "placeholder": "Select eligible contracted player",
    },
    {
        "id": "is_playing_xi", "label": "Squad Status", "type": "switch",
        "col": 3, "default": True,
        "switch_label": "Playing XI (off = Reserve)",
    },
    {
        "id": "batting_order", "label": "Batting Order", "type": "number",
        "col": 3, "min": 1, "max": 11, "integer_only": True,
        "placeholder": "1 - 11", "help": "Required (1–11) for Playing XI; blank for Reserves",
    },
    {
        "type": "section",
        "title": "Role & Leadership",
        "subtitle": "Match-specific role, designated captain, and designated wicket-keeper",
    },
    {
        "id": "player_role", "label": "Role in XI", "type": "select", "col": 6,
        "options": ["Opener", "Top Order", "Middle Order", "Finisher",
                    "Bowler", "All-Rounder"],
        "default": "Top Order", "placeholder": "Select role",
    },
    {
        "id": "is_captain", "label": "Captain", "type": "switch", "col": 3,
        "switch_label": "Captain",
    },
    {
        "id": "is_wicket_keeper", "label": "Wicket-Keeper", "type": "switch",
        "col": 3, "switch_label": "Wicket-keeper",
    },
]

FORMS = [
    {"key": "lineups", "record": "Lineup entry",
     "title": "Add / Edit Player in XI", "fields": FIELDS},
]


def _build_batch_xi_tab():
    """Multi-row Quick XI Builder with '+ Add Player Row' and 'Fill 11 Slots' buttons."""
    DYNAMIC_DROPDOWNS.append(("xi-batch-match", queries.fetch_matches))
    return dbc.Card(
        dbc.CardBody(
            [
                dcc.Store(id="xi-batch-row-count", data=5),
                html.Div(
                    [
                        html.Span(icon("users", 20, BLUE), className="form-icon"),
                        html.Div(
                            [
                                html.H5("Quick Playing XI Batch Builder (+)", className="form-card-title"),
                                html.P(
                                    "Add multiple players (up to a full 11) on one page and save the entire lineup in one atomic transaction.",
                                    className="form-subtitle",
                                ),
                            ]
                        ),
                    ],
                    className="d-flex align-items-center gap-3 mb-3",
                ),
                dbc.Row(
                    [
                        dbc.Col(
                            [
                                html.Label("Match *", className="form-label"),
                                dcc.Dropdown(
                                    id="xi-batch-match",
                                    options=queries.fetch_matches(),
                                    placeholder="Select match...",
                                    className="form-dropdown",
                                ),
                            ],
                            lg=6, md=12, class_name="mb-3",
                        ),
                        dbc.Col(
                            [
                                html.Label("Participating Team *", className="form-label"),
                                dcc.Dropdown(
                                    id="xi-batch-team",
                                    options=[],
                                    placeholder="Select match first...",
                                    className="form-dropdown",
                                ),
                            ],
                            lg=6, md=12, class_name="mb-3",
                        ),
                    ]
                ),
                html.Div(
                    [
                        dbc.Button(
                            [icon("plus", 14, WHITE), html.Span(" Add Player Row (+)")],
                            id="btn-xi-add-row", color="success", size="sm", n_clicks=0,
                        ),
                        dbc.Button(
                            [icon("list", 14, BLUE), html.Span(" Expand to 11 Slots")],
                            id="btn-xi-fill-11", color="primary", outline=True, size="sm", n_clicks=0,
                        ),
                        dbc.Button(
                            [icon("minus", 14, INK), html.Span(" Remove Last Row")],
                            id="btn-xi-remove-row", color="secondary", outline=True, size="sm", n_clicks=0,
                        ),
                        dbc.Button(
                            [icon("save", 14, WHITE), html.Span(" Save Batch XI")],
                            id="btn-xi-save-batch", color="primary", size="sm", n_clicks=0,
                        ),
                    ],
                    className="d-flex flex-wrap gap-2 mb-3",
                ),
                dbc.Alert(id="xi-batch-alert", is_open=False, className="form-alert mb-3"),
                html.Div(id="xi-batch-rows-container"),
            ]
        ),
        className="form-card",
    )


layout = html.Div(
    [
        page_header(
            "Playing XI & Lineups",
            "Build, review, validate, and edit match lineups (single entry or batch +)",
            "list", badge="Input Module",
        ),
        info_banner(
            "Only participating teams and active players contracted on the match date are listed. "
            "Use the Readiness Board below to verify both XIs (11/11), captain, and keeper before starting a match."
        ),
        dbc.Tabs(
            [
                dbc.Tab(
                    build_form(
                        "lineups", "Add / Edit Player in XI",
                        "One lineup entry: match, team, player, batting position, role, captain & keeper",
                        FIELDS, "list",
                    ),
                    label="Single Player Entry & Edit",
                    tab_id="tab-lineups-single",
                ),
                dbc.Tab(
                    _build_batch_xi_tab(),
                    label="Quick XI Batch Builder (+)",
                    tab_id="tab-lineups-batch",
                ),
            ],
            id="lineups-main-tabs",
            active_tab="tab-lineups-single",
            className="form-tabs mb-4",
        ),
        # Live Match Lineup Readiness Review Board (Item 06)
        dbc.Card(
            [
                html.Div(
                    [
                        icon("check", 18, BLUE),
                        html.Strong(" Match Lineup Readiness & Saved XIs Review", className="ms-2"),
                        html.Span("Select a Match above to inspect both saved XIs", className="text-muted small ms-auto"),
                    ],
                    className="analytics-subhead",
                ),
                dbc.CardBody(html.Div(id="lineup-readiness-board")),
            ],
            className="form-card mt-3",
        ),
        page_footer(),
    ],
    className="page-inner",
)
