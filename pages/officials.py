"""Officials input module - official profiles + match assignments (tabs).

Covers two related records:
- Official Profile  -> officials table
- Match Assignment  -> match_officials junction table
"""

from dash import html

import dash_bootstrap_components as dbc

from components.form_components import build_form, page_header, info_banner, page_footer
from database import queries

PAGE_KEY = "officials"

PROFILE_FIELDS = [
    {
        "type": "section",
        "title": "Official Profile",
        "subtitle": "Identity, panel classification and nationality",
    },
    {
        "id": "full_name", "label": "Full Name", "type": "text",
        "required": True, "name_only": True, "maxlength": 100, "col": 6,
        "placeholder": "e.g. Aleem Dar",
    },
    {
        "id": "official_type", "label": "Official Type", "type": "select",
        "required": True, "col": 6,
        "options": ["Umpire", "Match Referee", "TV Umpire", "Scorer"],
        "placeholder": "Select type",
    },
    {
        "id": "country", "label": "Country", "type": "select", "col": 6,
        "options": queries.fetch_countries,
        "placeholder": "Select country",
    },
    {
        "id": "date_of_birth", "label": "Date of Birth", "type": "date",
        "required": True, "no_future_date": True, "col": 6,
    },
    {
        "id": "experience_years", "label": "Experience (years)", "type": "number",
        "required": True, "integer_only": True, "col": 6, "min": 0, "max": 60,
        "placeholder": "e.g. 10",
    },
    {
        "type": "section",
        "title": "Contact & Status",
        "subtitle": "Email, phone number and panel availability",
    },
    {
        "id": "contact_email", "label": "Email", "type": "email", "required": True,
        "maxlength": 254, "col": 6, "placeholder": "name@example.com",
    },
    {
        "id": "contact_phone", "label": "Phone", "type": "text", "required": True,
        "phone": True, "maxlength": 30, "col": 6, "placeholder": "+92 300 1234567",
    },
    {
        "id": "status", "label": "Status", "type": "radio", "col": 6,
        "options": ["Active", "Inactive"], "default": "Active",
    },
]

ASSIGNMENT_FIELDS = [
    {
        "type": "section",
        "title": "Match Appointment",
        "subtitle": "Assign a registered official to a match duty role",
    },
    {
        "id": "match", "label": "Match", "type": "select", "required": True,
        "col": 6, "options": queries.fetch_matches,
        "placeholder": "Select match",
    },
    {
        "id": "official", "label": "Official", "type": "select",
        "required": True, "col": 6, "options": queries.fetch_officials,
        "placeholder": "Select official",
    },
    {
        "id": "assigned_role", "label": "Assigned Role", "type": "select",
        "required": True, "col": 6,
        "options": ["On-Field Umpire 1", "On-Field Umpire 2", "TV Umpire",
                    "Match Referee", "Scorer"],
        "placeholder": "Select duty role",
    },
]

FORMS = [
    {"key": "officials", "record": "Official",
     "title": "Add New Official",
     "fields": PROFILE_FIELDS},
    {"key": "match-officials", "record": "Official assignment",
     "title": "Assign Official to Match",
     "fields": ASSIGNMENT_FIELDS},
]

layout = html.Div(
    [
        page_header(
            "Match Officials", "Register officials and assign them to matches",
            "shield", badge="Input Module",
        ),
        info_banner(
            "First register the official's profile, then use the Match "
            "Assignment tab to appoint them to a match with a specific duty."
        ),
        dbc.Tabs(
            [
                dbc.Tab(
                    build_form(
                        "officials", "Add New Official",
                        "Personal and contact details", PROFILE_FIELDS,
                        "shield",
                    ),
                    label="Official Profile", tab_id="tab-officials-profile",
                ),
                dbc.Tab(
                    build_form(
                        "match-officials", "Assign Official to Match",
                        "Link an official to a match with a duty role",
                        ASSIGNMENT_FIELDS, "calendar",
                    ),
                    label="Match Assignment", tab_id="tab-officials-assign",
                ),
            ],
            active_tab="tab-officials-profile",
            className="form-tabs",
        ),
        page_footer(),
    ],
    className="page-inner",
)
