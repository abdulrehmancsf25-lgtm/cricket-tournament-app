"""Scorecard & Live Ball-by-Ball Scoring module.

Covers:
- Live Ball-by-Ball Scoring (Single Ball + Full Over Batch Entry with '+' button)
  plus complete Match Lifecycle controls (Start Match / Toss / Init Innings / Reopen / Complete Match)
- Innings Summary (manual summary / initialization)
- Batting Performance (per-innings manual batting figures)
- Bowling Performance (per-innings manual bowling figures)
"""

from dash import dcc, html

import dash_bootstrap_components as dbc

from components.form_components import DYNAMIC_DROPDOWNS, build_form, page_header, info_banner, page_footer
from components.icons import BLUE, WHITE, INK, icon
from database import queries

PAGE_KEY = "scorecards"

INNINGS_FIELDS = [
    {
        "type": "section",
        "title": "Innings Context",
        "subtitle": "Match, innings number, batting side and innings status",
    },
    {
        "id": "match", "label": "Match", "type": "select", "required": True,
        "col": 6, "options": queries.fetch_matches,
        "placeholder": "Select match",
    },
    {
        "id": "innings_no", "label": "Innings", "type": "select", "required": True, "col": 6,
        "options": [
            {"label": "1st Innings", "value": 1},
            {"label": "2nd Innings", "value": 2},
            {"label": "3rd Innings (Test)", "value": 3},
            {"label": "4th Innings (Test)", "value": 4},
            {"label": "Super Over Innings 1 (5)", "value": 5},
            {"label": "Super Over Innings 2 (6)", "value": 6},
        ],
        "default": 1,
    },
    {
        "id": "batting_team", "label": "Batting Team", "type": "select",
        "required": True, "col": 6, "options": queries.fetch_teams,
        "placeholder": "Select batting team (filtered by match)",
    },
    {
        "id": "innings_status", "label": "Innings Status", "type": "select",
        "col": 6,
        "options": ["Not Started", "In Progress", "Completed", "Declared", "Forfeited"],
        "default": "Not Started",
        "help": "Zero-score initializations default to Not Started so Live Scoring stays open",
    },
    {
        "type": "section",
        "title": "Team Score Totals",
        "subtitle": "Runs, wickets, overs and extras (leave 0 for a newly initialized innings)",
    },
    {
        "id": "total_runs", "label": "Total Runs", "type": "number",
        "required": True, "integer_only": True, "col": 3, "min": 0, "default": 0, "placeholder": "e.g. 187",
    },
    {
        "id": "wickets_lost", "label": "Wickets Lost", "type": "number",
        "integer_only": True, "col": 3, "min": 0, "max": 10, "default": 0, "placeholder": "e.g. 6",
    },
    {
        "id": "overs_played", "label": "Overs Played (e.g. 2.5 = 17 balls)", "type": "number",
        "cricket_overs": True, "col": 3, "min": 0, "max": 500, "default": 0, "placeholder": "e.g. 19.2",
        "help": "Cricket notation: .0 to .5 balls only",
    },
    {
        "id": "extras", "label": "Extras", "type": "number", "integer_only": True, "col": 3,
        "min": 0, "default": 0, "placeholder": "e.g. 12",
    },
]

