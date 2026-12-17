"""Tournament input module - add tournaments with format, dates and status."""

from dash import html

from components.form_components import build_form, page_header, page_footer
from database import queries

PAGE_KEY = "tournaments"

FIELDS = [
    {
        "type": "section",
        "title": "Competition Overview",
        "subtitle": "Name, host nation, format and current competition status",
    },
    {
        "id": "tournament_name", "label": "Tournament Name", "type": "text",
        "required": True, "entity_name": True, "maxlength": 100, "col": 6,
        "placeholder": "e.g. National T20 Championship 2026",
    },
    {
        "id": "host_country", "label": "Host Country", "type": "select",
        "required": True, "col": 6, "options": queries.fetch_countries,
        "placeholder": "Select host country",
    },
    {
        "id": "format", "label": "Tournament Format", "type": "select",
        "required": True, "col": 6,
        "options": ["T10", "T20", "ODI", "Test", "Custom"],
        "default": "T20", "placeholder": "Select format",
    },
    {
        "id": "status", "label": "Status", "type": "radio", "col": 6,
        "options": ["Planned", "Ongoing", "Completed", "Cancelled"],
        "default": "Planned",
    },
    {
        "type": "section",
        "title": "Schedule & Notes",
        "subtitle": "Competition window and optional overview",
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
        "id": "description", "label": "Description", "type": "textarea",
        "maxlength": 500, "col": 12,
        "placeholder": "Short description of the competition, participating teams, rules...",
    },
]

CHECKS = [
    {"type": "date_order", "start": "start_date", "end": "end_date"},
]

FORMS = [
    {"key": "tournaments", "record": "Tournament",
     "title": "Add New Tournament", "fields": FIELDS,
     "checks": CHECKS},
]

layout = html.Div(
    [
        page_header(
            "Tournament Management",
            "Create tournaments and set format, dates and status", "trophy",
            badge="Input Module",
        ),
        build_form(
            "tournaments", "Add New Tournament",
            "Core details of the competition", FIELDS, "trophy",
        ),
        page_footer(),
    ],
    className="page-inner",
)
