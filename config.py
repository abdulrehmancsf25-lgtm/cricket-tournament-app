"""Central application configuration.

Single source of truth for app metadata, streamlined navigation registry
(8 Analytics screens + 15 Data Entry screens), route aliases, and RBAC roles.
"""

APP_NAME = "Cricket Hub"
APP_TITLE = "Cricket Tournament Management & Analytics"
VERSION = "2.1.0"

# Data-Entry Input Modules
INPUT_PAGES = [
    {
        "key": "home", "path": "/home", "label": "Data Entry Home",
        "group": "Overview", "section": "input", "icon": "home",
        "title": "Data Entry Console",
        "desc": "Quick access to all tournament input forms",
        "roles": {"admin", "organiser", "official"},
    },
    {
        "key": "tournaments", "path": "/tournaments", "label": "Tournaments",
        "group": "Competition Setup", "section": "input", "icon": "trophy",
        "title": "Tournament Management",
        "desc": "Create tournaments and set format, dates, and status",
        "roles": {"admin", "organiser"},
    },
    {
        "key": "seasons", "path": "/seasons", "label": "Seasons",
        "group": "Competition Setup", "section": "input", "icon": "repeat",
        "title": "Season Management",
        "desc": "Add seasons under a tournament calendar",
        "roles": {"admin", "organiser"},
    },
    {
        "key": "venues", "path": "/venues", "label": "Venues",
        "group": "Competition Setup", "section": "input", "icon": "map-pin",
        "title": "Venue Management",
        "desc": "Register stadiums and ground details",
        "roles": {"admin", "organiser"},
    },
    {
        "key": "teams", "path": "/teams", "label": "Teams",
        "group": "Teams & Players", "section": "input", "icon": "flag",
        "title": "Team Management",
        "desc": "Add teams with home venues and squad basics",
        "roles": {"admin", "organiser"},
    },
    {
        "key": "players", "path": "/players", "label": "Players",
        "group": "Teams & Players", "section": "input", "icon": "user",
        "title": "Player Registration",
        "desc": "Register players with roles and playing styles",
        "roles": {"admin", "organiser"},
    },
    {
        "key": "coaches", "path": "/coaches", "label": "Coaches",
        "group": "Teams & Players", "section": "input", "icon": "megaphone",
        "title": "Coaching Staff",
        "desc": "Add coaches and team support staff",
        "roles": {"admin", "organiser"},
    },
    {
        "key": "contracts", "path": "/contracts", "label": "Player Contracts",
        "group": "Teams & Players", "section": "input", "icon": "file-text",
        "title": "Player Contracts",
        "desc": "Record contracts between players and teams",
        "roles": {"admin", "organiser"},
    },
    {
        "key": "matches", "path": "/matches", "label": "Matches",
        "group": "Match Day", "section": "input", "icon": "calendar",
        "title": "Match Scheduling",
        "desc": "Schedule matches and capture toss and result details",
        "roles": {"admin", "organiser", "official"},
    },
    {
        "key": "officials", "path": "/officials", "label": "Officials",
        "group": "Match Day", "section": "input", "icon": "shield",
        "title": "Match Officials",
        "desc": "Register officials and assign them to matches",
        "roles": {"admin", "organiser"},
    },
    {
        "key": "lineups", "path": "/lineups", "label": "Playing XI",
        "group": "Match Day", "section": "input", "icon": "list",
        "title": "Playing XI & Lineups",
        "desc": "Build match lineups player by player",
        "roles": {"admin", "organiser", "official"},
    },
    {
        "key": "scorecards", "path": "/scorecards", "label": "Scorecards",
        "group": "Match Day", "section": "input", "icon": "clipboard",
        "title": "Scorecard Entry",
        "desc": "Record innings, live balls, batting and bowling figures",
        "roles": {"admin", "organiser", "official"},
    },
    {
        "key": "awards", "path": "/awards", "label": "Awards",
        "group": "Records & Admin", "section": "input", "icon": "medal",
        "title": "Awards",
        "desc": "Record match and series awards",
        "roles": {"admin", "organiser"},
    },
    {
        "key": "penalties", "path": "/penalties", "label": "Penalties",
        "group": "Records & Admin", "section": "input", "icon": "alert",
        "title": "Penalties",
        "desc": "Log fines, suspensions, and disciplinary actions",
        "roles": {"admin", "official"},
    },
    {
        "key": "users", "path": "/users", "label": "Users & Roles",
        "group": "Records & Admin", "section": "input", "icon": "users",
        "title": "Users & Roles",
        "desc": "Manage system users and access roles",
        "roles": {"admin"},
    },
]