BATTING_FIELDS = [
    {
        "type": "section",
        "title": "Batsman & Innings",
        "subtitle": "Link the per-innings batting figure to an innings and batting XI player",
    },
    {
        "id": "scorecard", "label": "Innings", "type": "select",
        "required": True, "col": 6, "options": queries.fetch_innings,
        "placeholder": "Select innings",
    },
    {
        "id": "player", "label": "Player", "type": "select", "required": True,
        "col": 6, "options": queries.fetch_players,
        "placeholder": "Select batsman (filtered by innings batting team)",
    },
    {
        "type": "section",
        "title": "Batting Figures",
        "subtitle": "Order, runs, balls faced, boundaries and dismissal",
    },
    {
        "id": "batting_position", "label": "Batting Position", "type": "number",
        "col": 4, "min": 1, "max": 11, "default": 1, "integer_only": True,
    },
    {
        "id": "runs_scored", "label": "Runs Scored", "type": "number",
        "required": True, "col": 4, "min": 0, "integer_only": True, "placeholder": "e.g. 68",
    },
    {
        "id": "balls_faced", "label": "Balls Faced", "type": "number",
        "col": 4, "min": 0, "integer_only": True, "placeholder": "e.g. 46",
    },
    {
        "id": "fours", "label": "Fours", "type": "number", "col": 3,
        "min": 0, "integer_only": True, "placeholder": "e.g. 5",
    },
    {
        "id": "sixes", "label": "Sixes", "type": "number", "col": 3,
        "min": 0, "integer_only": True, "placeholder": "e.g. 2",
    },
    {
        "id": "dismissal_type", "label": "Dismissal", "type": "select",
        "col": 6,
        "options": [
            "Not Out", "Bowled", "Caught", "LBW", "Run Out",
            "Stumped", "Hit Wicket", "Caught & Bowled",
            "Retired Hurt", "Retired Out", "Obstructing the Field", "Timed Out",
        ],
        "default": "Not Out", "placeholder": "Select dismissal",
    },
]

BOWLING_FIELDS = [
    {
        "type": "section",
        "title": "Bowler & Innings",
        "subtitle": "Link the per-innings bowling spell to an innings and bowling XI player",
    },
    {
        "id": "scorecard", "label": "Innings", "type": "select",
        "required": True, "col": 6, "options": queries.fetch_innings,
        "placeholder": "Select innings",
    },
    {
        "id": "player", "label": "Player", "type": "select", "required": True,
        "col": 6, "options": queries.fetch_players,
        "placeholder": "Select bowler (filtered by innings bowling team)",
    },
    {
        "type": "section",
        "title": "Bowling Figures",
        "subtitle": "Overs (.0-.5), maidens, runs, wickets and extras bowled",
    },
    {
        "id": "overs_bowled", "label": "Overs Bowled", "type": "number",
        "required": True, "cricket_overs": True, "col": 4, "min": 0, "max": 100, "placeholder": "e.g. 4.0",
        "help": "Cricket notation: .0 to .5 balls only",
    },
    {
        "id": "maidens", "label": "Maidens", "type": "number", "col": 4,
        "min": 0, "max": 100, "integer_only": True, "placeholder": "e.g. 1",
    },
    {
        "id": "runs_conceded", "label": "Runs Conceded", "type": "number",
        "col": 4, "min": 0, "integer_only": True, "placeholder": "e.g. 28",
    },
    {
        "id": "wickets", "label": "Wickets", "type": "number", "col": 3,
        "min": 0, "max": 10, "integer_only": True, "placeholder": "e.g. 3",
    },
    {
        "id": "wides", "label": "Wides", "type": "number", "col": 3,
        "min": 0, "integer_only": True, "placeholder": "e.g. 2",
    },
    {
        "id": "no_balls", "label": "No Balls", "type": "number", "col": 3,
        "min": 0, "integer_only": True, "placeholder": "e.g. 0",
    },
]

FORMS = [
    {"key": "scorecards", "record": "Innings summary",
     "title": "Add / Edit Innings Summary",
     "fields": INNINGS_FIELDS},
    {"key": "batting", "record": "Batting performance",
     "title": "Add / Edit Batting Performance",
     "fields": BATTING_FIELDS},
    {"key": "bowling", "record": "Bowling performance",
     "title": "Add / Edit Bowling Performance",
     "fields": BOWLING_FIELDS},
]

EXTRAS_OPTIONS = [
    {"label": "None", "value": "none"},
    {"label": "Wide", "value": "wide"},
    {"label": "No-Ball", "value": "no_ball"},
    {"label": "Bye", "value": "bye"},
    {"label": "Leg-Bye", "value": "leg_bye"},
    {"label": "Penalty", "value": "penalty"},
]

DISMISSAL_OPTIONS = [
    {"label": "No Wicket", "value": "none"},
    {"label": "Bowled", "value": "bowled"},
    {"label": "Caught", "value": "caught"},
    {"label": "Caught & Bowled", "value": "caught_and_bowled"},
    {"label": "LBW", "value": "lbw"},
    {"label": "Run Out", "value": "run_out"},
    {"label": "Stumped", "value": "stumped"},
    {"label": "Hit Wicket", "value": "hit_wicket"},
    {"label": "Retired Hurt", "value": "retired_hurt"},
    {"label": "Retired Out", "value": "retired_out"},
    {"label": "Obstructing the Field", "value": "obstructing_the_field"},
    {"label": "Timed Out", "value": "timed_out"},
]


