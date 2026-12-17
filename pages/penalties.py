"""Penalties input module - fines, run penalties, suspensions and disciplinary actions.

Fixes:
- Item 13 & 14: Removed browser step=1000 / HTML min blocking so any valid fine (e.g. 500, 5000, 50000)
  is accepted and negative/zero/missing values return exact distinct validation messages.
- Item 15: Duplicate incident prevention + full Edit mode via Records Browser.
- Item 23 & 25: Context-aware Match -> Team -> Lineup Player filtering, status & suspension persistence.
"""

from dash import html

from components.form_components import build_form, page_header, info_banner, page_footer
from database import queries

PAGE_KEY = "penalties"

FIELDS = [
    {
        "type": "section",
        "title": "Disciplinary Subject",
        "subtitle": "Select Match first to filter participating teams and eligible lineup players",
    },
    {
        "id": "match", "label": "Match", "type": "select", "required": True,
        "col": 6, "options": queries.fetch_matches,
        "placeholder": "Select match",
    },
    {
        "id": "penalty_type", "label": "Penalty Type", "type": "select",
        "required": True, "col": 6,
        "options": ["Warning", "Fine", "Run Penalty", "Suspension", "Ban"],
        "default": "Warning", "placeholder": "Select penalty type",
    },
    {
        "id": "team", "label": "Team (Derived / Filter)", "type": "select", "col": 6,
        "options": queries.fetch_teams, "placeholder": "Select participating team (optional)",
        "clearable": True,
    },
    {
        "id": "player", "label": "Player", "type": "select", "required": True,
        "col": 6, "options": queries.fetch_players,
        "placeholder": "Select player from match lineup",
    },
    {
        "type": "section",
        "title": "Sanction Details",
        "subtitle": "Date, resolution status, fine/run/suspension terms and incident notes",
    },
    {
        "id": "penalty_date", "label": "Penalty Date", "type": "date",
        "required": True, "col": 6,
    },
    {
        "id": "status", "label": "Status", "type": "select", "col": 6,
        "options": ["Pending", "Served", "Appealed", "Waived"],
        "default": "Pending", "placeholder": "Select status",
    },
    {
        "id": "fine_amount", "label": "Fine Amount", "type": "number",
        "col": 4, "placeholder": "e.g. 500, 5000, or 50000",
        "help": "Required (> 0) for Fine penalties only; any positive amount is allowed",
        "wrap_id": "penalties-fine-wrap", "hidden": True,
    },
    {
        "id": "currency", "label": "Currency", "type": "select",
        "col": 2, "options": ["PKR", "USD", "GBP", "EUR"],
        "default": "PKR", "clearable": False,
        "wrap_id": "penalties-currency-wrap", "hidden": True,
    },
    {
        "id": "runs_penalized", "label": "Runs Penalized",
        "type": "number", "col": 3, "min": 1, "max": 255, "integer_only": True,
        "placeholder": "e.g. 5",
        "help": "Required (> 0) for Run Penalty only",
        "wrap_id": "penalties-runs-wrap", "hidden": True,
    },
    {
        "id": "run_penalty_innings", "label": "Apply to Innings (Optional)",
        "type": "select", "col": 3, "options": queries.fetch_innings,
        "placeholder": "Select innings to credit runs",
        "help": "Automatically reconciles innings scorecard total",
        "wrap_id": "penalties-run-innings-wrap", "hidden": True,
    },
    {
        "id": "suspension_matches", "label": "Suspension (matches)",
        "type": "number", "col": 4, "min": 1, "max": 20, "integer_only": True,
        "placeholder": "e.g. 2",
        "help": "Number of suspended matches",
        "wrap_id": "penalties-suspension-wrap", "hidden": True,
    },
    {
        "id": "suspension_start_date", "label": "Suspension Start Date",
        "type": "date", "col": 4,
        "help": "Defaults to penalty date if left blank",
        "wrap_id": "penalties-susp-start-wrap", "hidden": True,
    },
    {
        "id": "suspension_end_date", "label": "Suspension End Date",
        "type": "date", "col": 4,
        "help": "Blocks lineup selection until this date",
        "wrap_id": "penalties-susp-end-wrap", "hidden": True,
    },
    {
        "id": "reason", "label": "Reason", "type": "textarea", "required": True,
        "maxlength": 250, "col": 12, "placeholder": "Describe the incident or breach...",
    },
]

FORMS = [
    {"key": "penalties", "record": "Penalty",
     "title": "Add / Edit Penalty", "fields": FIELDS},
]

layout = html.Div(
    [
        page_header(
            "Penalties", "Log and update fines, run penalties, suspensions and disciplinary actions",
            "alert", badge="Input Module",
        ),
        info_banner(
            "Select a Match to filter eligible lineup players and pre-fill the match date. "
            "Fine, run-penalty, and suspension inputs appear automatically based on the penalty type."
        ),
        build_form(
            "penalties", "Add / Edit Penalty",
            "Disciplinary record for a player (with duplicate-incident protection)", FIELDS, "alert",
        ),
        page_footer(),
    ],
    className="page-inner",
)
