"""Curated Analytical SQL Query Catalog - Part 1 (50 Queries).

Covers:
- Batting (16 queries)
- Bowling (16 queries)
- Fielding & Wickets (10 queries)
- Teams & Standings - Part 1 (8 queries)

Every match/performance query supports optional cascading filtering by
Tournament -> Season -> Match (empty = Overall across all competitions).
"""

PUBLIC_ROLES = {"admin", "organiser", "official", "viewer"}
MANAGEMENT_ROLES = {"admin", "organiser"}
OFFICIAL_ROLES = {"admin", "organiser", "official"}
ADMIN_ONLY = {"admin"}

# Reusable hierarchical filter presets
F_TOURNAMENT = {
    "name": "tournament_id", "label": "Tournament", "type": "select",
    "options_key": "tournaments", "placeholder": "All Tournaments",
}
F_SEASON = {
    "name": "season_id", "label": "Season", "type": "select",
    "options_key": "seasons", "placeholder": "All Seasons",
}
F_MATCH = {
    "name": "match_id", "label": "Match", "type": "select",
    "options_key": "matches", "placeholder": "All Matches",
}
F_INNINGS = {
    "name": "innings_id", "label": "Innings", "type": "select",
    "options_key": "innings", "placeholder": "All Innings",
}
F_TEAM = {
    "name": "team_id", "label": "Team", "type": "select",
    "options_key": "all_teams", "placeholder": "All Teams",
}
F_OPPONENT = {
    "name": "opponent_id", "label": "Opponent Team", "type": "select",
    "options_key": "all_teams", "placeholder": "All Opponents",
}
F_PLAYER = {
    "name": "player_id", "label": "Player", "type": "select",
    "options_key": "players", "placeholder": "All Players",
}
F_VENUE = {
    "name": "venue_id", "label": "Venue", "type": "select",
    "options_key": "venues", "placeholder": "All Venues",
}
F_LIMIT = {
    "name": "limit", "label": "Show Top", "type": "select",
    "options_key": "limits", "default": 10,
}

SCOPE_TSM = [F_TOURNAMENT, F_SEASON, F_MATCH]
SCOPE_TS = [F_TOURNAMENT, F_SEASON]

