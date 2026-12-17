"""Team input module - team profiles and season team registrations (tabs)."""

import datetime

from dash import html
import dash_bootstrap_components as dbc

from components.form_components import build_form, page_header, info_banner, page_footer
from database import queries

PAGE_KEY = "teams"

FIELDS = [
    {
        "type": "section",
        "title": "Team Identity",
        "subtitle": "Official name, category, city and founding year",
    },
    {
        "id": "team_name", "label": "Team Name", "type": "text",
        "required": True, "entity_name": True, "maxlength": 100, "col": 6,
        "placeholder": "e.g. Karachi Kings",
    },
    {
        "id": "category", "label": "Category", "type": "select",
        "required": True, "col": 3,
        "options": ["Senior", "Under-19", "Under-16", "Women", "Club"],
        "default": "Senior", "placeholder": "Select category",
    },
    {
        "id": "founded_year", "label": "Founded Year", "type": "number",
        "col": 3, "min": 1901, "max": datetime.date.today().year,
        "no_future_year": True, "integer_only": True, "placeholder": "e.g. 2015",
    },
    {
        "type": "section",
        "title": "Home Base & Status",
        "subtitle": "City, home venue and active status",
    },
    {
        "id": "city", "label": "City", "type": "text",
        "name_only": True, "maxlength": 60, "col": 6,
        "placeholder": "e.g. Lahore",
    },
    {
        "id": "home_venue", "label": "Home Venue", "type": "select", "col": 6,
        "options": queries.fetch_venues,
        "placeholder": "Select home venue (optional)",
    },
    {
        "id": "status", "label": "Status", "type": "radio", "col": 6,
        "options": ["Active", "Inactive"], "default": "Active",
    },
    {
        "id": "description", "label": "Description", "type": "textarea",
        "maxlength": 500, "col": 12,
        "placeholder": "Team colours, owner, home city notes...",
    },
]

REGISTRATION_FIELDS = [
    {
        "type": "section",
        "title": "Season Registration",
        "subtitle": "Register and approve a team for a tournament season (required before scheduling matches)",
    },
    {
        "id": "season", "label": "Season", "type": "select", "required": True,
        "col": 6, "options": queries.fetch_seasons,
        "placeholder": "Select season",
    },
    {
        "id": "team", "label": "Team", "type": "select", "required": True,
        "col": 6, "options": queries.fetch_teams,
        "placeholder": "Select active team",
    },
    {
        "id": "registered_on", "label": "Registration Date", "type": "date",
        "required": True, "col": 4,
    },
    {
        "id": "status", "label": "Registration Status", "type": "select",
        "required": True, "col": 4,
        "options": ["Approved", "Pending", "Rejected", "Withdrawn"],
        "default": "Approved",
    },
    {
        "id": "group_name", "label": "Group Name", "type": "text",
        "entity_name": True, "maxlength": 30, "col": 4,
        "placeholder": "e.g. Group A (optional)",
    },
]

FORMS = [
    {"key": "teams", "record": "Team",
     "title": "Add New Team", "fields": FIELDS},
    {"key": "team-registrations", "record": "Team Registration",
     "title": "Register Team for Season", "fields": REGISTRATION_FIELDS},
]

layout = html.Div(
    [
        page_header(
            "Team Management", "Manage teams and season registrations",
            "flag", badge="Input Module",
        ),
        info_banner(
            "Teams must have an Approved season registration before they can be "
            "scheduled in matches for that season."
        ),
        dbc.Tabs(
            [
                dbc.Tab(
                    build_form(
                        "teams", "Add New Team",
                        "Squad identity, category, home city and status", FIELDS, "flag",
                    ),
                    label="Team Profile", tab_id="tab-teams-profile",
                ),
                dbc.Tab(
                    build_form(
                        "team-registrations", "Register Team for Season",
                        "Approve team entry and group assignment for a season",
                        REGISTRATION_FIELDS, "check",
                    ),
                    label="Season Registration", tab_id="tab-teams-registration",
                ),
            ],
            active_tab="tab-teams-profile",
            className="form-tabs",
        ),
        page_footer(),
    ],
    className="page-inner",
)
