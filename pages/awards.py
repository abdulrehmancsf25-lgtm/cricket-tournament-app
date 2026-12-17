"""Awards input module - record match and series awards."""

from dash import html

from components.form_components import build_form, page_header, page_footer
from database import queries

PAGE_KEY = "awards"

FIELDS = [
    {
        "type": "section",
        "title": "Award Recipient",
        "subtitle": "Award category, winning player and associated team",
    },
    {
        "id": "award_type", "label": "Award Type", "type": "select",
        "required": True, "col": 6,
        "options": [
            "Player of the Match", "Man of the Match",
            "Player of the Series", "Man of the Series",
            "Best Batsman", "Best Bowler", "Best Fielder",
            "Emerging Player", "Fair Play Award",
            "Tournament Champions", "Runners-Up",
        ],
        "placeholder": "Select award type",
    },
    {
        "id": "player", "label": "Player (or leave empty for Team Award)", "type": "select",
        "col": 6, "options": queries.fetch_players,
        "placeholder": "Select player (for individual awards)",
    },
    {
        "id": "team", "label": "Team (or leave empty for Player Award)", "type": "select", "col": 6,
        "options": queries.fetch_teams, "placeholder": "Select team (for team awards)",
    },
    {
        "id": "award_date", "label": "Award Date", "type": "date",
        "required": True, "col": 6,
    },
    {
        "type": "section",
        "title": "Competition Context",
        "subtitle": "Associate with a season (award date must fall within the season)",
    },
    {
        "id": "match", "label": "Match", "type": "select", "col": 6,
        "options": queries.fetch_matches,
        "placeholder": "Select match (optional reference)",
    },
    {
        "id": "season", "label": "Season", "type": "select", "required": True,
        "col": 6, "options": queries.fetch_seasons,
        "placeholder": "Select season",
    },
    {
        "id": "description", "label": "Description", "type": "textarea",
        "maxlength": 500, "col": 12,
        "placeholder": "e.g. Awarded for an outstanding all-round performance",
    },
]

FORMS = [
    {"key": "awards", "record": "Award",
     "title": "Add New Award", "fields": FIELDS},
]

layout = html.Div(
    [
        page_header(
            "Awards", "Record match and series awards", "medal",
            badge="Input Module",
        ),
        build_form(
            "awards", "Add New Award",
            "Recognition given to a player for a match or season",
            FIELDS, "medal",
        ),
        page_footer(),
    ],
    className="page-inner",
)