def _build_live_scoring_tab():
    """Transactional ball-by-ball scoring panel with Match Lifecycle & Over Batch Entry (+)."""
    DYNAMIC_DROPDOWNS.append(("live-match-select", queries.fetch_matches))
    return dbc.Card(
        dbc.CardBody(
            [
                dcc.Store(id="live-score-tick", data=0),
                dcc.Store(id="over-batch-row-count", data=6),
                html.Div(
                    [
                        html.Span(icon("activity", 20, BLUE), className="form-icon"),
                        html.Div(
                            [
                                html.H5("Live Ball-by-Ball Scoring & Match Control", className="form-card-title"),
                                html.P(
                                    "Start scheduled matches, initialize/reopen innings, record single balls or an entire over (+) atomically.",
                                    className="form-subtitle",
                                ),
                            ]
                        ),
                    ],
                    className="d-flex align-items-center gap-3 mb-3",
                ),
                # --- Match & Innings selector row ---
                dbc.Row(
                    [
                        dbc.Col(
                            [
                                html.Label("Match", className="form-label"),
                                dcc.Dropdown(
                                    id="live-match-select",
                                    options=queries.fetch_matches(),
                                    placeholder="Select match to manage or score...",
                                    className="form-dropdown",
                                ),
                            ],
                            lg=6, md=12, class_name="mb-3",
                        ),
                        dbc.Col(
                            [
                                html.Label("Innings", className="form-label"),
                                dcc.Dropdown(
                                    id="live-innings-select",
                                    options=[],
                                    placeholder="Select innings (or initialize below)...",
                                    className="form-dropdown",
                                ),
                            ],
                            lg=6, md=12, class_name="mb-3",
                        ),
                    ]
                ),
                html.Div(id="live-match-banner", className="mb-3"),

                # --- Match Lifecycle Control Bar (Items 05, 08, 09, 26) ---
                html.Div(
                    [
                        html.Div(
                            [icon("play", 15, BLUE), html.Strong(" Match & Innings Lifecycle Controls", className="ms-1")],
                            className="mb-2",
                        ),
                        dbc.Row(
                            [
                                dbc.Col(
                                    [
                                        html.Label("Toss Winner", className="form-label small"),
                                        dcc.Dropdown(
                                            id="live-toss-winner",
                                            options=[],
                                            placeholder="Select toss winner",
                                            className="form-dropdown",
                                        ),
                                    ],
                                    lg=3, md=6, class_name="mb-2",
                                ),
                                dbc.Col(
                                    [
                                        html.Label("Toss Decision", className="form-label small"),
                                        dcc.Dropdown(
                                            id="live-toss-decision",
                                            options=[
                                                {"label": "Bat First", "value": "bat"},
                                                {"label": "Bowl / Field First", "value": "field"},
                                            ],
                                            placeholder="Select toss winner first",
                                            disabled=True,
                                            className="form-dropdown",
                                        ),
                                    ],
                                    lg=3, md=6, class_name="mb-2",
                                ),
                                dbc.Col(
                                    [
                                        html.Label("Match Result Mode (for Complete Match)", className="form-label small"),
                                        dcc.Dropdown(
                                            id="live-match-result-type",
                                            options=[
                                                {"label": "Auto-Derive from Scorecards", "value": "auto"},
                                                {"label": "Decisive — Won by Runs", "value": "runs"},
                                                {"label": "Decisive — Won by Wickets", "value": "wickets"},
                                                {"label": "Super Over Winner", "value": "super_over"},
                                                {"label": "Tie (No Winner)", "value": "tie"},
                                                {"label": "Draw (Test / No Winner)", "value": "draw"},
                                                {"label": "No Result", "value": "no_result"},
                                                {"label": "Abandoned", "value": "abandoned"},
                                            ],
                                            value="auto",
                                            clearable=False,
                                            className="form-dropdown",
                                        ),
                                    ],
                                    lg=3, md=6, class_name="mb-2",
                                ),
                                dbc.Col(
                                    [
                                        html.Label("Playing Conditions", className="form-label small"),
                                        dbc.Switch(
                                            id="live-allow-reduced-xi",
                                            label="Allow reduced XI (<11)",
                                            value=False,
                                            className="mt-1 small",
                                        ),
                                        dbc.Switch(
                                            id="live-follow-on",
                                            label="Enforce Follow-On (Test)",
                                            value=False,
                                            className="mt-1 small",
                                        ),
                                    ],
                                    lg=3, md=6, class_name="mb-2",
                                ),
                            ],
                            class_name="g-2 mb-2",
                        ),
                        html.Div(
                            [
                                dbc.Button(
                                    [icon("play", 14, WHITE), html.Span("Start Match & Init 1st Innings")],
                                    id="btn-start-match", color="success", size="sm", n_clicks=0,
                                ),
                                dbc.Button(
                                    [icon("plus", 14, BLUE), html.Span("Initialize Next Innings")],
                                    id="btn-init-next-innings", color="primary", outline=True, size="sm", n_clicks=0,
                                ),
                                dbc.Button(
                                    [icon("zap", 14, BLUE), html.Span("Init Super Over")],
                                    id="btn-init-super-over", color="primary", outline=True, size="sm", n_clicks=0,
                                ),
                                dbc.Button(
                                    [icon("layers", 14, INK), html.Span("Declare Innings (Test)")],
                                    id="btn-declare-innings", color="secondary", outline=True, size="sm", n_clicks=0,
                                ),
                                dbc.Button(
                                    [icon("refresh", 14, INK), html.Span("Reopen Innings")],
                                    id="btn-reopen-innings", color="warning", outline=True, size="sm", n_clicks=0,
                                ),
                                dbc.Button(
                                    [icon("edit", 14, BLUE), html.Span("Convert Manual -> Live Mode")],
                                    id="btn-convert-live-mode", color="info", outline=True, size="sm", n_clicks=0,
                                ),
                                dbc.Button(
                                    [icon("check", 14, WHITE), html.Span("Complete Match & Update Standings")],
                                    id="btn-complete-match", color="primary", size="sm", n_clicks=0,
                                ),
                            ],
                            className="d-flex flex-wrap gap-2",
                        ),
                    ],
                    className="p-3 mb-3 rounded border",
                    style={"background": "#F4F8FF", "borderColor": "#D5E4FA"},
                ),

                html.Div(id="live-score-summary", className="mb-3"),
                dbc.Alert(id="live-scoring-alert", is_open=False, className="form-alert mb-3"),

                # --- Entry Mode Switch: Single Ball vs Over Batch (+) ---
                dbc.Tabs(
                    [
                        dbc.Tab(
                            html.Div(
                                [
                                    dbc.Row(
                                        [
                                            dbc.Col(
                                                [
                                                    html.Label("Striker (Batter) *", className="form-label"),
                                                    dcc.Dropdown(id="live-batter", options=[], placeholder="Select striker", className="form-dropdown"),
                                                ],
                                                lg=4, md=6, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Non-Striker", className="form-label"),
                                                    dcc.Dropdown(id="live-non-striker", options=[], placeholder="Select non-striker", className="form-dropdown"),
                                                ],
                                                lg=4, md=6, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Bowler *", className="form-label"),
                                                    dcc.Dropdown(id="live-bowler", options=[], placeholder="Select bowler", className="form-dropdown"),
                                                ],
                                                lg=4, md=6, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Runs Off Bat", className="form-label"),
                                                    dbc.Input(id="live-runs-bat", type="text", inputMode="numeric", pattern="[0-9]*", value="0", class_name="input-control integer-only-input"),
                                                ],
                                                lg=2, md=4, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Boundary (4/6)", className="form-label"),
                                                    html.Div(
                                                        dbc.Switch(id="live-is-boundary", label="Boundary", value=False, className="switch-field"),
                                                        className="switch-tile",
                                                    ),
                                                ],
                                                lg=2, md=4, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Extras Type", className="form-label"),
                                                    dcc.Dropdown(
                                                        id="live-extras-type",
                                                        options=EXTRAS_OPTIONS,
                                                        value="none",
                                                        clearable=False,
                                                        className="form-dropdown",
                                                    ),
                                                ],
                                                lg=3, md=4, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Extras Runs", className="form-label"),
                                                    dbc.Input(id="live-extras-runs", type="text", inputMode="numeric", pattern="[0-9]*", value="0", class_name="input-control integer-only-input"),
                                                ],
                                                lg=2, md=4, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("2nd Extras (on NB)", className="form-label"),
                                                    dcc.Dropdown(
                                                        id="live-sec-extras-type",
                                                        options=[
                                                            {"label": "None", "value": "none"},
                                                            {"label": "Bye", "value": "bye"},
                                                            {"label": "Leg-Bye", "value": "leg_bye"},
                                                        ],
                                                        value="none",
                                                        clearable=False,
                                                        className="form-dropdown",
                                                    ),
                                                ],
                                                lg=3, md=4, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("2nd Extras Runs", className="form-label"),
                                                    dbc.Input(id="live-sec-extras-runs", type="text", inputMode="numeric", pattern="[0-9]*", value="0", class_name="input-control integer-only-input"),
                                                ],
                                                lg=2, md=4, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Wicket / Dismissal", className="form-label"),
                                                    dcc.Dropdown(
                                                        id="live-dismissal-type",
                                                        options=DISMISSAL_OPTIONS,
                                                        value="none",
                                                        clearable=False,
                                                        className="form-dropdown",
                                                    ),
                                                ],
                                                lg=3, md=6, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Dismissed Batter", className="form-label"),
                                                    dcc.Dropdown(
                                                        id="live-batter-out",
                                                        options=[],
                                                        placeholder="Defaults to striker (choose non-striker for run-out)",
                                                        className="form-dropdown",
                                                    ),
                                                ],
                                                lg=3, md=6, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Fielder (Caught / Run Out / Stumped)", className="form-label"),
                                                    dcc.Dropdown(id="live-fielder", options=[], placeholder="Select fielder if applicable", className="form-dropdown"),
                                                ],
                                                lg=4, md=6, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Commentary (Optional)", className="form-label"),
                                                    dbc.Input(id="live-commentary", type="text", placeholder="e.g. Driven through covers for four", class_name="input-control"),
                                                ],
                                                lg=12, md=12, class_name="mb-3",
                                            ),
                                        ]
                                    ),
                                    html.Div(
                                        [
                                            dbc.Button(
                                                [icon("save", 15, WHITE), html.Span("Record Delivery")],
                                                id="btn-record-delivery", color="primary", className="btn-save", n_clicks=0,
                                            ),
                                            dbc.Button(
                                                [icon("refresh", 15, BLUE), html.Span("Undo Last Ball")],
                                                id="btn-undo-delivery", color="primary", outline=True, className="btn-update", n_clicks=0,
                                            ),
                                            dbc.Button(
                                                [icon("check", 15, BLUE), html.Span("Complete Innings")],
                                                id="btn-complete-innings", color="secondary", outline=True, className="btn-reset", n_clicks=0,
                                            ),
                                            dbc.Button(
                                                [icon("layers", 15, BLUE), html.Span("Recalculate Standings")],
                                                id="btn-recalc-standings", color="secondary", outline=True, className="btn-reset", n_clicks=0,
                                            ),
                                        ],
                                        className="d-flex flex-wrap gap-2 mb-3",
                                    ),
                                ],
                                className="pt-3",
                            ),
                            label="Single Delivery",
                            tab_id="subtab-single-ball",
                        ),
                        dbc.Tab(
                            html.Div(
                                [
                                    html.Div(
                                        [
                                            html.P(
                                                "Enter a full over (6+ balls) on the same page! Use '+ Add Ball' for extra deliveries (wides / no-balls). "
                                                "All filled rows are saved together in one atomic MySQL transaction.",
                                                className="small text-muted mb-2",
                                            ),
                                            dbc.Row(
                                                [
                                                    dbc.Col(
                                                        [
                                                            html.Label("Over Bowler (Shared for this Over) *", className="form-label"),
                                                            dcc.Dropdown(
                                                                id="over-batch-bowler",
                                                                options=[],
                                                                placeholder="Select bowler for this over...",
                                                                className="form-dropdown",
                                                            ),
                                                        ],
                                                        lg=5, md=12,
                                                    ),
                                                    dbc.Col(
                                                        [
                                                            html.Label("Over Batch Actions", className="form-label"),
                                                            html.Div(
                                                                [
                                                                    dbc.Button(
                                                                        [icon("plus", 14, WHITE), html.Span(" Add Ball (+)")],
                                                                        id="btn-over-add-ball",
                                                                        color="success",
                                                                        size="sm",
                                                                        n_clicks=0,
                                                                    ),
                                                                    dbc.Button(
                                                                        [icon("minus", 14, INK), html.Span(" Remove Last Row")],
                                                                        id="btn-over-remove-ball",
                                                                        color="secondary",
                                                                        outline=True,
                                                                        size="sm",
                                                                        n_clicks=0,
                                                                    ),
                                                                    dbc.Button(
                                                                        [icon("save", 14, WHITE), html.Span(" Save Entire Over")],
                                                                        id="btn-save-over-batch",
                                                                        color="primary",
                                                                        size="sm",
                                                                        n_clicks=0,
                                                                    ),
                                                                ],
                                                                className="d-flex flex-wrap gap-2",
                                                            ),
                                                        ],
                                                        lg=7, md=12,
                                                    ),
                                                ],
                                                class_name="g-2 mb-3 align-items-end",
                                            ),
                                        ]
                                    ),
                                    html.Div(id="over-batch-rows-container"),
                                ],
                                className="pt-3",
                            ),
                            label="Over Batch Entry (+ Add Ball)",
                            tab_id="subtab-over-batch",
                        ),
                        dbc.Tab(
                            html.Div(
                                [
                                    html.P(
                                        "Select any previously recorded delivery in this innings to correct its runs, extras, boundary, or dismissal. "
                                        "Saving replays and reconciles the entire innings, overs, free-hit chain, scorecard, and player appearances atomically.",
                                        className="small text-muted mb-3",
                                    ),
                                    dbc.Row(
                                        [
                                            dbc.Col(
                                                [
                                                    html.Label("Delivery to Edit *", className="form-label"),
                                                    dcc.Dropdown(
                                                        id="edit-delivery-select",
                                                        options=[],
                                                        placeholder="Select an earlier delivery to edit...",
                                                        className="form-dropdown",
                                                    ),
                                                ],
                                                lg=12, md=12, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Striker (Batter) *", className="form-label"),
                                                    dcc.Dropdown(id="edit-ball-batter", options=[], placeholder="Select striker", className="form-dropdown"),
                                                ],
                                                lg=4, md=6, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Non-Striker", className="form-label"),
                                                    dcc.Dropdown(id="edit-ball-non-striker", options=[], placeholder="Select non-striker", className="form-dropdown"),
                                                ],
                                                lg=4, md=6, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Bowler *", className="form-label"),
                                                    dcc.Dropdown(id="edit-ball-bowler", options=[], placeholder="Select bowler", className="form-dropdown"),
                                                ],
                                                lg=4, md=6, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Runs Off Bat", className="form-label"),
                                                    dbc.Input(id="edit-ball-runs", type="text", inputMode="numeric", pattern="[0-9]*", value="0", class_name="input-control integer-only-input"),
                                                ],
                                                lg=2, md=4, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Boundary (4/6)", className="form-label"),
                                                    html.Div(
                                                        dbc.Switch(id="edit-ball-boundary", label="Boundary", value=False, className="switch-field"),
                                                        className="switch-tile",
                                                    ),
                                                ],
                                                lg=2, md=4, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Extras Type", className="form-label"),
                                                    dcc.Dropdown(
                                                        id="edit-ball-extras-type",
                                                        options=EXTRAS_OPTIONS,
                                                        value="none",
                                                        clearable=False,
                                                        className="form-dropdown",
                                                    ),
                                                ],
                                                lg=3, md=4, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Extras Runs", className="form-label"),
                                                    dbc.Input(id="edit-ball-extras-runs", type="text", inputMode="numeric", pattern="[0-9]*", value="0", class_name="input-control integer-only-input"),
                                                ],
                                                lg=2, md=4, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("2nd Extras (on NB)", className="form-label"),
                                                    dcc.Dropdown(
                                                        id="edit-ball-sec-extras-type",
                                                        options=[
                                                            {"label": "None", "value": "none"},
                                                            {"label": "Bye", "value": "bye"},
                                                            {"label": "Leg-Bye", "value": "leg_bye"},
                                                        ],
                                                        value="none",
                                                        clearable=False,
                                                        className="form-dropdown",
                                                    ),
                                                ],
                                                lg=3, md=4, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("2nd Extras Runs", className="form-label"),
                                                    dbc.Input(id="edit-ball-sec-extras-runs", type="text", inputMode="numeric", pattern="[0-9]*", value="0", class_name="input-control integer-only-input"),
                                                ],
                                                lg=2, md=4, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Wicket / Dismissal", className="form-label"),
                                                    dcc.Dropdown(
                                                        id="edit-ball-dismissal",
                                                        options=DISMISSAL_OPTIONS,
                                                        value="none",
                                                        clearable=False,
                                                        className="form-dropdown",
                                                    ),
                                                ],
                                                lg=3, md=6, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Dismissed Batter", className="form-label"),
                                                    dcc.Dropdown(
                                                        id="edit-ball-batter-out",
                                                        options=[],
                                                        placeholder="Defaults to striker",
                                                        className="form-dropdown",
                                                    ),
                                                ],
                                                lg=3, md=6, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Fielder", className="form-label"),
                                                    dcc.Dropdown(id="edit-ball-fielder", options=[], placeholder="Select fielder if applicable", className="form-dropdown"),
                                                ],
                                                lg=4, md=6, class_name="mb-3",
                                            ),
                                            dbc.Col(
                                                [
                                                    html.Label("Commentary (Optional)", className="form-label"),
                                                    dbc.Input(id="edit-ball-commentary", type="text", placeholder="Updated delivery note...", class_name="input-control"),
                                                ],
                                                lg=12, md=12, class_name="mb-3",
                                            ),
                                        ]
                                    ),
                                    dbc.Button(
                                        [icon("edit", 15, WHITE), html.Span("Update Selected Delivery & Reconcile")],
                                        id="btn-update-delivery", color="primary", className="btn-save", n_clicks=0,
                                    ),
                                ],
                                className="pt-3",
                            ),
                            label="Edit Earlier Delivery",
                            tab_id="subtab-edit-ball",
                        ),
                    ],
                    id="live-scoring-mode-tabs",
                    active_tab="subtab-single-ball",
                    className="mb-3",
                ),

                html.H6("Recent Deliveries", className="fw-bold mt-2 mb-2"),
                html.Div(id="live-recent-balls"),
            ]
        ),
        className="form-card",
    )