# Streamlined Analytics Modules (100 Curated Reports across 7 clear categories + Dashboard)
ANALYTICS_PAGES = [
    {
        "key": "analytics_overview", "path": "/", "label": "Dashboard",
        "group": "Analytics", "section": "analytics", "icon": "bar-chart",
        "title": "Dashboard Overview",
        "desc": "Live tournament KPIs, top performers, standings, and fixtures",
        "roles": {"admin", "organiser", "official", "viewer"},
    },
    {
        "key": "analytics_batting", "path": "/analytics/batting", "label": "Batting",
        "group": "Analytics", "section": "analytics", "icon": "trending-up",
        "title": "Batting Analytics",
        "desc": "Run scorers, strike rates, averages, milestones, form, and partnerships",
        "roles": {"admin", "organiser", "official", "viewer"},
    },
    {
        "key": "analytics_bowling", "path": "/analytics/bowling", "label": "Bowling",
        "group": "Analytics", "section": "analytics", "icon": "target",
        "title": "Bowling Analytics",
        "desc": "Wicket takers, economy rates, spells, dot balls, phases, and spin vs pace",
        "roles": {"admin", "organiser", "official", "viewer"},
    },
    {
        "key": "analytics_fielding", "path": "/analytics/fielding", "label": "Fielding & Wickets",
        "group": "Analytics", "section": "analytics", "icon": "activity",
        "title": "Fielding & Wickets",
        "desc": "Catches, stumpings, run-outs, wicket-keepers, and how wickets fall",
        "roles": {"admin", "organiser", "official", "viewer"},
    },
    {
        "key": "analytics_teams", "path": "/analytics/teams", "label": "Teams & Standings",
        "group": "Analytics", "section": "analytics", "icon": "flag",
        "title": "Teams & Standings",
        "desc": "Points table, win rates, head-to-head, home vs away, chasing, and net run rate",
        "roles": {"admin", "organiser", "official", "viewer"},
    },
    {
        "key": "analytics_matches", "path": "/analytics/matches", "label": "Matches & Venues",
        "group": "Analytics", "section": "analytics", "icon": "calendar",
        "title": "Matches & Venues",
        "desc": "Fixtures, scorecards, over-by-over breakdown, pitch scoring, and super overs",
        "roles": {"admin", "organiser", "official", "viewer"},
    },
    {
        "key": "analytics_tournaments", "path": "/analytics/tournaments", "label": "Tournaments & Squads",
        "group": "Analytics", "section": "analytics", "icon": "trophy",
        "title": "Tournaments & Squads",
        "desc": "Competition summaries, squad rosters, payroll, coaches, officials, awards, and penalties",
        "roles": {"admin", "organiser", "official", "viewer"},
    },
    {
        "key": "analytics_advanced", "path": "/analytics/advanced", "label": "Advanced Insights",
        "group": "Analytics", "section": "analytics", "icon": "sliders",
        "title": "Advanced Insights",
        "desc": "MVP rankings, all-rounders, batter vs bowler duels, value-for-money, and data checks",
        "roles": {"admin", "organiser", "official", "viewer"},
    },
    {
        "key": "analytics_sql", "path": "/analytics/sql", "label": "General SQL Console",
        "group": "General (Admin)", "section": "analytics", "icon": "database",
        "title": "General SQL Query Console",
        "desc": "Run custom read-only SQL queries directly against the database and view the schema PDF",
        "roles": {"admin"},
    },
]

# Backward-compatible aliases so legacy links still land on the right consolidated page
LEGACY_ANALYTICS_ALIASES = {
    "/analytics": "/",
    "/analytics/seasons": "/analytics/tournaments",
    "/analytics/standings": "/analytics/teams",
    "/analytics/players": "/analytics/tournaments",
    "/analytics/venues": "/analytics/matches",
    "/analytics/toss": "/analytics/teams",
    "/analytics/wickets": "/analytics/fielding",
    "/analytics/awards": "/analytics/tournaments",
    "/analytics/officials": "/analytics/tournaments",
    "/analytics/reports": "/analytics/advanced",
}

PAGES = ANALYTICS_PAGES + INPUT_PAGES
PAGE_BY_PATH = {p["path"]: p for p in PAGES}
PAGE_BY_KEY = {p["key"]: p for p in PAGES}
