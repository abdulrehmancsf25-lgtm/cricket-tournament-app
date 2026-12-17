"""Venue input module - register stadiums and ground details."""

from dash import html

from components.form_components import build_form, page_header, page_footer
from database import queries

PAGE_KEY = "venues"

FIELDS = [
    {
        "type": "section",
        "title": "Stadium Location",
        "subtitle": "Ground name, city and country",
    },
    {
        "id": "venue_name", "label": "Venue Name", "type": "text",
        "required": True, "entity_name": True, "maxlength": 100, "col": 6,
        "placeholder": "e.g. National Stadium",
    },
    {
        "id": "city", "label": "City", "type": "text", "required": True,
        "name_only": True, "maxlength": 60, "col": 6, "placeholder": "e.g. Karachi",
    },
    {
        "id": "country", "label": "Country", "type": "select", "required": True,
        "col": 6, "options": queries.fetch_countries,
        "placeholder": "Select country",
    },
    {
        "id": "status", "label": "Status", "type": "radio", "col": 6,
        "options": ["Active", "Inactive"], "default": "Active",
    },
    {
        "type": "section",
        "title": "Ground Specifications",
        "subtitle": "Seating capacity, pitch profile and additional notes",
    },
    {
        "id": "capacity", "label": "Capacity", "type": "number", "col": 6,
        "min": 100, "max": 150000, "integer_only": True,
        "placeholder": "e.g. 34228", "help": "Seating capacity of the ground",
    },
    {
        "id": "pitch_type", "label": "Pitch Type", "type": "select", "col": 6,
        "options": ["Balanced", "Batting Friendly", "Bowling Friendly",
                    "Green Top", "Dusty"],
        "placeholder": "Select pitch type",
    },
    {
        "id": "description", "label": "Description", "type": "textarea",
        "maxlength": 500, "col": 12,
        "placeholder": "Notable details about the ground, ends, floodlights...",
    },
]

FORMS = [
    {"key": "venues", "record": "Venue",
     "title": "Add New Venue", "fields": FIELDS},
]

layout = html.Div(
    [
        page_header(
            "Venue Management", "Register stadiums and ground details",
            "map-pin", badge="Input Module",
        ),
        build_form(
            "venues", "Add New Venue",
            "Stadium details used when scheduling matches", FIELDS, "map-pin",
        ),
        page_footer(),
    ],
    className="page-inner",
)
