"""Data Entry Console home page - role-aware quick access cards and guide."""

from dash import dcc, html

from config import INPUT_PAGES
from components.icons import BLUE, icon
from database.auth import can_access_route

HERO_ART_URL = "/assets/images/hero-cricket.svg"


def build_layout(user=None):
    """Build the Data Entry Console home layout filtered by ``user`` role."""
    role = (user or {}).get("role", "admin")
    quick_cards = []
    for page in INPUT_PAGES:
        if page["key"] == "home":
            continue
        if user is not None and not can_access_route(role, page["path"]):
            continue
        quick_cards.append(
            dcc.Link(
                [
                    html.Div(
                        [
                            html.Span(icon(page["icon"], 18, BLUE), className="quick-icon"),
                            html.Span(page["label"], className="quick-title"),
                        ],
                        className="quick-head",
                    ),
                    html.P(page["desc"], className="quick-desc"),
                    html.Span("Open form", className="quick-open"),
                ],
                href=page["path"],
                className="quick-card",
            )
        )

    steps = [
        ("01", "Set up the competition",
         "Create tournaments, add seasons and register venues."),
        ("02", "Build the squads",
         "Add teams, register players and coaches, record contracts."),
        ("03", "Schedule the action",
         "Create matches, assign officials and build the Playing XI."),
        ("04", "Record the results",
         "Enter scorecards, awards and penalties as the tournament unfolds."),
    ]

    return html.Div(
        [
            html.Div(
                className="hero",
                children=[
                    html.Img(
                        src=HERO_ART_URL,
                        className="hero-art",
                        alt="Cricket stadium illustration",
                    ),
                    html.Span("Data Entry Console", className="hero-kicker"),
                    html.H1("Tournament Record Management"),
                    html.P(
                        "Add and maintain every record of your tournament — "
                        "teams, players, staff, matches, lineups, scorecards, "
                        "awards and penalties — synced directly with MySQL."
                    ),
                ],
            ),
            html.H3("Authorized Input Modules", className="home-section-title"),
            html.P(
                "Open any module below to create new records or browse and edit existing records in MySQL.",
                className="home-section-sub",
            ),
            html.Div(quick_cards, className="quick-grid"),
            html.Div(
                className="steps-card",
                children=[
                    html.H3("Workflow Guide", className="home-section-title"),
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Div(step[0], className="step-num"),
                                    html.Div(step[1], className="step-title"),
                                    html.P(step[2], className="step-text"),
                                ],
                                className="step",
                            )
                            for step in steps
                        ],
                        className="steps-grid",
                    ),
                ],
            ),
        ],
        className="page-inner",
    )
