"""Season input module - add seasons under a tournament calendar."""

from dash import html

from components.form_components import build_form, page_header, page_footer
from database import queries

PAGE_KEY = "seasons"

FIELDS = [
    {
        "type": "section",
        "title": "Season Identity",
        "subtitle": "Link the season to an existing tournament",
    },
    {
        "id": "tournament", "label": "Tournament", "type": "select",
        "required": True, "col": 6, "options": queries.fetch_tournaments,
        "placeholder": "Select tournament",
    },
    {
        "id": "season_name", "label": "Season Name", "type": "text",
        "required": True, "entity_name": True, "maxlength": 20, "col": 6,
        "placeholder": "e.g. 2026 Season",
    },
    {
        "type": "section",
        "title": "Calendar & Status",
        "subtitle": "Season dates and current stage",
    },
    {
        "id": "start_date", "label": "Start Date", "type": "date",
        "required": True, "col": 6,
    },
    {
        "id": "end_date", "label": "End Date", "type": "date",
        "required": True, "col": 6,
    },
    {
        "id": "status", "label": "Status", "type": "radio", "col": 6,
        "options": ["Upcoming", "Ongoing", "Completed"], "default": "Upcoming",
    },
]

CHECKS = [
    {"type": "date_order", "start": "start_date", "end": "end_date"},
]

FORMS = [
    {"key": "seasons", "record": "Season",
     "title": "Add New Season", "fields": FIELDS,
     "checks": CHECKS},
]

layout = html.Div(
    [
        page_header(
            "Season Management",
            "Add seasons under a tournament calendar", "repeat",
            badge="Input Module",
        ),
        build_form(
            "seasons", "Add New Season",
            "Group matches into a season of the selected tournament",
            FIELDS, "repeat",
        ),
        page_footer(),
    ],
    className="page-inner",
)