layout = html.Div(
    [
        page_header(
            "Scorecard & Live Scoring",
            "Manage matches, record live single balls or full overs (+), and edit manual scorecards", "clipboard",
            badge="Input Module",
        ),
        info_banner(
            "Start a scheduled match or initialize innings in Live Ball-by-Ball Scoring for automatic transactional "
            "reconciliation, or use Innings Summary / Batting / Bowling for manual historical scorecards."
        ),
        dbc.Tabs(
            [
                dbc.Tab(
                    _build_live_scoring_tab(),
                    label="Live Ball-by-Ball Scoring", tab_id="tab-score-live",
                ),
                dbc.Tab(
                    build_form(
                        "scorecards", "Add / Edit Innings Summary",
                        "Team total for one innings of a match",
                        INNINGS_FIELDS, "clipboard",
                    ),
                    label="Innings Summary", tab_id="tab-score-innings",
                ),
                dbc.Tab(
                    build_form(
                        "batting", "Add / Edit Batting Performance",
                        "One batsman's per-innings score",
                        BATTING_FIELDS, "user",
                    ),
                    label="Batting", tab_id="tab-score-batting",
                ),
                dbc.Tab(
                    build_form(
                        "bowling", "Add / Edit Bowling Performance",
                        "One bowler's per-innings spell",
                        BOWLING_FIELDS, "trophy",
                    ),
                    label="Bowling", tab_id="tab-score-bowling",
                ),
            ],
            id="scorecards-main-tabs",
            active_tab="tab-score-live",
            className="form-tabs",
        ),
        page_footer(),
    ],
    className="page-inner",
)
