"""Coach input module - add coaches and team support staff."""

from dash import html

from components.form_components import build_form, page_header, page_footer
from database import queries

PAGE_KEY = "coaches"

FIELDS = [
    {
        "type": "section",
        "title": "Staff Profile",
        "subtitle": "Name, coaching role and team assignment",
    },
    {
        "id": "full_name", "label": "Full Name", "type": "text",
        "required": True, "name_only": True, "maxlength": 100, "col": 6,
        "placeholder": "e.g. Jason Gillespie",
    },
    {
        "id": "coach_role", "label": "Coaching Role", "type": "select",
        "required": True, "col": 6,
        "options": ["Head Coach", "Batting Coach", "Bowling Coach",
                    "Fielding Coach", "Physiotherapist", "Analyst"],
        "placeholder": "Select role",
    },
    {
        "id": "team", "label": "Team", "type": "select",
        "required": True, "col": 6,
        "options": queries.fetch_teams, "placeholder": "Select team",
    },
    {
        "id": "country", "label": "Country", "type": "select", "col": 6,
        "options": queries.fetch_countries,
        "placeholder": "Select nationality",
    },
    {
        "type": "section",
        "title": "Background & Contact",
        "subtitle": "Experience, contact information and active status",
    },
    {
        "id": "date_of_birth", "label": "Date of Birth", "type": "date",
        "required": True, "no_future_date": True, "col": 6,
    },
    {
        "id": "experience_years", "label": "Experience (years)", "type": "number",
        "required": True, "integer_only": True, "col": 6, "min": 0, "max": 50, "placeholder": "e.g. 12",
    },
    {
        "id": "email", "label": "Email", "type": "email", "required": True,
        "maxlength": 254, "col": 6, "placeholder": "name@example.com",
    },
    {
        "id": "phone", "label": "Phone", "type": "text", "required": True,
        "phone": True, "maxlength": 30, "col": 6, "placeholder": "+92 300 1234567",
    },
    {
        "id": "status", "label": "Status", "type": "radio", "col": 6,
        "options": ["Active", "Inactive"], "default": "Active",
    },
]

FORMS = [
    {"key": "coaches", "record": "Coach",
     "title": "Add New Coach", "fields": FIELDS},
]

layout = html.Div(
    [
        page_header(
            "Coaching Staff", "Add coaches and team support staff",
            "megaphone", badge="Input Module",
        ),
        build_form(
            "coaches", "Add New Coach",
            "Staff member details and team assignment", FIELDS, "megaphone",
        ),
        page_footer(),
    ],
    className="page-inner",
)
