"""Player contract input module - record player-team contracts."""

from dash import html

from components.form_components import build_form, page_header, page_footer
from database import queries

PAGE_KEY = "contracts"

FIELDS = [
    {
        "type": "section",
        "title": "Contract Parties",
        "subtitle": "Select the contracted player, team and agreement type",
    },
    {
        "id": "player", "label": "Player", "type": "select", "required": True,
        "col": 6, "options": queries.fetch_players,
        "placeholder": "Select player",
    },
    {
        "id": "team", "label": "Team", "type": "select", "required": True,
        "col": 6, "options": queries.fetch_teams,
        "placeholder": "Select team",
    },
    {
        "id": "contract_type", "label": "Contract Type", "type": "select",
        "required": True, "col": 6,
        "options": ["Permanent", "Seasonal", "Loan", "Draft"],
        "placeholder": "Select contract type",
    },
    {
        "id": "status", "label": "Status", "type": "radio", "col": 6,
        "options": ["Active", "Expired", "Terminated"], "default": "Active",
    },
    {
        "type": "section",
        "title": "Term & Valuation",
        "subtitle": "Contract validity dates and agreed compensation",
    },
    {
        "id": "jersey_number", "label": "Jersey Number", "type": "number",
        "col": 4, "min": 1, "max": 99, "integer_only": True, "placeholder": "e.g. 7 (1-99)",
        "help": "Optional unique squad jersey number during contract period",
    },
    {
        "id": "start_date", "label": "Start Date", "type": "date",
        "required": True, "col": 4,
    },
    {
        "id": "end_date", "label": "End Date (Optional)", "type": "date",
        "col": 4, "help": "Leave blank for ongoing open-ended contracts",
    },
    {
        "id": "contract_value", "label": "Contract Value", "type": "number",
        "col": 6, "min": 0, "placeholder": "e.g. 2500000",
        "help": "Total contract amount (PKR)",
    },
]

CHECKS = [
    {"type": "date_order", "start": "start_date", "end": "end_date"},
]

FORMS = [
    {"key": "contracts", "record": "Contract",
     "title": "Add New Contract", "fields": FIELDS,
     "checks": CHECKS},
]

layout = html.Div(
    [
        page_header(
            "Player Contracts", "Record contracts between players and teams",
            "file-text", badge="Input Module",
        ),
        build_form(
            "contracts", "Add New Contract",
            "Link a player to a team under agreed terms", FIELDS, "file-text",
        ),
        page_footer(),
    ],
    className="page-inner",
)