QUERIES_PART_1 = [
    # =========================================================================
    # BATTING ANALYTICS (16 Queries)
    # =========================================================================
    {
        "id": "bat_top_scorers",
        "title": "Top Run Scorers",
        "category": "Batting",
        "page_key": "analytics_batting",
        "description": "Leading run scorers ranked by total runs across all matches, or filtered by tournament, season, or match.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_MATCH, F_LIMIT],
        "viz": {"type": "hbar", "x": "total_runs", "y": "full_name", "title": "Top Run Scorers"},
        "sql": """
SELECT
    p.full_name,
    COUNT(*) AS innings,
    SUM(pa.runs_scored) AS total_runs,
    SUM(pa.balls_faced) AS balls_faced,
    ROUND(100.0 * SUM(pa.runs_scored) / NULLIF(SUM(pa.balls_faced), 0), 1) AS strike_rate,
    SUM(pa.fours) AS fours,
    SUM(pa.sixes) AS sixes
FROM Tournaments t
JOIN Seasons s            ON s.tournament_id = t.tournament_id
JOIN Matches m            ON m.season_id = s.season_id
JOIN Lineups l            ON l.match_id = m.match_id
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
JOIN Players p            ON p.player_id = l.player_id
WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY p.player_id, p.full_name
ORDER BY total_runs DESC, p.full_name ASC
LIMIT %(limit)s;
""",
    },
    {
        "id": "bat_highest_scores",
        "title": "Highest Individual Scores",
        "category": "Batting",
        "page_key": "analytics_batting",
        "description": "Biggest single-innings batting scores with team, balls faced, and boundaries.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_MATCH, F_LIMIT],
        "viz": {"type": "hbar", "x": "runs_scored", "y": "full_name", "title": "Highest Individual Scores"},
        "sql": """
SELECT
    p.full_name,
    tm.team_name,
    DATE(m.match_date) AS match_date,
    pa.runs_scored,
    pa.balls_faced,
    ROUND(100.0 * pa.runs_scored / NULLIF(pa.balls_faced, 0), 1) AS strike_rate,
    pa.fours,
    pa.sixes
FROM Tournaments t
JOIN Seasons s            ON s.tournament_id = t.tournament_id
JOIN Matches m            ON m.season_id = s.season_id
JOIN Lineups l            ON l.match_id = m.match_id
JOIN Teams tm             ON tm.team_id = l.team_id
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
JOIN Players p            ON p.player_id = l.player_id
WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
ORDER BY pa.runs_scored DESC, pa.balls_faced ASC
LIMIT %(limit)s;
""",
    },
    {
        "id": "bat_most_sixes",
        "title": "Most Sixes",
        "category": "Batting",
        "page_key": "analytics_batting",
        "description": "Power hitters ranked by total sixes hit.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_MATCH, F_LIMIT],
        "viz": {"type": "hbar", "x": "sixes", "y": "full_name", "title": "Most Sixes"},
        "sql": """
SELECT
    p.full_name,
    SUM(pa.sixes) AS sixes,
    SUM(pa.fours) AS fours,
    SUM(pa.runs_scored) AS total_runs,
    COUNT(*) AS innings
FROM Tournaments t
JOIN Seasons s            ON s.tournament_id = t.tournament_id
JOIN Matches m            ON m.season_id = s.season_id
JOIN Lineups l            ON l.match_id = m.match_id
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
JOIN Players p            ON p.player_id = l.player_id
WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY p.player_id, p.full_name
ORDER BY sixes DESC, total_runs DESC
LIMIT %(limit)s;
""",
    },
    {
        "id": "bat_most_fours",
        "title": "Most Fours",
        "category": "Batting",
        "page_key": "analytics_batting",
        "description": "Batters ranked by the highest number of fours struck.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_MATCH, F_LIMIT],
        "viz": {"type": "hbar", "x": "fours", "y": "full_name", "title": "Most Fours"},
        "sql": """
SELECT
    p.full_name,
    SUM(pa.fours) AS fours,
    SUM(pa.sixes) AS sixes,
    SUM(pa.runs_scored) AS total_runs,
    COUNT(*) AS innings
FROM Tournaments t
JOIN Seasons s            ON s.tournament_id = t.tournament_id
JOIN Matches m            ON m.season_id = s.season_id
JOIN Lineups l            ON l.match_id = m.match_id
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
JOIN Players p            ON p.player_id = l.player_id
WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY p.player_id, p.full_name
ORDER BY fours DESC, total_runs DESC
LIMIT %(limit)s;
""",
    },
    {
        "id": "bat_player_log",
        "title": "Player Match-by-Match Batting Log",
        "category": "Batting",
        "page_key": "analytics_batting",
        "description": "Game-by-game batting scores with opponent and boundaries. Pick a player to focus on one batter.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_MATCH, F_PLAYER],
        "viz": {"type": "bar", "x": "match_label", "y": "runs_scored", "title": "Runs Scored by Match"},
        "sql": """
SELECT
    p.full_name,
    DATE(m.match_date) AS match_day,
    CONCAT(p.full_name, ' vs ',
           CASE WHEN m.home_team_id = l.team_id THEN away.team_name ELSE home.team_name END) AS match_label,
    CASE WHEN m.home_team_id = l.team_id THEN away.team_name ELSE home.team_name END AS opponent,
    pa.runs_scored,
    pa.balls_faced,
    pa.fours,
    pa.sixes
FROM Tournaments t
JOIN Seasons s            ON s.tournament_id = t.tournament_id
JOIN Matches m            ON m.season_id = s.season_id
JOIN Teams home           ON home.team_id = m.home_team_id
JOIN Teams away           ON away.team_id = m.away_team_id
JOIN Lineups l            ON l.match_id = m.match_id
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
JOIN Players p            ON p.player_id = l.player_id
WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
  AND (%(player_id)s IS NULL OR p.player_id = %(player_id)s)
ORDER BY m.match_date DESC, pa.runs_scored DESC;
""",
    },
    {
        "id": "bat_strike_rate",
        "title": "Best Batting Strike Rates",
        "category": "Batting",
        "page_key": "analytics_batting",
        "description": "Fastest scoring batters ranked by runs per 100 balls faced.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [
            F_TOURNAMENT, F_SEASON, F_MATCH,
            {"name": "min_balls", "label": "Min Balls Faced", "type": "select", "options_key": "min_balls_opts", "default": 1},
        ],
        "viz": {"type": "scatter", "x": "balls_faced", "y": "strike_rate", "size": "runs", "text": "full_name", "title": "Strike Rate vs Balls Faced"},
        "sql": """
SELECT
    p.full_name,
    SUM(pa.runs_scored) AS runs,
    SUM(pa.balls_faced) AS balls_faced,
    ROUND(100.0 * SUM(pa.runs_scored) / NULLIF(SUM(pa.balls_faced), 0), 1) AS strike_rate
FROM Tournaments t
JOIN Seasons s            ON s.tournament_id = t.tournament_id
JOIN Matches m            ON m.season_id = s.season_id
JOIN Lineups l            ON l.match_id = m.match_id
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
JOIN Players p            ON p.player_id = l.player_id
WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY p.player_id, p.full_name
HAVING SUM(pa.balls_faced) >= COALESCE(%(min_balls)s, 1)
ORDER BY strike_rate DESC, runs DESC;
""",
    },
    {
        "id": "bat_averages",
        "title": "Best Batting Averages",
        "category": "Batting",
        "page_key": "analytics_batting",
        "description": "True batting averages calculated as runs per dismissal, showing not-out innings.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "grouped_bar", "x": "full_name", "y": ["runs", "batting_average"], "title": "Runs & Batting Average"},
        "sql": """
WITH live_outs AS (
    SELECT i.match_id, w.batter_out_id AS player_id, COUNT(*) AS dismissals
    FROM Tournaments t
    JOIN Seasons s    ON s.tournament_id = t.tournament_id
    JOIN Matches m    ON m.season_id = s.season_id
    JOIN Innings i    ON i.match_id = m.match_id
    JOIN Deliveries d ON d.innings_id = i.innings_id
    JOIN Wickets w    ON w.delivery_id = d.delivery_id
    WHERE i.is_super_over = FALSE
      AND w.dismissal_type <> 'retired_hurt'
      AND (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
    GROUP BY i.match_id, w.batter_out_id
),
manual_outs AS (
    SELECT i.match_id, ips.player_id, COUNT(*) AS dismissals
    FROM Tournaments t
    JOIN Seasons s              ON s.tournament_id = t.tournament_id
    JOIN Matches m              ON m.season_id = s.season_id
    JOIN Innings i              ON i.match_id = m.match_id
    JOIN InningsPlayerStats ips ON ips.innings_id = i.innings_id
    WHERE i.is_super_over = FALSE
      AND ips.source_mode = 'manual'
      AND ips.dismissal_type IS NOT NULL
      AND ips.dismissal_type NOT IN ('not_out', 'retired_hurt')
      AND NOT EXISTS (SELECT 1 FROM Deliveries d0 WHERE d0.innings_id = i.innings_id)
      AND (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
    GROUP BY i.match_id, ips.player_id
),
match_outs AS (
    SELECT match_id, player_id, SUM(dismissals) AS dismissals
    FROM (
        SELECT match_id, player_id, dismissals FROM live_outs
        UNION ALL
        SELECT match_id, player_id, dismissals FROM manual_outs
    ) u
    GROUP BY match_id, player_id
),
bat AS (
    SELECT p.player_id, p.full_name,
           SUM(GREATEST(
               CASE WHEN pa.balls_faced > 0 OR pa.runs_scored > 0 OR COALESCE(mo.dismissals, 0) > 0 THEN 1 ELSE 0 END,
               COALESCE(mo.dismissals, 0)
           )) AS innings,
           SUM(COALESCE(mo.dismissals, 0)) AS dismissals,
           SUM(pa.runs_scored) AS runs
    FROM Tournaments t
    JOIN Seasons s            ON s.tournament_id = t.tournament_id
    JOIN Matches m            ON m.season_id = s.season_id
    JOIN Lineups l            ON l.match_id = m.match_id
    JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
    JOIN Players p            ON p.player_id = l.player_id
    LEFT JOIN match_outs mo   ON mo.match_id = m.match_id AND mo.player_id = p.player_id
    WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
    GROUP BY p.player_id, p.full_name
    HAVING innings > 0
)
SELECT
    b.full_name,
    b.innings,
    b.dismissals,
    GREATEST(b.innings - b.dismissals, 0) AS not_outs,
    b.runs,
    ROUND(b.runs / NULLIF(b.dismissals, 0), 2) AS batting_average
FROM bat b
ORDER BY batting_average DESC, b.runs DESC;
""",
    },
    {
        "id": "bat_milestones",
        "title": "Fifties & Centuries",
        "category": "Batting",
        "page_key": "analytics_batting",
        "description": "Counts of 50+ and 100+ scores per batter along with their highest score.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "grouped_bar", "x": "full_name", "y": ["centuries", "fifties", "highest_score"], "title": "Milestones & Highest Score"},
        "sql": """
SELECT
    p.full_name,
    SUM(pa.runs_scored >= 100) AS centuries,
    SUM(pa.runs_scored >= 50 AND pa.runs_scored < 100) AS fifties,
    MAX(pa.runs_scored) AS highest_score,
    COUNT(*) AS innings
FROM Tournaments t
JOIN Seasons s            ON s.tournament_id = t.tournament_id
JOIN Matches m            ON m.season_id = s.season_id
JOIN Lineups l            ON l.match_id = m.match_id
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
JOIN Players p            ON p.player_id = l.player_id
WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY p.player_id, p.full_name
ORDER BY centuries DESC, fifties DESC, highest_score DESC;
""",
    },
    {
        "id": "bat_fastest_fifty",
        "title": "Fastest Fifties",
        "category": "Batting",
        "page_key": "analytics_batting",
        "description": "Quickest half-centuries (50+ runs) ranked by fewest balls faced.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_MATCH, F_LIMIT],
        "viz": {"type": "hbar", "x": "balls_faced", "y": "full_name", "title": "Fastest Half-Centuries (Balls Faced)"},
        "sql": """
SELECT
    p.full_name,
    tm.team_name,
    DATE(m.match_date) AS match_date,
    pa.runs_scored,
    pa.balls_faced,
    ROUND(100.0 * pa.runs_scored / NULLIF(pa.balls_faced, 0), 1) AS strike_rate
FROM Tournaments t
JOIN Seasons s            ON s.tournament_id = t.tournament_id
JOIN Matches m            ON m.season_id = s.season_id
JOIN Lineups l            ON l.match_id = m.match_id
JOIN Teams tm             ON tm.team_id = l.team_id
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
JOIN Players p            ON p.player_id = l.player_id
WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
  AND pa.runs_scored >= 50
ORDER BY pa.balls_faced ASC, pa.runs_scored DESC
LIMIT %(limit)s;
""",
    },
    {
        "id": "bat_ducks",
        "title": "Most Ducks (Zero Scores)",
        "category": "Batting",
        "page_key": "analytics_batting",
        "description": "Batters with the most innings ended without scoring a run.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "bar", "x": "full_name", "y": "ducks", "title": "Zero-Run Innings by Batter"},
        "sql": """
WITH live_bat_inn AS (
    SELECT i.innings_id, p.player_id, p.full_name,
           COALESCE((
               SELECT SUM(d2.runs_off_bat)
               FROM Deliveries d2
               WHERE d2.innings_id = i.innings_id AND d2.batter_id = p.player_id
           ), 0) AS runs_scored,
           EXISTS (
               SELECT 1
               FROM Deliveries d3
               JOIN Wickets w3 ON w3.delivery_id = d3.delivery_id
               WHERE d3.innings_id = i.innings_id
                 AND w3.batter_out_id = p.player_id
                 AND w3.dismissal_type <> 'retired_hurt'
           ) AS was_dismissed
    FROM Tournaments t
    JOIN Seasons s ON s.tournament_id = t.tournament_id
    JOIN Matches m ON m.season_id = s.season_id
    JOIN Innings i ON i.match_id = m.match_id
    JOIN Lineups l ON l.match_id = m.match_id AND l.team_id = i.batting_team_id
    JOIN Players p ON p.player_id = l.player_id
    WHERE i.is_super_over = FALSE
      AND EXISTS (SELECT 1 FROM Deliveries d0 WHERE d0.innings_id = i.innings_id)
      AND (
          EXISTS (SELECT 1 FROM Deliveries d1 WHERE d1.innings_id = i.innings_id AND (d1.batter_id = p.player_id OR d1.non_striker_id = p.player_id))
          OR EXISTS (SELECT 1 FROM Deliveries dw JOIN Wickets ww ON ww.delivery_id = dw.delivery_id WHERE dw.innings_id = i.innings_id AND ww.batter_out_id = p.player_id)
      )
      AND (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
),
manual_bat_inn AS (
    SELECT i.innings_id, p.player_id, p.full_name,
           ips.runs_scored,
           (ips.dismissal_type IS NOT NULL AND ips.dismissal_type NOT IN ('not_out', 'retired_hurt')) AS was_dismissed
    FROM Tournaments t
    JOIN Seasons s              ON s.tournament_id = t.tournament_id
    JOIN Matches m              ON m.season_id = s.season_id
    JOIN Innings i              ON i.match_id = m.match_id
    JOIN InningsPlayerStats ips ON ips.innings_id = i.innings_id
    JOIN Players p              ON p.player_id = ips.player_id
    WHERE i.is_super_over = FALSE
      AND ips.source_mode = 'manual'
      AND NOT EXISTS (SELECT 1 FROM Deliveries d4 WHERE d4.innings_id = i.innings_id)
      AND (ips.balls_faced > 0 OR ips.runs_scored > 0 OR (ips.dismissal_type IS NOT NULL AND ips.dismissal_type <> 'not_out'))
      AND (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
),
all_bat_inn AS (
    SELECT player_id, full_name, runs_scored, was_dismissed FROM live_bat_inn
    UNION ALL
    SELECT player_id, full_name, runs_scored, was_dismissed FROM manual_bat_inn
)
SELECT
    full_name,
    COUNT(*) AS innings,
    SUM(runs_scored = 0 AND was_dismissed) AS ducks,
    SUM(runs_scored > 0) AS scoring_innings
FROM all_bat_inn
GROUP BY player_id, full_name
HAVING ducks > 0
ORDER BY ducks DESC, innings ASC;
""",
    },
    {
        "id": "bat_vs_opponent",
        "title": "Batting Performance vs Opponent",
        "category": "Batting",
        "page_key": "analytics_batting",
        "description": "How batters perform against specific opposition teams. Select an opponent team to narrow the matchup.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_MATCH, F_OPPONENT],
        "viz": {"type": "hbar", "x": "runs_vs_opponent", "y": "full_name", "title": "Runs Scored Against Selected Opponent"},
        "sql": """
SELECT
    p.full_name,
    opp.team_name AS opponent,
    COUNT(*) AS innings,
    SUM(pa.runs_scored) AS runs_vs_opponent,
    MAX(pa.runs_scored) AS best_innings,
    ROUND(100.0 * SUM(pa.runs_scored) / NULLIF(SUM(pa.balls_faced), 0), 1) AS strike_rate
FROM Tournaments t
JOIN Seasons s            ON s.tournament_id = t.tournament_id
JOIN Matches m            ON m.season_id = s.season_id
JOIN Lineups l            ON l.match_id = m.match_id
JOIN Teams opp            ON opp.team_id = CASE
                                WHEN m.home_team_id = l.team_id THEN m.away_team_id
                                ELSE m.home_team_id END
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
JOIN Players p            ON p.player_id = l.player_id
WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
  AND (%(opponent_id)s IS NULL OR opp.team_id = %(opponent_id)s)
GROUP BY p.player_id, p.full_name, opp.team_id, opp.team_name
ORDER BY runs_vs_opponent DESC, strike_rate DESC;
""",
    },
    {
        "id": "bat_boundary_reliance",
        "title": "Boundary Reliance by Batter",
        "category": "Batting",
        "page_key": "analytics_batting",
        "description": "Share of each batter's runs coming from boundaries (4s and 6s) from ball-by-ball records.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "grouped_bar", "x": "full_name", "y": ["runs_off_bat", "boundary_runs"], "title": "Total Runs vs Boundary Runs"},
        "sql": """
SELECT
    p.full_name,
    SUM(d.extras_type <> 'wide') AS balls_faced,
    SUM(d.runs_off_bat) AS runs_off_bat,
    SUM(d.is_boundary) AS boundary_balls,
    ROUND(100.0 * SUM(d.is_boundary) / NULLIF(SUM(d.extras_type <> 'wide'), 0), 1) AS boundary_shot_pct,
    SUM(d.runs_off_bat * d.is_boundary) AS boundary_runs,
    ROUND(100.0 * SUM(d.runs_off_bat * d.is_boundary) / NULLIF(SUM(d.runs_off_bat), 0), 1) AS boundary_run_pct
FROM Tournaments t
JOIN Seasons s    ON s.tournament_id = t.tournament_id
JOIN Matches m    ON m.season_id = s.season_id
JOIN Innings i    ON i.match_id = m.match_id
JOIN Deliveries d ON d.innings_id = i.innings_id
JOIN Players p    ON p.player_id = d.batter_id
WHERE i.is_super_over = FALSE
  AND (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY p.player_id, p.full_name
HAVING balls_faced > 0
ORDER BY boundary_run_pct DESC, runs_off_bat DESC;
""",
    },
    {
        "id": "bat_consistency",
        "title": "Most Consistent Batters",
        "category": "Batting",
        "page_key": "analytics_batting",
        "description": "Average score and score spread (standard deviation) across innings — lower spread means steadier scoring.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "scatter", "x": "score_spread", "y": "avg_runs", "text": "full_name", "title": "Average Runs vs Score Spread"},
        "sql": """
WITH per_innings AS (
    SELECT p.player_id, p.full_name, pa.runs_scored
    FROM Tournaments t
    JOIN Seasons s            ON s.tournament_id = t.tournament_id
    JOIN Matches m            ON m.season_id = s.season_id
    JOIN Lineups l            ON l.match_id = m.match_id
    JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
    JOIN Players p            ON p.player_id = l.player_id
    WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
)
SELECT
    full_name,
    COUNT(*) AS innings,
    ROUND(AVG(runs_scored), 1) AS avg_runs,
    ROUND(STDDEV_POP(runs_scored), 1) AS score_spread,
    MIN(runs_scored) AS lowest_score,
    MAX(runs_scored) AS highest_score
FROM per_innings
GROUP BY player_id, full_name
ORDER BY innings DESC, score_spread ASC, avg_runs DESC;
""",
    },
    {
        "id": "bat_rolling_form",
        "title": "Recent 5-Match Batting Form",
        "category": "Batting",
        "page_key": "analytics_batting",
        "description": "Rolling 5-match average showing how each batter's form trends over consecutive games.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_PLAYER],
        "viz": {"type": "line", "x": "match_date", "y": "rolling_5_avg", "color": "full_name", "title": "Rolling 5-Match Batting Average"},
        "sql": """
WITH bat AS (
    SELECT p.player_id, p.full_name, DATE(m.match_date) AS match_date, m.match_id,
           pa.runs_scored
    FROM Tournaments t
    JOIN Seasons s            ON s.tournament_id = t.tournament_id
    JOIN Matches m            ON m.season_id = s.season_id
    JOIN Lineups l            ON l.match_id = m.match_id
    JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
    JOIN Players p            ON p.player_id = l.player_id
    WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
      AND (%(player_id)s IS NULL OR p.player_id = %(player_id)s)
)
SELECT
    full_name,
    match_date,
    runs_scored AS this_match,
    ROUND(AVG(runs_scored) OVER w, 1) AS rolling_5_avg
FROM bat
WINDOW w AS (
    PARTITION BY player_id
    ORDER BY match_date, match_id
    ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
)
ORDER BY full_name, match_date, match_id;
""",
    },
    {
        "id": "bat_partnerships",
        "title": "Highest Batting Partnerships",
        "category": "Batting",
        "page_key": "analytics_batting",
        "description": "Biggest runs added between consecutive wickets with both batters involved.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_MATCH, F_LIMIT],
        "viz": {"type": "hbar", "x": "partnership_runs", "y": "pair_label", "title": "Highest Partnerships"},
        "sql": """
WITH runs AS (
    SELECT d.innings_id, d.delivery_number, d.batter_id, d.non_striker_id,
           SUM(d.runs_off_bat + d.extras_runs + COALESCE(d.secondary_extras_runs, 0)) OVER (
               PARTITION BY d.innings_id
               ORDER BY d.delivery_number) AS cum_runs,
           w.wicket_id
    FROM Deliveries d
    JOIN Innings i ON i.innings_id = d.innings_id
    JOIN Matches m ON m.match_id = i.match_id
    JOIN Seasons s ON s.season_id = m.season_id
    LEFT JOIN Wickets w ON w.delivery_id = d.delivery_id
    WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
),
falls AS (
    SELECT innings_id, delivery_number, batter_id, non_striker_id,
           cum_runs, wicket_id,
           LAG(cum_runs) OVER (
               PARTITION BY innings_id
               ORDER BY delivery_number) AS prev_cum_runs
    FROM runs
    WHERE wicket_id IS NOT NULL
)
SELECT
    CONCAT(out_p.full_name, ' & ', in_p.full_name) AS pair_label,
    out_p.full_name AS batter_dismissed,
    in_p.full_name AS partner,
    (f.cum_runs - COALESCE(f.prev_cum_runs, 0)) AS partnership_runs,
    w.dismissal_type
FROM falls f
JOIN Wickets w     ON w.wicket_id = f.wicket_id
JOIN Players out_p ON out_p.player_id = w.batter_out_id
JOIN Players in_p  ON in_p.player_id = CASE
                         WHEN w.batter_out_id = f.batter_id THEN f.non_striker_id
                         ELSE f.batter_id END
ORDER BY partnership_runs DESC
LIMIT %(limit)s;
""",
    },
    {
        "id": "bat_innings_momentum",
        "title": "Innings Run Progression by Over",
        "category": "Batting",
        "page_key": "analytics_batting",
        "description": "Over-by-over scoring pace, cumulative total, and current run rate for an innings or match.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_MATCH, F_INNINGS],
        "viz": {"type": "line", "x": "over_number", "y": "cumulative_runs", "color": "innings_label", "title": "Cumulative Runs by Over"},
        "sql": """
WITH over_runs AS (
    SELECT
        d.innings_id,
        CONCAT('Match #', m.match_id, ' · Inn ', i.innings_number, ' (', tm.team_name, ')') AS innings_label,
        d.over_number,
        SUM(d.runs_off_bat + d.extras_runs + COALESCE(d.secondary_extras_runs, 0)) AS over_runs
    FROM Deliveries d
    JOIN Innings i ON i.innings_id = d.innings_id
    JOIN Matches m ON m.match_id = i.match_id
    JOIN Seasons s ON s.season_id = m.season_id
    JOIN Teams tm  ON tm.team_id = i.batting_team_id
    WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
      AND (%(innings_id)s IS NULL OR d.innings_id = %(innings_id)s)
    GROUP BY d.innings_id, m.match_id, i.innings_number, tm.team_name, d.over_number
)
SELECT
    innings_label,
    over_number,
    over_runs,
    SUM(over_runs) OVER (PARTITION BY innings_id ORDER BY over_number) AS cumulative_runs,
    ROUND(SUM(over_runs) OVER (PARTITION BY innings_id ORDER BY over_number) / NULLIF(over_number, 0), 2) AS run_rate
FROM over_runs
ORDER BY innings_id, over_number;
""",
    },

    # =========================================================================
    # BOWLING ANALYTICS (16 Queries)
    # =========================================================================
    {
        "id": "bowl_top_wickets",
        "title": "Top Wicket Takers",
        "category": "Bowling",
        "page_key": "analytics_bowling",
        "description": "Leading wicket takers ranked by wickets taken, runs conceded, and economy.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_MATCH, F_LIMIT],
        "viz": {"type": "hbar", "x": "wickets", "y": "full_name", "title": "Top Wicket Takers"},
        "sql": """
SELECT
    p.full_name,
    tm.team_name,
    SUM(pa.wickets_taken) AS wickets,
    SUM(pa.runs_conceded) AS runs_conceded,
    CONCAT(FLOOR(SUM(pa.balls_bowled) / 6), '.', SUM(pa.balls_bowled) MOD 6) AS overs,
    ROUND(6.0 * SUM(pa.runs_conceded) / NULLIF(SUM(pa.balls_bowled), 0), 2) AS economy
FROM Tournaments t
JOIN Seasons s            ON s.tournament_id = t.tournament_id
JOIN Matches m            ON m.season_id = s.season_id
JOIN Lineups l            ON l.match_id = m.match_id
JOIN Teams tm             ON tm.team_id = l.team_id
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
JOIN Players p            ON p.player_id = l.player_id
WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
  AND pa.balls_bowled > 0
GROUP BY p.player_id, p.full_name, tm.team_name
ORDER BY wickets DESC, runs_conceded ASC
LIMIT %(limit)s;
""",
    },
    {
        "id": "bowl_best_figures",
        "title": "Best Bowling Figures in a Match",
        "category": "Bowling",
        "page_key": "analytics_bowling",
        "description": "Top single-innings bowling spells ranked by wickets taken and fewest runs conceded.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_MATCH, F_LIMIT],
        "viz": {"type": "table_only", "title": "Best Bowling Figures"},
        "sql": """
SELECT
    p.full_name,
    tm.team_name,
    DATE(m.match_date) AS match_date,
    CONCAT(pa.wickets_taken, '/', pa.runs_conceded) AS figures,
    pa.wickets_taken AS wickets,
    pa.runs_conceded AS runs,
    CONCAT(FLOOR(pa.balls_bowled / 6), '.', pa.balls_bowled MOD 6) AS overs,
    ROUND(6.0 * pa.runs_conceded / NULLIF(pa.balls_bowled, 0), 2) AS economy
FROM Tournaments t
JOIN Seasons s            ON s.tournament_id = t.tournament_id
JOIN Matches m            ON m.season_id = s.season_id
JOIN Lineups l            ON l.match_id = m.match_id
JOIN Teams tm             ON tm.team_id = l.team_id
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
JOIN Players p            ON p.player_id = l.player_id
WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
  AND pa.balls_bowled > 0
ORDER BY pa.wickets_taken DESC, pa.runs_conceded ASC, pa.balls_bowled ASC
LIMIT %(limit)s;
""",
    },
    {
        "id": "bowl_workload",
        "title": "Most Overs Bowled",
        "category": "Bowling",
        "page_key": "analytics_bowling",
        "description": "Bowlers carrying the heaviest bowling workload in balls and overs.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_MATCH, F_LIMIT],
        "viz": {"type": "hbar", "x": "total_balls", "y": "full_name", "title": "Bowling Workload (Balls Bowled)"},
        "sql": """
SELECT
    p.full_name,
    tm.team_name,
    SUM(pa.balls_bowled) AS total_balls,
    CONCAT(FLOOR(SUM(pa.balls_bowled) / 6), '.', SUM(pa.balls_bowled) MOD 6) AS overs_bowled,
    SUM(pa.wickets_taken) AS wickets,
    SUM(pa.runs_conceded) AS runs_conceded
FROM Tournaments t
JOIN Seasons s            ON s.tournament_id = t.tournament_id
JOIN Matches m            ON m.season_id = s.season_id
JOIN Lineups l            ON l.match_id = m.match_id
JOIN Teams tm             ON tm.team_id = l.team_id
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
JOIN Players p            ON p.player_id = l.player_id
WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
  AND pa.balls_bowled > 0
GROUP BY p.player_id, p.full_name, tm.team_name
ORDER BY total_balls DESC, wickets DESC
LIMIT %(limit)s;
""",
    },
    {
        "id": "bowl_expensive_spells",
        "title": "Most Expensive Bowling Spells",
        "category": "Bowling",
        "page_key": "analytics_bowling",
        "description": "Single-match spells with the highest runs conceded and economy rate.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_MATCH, F_LIMIT],
        "viz": {"type": "hbar", "x": "runs_conceded", "y": "full_name", "title": "Most Expensive Spells"},
        "sql": """
SELECT
    p.full_name,
    tm.team_name,
    DATE(m.match_date) AS match_date,
    pa.runs_conceded,
    CONCAT(FLOOR(pa.balls_bowled / 6), '.', pa.balls_bowled MOD 6) AS overs,
    pa.wickets_taken AS wickets,
    ROUND(6.0 * pa.runs_conceded / NULLIF(pa.balls_bowled, 0), 2) AS spell_economy
FROM Tournaments t
JOIN Seasons s            ON s.tournament_id = t.tournament_id
JOIN Matches m            ON m.season_id = s.season_id
JOIN Lineups l            ON l.match_id = m.match_id
JOIN Teams tm             ON tm.team_id = l.team_id
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
JOIN Players p            ON p.player_id = l.player_id
WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
  AND pa.balls_bowled > 0
ORDER BY pa.runs_conceded DESC, spell_economy DESC
LIMIT %(limit)s;
""",
    },
    {
        "id": "bowl_economy_leaders",
        "title": "Best Economy Rates",
        "category": "Bowling",
        "page_key": "analytics_bowling",
        "description": "Most economical bowlers ranked by fewest runs conceded per over.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [
            F_TOURNAMENT, F_SEASON, F_MATCH,
            {"name": "min_balls", "label": "Min Balls Bowled", "type": "select", "options_key": "min_balls_opts", "default": 6},
        ],
        "viz": {"type": "hbar", "x": "economy_rate", "y": "full_name", "title": "Best Economy Rates (Runs / Over)"},
        "sql": """
SELECT
    p.full_name,
    tm.team_name,
    SUM(pa.wickets_taken) AS wickets,
    SUM(pa.balls_bowled) AS balls_bowled,
    SUM(pa.runs_conceded) AS runs_conceded,
    ROUND(6.0 * SUM(pa.runs_conceded) / NULLIF(SUM(pa.balls_bowled), 0), 2) AS economy_rate
FROM Tournaments t
JOIN Seasons s            ON s.tournament_id = t.tournament_id
JOIN Matches m            ON m.season_id = s.season_id
JOIN Lineups l            ON l.match_id = m.match_id
JOIN Teams tm             ON tm.team_id = l.team_id
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
JOIN Players p            ON p.player_id = l.player_id
WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY p.player_id, p.full_name, tm.team_name
HAVING SUM(pa.balls_bowled) >= COALESCE(%(min_balls)s, 6)
ORDER BY economy_rate ASC, wickets DESC;
""",
    },
    {
        "id": "bowl_avg_strike_rate",
        "title": "Bowling Average & Strike Rate",
        "category": "Bowling",
        "page_key": "analytics_bowling",
        "description": "Runs conceded per wicket (average) and balls bowled per wicket (strike rate).",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "scatter", "x": "bowling_average", "y": "balls_per_wicket", "size": "wickets", "text": "full_name", "title": "Bowling Average vs Balls per Wicket"},
        "sql": """
SELECT
    p.full_name,
    tm.team_name,
    SUM(pa.wickets_taken) AS wickets,
    SUM(pa.runs_conceded) AS runs_conceded,
    SUM(pa.balls_bowled) AS balls_bowled,
    ROUND(SUM(pa.runs_conceded) / NULLIF(SUM(pa.wickets_taken), 0), 2) AS bowling_average,
    ROUND(SUM(pa.balls_bowled) / NULLIF(SUM(pa.wickets_taken), 0), 1) AS balls_per_wicket
FROM Tournaments t
JOIN Seasons s            ON s.tournament_id = t.tournament_id
JOIN Matches m            ON m.season_id = s.season_id
JOIN Lineups l            ON l.match_id = m.match_id
JOIN Teams tm             ON tm.team_id = l.team_id
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
JOIN Players p            ON p.player_id = l.player_id
WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY p.player_id, p.full_name, tm.team_name
HAVING SUM(pa.wickets_taken) > 0
ORDER BY bowling_average ASC, balls_per_wicket ASC;
""",
    },
    {
        "id": "bowl_wicket_hauls",
        "title": "3, 4 & 5-Wicket Hauls",
        "category": "Bowling",
        "page_key": "analytics_bowling",
        "description": "Counts of 3-wicket, 4-wicket, and 5-wicket match hauls plus each bowler's best spell.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "grouped_bar", "x": "full_name", "y": ["three_wicket_hauls", "four_wicket_hauls", "five_wicket_hauls", "best_spell"], "title": "Wicket Hauls & Best Spell"},
        "sql": """
SELECT
    p.full_name,
    tm.team_name,
    SUM(pa.wickets_taken >= 5) AS five_wicket_hauls,
    SUM(pa.wickets_taken = 4) AS four_wicket_hauls,
    SUM(pa.wickets_taken = 3) AS three_wicket_hauls,
    MAX(pa.wickets_taken) AS best_spell
FROM Tournaments t
JOIN Seasons s            ON s.tournament_id = t.tournament_id
JOIN Matches m            ON m.season_id = s.season_id
JOIN Lineups l            ON l.match_id = m.match_id
JOIN Teams tm             ON tm.team_id = l.team_id
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
JOIN Players p            ON p.player_id = l.player_id
WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
  AND pa.balls_bowled > 0
GROUP BY p.player_id, p.full_name, tm.team_name
ORDER BY five_wicket_hauls DESC, four_wicket_hauls DESC, three_wicket_hauls DESC, best_spell DESC;
""",
    },
    {
        "id": "bowl_team_leaders",
        "title": "Leading Wicket Taker per Team",
        "category": "Bowling",
        "page_key": "analytics_bowling",
        "description": "Each team's #1 wicket taker for the selected scope.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "bar", "x": "team_name", "y": "wickets", "title": "Top Wicket Taker by Team"},
        "sql": """
WITH bowl AS (
    SELECT l.team_id, p.full_name, SUM(pa.wickets_taken) AS wickets
    FROM Tournaments t
    JOIN Seasons s            ON s.tournament_id = t.tournament_id
    JOIN Matches m            ON m.season_id = s.season_id
    JOIN Lineups l            ON l.match_id = m.match_id
    JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
    JOIN Players p            ON p.player_id = l.player_id
    WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
    GROUP BY l.team_id, p.player_id, p.full_name
),
ranked AS (
    SELECT team_id, full_name, wickets,
           DENSE_RANK() OVER (PARTITION BY team_id ORDER BY wickets DESC) AS rnk
    FROM bowl
)
SELECT
    tm.team_name,
    ranked.full_name AS lead_wicket_taker,
    ranked.wickets
FROM ranked
JOIN Teams tm ON tm.team_id = ranked.team_id
WHERE ranked.rnk = 1
ORDER BY ranked.wickets DESC, tm.team_name ASC;
""",
    },
    {
        "id": "bowl_maiden_overs",
        "title": "Most Maiden Overs",
        "category": "Bowling",
        "page_key": "analytics_bowling",
        "description": "Bowlers who delivered complete 6-ball overs without conceding any runs.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "bar", "x": "full_name", "y": "maiden_overs", "title": "Maiden Overs Bowled"},
        "sql": """
WITH over_totals AS (
    SELECT d.innings_id, d.over_number, d.bowler_id,
           SUM(CASE WHEN d.extras_type IN ('bye', 'leg_bye', 'penalty') THEN d.runs_off_bat ELSE d.runs_off_bat + d.extras_runs END) AS runs_in_over,
           SUM(d.is_legal_ball) AS legal_balls
    FROM Deliveries d
    JOIN Innings i ON i.innings_id = d.innings_id
    JOIN Matches m ON m.match_id = i.match_id
    JOIN Seasons s ON s.season_id = m.season_id
    WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
    GROUP BY d.innings_id, d.over_number, d.bowler_id
)
SELECT
    p.full_name,
    COUNT(*) AS maiden_overs
FROM over_totals ot
JOIN Players p ON p.player_id = ot.bowler_id
WHERE ot.runs_in_over = 0
  AND ot.legal_balls = 6
GROUP BY p.player_id, p.full_name
ORDER BY maiden_overs DESC, p.full_name ASC;
""",
    },
    {
        "id": "bowl_dot_ball_pct",
        "title": "Highest Dot-Ball Percentage",
        "category": "Bowling",
        "page_key": "analytics_bowling",
        "description": "Share of each bowler's legal deliveries where batters scored zero runs.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "hbar", "x": "dot_ball_pct", "y": "full_name", "title": "Dot-Ball Percentage (%)"},
        "sql": """
WITH bowl AS (
    SELECT d.bowler_id,
           COUNT(*) AS legal_balls,
           SUM(d.runs_off_bat + d.extras_runs = 0) AS dot_balls
    FROM Deliveries d
    JOIN Innings i ON i.innings_id = d.innings_id
    JOIN Matches m ON m.match_id = i.match_id
    JOIN Seasons s ON s.season_id = m.season_id
    WHERE d.is_legal_ball = TRUE
      AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
    GROUP BY d.bowler_id
)
SELECT
    p.full_name,
    b.legal_balls,
    b.dot_balls,
    ROUND(100.0 * b.dot_balls / NULLIF(b.legal_balls, 0), 1) AS dot_ball_pct
FROM bowl b
JOIN Players p ON p.player_id = b.bowler_id
ORDER BY dot_ball_pct DESC, b.legal_balls DESC;
""",
    },
    {
        "id": "bowl_phase_economy",
        "title": "Bowling Economy by Match Phase",
        "category": "Bowling",
        "page_key": "analytics_bowling",
        "description": "Compares each bowler's economy across Powerplay, Middle, and Death overs.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "grouped_bar", "x": "full_name", "y": ["runs", "economy"], "title": "Bowler Runs & Economy by Phase"},
        "sql": """
WITH bowl AS (
    SELECT d.bowler_id,
           CASE WHEN d.over_number <= 6  THEN 'Powerplay (1-6)'
                WHEN d.over_number <= 15 THEN 'Middle (7-15)'
                ELSE 'Death (16+)'
           END AS phase,
           CASE WHEN d.extras_type IN ('bye', 'leg_bye', 'penalty') THEN d.runs_off_bat ELSE d.runs_off_bat + d.extras_runs END AS ball_runs,
           d.is_legal_ball
    FROM Deliveries d
    JOIN Innings i ON i.innings_id = d.innings_id
    JOIN Matches m ON m.match_id = i.match_id
    JOIN Seasons s ON s.season_id = m.season_id
    WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
)
SELECT
    p.full_name,
    b.phase,
    SUM(b.ball_runs) AS runs,
    SUM(b.is_legal_ball) AS legal_balls,
    ROUND(6.0 * SUM(b.ball_runs) / NULLIF(SUM(b.is_legal_ball), 0), 2) AS economy
FROM bowl b
JOIN Players p ON p.player_id = b.bowler_id
GROUP BY p.player_id, p.full_name, b.phase
ORDER BY p.full_name, FIELD(b.phase, 'Powerplay (1-6)', 'Middle (7-15)', 'Death (16+)');
""",
    },
    {
        "id": "bowl_productive_over",
        "title": "Most Productive Over per Bowler",
        "category": "Bowling",
        "page_key": "analytics_bowling",
        "description": "Shows the over number where each bowler takes the most wickets.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "bar", "x": "full_name", "y": "wickets", "title": "Wickets in Bowler's Best Over"},
        "sql": """
WITH wkts AS (
    SELECT d.bowler_id, d.over_number, COUNT(*) AS wickets
    FROM Wickets w
    JOIN Deliveries d ON d.delivery_id = w.delivery_id
    JOIN Innings i    ON i.innings_id = d.innings_id
    JOIN Matches m    ON m.match_id = i.match_id
    JOIN Seasons s    ON s.season_id = m.season_id
    WHERE w.dismissal_type NOT IN ('run_out', 'retired_hurt', 'retired_out', 'obstructing_the_field', 'timed_out')
      AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
    GROUP BY d.bowler_id, d.over_number
),
best AS (
    SELECT bowler_id, over_number, wickets,
           DENSE_RANK() OVER (PARTITION BY bowler_id ORDER BY wickets DESC) AS rnk
    FROM wkts
)
SELECT
    p.full_name,
    b.over_number AS best_over,
    b.wickets
FROM best b
JOIN Players p ON p.player_id = b.bowler_id
WHERE b.rnk = 1
ORDER BY b.wickets DESC, p.full_name ASC;
""",
    },
    {
        "id": "bowl_wins_vs_losses",
        "title": "Bowling in Wins vs Losses",
        "category": "Bowling",
        "page_key": "analytics_bowling",
        "description": "Compares each bowler's wickets and runs conceded in team wins against losses.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "grouped_bar", "x": "full_name", "y": ["wkts_in_wins", "wkts_in_losses"], "title": "Wickets Taken in Wins vs Losses"},
        "sql": """
WITH bowl AS (
    SELECT p.player_id, p.full_name,
           (m.winner_team_id = l.team_id) AS won,
           pa.wickets_taken, pa.runs_conceded
    FROM Tournaments t
    JOIN Seasons s            ON s.tournament_id = t.tournament_id
    JOIN Matches m            ON m.season_id = s.season_id
    JOIN Lineups l            ON l.match_id = m.match_id
    JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
    JOIN Players p            ON p.player_id = l.player_id
    WHERE m.status = 'completed'
      AND m.winner_team_id IS NOT NULL
      AND pa.balls_bowled > 0
      AND (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
)
SELECT
    full_name,
    SUM(won) AS matches_won,
    SUM(NOT won) AS matches_lost,
    SUM(CASE WHEN won THEN wickets_taken ELSE 0 END) AS wkts_in_wins,
    SUM(CASE WHEN won THEN runs_conceded ELSE 0 END) AS runs_in_wins,
    SUM(CASE WHEN NOT won THEN wickets_taken ELSE 0 END) AS wkts_in_losses,
    SUM(CASE WHEN NOT won THEN runs_conceded ELSE 0 END) AS runs_in_losses
FROM bowl
GROUP BY player_id, full_name
ORDER BY wkts_in_wins DESC, matches_won DESC;
""",
    },
    {
        "id": "bowl_dismissal_mix",
        "title": "How Each Bowler Takes Wickets",
        "category": "Bowling",
        "page_key": "analytics_bowling",
        "description": "Breakdown of bowler wickets by dismissal type (bowled, caught, LBW, stumped, etc.).",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "bar", "x": "bowler", "y": "wickets", "title": "Bowler Wickets by Dismissal Type"},
        "sql": """
SELECT
    p.full_name AS bowler,
    w.dismissal_type,
    COUNT(*) AS wickets
FROM Wickets w
JOIN Deliveries d ON d.delivery_id = w.delivery_id
JOIN Innings i    ON i.innings_id = d.innings_id
JOIN Matches m    ON m.match_id = i.match_id
JOIN Seasons s    ON s.season_id = m.season_id
JOIN Players p    ON p.player_id = d.bowler_id
WHERE w.dismissal_type NOT IN ('run_out', 'retired_hurt', 'retired_out', 'obstructing_the_field', 'timed_out')
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY p.player_id, p.full_name, w.dismissal_type
ORDER BY wickets DESC, p.full_name ASC;
""",
    },
    {
        "id": "bowl_spin_vs_pace",
        "title": "Spin vs Pace Effectiveness",
        "category": "Bowling",
        "page_key": "analytics_bowling",
        "description": "Side-by-side comparison of spin bowlers and pace bowlers on wickets, economy, and strike rate.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "grouped_bar", "x": "bowling_class", "y": ["wickets", "economy", "balls_per_wicket"], "title": "Spin vs Pace Performance"},
        "sql": """
SELECT
    CASE WHEN LOWER(COALESCE(p.bowling_style, '')) LIKE '%spin%' THEN 'Spin'
         WHEN LOWER(COALESCE(p.bowling_style, '')) LIKE '%fast%'
           OR LOWER(COALESCE(p.bowling_style, '')) LIKE '%medium%' THEN 'Pace'
         ELSE 'Other'
    END AS bowling_class,
    COUNT(DISTINCT p.player_id) AS bowlers,
    SUM(pa.wickets_taken) AS wickets,
    ROUND(6.0 * SUM(pa.runs_conceded) / NULLIF(SUM(pa.balls_bowled), 0), 2) AS economy,
    ROUND(SUM(pa.balls_bowled) / NULLIF(SUM(pa.wickets_taken), 0), 1) AS balls_per_wicket
FROM Tournaments t
JOIN Seasons s            ON s.tournament_id = t.tournament_id
JOIN Matches m            ON m.season_id = s.season_id
JOIN Lineups l            ON l.match_id = m.match_id
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
JOIN Players p            ON p.player_id = l.player_id
WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
  AND pa.balls_bowled > 0
GROUP BY bowling_class
ORDER BY wickets DESC;
""",
    },
    {
        "id": "bowl_illegal_delivery_rate",
        "title": "Wides & No-Ball Rate by Team",
        "category": "Bowling",
        "page_key": "analytics_bowling",
        "description": "Measures bowling discipline by tracking wides and no-balls as a percentage of all deliveries.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "grouped_bar", "x": "bowling_team", "y": ["wides", "no_balls", "illegal_delivery_pct"], "title": "Wides, No-Balls & Illegal Delivery Rate"},
        "sql": """
SELECT
    tm.team_name AS bowling_team,
    COUNT(*) AS deliveries,
    SUM(d.extras_type = 'wide') AS wides,
    SUM(d.extras_type = 'no_ball') AS no_balls,
    ROUND(100.0 * (SUM(d.extras_type = 'wide') + SUM(d.extras_type = 'no_ball')) / NULLIF(COUNT(*), 0), 2) AS illegal_delivery_pct
FROM Deliveries d
JOIN Innings i ON i.innings_id = d.innings_id
JOIN Matches m ON m.match_id = i.match_id
JOIN Seasons s ON s.season_id = m.season_id
JOIN Teams tm  ON tm.team_id = i.bowling_team_id
WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY tm.team_id, tm.team_name
ORDER BY illegal_delivery_pct DESC;
""",
    },

    # =========================================================================
    # FIELDING & WICKETS ANALYTICS (10 Queries)
    # =========================================================================
    {
        "id": "fld_most_catches",
        "title": "Most Catches by Fielder",
        "category": "Fielding & Wickets",
        "page_key": "analytics_fielding",
        "description": "Fielders ranked by total catches taken.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "hbar", "x": "catches", "y": "full_name", "title": "Most Catches"},
        "sql": """
SELECT
    p.full_name,
    COUNT(*) AS catches
FROM Wickets w
JOIN Deliveries d ON d.delivery_id = w.delivery_id
JOIN Innings i    ON i.innings_id = d.innings_id
JOIN Matches m    ON m.match_id = i.match_id
JOIN Seasons s    ON s.season_id = m.season_id
JOIN Players p    ON p.player_id = w.fielder_id
WHERE w.dismissal_type = 'caught'
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY p.player_id, p.full_name
ORDER BY catches DESC, p.full_name ASC;
""",
    },
    {
        "id": "fld_most_stumpings",
        "title": "Most Stumpings by Wicket-Keeper",
        "category": "Fielding & Wickets",
        "page_key": "analytics_fielding",
        "description": "Wicket-keepers ranked by stumpings completed.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "bar", "x": "full_name", "y": "stumpings", "title": "Most Stumpings"},
        "sql": """
SELECT
    p.full_name,
    COUNT(*) AS stumpings
FROM Wickets w
JOIN Deliveries d ON d.delivery_id = w.delivery_id
JOIN Innings i    ON i.innings_id = d.innings_id
JOIN Matches m    ON m.match_id = i.match_id
JOIN Seasons s    ON s.season_id = m.season_id
JOIN Players p    ON p.player_id = w.fielder_id
WHERE w.dismissal_type = 'stumped'
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY p.player_id, p.full_name
ORDER BY stumpings DESC, p.full_name ASC;
""",
    },
    {
        "id": "fld_most_runouts",
        "title": "Most Run-Outs by Fielder",
        "category": "Fielding & Wickets",
        "page_key": "analytics_fielding",
        "description": "Fielders credited with the most run-out dismissals.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "bar", "x": "full_name", "y": "run_outs", "title": "Most Run-Outs"},
        "sql": """
SELECT
    p.full_name,
    COUNT(*) AS run_outs
FROM Wickets w
JOIN Deliveries d ON d.delivery_id = w.delivery_id
JOIN Innings i    ON i.innings_id = d.innings_id
JOIN Matches m    ON m.match_id = i.match_id
JOIN Seasons s    ON s.season_id = m.season_id
JOIN Players p    ON p.player_id = w.fielder_id
WHERE w.dismissal_type = 'run_out'
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY p.player_id, p.full_name
ORDER BY run_outs DESC, p.full_name ASC;
""",
    },
    {
        "id": "fld_total_dismissals",
        "title": "Top Fielders Overall",
        "category": "Fielding & Wickets",
        "page_key": "analytics_fielding",
        "description": "Combined fielding leaderboard counting catches, run-outs, and stumpings.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "stacked_bar", "x": "full_name", "y": ["catches", "run_outs", "stumpings"], "title": "Fielding Dismissals Breakdown"},
        "sql": """
SELECT
    p.full_name,
    COUNT(*) AS total_dismissals,
    SUM(w.dismissal_type = 'caught') AS catches,
    SUM(w.dismissal_type = 'run_out') AS run_outs,
    SUM(w.dismissal_type = 'stumped') AS stumpings
FROM Wickets w
JOIN Deliveries d ON d.delivery_id = w.delivery_id
JOIN Innings i    ON i.innings_id = d.innings_id
JOIN Matches m    ON m.match_id = i.match_id
JOIN Seasons s    ON s.season_id = m.season_id
JOIN Players p    ON p.player_id = w.fielder_id
WHERE w.dismissal_type IN ('caught', 'run_out', 'stumped')
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY p.player_id, p.full_name
ORDER BY total_dismissals DESC, p.full_name ASC;
""",
    },
    {
        "id": "fld_dismissal_types",
        "title": "How Wickets Fall",
        "category": "Fielding & Wickets",
        "page_key": "analytics_fielding",
        "description": "Share of wickets falling via caught, bowled, LBW, run-out, and other modes.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "doughnut", "names": "dismissal_type", "values": "dismissals", "title": "Wicket Types Distribution"},
        "sql": """
SELECT
    w.dismissal_type,
    COUNT(*) AS dismissals,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS share_pct
FROM Wickets w
JOIN Deliveries d ON d.delivery_id = w.delivery_id
JOIN Innings i    ON i.innings_id = d.innings_id
JOIN Matches m    ON m.match_id = i.match_id
JOIN Seasons s    ON s.season_id = m.season_id
WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY w.dismissal_type
ORDER BY dismissals DESC;
""",
    },
    {
        "id": "fld_batter_weakness",
        "title": "Most Common Dismissal per Batter",
        "category": "Fielding & Wickets",
        "page_key": "analytics_fielding",
        "description": "Shows the most frequent way each batter gets out.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "table_only", "title": "Most Common Dismissal per Batter"},
        "sql": """
WITH cnt AS (
    SELECT w.batter_out_id, w.dismissal_type, COUNT(*) AS times_out
    FROM Wickets w
    JOIN Deliveries d ON d.delivery_id = w.delivery_id
    JOIN Innings i    ON i.innings_id = d.innings_id
    JOIN Matches m    ON m.match_id = i.match_id
    JOIN Seasons s    ON s.season_id = m.season_id
    WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
    GROUP BY w.batter_out_id, w.dismissal_type
),
ranked AS (
    SELECT batter_out_id, dismissal_type, times_out,
           DENSE_RANK() OVER (PARTITION BY batter_out_id ORDER BY times_out DESC) AS rnk
    FROM cnt
)
SELECT
    p.full_name,
    r.dismissal_type AS most_common_dismissal,
    r.times_out
FROM ranked r
JOIN Players p ON p.player_id = r.batter_out_id
WHERE r.rnk = 1
ORDER BY r.times_out DESC, p.full_name ASC;
""",
    },
    {
        "id": "fld_team_catches",
        "title": "Catches Taken by Team",
        "category": "Fielding & Wickets",
        "page_key": "analytics_fielding",
        "description": "Compares fielding teams by total catches taken while bowling.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "bar", "x": "team_name", "y": "catches_taken", "title": "Catches by Team"},
        "sql": """
SELECT
    tm.team_name,
    COUNT(*) AS catches_taken
FROM Wickets w
JOIN Deliveries d ON d.delivery_id = w.delivery_id
JOIN Innings i    ON i.innings_id = d.innings_id
JOIN Matches m    ON m.match_id = i.match_id
JOIN Seasons s    ON s.season_id = m.season_id
JOIN Teams tm     ON tm.team_id = i.bowling_team_id
WHERE w.dismissal_type = 'caught'
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY tm.team_id, tm.team_name
ORDER BY catches_taken DESC, tm.team_name ASC;
""",
    },
    {
        "id": "fld_caught_bowled",
        "title": "Caught & Bowled Leaders",
        "category": "Fielding & Wickets",
        "page_key": "analytics_fielding",
        "description": "Bowlers who took catches off their own bowling.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "bar", "x": "full_name", "y": "caught_and_bowled", "title": "Caught & Bowled Dismissals"},
        "sql": """
SELECT
    p.full_name,
    COUNT(*) AS caught_and_bowled
FROM Wickets w
JOIN Deliveries d ON d.delivery_id = w.delivery_id
JOIN Innings i    ON i.innings_id = d.innings_id
JOIN Matches m    ON m.match_id = i.match_id
JOIN Seasons s    ON s.season_id = m.season_id
JOIN Players p    ON p.player_id = d.bowler_id
WHERE w.dismissal_type = 'caught'
  AND w.fielder_id = d.bowler_id
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY p.player_id, p.full_name
ORDER BY caught_and_bowled DESC, p.full_name ASC;
""",
    },
    {
        "id": "fld_keeper_rate",
        "title": "Wicket-Keeper Dismissals per Innings",
        "category": "Fielding & Wickets",
        "page_key": "analytics_fielding",
        "description": "Evaluates wicket-keepers by average dismissals effected per innings kept.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "hbar", "x": "dismissals_per_innings", "y": "full_name", "title": "Keeper Dismissals per Innings"},
        "sql": """
WITH kept AS (
    SELECT l.player_id, COUNT(DISTINCT i.innings_id) AS innings_kept
    FROM Lineups l
    JOIN Matches m ON m.match_id = l.match_id
    JOIN Seasons s ON s.season_id = m.season_id
    JOIN Innings i ON i.match_id = l.match_id AND i.bowling_team_id = l.team_id
    JOIN Players p ON p.player_id = l.player_id
    WHERE (l.is_wicket_keeper = TRUE OR LOWER(COALESCE(l.role_in_xi, p.playing_role, '')) LIKE '%keeper%')
      AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
    GROUP BY l.player_id
),
dis AS (
    SELECT w.fielder_id, COUNT(*) AS dismissals
    FROM Wickets w
    JOIN Deliveries d ON d.delivery_id = w.delivery_id
    JOIN Innings i    ON i.innings_id = d.innings_id
    JOIN Matches m    ON m.match_id = i.match_id
    JOIN Seasons s    ON s.season_id = m.season_id
    WHERE w.fielder_id IS NOT NULL
      AND w.dismissal_type IN ('caught', 'stumped', 'run_out')
      AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
    GROUP BY w.fielder_id
)
SELECT
    p.full_name,
    k.innings_kept,
    COALESCE(dis_agg.dismissals, 0) AS dismissals,
    ROUND(COALESCE(dis_agg.dismissals, 0) / NULLIF(k.innings_kept, 0), 2) AS dismissals_per_innings
FROM kept k
LEFT JOIN dis dis_agg ON dis_agg.fielder_id = k.player_id
JOIN Players p        ON p.player_id = k.player_id
ORDER BY dismissals_per_innings DESC, k.innings_kept DESC;
""",
    },
    {
        "id": "fld_impact_per_match",
        "title": "Fielding Impact per Match",
        "category": "Fielding & Wickets",
        "page_key": "analytics_fielding",
        "description": "Dismissals effected per match played to highlight the sharpest fielders.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "hbar", "x": "dismissals_per_match", "y": "full_name", "title": "Fielding Dismissals per Match"},
        "sql": """
WITH mp AS (
    SELECT l.player_id, COUNT(DISTINCT l.match_id) AS matches_played
    FROM Lineups l
    JOIN Matches m ON m.match_id = l.match_id
    JOIN Seasons s ON s.season_id = m.season_id
    WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
    GROUP BY l.player_id
),
dis AS (
    SELECT w.fielder_id, COUNT(*) AS dismissals
    FROM Wickets w
    JOIN Deliveries d ON d.delivery_id = w.delivery_id
    JOIN Innings i    ON i.innings_id = d.innings_id
    JOIN Matches m    ON m.match_id = i.match_id
    JOIN Seasons s    ON s.season_id = m.season_id
    WHERE w.fielder_id IS NOT NULL
      AND w.dismissal_type IN ('caught', 'run_out', 'stumped')
      AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
    GROUP BY w.fielder_id
)
SELECT
    p.full_name,
    mp.matches_played,
    COALESCE(dis_agg.dismissals, 0) AS dismissals,
    ROUND(COALESCE(dis_agg.dismissals, 0) / NULLIF(mp.matches_played, 0), 2) AS dismissals_per_match
FROM mp
JOIN dis dis_agg ON dis_agg.fielder_id = mp.player_id
JOIN Players p   ON p.player_id = mp.player_id
WHERE dis_agg.dismissals > 0
ORDER BY dismissals_per_match DESC, dis_agg.dismissals DESC;
""",
    },

    # =========================================================================
    # TEAMS & STANDINGS - PART 1 (8 Queries; 7 more in Part 2 = 15 total)
    # =========================================================================
    {
        "id": "team_points_table",
        "title": "Points Table & Standings",
        "category": "Teams & Standings",
        "page_key": "analytics_teams",
        "description": "Official league standings with matches played, wins, losses, points, net run rate, and rank.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "grouped_bar", "x": "team_name", "y": ["points", "wins", "losses"], "title": "Points & Win-Loss Standings"},
        "sql": """
SELECT
    t.tournament_name,
    s.season_label,
    COALESCE(v.group_name, '-') AS group_name,
    v.team_name,
    v.matches_played,
    v.wins,
    v.losses,
    v.ties,
    v.draws,
    v.no_results,
    v.points,
    v.net_run_rate,
    v.rank_position,
    v.group_rank
FROM vw_team_standings v
JOIN Seasons s     ON s.season_id = v.season_id
JOIN Tournaments t ON t.tournament_id = s.tournament_id
WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR v.season_id = %(season_id)s)
ORDER BY s.season_id DESC, v.rank_position ASC, v.team_name ASC;
""",
    },
    {
        "id": "team_highest_totals",
        "title": "Highest Team Totals",
        "category": "Teams & Standings",
        "page_key": "analytics_teams",
        "description": "Biggest single-innings team scores with venue, overs played, and run rate.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_MATCH, F_LIMIT],
        "viz": {"type": "hbar", "x": "total_runs", "y": "batting_team", "title": "Highest Team Totals"},
        "sql": """
SELECT
    tm.team_name AS batting_team,
    DATE(m.match_date) AS match_date,
    v.venue_name,
    sc.total_runs,
    sc.wickets_lost,
    CONCAT(FLOOR(sc.balls_played / 6), '.', sc.balls_played MOD 6) AS overs,
    ROUND(sc.total_runs * 6.0 / NULLIF(sc.balls_played, 0), 2) AS run_rate
FROM Scorecards sc
JOIN Innings i ON i.innings_id = sc.innings_id
JOIN Matches m ON m.match_id = i.match_id
JOIN Seasons s ON s.season_id = m.season_id
JOIN Teams tm  ON tm.team_id = i.batting_team_id
JOIN Venues v  ON v.venue_id = m.venue_id
WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
ORDER BY sc.total_runs DESC, sc.wickets_lost ASC
LIMIT %(limit)s;
""",
    },
    {
        "id": "team_win_pct",
        "title": "Team Win Percentage & Record",
        "category": "Teams & Standings",
        "page_key": "analytics_teams",
        "description": "Each team's wins, losses, and win percentage computed directly from match results.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "grouped_bar", "x": "team_name", "y": ["wins", "losses", "win_pct"], "title": "Team Win Record & Win %"},
        "sql": """
WITH team_match AS (
    SELECT m.match_id, m.home_team_id AS team_id, m.winner_team_id, m.status
    FROM Matches m
    JOIN Seasons s ON s.season_id = m.season_id
    WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
    UNION ALL
    SELECT m.match_id, m.away_team_id, m.winner_team_id, m.status
    FROM Matches m
    JOIN Seasons s ON s.season_id = m.season_id
    WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
)
SELECT
    tm.team_name,
    COUNT(*) AS matches,
    SUM(tm2.winner_team_id = tm2.team_id) AS wins,
    SUM(tm2.status = 'completed' AND tm2.winner_team_id IS NOT NULL AND tm2.winner_team_id <> tm2.team_id) AS losses,
    SUM(tm2.status = 'completed' AND tm2.winner_team_id IS NULL) AS ties_or_nr,
    ROUND(100.0 * SUM(tm2.winner_team_id = tm2.team_id) / NULLIF(SUM(tm2.status = 'completed'), 0), 1) AS win_pct
FROM team_match tm2
JOIN Teams tm ON tm.team_id = tm2.team_id
GROUP BY tm.team_id, tm.team_name
ORDER BY win_pct DESC, wins DESC;
""",
    },
    {
        "id": "team_batting_strength",
        "title": "Team Batting Comparison",
        "category": "Teams & Standings",
        "page_key": "analytics_teams",
        "description": "Ranks teams by total runs, team strike rate, fours, and sixes.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "grouped_bar", "x": "team_name", "y": ["total_runs", "team_strike_rate"], "title": "Team Runs & Strike Rate"},
        "sql": """
SELECT
    tm.team_name,
    COUNT(*) AS batting_entries,
    SUM(pa.runs_scored) AS total_runs,
    SUM(pa.balls_faced) AS total_balls,
    ROUND(100.0 * SUM(pa.runs_scored) / NULLIF(SUM(pa.balls_faced), 0), 1) AS team_strike_rate,
    SUM(pa.fours) AS fours,
    SUM(pa.sixes) AS sixes
FROM Seasons s
JOIN Matches m            ON m.season_id = s.season_id
JOIN Lineups l            ON l.match_id = m.match_id
JOIN Teams tm             ON tm.team_id = l.team_id
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY tm.team_id, tm.team_name
ORDER BY total_runs DESC;
""",
    },
    {
        "id": "team_bowling_strength",
        "title": "Team Bowling Comparison",
        "category": "Teams & Standings",
        "page_key": "analytics_teams",
        "description": "Ranks teams by wickets taken, runs conceded, and overall bowling economy.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "grouped_bar", "x": "team_name", "y": ["total_wickets", "team_economy"], "title": "Team Wickets & Economy"},
        "sql": """
SELECT
    tm.team_name,
    SUM(pa.wickets_taken) AS total_wickets,
    SUM(pa.balls_bowled) AS total_balls,
    SUM(pa.runs_conceded) AS total_runs_conceded,
    ROUND(6.0 * SUM(pa.runs_conceded) / NULLIF(SUM(pa.balls_bowled), 0), 2) AS team_economy
FROM Seasons s
JOIN Matches m            ON m.season_id = s.season_id
JOIN Lineups l            ON l.match_id = m.match_id
JOIN Teams tm             ON tm.team_id = l.team_id
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
WHERE pa.balls_bowled > 0
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY tm.team_id, tm.team_name
ORDER BY total_wickets DESC, team_economy ASC;
""",
    },
    {
        "id": "team_head_to_head",
        "title": "Head-to-Head Team Record",
        "category": "Teams & Standings",
        "page_key": "analytics_teams",
        "description": "Direct matchup record between teams. Leave teams blank to view all rivalries or pick two teams.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [
            F_TOURNAMENT, F_SEASON,
            {"name": "team1_id", "label": "Team 1", "type": "select", "options_key": "all_teams", "placeholder": "Any Team"},
            {"name": "team2_id", "label": "Team 2", "type": "select", "options_key": "all_teams", "placeholder": "Any Opponent"},
        ],
        "viz": {"type": "grouped_bar", "x": "matchup", "y": ["team_a_wins", "team_b_wins"], "title": "Head-to-Head Wins"},
        "sql": """
SELECT
    CONCAT(ta.team_name, ' vs ', tb.team_name) AS matchup,
    COUNT(*) AS matches_played,
    SUM(m.winner_team_id = ta.team_id) AS team_a_wins,
    SUM(m.winner_team_id = tb.team_id) AS team_b_wins,
    SUM(m.status = 'completed' AND m.winner_team_id IS NULL) AS ties_or_nr
FROM Matches m
JOIN Seasons s ON s.season_id = m.season_id
JOIN Teams ta  ON ta.team_id = LEAST(m.home_team_id, m.away_team_id)
JOIN Teams tb  ON tb.team_id = GREATEST(m.home_team_id, m.away_team_id)
WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(team1_id)s IS NULL OR m.home_team_id = %(team1_id)s OR m.away_team_id = %(team1_id)s)
  AND (%(team2_id)s IS NULL OR m.home_team_id = %(team2_id)s OR m.away_team_id = %(team2_id)s)
GROUP BY ta.team_id, ta.team_name, tb.team_id, tb.team_name
ORDER BY matches_played DESC, matchup ASC;
""",
    },
    {
        "id": "team_home_vs_away",
        "title": "Home vs Away Win Record",
        "category": "Teams & Standings",
        "page_key": "analytics_teams",
        "description": "Compares each team's win rate when playing at home versus away.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "grouped_bar", "x": "team_name", "y": ["matches", "wins"], "title": "Home & Away Matches Won"},
        "sql": """
WITH side AS (
    SELECT m.home_team_id AS team_id, m.winner_team_id, m.status, 'Home' AS venue_side
    FROM Matches m
    JOIN Seasons s ON s.season_id = m.season_id
    WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
    UNION ALL
    SELECT m.away_team_id, m.winner_team_id, m.status, 'Away'
    FROM Matches m
    JOIN Seasons s ON s.season_id = m.season_id
    WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
)
SELECT
    tm.team_name,
    sd.venue_side,
    COUNT(*) AS matches,
    SUM(sd.winner_team_id = sd.team_id) AS wins,
    ROUND(100.0 * SUM(sd.winner_team_id = sd.team_id) / NULLIF(SUM(sd.winner_team_id IS NOT NULL), 0), 1) AS win_pct
FROM side sd
JOIN Teams tm ON tm.team_id = sd.team_id
GROUP BY tm.team_id, tm.team_name, sd.venue_side
ORDER BY tm.team_name, sd.venue_side;
""",
    },
    {
        "id": "team_toss_impact",
        "title": "Toss Decision Impact on Victory",
        "category": "Teams & Standings",
        "page_key": "analytics_teams",
        "description": "Shows how often winning the toss and choosing to bat or field turns into a match win.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "grouped_bar", "x": "toss_winner", "y": ["tosses_won", "matches_also_won"], "title": "Tosses Won vs Matches Won"},
        "sql": """
SELECT
    tw.team_name AS toss_winner,
    m.toss_decision,
    COUNT(*) AS tosses_won,
    SUM(m.winner_team_id = m.toss_winner_team_id) AS matches_also_won,
    ROUND(100.0 * SUM(m.winner_team_id = m.toss_winner_team_id) / NULLIF(COUNT(*), 0), 1) AS conversion_pct
FROM Matches m
JOIN Seasons s ON s.season_id = m.season_id
JOIN Teams tw  ON tw.team_id = m.toss_winner_team_id
WHERE m.toss_winner_team_id IS NOT NULL
  AND m.winner_team_id IS NOT NULL
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
GROUP BY tw.team_id, tw.team_name, m.toss_decision
ORDER BY conversion_pct DESC, tosses_won DESC;
""",
    },
]
