"""Match input module - schedule & edit matches with toss and structured outcome details."""

from dash import html

from components.form_components import build_form, page_header, info_banner, page_footer
from database import queries

PAGE_KEY = "matches"

FIELDS = [
    {
        "type": "section",
        "title": "Fixture & Venue",
        "subtitle": "Season, match classification, stadium and schedule",
    },
    {
        "id": "season", "label": "Season", "type": "select", "required": True,
        "col": 4, "options": queries.fetch_seasons,
        "placeholder": "Select season",
    },
    {
        "id": "match_type", "label": "Match Type", "type": "select", "col": 4,
        "options": ["League", "Qualifier", "Eliminator", "Final", "Practice", "Test", "Exhibition"],
        "default": "League", "placeholder": "Select type",
    },
    {
        "id": "match_no", "label": "Match No.", "type": "text",
        "maxlength": 40, "col": 4, "placeholder": "e.g. Match 01",
    },
    {
        "id": "venue", "label": "Venue", "type": "select", "required": True,
        "col": 4, "options": queries.fetch_venues,
        "placeholder": "Select venue",
    },
    {
        "id": "match_date", "label": "Match Date", "type": "date",
        "required": True, "col": 4,
    },
    {
        "id": "start_time", "label": "Start Time", "type": "time", "col": 4,
        "help": "Local start time (default 18:30)",
    },
    {
        "type": "section",
        "title": "Competing Teams & Match Format",
        "subtitle": "Only approved teams for the selected season are shown",
    },
    {
        "id": "team_1", "label": "Team 1 (Home)", "type": "select",
        "required": True, "col": 6, "options": queries.fetch_teams,
        "placeholder": "Select team 1",
    },
    {
        "id": "team_2", "label": "Team 2 (Away)", "type": "select",
        "required": True, "col": 6, "options": queries.fetch_teams,
        "placeholder": "Select team 2",
    },
    {
        "id": "overs_limit", "label": "Overs Per Innings (Optional / Custom)", "type": "number", "col": 4,
        "min": 1, "max": 100, "integer_only": True,
        "placeholder": "Blank = format default (1-100)",
        "help": "Required for Custom format (e.g. 5, 6, 7); leave blank for Test",
    },
    {
        "id": "status", "label": "Status", "type": "select", "required": True,
        "col": 4,
        "options": ["Scheduled", "Live", "Completed", "Abandoned", "Postponed"],
        "default": "Scheduled", "placeholder": "Select status",
    },
    {
        "id": "result_type", "label": "Result Type", "type": "select", "col": 4,
        "options": ["Yet to Play", "Runs", "Wickets", "Super Over", "Tie", "Draw",
                    "No Result", "Abandoned"],
        "default": "Yet to Play", "placeholder": "Select result",
    },
    {
        "type": "section",
        "title": "Toss & Match Outcome",
        "subtitle": "Leave unset before the toss; Winner is required only for decisive Completed results (Runs / Wickets / Super Over)",
    },
    {
        "id": "toss_winner", "label": "Toss Winner", "type": "select", "col": 4,
        "options": queries.fetch_teams, "placeholder": "Optional — after toss",
        "clearable": True,
    },
    {
        "id": "toss_decision", "label": "Toss Decision", "type": "select",
        "col": 4, "options": ["Bat", "Bowl"],
        "placeholder": "Select after toss winner",
        "clearable": True,
        "disabled": True,
        "help": "Disabled until a Toss Winner is selected; stored as NULL pre-toss",
    },
    {
        "id": "winner_team", "label": "Winner", "type": "select", "col": 4,
        "options": queries.fetch_teams, "placeholder": "Required only for decisive Completed matches",
        "clearable": True,
    },
    {
        "id": "notes", "label": "Notes / Result Summary", "type": "textarea",
        "maxlength": 500, "col": 12,
        "placeholder": "Weather, reserve day, match result summary or other remarks...",
    },
]

CHECKS = [
    {
        "type": "not_equal", "fields": ["team_1", "team_2"],
        "message": "Team 1 and Team 2 must be different teams.",
    },
]

FORMS = [
    {"key": "matches", "record": "Match",
     "title": "Add / Edit Match", "fields": FIELDS,
     "checks": CHECKS},
]

layout = html.Div(
    [
        page_header(
            "Match Scheduling",
            "Schedule and edit matches, record toss details, and manage match outcomes", "calendar",
            badge="Input Module",
        ),
        info_banner(
            "Toss and result fields stay unset until decided. A Winner is required only for decisive "
            "Completed matches (Runs, Wickets, or Super Over) — Ties, Draws, No Result, and Abandoned matches do not require a winner."
        ),
        html.Div(id="matches-season-hint", className="mb-2"),
        build_form(
            "matches", "Add / Edit Match",
            "Fixture, approved teams, toss and structured outcome", FIELDS, "calendar",
        ),
        page_footer(),
    ],
    className="page-inner",
)
