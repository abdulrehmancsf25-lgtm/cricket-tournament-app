"""Curated Analytical SQL Query Catalog - Part 2 (50 Queries).

Covers:
- Teams & Standings - Part 2 (7 queries; total 15)
- Matches & Venues (15 queries)
- Tournaments, Squads & Operations (16 queries)
- Advanced Insights (12 queries)

Combined with Part 1, this catalog provides 100 curated queries with
optional cascading Tournament -> Season -> Match filtering.
"""

from database.analytics_catalog_a import (
    ADMIN_ONLY,
    F_INNINGS,
    F_LIMIT,
    F_MATCH,
    F_PLAYER,
    F_SEASON,
    F_TEAM,
    F_TOURNAMENT,
    F_VENUE,
    MANAGEMENT_ROLES,
    OFFICIAL_ROLES,
    PUBLIC_ROLES,
    SCOPE_TS,
    SCOPE_TSM,
)

F_FORMAT = {
    "name": "format", "label": "Format", "type": "select",
    "options_key": "formats", "placeholder": "All Formats",
}
F_MATCH_STATUS = {
    "name": "match_status", "label": "Match Status", "type": "select",
    "options_key": "match_statuses", "placeholder": "All Statuses",
}
F_SEASON_STATUS = {
    "name": "season_status", "label": "Season Status", "type": "select",
    "options_key": "season_statuses", "placeholder": "All Statuses",
}
F_PLAYING_ROLE = {
    "name": "playing_role", "label": "Playing Role", "type": "select",
    "options_key": "playing_roles", "placeholder": "All Roles",
}

QUERIES_PART_2 = [
    # =========================================================================
    # TEAMS & STANDINGS - PART 2 (7 Queries)
    # =========================================================================
    {
        "id": "team_venue_record",
        "title": "Team Performance by Venue",
        "category": "Teams & Standings",
        "page_key": "analytics_teams",
        "description": "Each team's win-loss record at every stadium played.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_VENUE],
        "viz": {"type": "heatmap", "x": "venue_name", "y": "team_name", "z": "wins", "title": "Team Wins by Venue"},
        "sql": """
SELECT
    v.venue_name,
    tm.team_name,
    COUNT(*) AS matches,
    SUM(m.winner_team_id = tm.team_id) AS wins,
    ROUND(100.0 * SUM(m.winner_team_id = tm.team_id) / NULLIF(SUM(m.winner_team_id IS NOT NULL), 0), 1) AS win_pct
FROM Matches m
JOIN Seasons s ON s.season_id = m.season_id
JOIN Teams tm  ON tm.team_id IN (m.home_team_id, m.away_team_id)
JOIN Venues v  ON v.venue_id = m.venue_id
WHERE m.winner_team_id IS NOT NULL
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(venue_id)s IS NULL OR v.venue_id = %(venue_id)s)
GROUP BY v.venue_id, v.venue_name, tm.team_id, tm.team_name
ORDER BY v.venue_name, wins DESC;
""",
    },
    {
        "id": "team_phase_scoring",
        "title": "Team Scoring by Match Phase",
        "category": "Teams & Standings",
        "page_key": "analytics_teams",
        "description": "Compares team scoring rates across Powerplay, Middle, and Death overs.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "grouped_bar", "x": "team_name", "y": ["runs", "run_rate"], "title": "Team Runs & Run Rate by Phase"},
        "sql": """
WITH phase AS (
    SELECT i.batting_team_id AS team_id,
           CASE WHEN d.over_number <= 6  THEN 'Powerplay'
                WHEN d.over_number <= 15 THEN 'Middle'
                ELSE 'Death'
           END AS phase,
           d.runs_off_bat + d.extras_runs + COALESCE(d.secondary_extras_runs, 0) AS runs,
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
    tm.team_name,
    ph.phase,
    SUM(ph.runs) AS runs,
    SUM(ph.is_legal_ball) AS legal_balls,
    ROUND(SUM(ph.runs) * 6.0 / NULLIF(SUM(ph.is_legal_ball), 0), 2) AS run_rate
FROM phase ph
JOIN Teams tm ON tm.team_id = ph.team_id
GROUP BY tm.team_id, tm.team_name, ph.phase
ORDER BY tm.team_name, FIELD(ph.phase, 'Powerplay', 'Middle', 'Death');
""",
    },
    {
        "id": "team_best_chasers",
        "title": "Best Run-Chasing Teams",
        "category": "Teams & Standings",
        "page_key": "analytics_teams",
        "description": "Teams ranked by wins achieved while batting second.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "bar", "x": "team_name", "y": "successful_chases", "title": "Successful Run Chases by Team"},
        "sql": """
SELECT
    tm.team_name,
    COUNT(*) AS chase_innings,
    SUM(m.winner_team_id = i.batting_team_id) AS successful_chases,
    ROUND(100.0 * SUM(m.winner_team_id = i.batting_team_id) / NULLIF(COUNT(*), 0), 1) AS chase_win_pct
FROM Matches m
JOIN Seasons s ON s.season_id = m.season_id
JOIN Innings i ON i.match_id = m.match_id
              AND i.innings_number = 2
              AND i.is_super_over = FALSE
JOIN Teams tm  ON tm.team_id = i.batting_team_id
WHERE m.status = 'completed'
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
GROUP BY tm.team_id, tm.team_name
ORDER BY successful_chases DESC, chase_win_pct DESC;
""",
    },
    {
        "id": "team_extras_discipline",
        "title": "Extras Conceded by Team",
        "category": "Teams & Standings",
        "page_key": "analytics_teams",
        "description": "Bowling sides ranked by total extras given away and extras per over.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "grouped_bar", "x": "bowling_team", "y": ["extras_conceded", "extras_per_over"], "title": "Extras Conceded by Bowling Team"},
        "sql": """
SELECT
    tm.team_name AS bowling_team,
    SUM(d.extras_runs + COALESCE(d.secondary_extras_runs, 0)) AS extras_conceded,
    SUM(d.is_legal_ball) AS legal_balls,
    ROUND(6.0 * SUM(d.extras_runs + COALESCE(d.secondary_extras_runs, 0)) / NULLIF(SUM(d.is_legal_ball), 0), 2) AS extras_per_over
FROM Deliveries d
JOIN Innings i ON i.innings_id = d.innings_id
JOIN Matches m ON m.match_id = i.match_id
JOIN Seasons s ON s.season_id = m.season_id
JOIN Teams tm  ON tm.team_id = i.bowling_team_id
WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY tm.team_id, tm.team_name
ORDER BY extras_conceded DESC, extras_per_over DESC;
""",
    },
    {
        "id": "team_biggest_wins",
        "title": "Biggest Victory Margins",
        "category": "Teams & Standings",
        "page_key": "analytics_teams",
        "description": "Largest wins by runs or wickets based on match result summaries.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "hbar", "x": "margin", "y": "winner", "title": "Largest Win Margins"},
        "sql": """
SELECT
    DATE(m.match_date) AS match_date,
    win.team_name AS winner,
    m.result_summary,
    CAST(REGEXP_SUBSTR(m.result_summary, '[0-9]+') AS UNSIGNED) AS margin,
    CASE WHEN LOWER(m.result_summary) LIKE '%run%' THEN 'runs'
         WHEN LOWER(m.result_summary) LIKE '%wicket%' THEN 'wickets'
         ELSE 'other'
    END AS margin_unit
FROM Matches m
JOIN Seasons s  ON s.season_id = m.season_id
JOIN Teams win  ON win.team_id = m.winner_team_id
WHERE m.winner_team_id IS NOT NULL
  AND m.result_summary IS NOT NULL
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
ORDER BY margin DESC;
""",
    },
    {
        "id": "team_nrr_audit",
        "title": "Net Run Rate Breakdown & Check",
        "category": "Teams & Standings",
        "page_key": "analytics_teams",
        "description": "Compares each team's run rate scored against run rate conceded and checks stored NRR.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "bar", "x": "team_name", "y": "computed_nrr", "title": "Computed Net Run Rate by Team"},
        "sql": """
WITH inn_eff AS (
    SELECT i.innings_id, i.batting_team_id, i.bowling_team_id,
           sc.total_runs,
           CASE
               WHEN t.format <> 'Test' AND sc.wickets_lost >= 10
                    AND COALESCE(m.overs_per_innings,
                        CASE t.format WHEN 'T10' THEN 10 WHEN 'T20' THEN 20 WHEN 'ODI' THEN 50 ELSE 0 END) > 0
               THEN GREATEST(
                   sc.balls_played,
                   COALESCE(m.overs_per_innings,
                       CASE t.format WHEN 'T10' THEN 10 WHEN 'T20' THEN 20 WHEN 'ODI' THEN 50 ELSE 0 END) * 6
               )
               ELSE sc.balls_played
           END AS eff_balls
    FROM Innings i
    JOIN Matches m     ON m.match_id = i.match_id
    JOIN Seasons s     ON s.season_id = m.season_id
    JOIN Tournaments t ON t.tournament_id = s.tournament_id
    JOIN Scorecards sc ON sc.innings_id = i.innings_id
    WHERE m.status = 'completed'
      AND COALESCE(m.result_type, 'runs') <> 'no_result'
      AND i.is_super_over = FALSE
      AND sc.balls_played > 0
      AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
),
sides AS (
    SELECT innings_id, 'batting' AS side, batting_team_id AS team_id, total_runs, eff_balls AS balls_played
    FROM inn_eff
    UNION ALL
    SELECT innings_id, 'bowling' AS side, bowling_team_id AS team_id, total_runs, eff_balls AS balls_played
    FROM inn_eff
),
rates AS (
    SELECT team_id,
           SUM(CASE WHEN side = 'batting' THEN total_runs ELSE 0 END) * 6.0
             / NULLIF(SUM(CASE WHEN side = 'batting' THEN balls_played ELSE 0 END), 0) AS rr_for,
           SUM(CASE WHEN side = 'bowling' THEN total_runs ELSE 0 END) * 6.0
             / NULLIF(SUM(CASE WHEN side = 'bowling' THEN balls_played ELSE 0 END), 0) AS rr_against
    FROM sides
    GROUP BY team_id
),
stored_standings AS (
    SELECT st.team_id, ROUND(AVG(st.net_run_rate), 3) AS stored_nrr
    FROM Standings st
    JOIN Seasons s ON s.season_id = st.season_id
    WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR st.season_id = %(season_id)s)
    GROUP BY st.team_id
)
SELECT
    tm.team_name,
    ROUND(r.rr_for, 3) AS run_rate_for,
    ROUND(r.rr_against, 3) AS run_rate_against,
    ROUND(r.rr_for - r.rr_against, 3) AS computed_nrr,
    ss.stored_nrr,
    ROUND(r.rr_for - r.rr_against - ss.stored_nrr, 3) AS difference
FROM rates r
JOIN Teams tm               ON tm.team_id = r.team_id
LEFT JOIN stored_standings ss ON ss.team_id = r.team_id
ORDER BY computed_nrr DESC;
""",
    },
    {
        "id": "team_coach_win_rate",
        "title": "Head Coach Experience vs Win Rate",
        "category": "Teams & Standings",
        "page_key": "analytics_teams",
        "description": "Compares each head coach's years of experience against their team's match win rate.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "scatter", "x": "experience_years", "y": "win_pct", "text": "team_name", "title": "Coach Experience vs Team Win %"},
        "sql": """
WITH team_match AS (
    SELECT m.home_team_id AS team_id, m.winner_team_id, m.status
    FROM Matches m
    JOIN Seasons s ON s.season_id = m.season_id
    WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
    UNION ALL
    SELECT m.away_team_id, m.winner_team_id, m.status
    FROM Matches m
    JOIN Seasons s ON s.season_id = m.season_id
    WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
),
win_rate AS (
    SELECT team_id,
           SUM(status = 'completed' AND winner_team_id = team_id) AS wins,
           SUM(status = 'completed') AS completed
    FROM team_match
    GROUP BY team_id
)
SELECT
    t.team_name,
    c.full_name AS head_coach,
    c.experience_years,
    COALESCE(wr.wins, 0) AS wins,
    COALESCE(wr.completed, 0) AS completed_matches,
    ROUND(100.0 * COALESCE(wr.wins, 0) / NULLIF(wr.completed, 0), 1) AS win_pct
FROM Coaches c
JOIN Teams t         ON t.team_id = c.team_id
LEFT JOIN win_rate wr ON wr.team_id = t.team_id
WHERE LOWER(c.coach_role) LIKE '%head%'
ORDER BY win_pct DESC, c.experience_years DESC;
""",
    },

    # =========================================================================
    # MATCHES & VENUES ANALYTICS (15 Queries)
    # =========================================================================
    {
        "id": "mat_schedule_results",
        "title": "Match Schedule & Results",
        "category": "Matches & Venues",
        "page_key": "analytics_matches",
        "description": "Complete list of upcoming, live, and completed matches with venues and outcomes.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_MATCH_STATUS, F_TEAM],
        "viz": {"type": "table_only", "title": "Match Schedule & Results"},
        "sql": """
SELECT
    t.tournament_name,
    s.season_label,
    DATE_FORMAT(m.match_date, '%Y-%m-%d %H:%i') AS kickoff,
    hm.team_name AS home_team,
    aw.team_name AS away_team,
    v.venue_name,
    m.stage,
    m.status,
    COALESCE(win.team_name, '-') AS winner,
    COALESCE(m.result_summary, '-') AS result
FROM Tournaments t
JOIN Seasons s  ON s.tournament_id = t.tournament_id
JOIN Matches m  ON m.season_id = s.season_id
JOIN Teams hm   ON hm.team_id = m.home_team_id
JOIN Teams aw   ON aw.team_id = m.away_team_id
JOIN Venues v   ON v.venue_id = m.venue_id
LEFT JOIN Teams win ON win.team_id = m.winner_team_id
WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(match_status)s IS NULL OR m.status = %(match_status)s)
  AND (%(team_id)s IS NULL OR m.home_team_id = %(team_id)s OR m.away_team_id = %(team_id)s)
ORDER BY m.match_date DESC;
""",
    },
    {
        "id": "mat_innings_scorecards",
        "title": "Match Innings Scorecards",
        "category": "Matches & Venues",
        "page_key": "analytics_matches",
        "description": "Innings totals, wickets lost, overs played, extras, and run rates across matches.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "grouped_bar", "x": "batting_team", "y": ["total_runs", "wickets_lost"], "title": "Innings Totals & Wickets"},
        "sql": """
SELECT
    DATE(m.match_date) AS match_date,
    i.innings_number,
    tm.team_name AS batting_team,
    sc.total_runs,
    sc.wickets_lost,
    CONCAT(FLOOR(sc.balls_played / 6), '.', sc.balls_played MOD 6) AS overs,
    sc.extras,
    ROUND(sc.total_runs * 6.0 / NULLIF(sc.balls_played, 0), 2) AS run_rate
FROM Innings i
JOIN Matches m     ON m.match_id = i.match_id
JOIN Seasons s     ON s.season_id = m.season_id
JOIN Teams tm      ON tm.team_id = i.batting_team_id
JOIN Scorecards sc ON sc.innings_id = i.innings_id
WHERE i.is_super_over = FALSE
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
ORDER BY m.match_date DESC, i.innings_number ASC;
""",
    },
    {
        "id": "mat_venue_usage",
        "title": "Matches Hosted per Venue",
        "category": "Matches & Venues",
        "page_key": "analytics_matches",
        "description": "Ground usage summary showing total matches hosted, completed, and abandoned.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "grouped_bar", "x": "venue_name", "y": ["matches_hosted", "completed", "abandoned"], "title": "Matches Hosted by Venue"},
        "sql": """
SELECT
    v.venue_name,
    v.city,
    v.capacity,
    COUNT(*) AS matches_hosted,
    SUM(m.status = 'completed') AS completed,
    SUM(m.status = 'abandoned') AS abandoned
FROM Matches m
JOIN Seasons s ON s.season_id = m.season_id
JOIN Venues v  ON v.venue_id = m.venue_id
WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
GROUP BY v.venue_id, v.venue_name, v.city, v.capacity
ORDER BY matches_hosted DESC, v.venue_name ASC;
""",
    },
    {
        "id": "mat_status_by_stage",
        "title": "Matches by Stage & Status",
        "category": "Matches & Venues",
        "page_key": "analytics_matches",
        "description": "Count of scheduled, live, completed, and abandoned matches across competition stages.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "bar", "x": "stage", "y": "match_count", "title": "Matches by Stage"},
        "sql": """
SELECT
    m.stage,
    m.status,
    COUNT(*) AS match_count
FROM Matches m
JOIN Seasons s ON s.season_id = m.season_id
WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
GROUP BY m.stage, m.status
ORDER BY m.stage, match_count DESC;
""",
    },
    {
        "id": "mat_venue_par_scores",
        "title": "Average First-Innings Score by Venue",
        "category": "Matches & Venues",
        "page_key": "analytics_matches",
        "description": "Average and highest first-innings totals at each ground to estimate par scores.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "grouped_bar", "x": "venue_name", "y": ["avg_first_innings", "highest_first_innings"], "title": "First-Innings Par Scores by Venue"},
        "sql": """
SELECT
    v.venue_name,
    COUNT(*) AS first_innings_played,
    ROUND(AVG(sc.total_runs), 1) AS avg_first_innings,
    MAX(sc.total_runs) AS highest_first_innings,
    ROUND(AVG(sc.wickets_lost), 1) AS avg_wickets
FROM Innings i
JOIN Matches m     ON m.match_id = i.match_id
JOIN Seasons s     ON s.season_id = m.season_id
JOIN Venues v      ON v.venue_id = m.venue_id
JOIN Scorecards sc ON sc.innings_id = i.innings_id
WHERE i.innings_number = 1
  AND i.is_super_over = FALSE
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
GROUP BY v.venue_id, v.venue_name
ORDER BY avg_first_innings DESC;
""",
    },
    {
        "id": "mat_first_vs_second",
        "title": "Batting First vs Batting Second",
        "category": "Matches & Venues",
        "page_key": "analytics_matches",
        "description": "Compares average runs, wickets lost, and run rate in 1st innings versus 2nd innings.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "grouped_bar", "x": "innings_label", "y": ["avg_runs", "avg_run_rate"], "title": "1st vs 2nd Innings Scoring"},
        "sql": """
SELECT
    CONCAT('Innings ', i.innings_number) AS innings_label,
    COUNT(*) AS innings_count,
    ROUND(AVG(sc.total_runs), 1) AS avg_runs,
    ROUND(AVG(sc.wickets_lost), 1) AS avg_wickets,
    ROUND(AVG(sc.total_runs * 6.0 / NULLIF(sc.balls_played, 0)), 2) AS avg_run_rate
FROM Innings i
JOIN Matches m     ON m.match_id = i.match_id
JOIN Seasons s     ON s.season_id = m.season_id
JOIN Scorecards sc ON sc.innings_id = i.innings_id
WHERE i.is_super_over = FALSE
  AND sc.balls_played > 0
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
GROUP BY i.innings_number
ORDER BY i.innings_number;
""",
    },
    {
        "id": "mat_pitch_scoring",
        "title": "Scoring & Wickets by Pitch Type",
        "category": "Matches & Venues",
        "page_key": "analytics_matches",
        "description": "Shows how dry, green, flat, or balanced pitches impact average totals and run rates.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "grouped_bar", "x": "pitch_type", "y": ["avg_innings_score", "avg_run_rate"], "title": "Scoring by Pitch Type"},
        "sql": """
SELECT
    COALESCE(v.pitch_type, 'Unspecified') AS pitch_type,
    COUNT(*) AS innings_played,
    ROUND(AVG(sc.total_runs), 1) AS avg_innings_score,
    ROUND(AVG(sc.wickets_lost), 1) AS avg_wickets,
    ROUND(AVG(sc.total_runs * 6.0 / NULLIF(sc.balls_played, 0)), 2) AS avg_run_rate
FROM Venues v
JOIN Matches m     ON m.venue_id = v.venue_id
JOIN Seasons s     ON s.season_id = m.season_id
JOIN Innings i     ON i.match_id = m.match_id AND i.is_super_over = FALSE
JOIN Scorecards sc ON sc.innings_id = i.innings_id
WHERE sc.balls_played > 0
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
GROUP BY COALESCE(v.pitch_type, 'Unspecified')
ORDER BY avg_run_rate DESC;
""",
    },
    {
        "id": "mat_extras_by_type",
        "title": "Extras Breakdown by Type",
        "category": "Matches & Venues",
        "page_key": "analytics_matches",
        "description": "Breaks down wides, no-balls, byes, leg-byes, and penalty runs conceded per team.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "bar", "x": "extras_type", "y": "runs_given", "title": "Extra Runs by Type"},
        "sql": """
SELECT
    tm.team_name AS bowling_team,
    d.extras_type,
    COUNT(*) AS occurrences,
    SUM(d.extras_runs) AS runs_given
FROM Deliveries d
JOIN Innings i ON i.innings_id = d.innings_id
JOIN Matches m ON m.match_id = i.match_id
JOIN Seasons s ON s.season_id = m.season_id
JOIN Teams tm  ON tm.team_id = i.bowling_team_id
WHERE d.extras_type <> 'none'
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY tm.team_id, tm.team_name, d.extras_type
ORDER BY runs_given DESC, tm.team_name ASC;
""",
    },
    {
        "id": "mat_runs_per_over",
        "title": "Average Runs per Over",
        "category": "Matches & Venues",
        "page_key": "analytics_matches",
        "description": "Average scoring tempo and highest score recorded at each over number.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "grouped_bar", "x": "over_number", "y": ["avg_runs_in_over", "best_over"], "title": "Average & Best Runs per Over"},
        "sql": """
WITH per_over AS (
    SELECT i.innings_id, d.over_number,
           SUM(d.runs_off_bat + d.extras_runs + COALESCE(d.secondary_extras_runs, 0)) AS over_runs
    FROM Deliveries d
    JOIN Innings i ON i.innings_id = d.innings_id
    JOIN Matches m ON m.match_id = i.match_id
    JOIN Seasons s ON s.season_id = m.season_id
    WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
    GROUP BY i.innings_id, d.over_number
)
SELECT
    over_number,
    COUNT(*) AS overs_bowled,
    ROUND(AVG(over_runs), 1) AS avg_runs_in_over,
    MAX(over_runs) AS best_over
FROM per_over
GROUP BY over_number
ORDER BY over_number;
""",
    },
    {
        "id": "mat_wickets_per_over",
        "title": "Wickets Fallen per Over",
        "category": "Matches & Venues",
        "page_key": "analytics_matches",
        "description": "Shows which overs produce the most wickets across matches.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "bar", "x": "over_number", "y": "wickets_fallen", "title": "Wickets by Over Number"},
        "sql": """
SELECT
    d.over_number,
    COUNT(*) AS wickets_fallen,
    COUNT(DISTINCT i.innings_id) AS innings_involved,
    ROUND(1.0 * COUNT(*) / NULLIF(COUNT(DISTINCT i.innings_id), 0), 2) AS wkts_per_innings
FROM Wickets w
JOIN Deliveries d ON d.delivery_id = w.delivery_id
JOIN Innings i    ON i.innings_id = d.innings_id
JOIN Matches m    ON m.match_id = i.match_id
JOIN Seasons s    ON s.season_id = m.season_id
WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY d.over_number
ORDER BY d.over_number;
""",
    },
    {
        "id": "mat_biggest_overs",
        "title": "Highest-Scoring Overs",
        "category": "Matches & Venues",
        "page_key": "analytics_matches",
        "description": "Most explosive overs with runs scored, boundaries hit, and bowler.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_MATCH, F_LIMIT],
        "viz": {"type": "hbar", "x": "over_runs", "y": "over_label", "title": "Highest-Scoring Overs"},
        "sql": """
SELECT
    CONCAT('Over ', d.over_number, ' (', p.full_name, ')') AS over_label,
    DATE(m.match_date) AS match_date,
    d.over_number,
    p.full_name AS bowler,
    SUM(d.runs_off_bat + d.extras_runs + COALESCE(d.secondary_extras_runs, 0)) AS over_runs,
    SUM(d.is_boundary) AS boundaries
FROM Deliveries d
JOIN Innings i ON i.innings_id = d.innings_id
JOIN Matches m ON m.match_id = i.match_id
JOIN Seasons s ON s.season_id = m.season_id
JOIN Players p ON p.player_id = d.bowler_id
WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY m.match_id, m.match_date, i.innings_id, d.over_number, p.player_id, p.full_name
ORDER BY over_runs DESC, boundaries DESC
LIMIT %(limit)s;
""",
    },
    {
        "id": "mat_manhattan",
        "title": "Over-by-Over Runs & Wickets",
        "category": "Matches & Venues",
        "page_key": "analytics_matches",
        "description": "Classic Manhattan view showing runs, boundaries, and wickets in each over.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_MATCH, F_INNINGS],
        "viz": {"type": "grouped_bar", "x": "over_number", "y": ["over_runs", "wickets_in_over"], "title": "Runs & Wickets per Over"},
        "sql": """
SELECT
    CONCAT('Inn ', i.innings_number, ' · ', tm.team_name) AS innings,
    d.over_number,
    SUM(d.runs_off_bat + d.extras_runs + COALESCE(d.secondary_extras_runs, 0)) AS over_runs,
    SUM(d.is_boundary) AS boundaries,
    COUNT(w.wicket_id) AS wickets_in_over
FROM Deliveries d
JOIN Innings i      ON i.innings_id = d.innings_id
JOIN Matches m      ON m.match_id = i.match_id
JOIN Seasons s      ON s.season_id = m.season_id
JOIN Teams tm       ON tm.team_id = i.batting_team_id
LEFT JOIN Wickets w ON w.delivery_id = d.delivery_id AND w.dismissal_type <> 'retired_hurt'
WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
  AND (%(innings_id)s IS NULL OR d.innings_id = %(innings_id)s)
GROUP BY d.innings_id, i.innings_number, tm.team_name, d.over_number
ORDER BY d.innings_id, d.over_number;
""",
    },
    {
        "id": "mat_collapses",
        "title": "Batting Collapses (2+ Wickets in an Over)",
        "category": "Matches & Venues",
        "page_key": "analytics_matches",
        "description": "Overs where two or more wickets fell, listing the dismissed batters.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "table_only", "title": "Multi-Wicket Overs"},
        "sql": """
SELECT
    DATE(m.match_date) AS match_date,
    tm.team_name AS batting_team,
    d.over_number,
    COUNT(*) AS wickets_in_over,
    GROUP_CONCAT(p.full_name ORDER BY w.wicket_id SEPARATOR ', ') AS batters_dismissed
FROM Wickets w
JOIN Deliveries d ON d.delivery_id = w.delivery_id
JOIN Innings i    ON i.innings_id = d.innings_id
JOIN Matches m    ON m.match_id = i.match_id
JOIN Seasons s    ON s.season_id = m.season_id
JOIN Teams tm     ON tm.team_id = i.batting_team_id
JOIN Players p    ON p.player_id = w.batter_out_id
WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY m.match_id, m.match_date, i.innings_id, tm.team_name, d.over_number
HAVING COUNT(*) >= 2
ORDER BY wickets_in_over DESC, m.match_date DESC, d.over_number ASC;
""",
    },
    {
        "id": "mat_super_overs",
        "title": "Super Over History",
        "category": "Matches & Venues",
        "page_key": "analytics_matches",
        "description": "Every super over played with venue, batting team, runs, and wickets lost.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "table_only", "title": "Super Over History"},
        "sql": """
SELECT
    DATE(m.match_date) AS match_date,
    v.venue_name,
    i.innings_number,
    tm.team_name AS batting_team,
    COALESCE(sc.total_runs, 0) AS total_runs,
    COALESCE(sc.wickets_lost, 0) AS wickets_lost
FROM Innings i
JOIN Matches m      ON m.match_id = i.match_id
JOIN Seasons s      ON s.season_id = m.season_id
JOIN Teams tm       ON tm.team_id = i.batting_team_id
LEFT JOIN Venues v      ON v.venue_id = m.venue_id
LEFT JOIN Scorecards sc ON sc.innings_id = i.innings_id
WHERE i.is_super_over = TRUE
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
ORDER BY m.match_date DESC, i.innings_number ASC;
""",
    },
    {
        "id": "mat_scorecard_audit",
        "title": "Scorecard Accuracy Check",
        "category": "Matches & Venues",
        "page_key": "analytics_matches",
        "description": "Verifies whether stored scorecard totals match ball-by-ball deliveries and flags any differences.",
        "allowed_roles": OFFICIAL_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "table_only", "title": "Scorecard vs Deliveries Check"},
        "sql": """
WITH deliv_agg AS (
    SELECT
        d.innings_id,
        SUM(d.runs_off_bat + d.extras_runs + COALESCE(d.secondary_extras_runs, 0)) AS delivery_runs
    FROM Deliveries d
    GROUP BY d.innings_id
),
wkt_agg AS (
    SELECT
        d2.innings_id,
        COUNT(*) AS wickets_count
    FROM Deliveries d2
    JOIN Wickets w ON w.delivery_id = d2.delivery_id
    WHERE w.dismissal_type <> 'retired_hurt'
    GROUP BY d2.innings_id
),
pen_agg AS (
    SELECT
        pen.run_penalty_innings_id AS innings_id,
        SUM(COALESCE(pen.runs_penalized, 0)) AS penalty_runs
    FROM Penalties pen
    WHERE pen.run_penalty_innings_id IS NOT NULL
      AND pen.penalty_type = 'run_penalty'
      AND COALESCE(pen.status, 'Active') NOT IN ('Rescinded', 'Cancelled')
    GROUP BY pen.run_penalty_innings_id
)
SELECT
    i.innings_id,
    DATE(m.match_date) AS match_date,
    tm.team_name AS batting_team,
    sc.total_runs AS stored_runs,
    COALESCE(da.delivery_runs, 0) + COALESCE(pa_pen.penalty_runs, 0) AS ball_by_ball_runs,
    sc.total_runs - (COALESCE(da.delivery_runs, 0) + COALESCE(pa_pen.penalty_runs, 0)) AS run_difference,
    sc.wickets_lost AS stored_wickets,
    COALESCE(wa.wickets_count, 0) AS recorded_wickets
FROM Innings i
JOIN Matches m           ON m.match_id = i.match_id
JOIN Seasons s           ON s.season_id = m.season_id
JOIN Teams tm            ON tm.team_id = i.batting_team_id
JOIN Scorecards sc       ON sc.innings_id = i.innings_id
LEFT JOIN deliv_agg da   ON da.innings_id = i.innings_id
LEFT JOIN wkt_agg wa     ON wa.innings_id = i.innings_id
LEFT JOIN pen_agg pa_pen ON pa_pen.innings_id = i.innings_id
WHERE i.scoring_mode = 'live'
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
  AND (
      sc.total_runs <> (COALESCE(da.delivery_runs, 0) + COALESCE(pa_pen.penalty_runs, 0))
      OR sc.wickets_lost <> COALESCE(wa.wickets_count, 0)
  )
ORDER BY m.match_date DESC;
""",
    },

    # =========================================================================
    # TOURNAMENTS, SQUADS & OPERATIONS (16 Queries)
    # =========================================================================
    {
        "id": "ops_overview_kpi",
        "title": "Tournament & Season Summary",
        "category": "Tournaments & Squads",
        "page_key": "analytics_tournaments",
        "description": "At-a-glance totals of tournaments, seasons, registrations, and match completion.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_FORMAT],
        "viz": {"type": "kpi", "title": "Competition Summary"},
        "sql": """
WITH t_agg AS (
    SELECT COUNT(*) AS tournaments
    FROM Tournaments
    WHERE (%(format)s IS NULL OR format = %(format)s)
),
s_agg AS (
    SELECT
        COUNT(*) AS seasons,
        SUM(s.status = 'ongoing') AS ongoing_seasons,
        SUM(s.status = 'completed') AS completed_seasons
    FROM Seasons s
    JOIN Tournaments t ON t.tournament_id = s.tournament_id
    WHERE (%(format)s IS NULL OR t.format = %(format)s)
),
m_agg AS (
    SELECT
        COUNT(*) AS total_matches,
        SUM(m.status = 'completed') AS completed_matches,
        SUM(m.status = 'scheduled' AND m.match_date >= NOW()) AS upcoming_matches
    FROM Matches m
    JOIN Seasons s     ON s.season_id = m.season_id
    JOIN Tournaments t ON t.tournament_id = s.tournament_id
    WHERE (%(format)s IS NULL OR t.format = %(format)s)
),
r_agg AS (
    SELECT
        SUM(tr.status = 'approved') AS approved_teams,
        SUM(tr.status = 'pending') AS pending_teams
    FROM TeamRegistrations tr
    JOIN Seasons s     ON s.season_id = tr.season_id
    JOIN Tournaments t ON t.tournament_id = s.tournament_id
    WHERE (%(format)s IS NULL OR t.format = %(format)s)
)
SELECT
    ta.tournaments,
    sa.seasons,
    sa.ongoing_seasons,
    ma.total_matches,
    ma.completed_matches,
    ma.upcoming_matches,
    COALESCE(ra.approved_teams, 0) AS approved_registrations,
    ROUND(ma.completed_matches * 100.0 / NULLIF(ma.total_matches, 0), 1) AS completion_pct
FROM t_agg ta
CROSS JOIN s_agg sa
CROSS JOIN m_agg ma
CROSS JOIN r_agg ra;
""",
    },
    {
        "id": "ops_season_progress",
        "title": "Season Progress & Completion",
        "category": "Tournaments & Squads",
        "page_key": "analytics_tournaments",
        "description": "Tracks each season's status, total fixtures, completed games, and completion percentage.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON_STATUS],
        "viz": {"type": "grouped_bar", "x": "season_title", "y": ["completed_matches", "scheduled_matches"], "title": "Season Match Progress"},
        "sql": """
SELECT
    CONCAT(t.tournament_name, ' (', s.season_label, ')') AS season_title,
    t.format,
    s.status AS season_status,
    s.start_date,
    s.end_date,
    COUNT(m.match_id) AS total_matches,
    SUM(m.status = 'completed') AS completed_matches,
    SUM(m.status = 'scheduled') AS scheduled_matches,
    ROUND(SUM(m.status = 'completed') * 100.0 / NULLIF(COUNT(m.match_id), 0), 1) AS completion_pct
FROM Seasons s
JOIN Tournaments t ON t.tournament_id = s.tournament_id
LEFT JOIN Matches m ON m.season_id = s.season_id
WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
  AND (%(season_status)s IS NULL OR s.status = %(season_status)s)
GROUP BY s.season_id, t.tournament_name, s.season_label, t.format, s.status, s.start_date, s.end_date
ORDER BY s.start_date DESC;
""",
    },
    {
        "id": "ops_format_comparison",
        "title": "Scoring Across Cricket Formats",
        "category": "Tournaments & Squads",
        "page_key": "analytics_tournaments",
        "description": "Compares average scores, wickets lost, and run rates across T10, T20, ODI, Test, and Custom formats.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_FORMAT],
        "viz": {"type": "grouped_bar", "x": "format", "y": ["avg_innings_score", "avg_run_rate"], "title": "Average Score & Run Rate by Format"},
        "sql": """
SELECT
    t.format,
    COUNT(DISTINCT m.match_id) AS matches_played,
    ROUND(AVG(sc.total_runs), 1) AS avg_innings_score,
    ROUND(AVG(sc.wickets_lost), 1) AS avg_wickets,
    ROUND(AVG(sc.total_runs * 6.0 / NULLIF(sc.balls_played, 0)), 2) AS avg_run_rate
FROM Tournaments t
JOIN Seasons s     ON s.tournament_id = t.tournament_id
JOIN Matches m     ON m.season_id = s.season_id
JOIN Innings i     ON i.match_id = m.match_id AND i.is_super_over = FALSE
JOIN Scorecards sc ON sc.innings_id = i.innings_id
WHERE sc.balls_played > 0
  AND (%(format)s IS NULL OR t.format = %(format)s)
GROUP BY t.format
ORDER BY avg_run_rate DESC;
""",
    },
    {
        "id": "ops_squad_list",
        "title": "Current Team Squads",
        "category": "Tournaments & Squads",
        "page_key": "analytics_tournaments",
        "description": "Active contracted players with playing role, jersey number, and contract period.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TEAM, F_PLAYING_ROLE],
        "viz": {"type": "table_only", "title": "Current Team Squads"},
        "sql": """
SELECT
    t.team_name,
    p.full_name,
    p.playing_role,
    pc.jersey_number,
    pc.start_date,
    COALESCE(CAST(pc.end_date AS CHAR), 'Open-ended') AS contract_end
FROM PlayerContracts pc
JOIN Players p ON p.player_id = pc.player_id
JOIN Teams t   ON t.team_id = pc.team_id
WHERE (pc.end_date IS NULL OR pc.end_date >= CURDATE())
  AND (%(team_id)s IS NULL OR t.team_id = %(team_id)s)
  AND (%(playing_role)s IS NULL OR p.playing_role = %(playing_role)s)
ORDER BY t.team_name, pc.jersey_number, p.full_name;
""",
    },
    {
        "id": "ops_officials_workload",
        "title": "Match Officials Workload",
        "category": "Tournaments & Squads",
        "page_key": "analytics_tournaments",
        "description": "Counts matches officiated and roles covered by each umpire, referee, and scorer.",
        "allowed_roles": OFFICIAL_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "bar", "x": "username", "y": "matches_officiated", "title": "Matches Officiated"},
        "sql": """
SELECT
    u.username,
    COUNT(DISTINCT mo.match_id) AS matches_officiated,
    COUNT(*) AS total_assignments,
    GROUP_CONCAT(DISTINCT mo.official_role ORDER BY mo.official_role SEPARATOR ', ') AS roles
FROM MatchOfficials mo
JOIN Matches m ON m.match_id = mo.match_id
JOIN Seasons s ON s.season_id = m.season_id
JOIN Users u   ON u.user_id = mo.user_id
WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY u.user_id, u.username
ORDER BY matches_officiated DESC, u.username ASC;
""",
    },
    {
        "id": "ops_awards_list",
        "title": "Season & Match Awards",
        "category": "Tournaments & Squads",
        "page_key": "analytics_tournaments",
        "description": "Every player and team award handed out across tournaments and seasons.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "table_only", "title": "Awards Registry"},
        "sql": """
SELECT
    t.tournament_name,
    s.season_label,
    a.award_name,
    COALESCE(p.full_name, tm.team_name) AS recipient,
    CASE WHEN a.player_id IS NOT NULL THEN 'Player' ELSE 'Team' END AS award_level,
    a.awarded_on
FROM Awards a
JOIN Seasons s     ON s.season_id = a.season_id
JOIN Tournaments t ON t.tournament_id = s.tournament_id
LEFT JOIN Players p ON p.player_id = a.player_id
LEFT JOIN Teams tm  ON tm.team_id = a.team_id
WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR a.season_id = %(season_id)s)
ORDER BY a.awarded_on DESC;
""",
    },
    {
        "id": "ops_squad_age",
        "title": "Team Age Profile",
        "category": "Tournaments & Squads",
        "page_key": "analytics_tournaments",
        "description": "Compares average, youngest, and oldest player ages across team squads.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TEAM],
        "viz": {"type": "grouped_bar", "x": "team_name", "y": ["avg_age", "youngest", "oldest"], "title": "Squad Age Profile"},
        "sql": """
SELECT
    t.team_name,
    COUNT(*) AS squad_size,
    ROUND(AVG(TIMESTAMPDIFF(YEAR, p.date_of_birth, CURDATE())), 1) AS avg_age,
    MIN(TIMESTAMPDIFF(YEAR, p.date_of_birth, CURDATE())) AS youngest,
    MAX(TIMESTAMPDIFF(YEAR, p.date_of_birth, CURDATE())) AS oldest
FROM Teams t
JOIN PlayerContracts pc ON pc.team_id = t.team_id
JOIN Players p          ON p.player_id = pc.player_id
WHERE (pc.end_date IS NULL OR pc.end_date >= CURDATE())
  AND p.date_of_birth IS NOT NULL
  AND (%(team_id)s IS NULL OR t.team_id = %(team_id)s)
GROUP BY t.team_id, t.team_name
ORDER BY avg_age ASC;
""",
    },
    {
        "id": "ops_role_balance",
        "title": "Team Playing-Role Balance",
        "category": "Tournaments & Squads",
        "page_key": "analytics_tournaments",
        "description": "Count of batters, bowlers, all-rounders, and wicket-keepers in each squad.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TEAM],
        "viz": {"type": "bar", "x": "playing_role", "y": "players", "title": "Players by Role"},
        "sql": """
SELECT
    t.team_name,
    COALESCE(p.playing_role, 'Unspecified') AS playing_role,
    COUNT(*) AS players
FROM Teams t
JOIN PlayerContracts pc ON pc.team_id = t.team_id
JOIN Players p          ON p.player_id = pc.player_id
WHERE (pc.end_date IS NULL OR pc.end_date >= CURDATE())
  AND (%(team_id)s IS NULL OR t.team_id = %(team_id)s)
GROUP BY t.team_id, t.team_name, COALESCE(p.playing_role, 'Unspecified')
ORDER BY t.team_name, players DESC;
""",
    },
    {
        "id": "ops_team_payroll",
        "title": "Team Payroll Summary",
        "category": "Tournaments & Squads",
        "page_key": "analytics_tournaments",
        "description": "Total payroll, average salary, and highest individual salary per team.",
        "allowed_roles": MANAGEMENT_ROLES,
        "filters": [F_TEAM],
        "viz": {"type": "bar", "x": "team_name", "y": "total_payroll", "title": "Total Payroll by Team"},
        "sql": """
SELECT
    t.team_name,
    COUNT(pc.contract_id) AS contracted_players,
    COALESCE(SUM(pc.salary), 0) AS total_payroll,
    ROUND(AVG(pc.salary), 0) AS avg_salary,
    MAX(pc.salary) AS highest_salary
FROM Teams t
LEFT JOIN PlayerContracts pc ON pc.team_id = t.team_id
  AND (pc.end_date IS NULL OR pc.end_date >= CURDATE())
WHERE (%(team_id)s IS NULL OR t.team_id = %(team_id)s)
GROUP BY t.team_id, t.team_name
ORDER BY total_payroll DESC;
""",
    },
    {
        "id": "ops_top_earners",
        "title": "Highest-Paid Players",
        "category": "Tournaments & Squads",
        "page_key": "analytics_tournaments",
        "description": "Top earning players currently under contract across the league.",
        "allowed_roles": MANAGEMENT_ROLES,
        "filters": [F_TEAM, F_LIMIT],
        "viz": {"type": "hbar", "x": "salary", "y": "full_name", "title": "Highest-Paid Players"},
        "sql": """
SELECT
    p.full_name,
    t.team_name,
    pc.jersey_number,
    pc.salary,
    pc.start_date,
    COALESCE(CAST(pc.end_date AS CHAR), 'Open-ended') AS contract_end
FROM PlayerContracts pc
JOIN Players p ON p.player_id = pc.player_id
JOIN Teams t   ON t.team_id = pc.team_id
WHERE (pc.end_date IS NULL OR pc.end_date >= CURDATE())
  AND (%(team_id)s IS NULL OR t.team_id = %(team_id)s)
ORDER BY pc.salary DESC, p.full_name ASC
LIMIT %(limit)s;
""",
    },
    {
        "id": "ops_player_utilisation",
        "title": "Player Match Appearances",
        "category": "Tournaments & Squads",
        "page_key": "analytics_tournaments",
        "description": "How many matches each player was selected for and how often they made the Playing XI.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_TEAM],
        "viz": {"type": "grouped_bar", "x": "full_name", "y": ["matches_selected", "playing_xi_matches"], "title": "Matches Selected vs Playing XI"},
        "sql": """
SELECT
    p.full_name,
    tm.team_name,
    COUNT(*) AS matches_selected,
    SUM(l.is_playing_xi) AS playing_xi_matches
FROM Seasons s
JOIN Matches m ON m.season_id = s.season_id
JOIN Lineups l ON l.match_id = m.match_id
JOIN Teams tm  ON tm.team_id = l.team_id
JOIN Players p ON p.player_id = l.player_id
WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
  AND (%(team_id)s IS NULL OR tm.team_id = %(team_id)s)
GROUP BY p.player_id, p.full_name, tm.team_name
ORDER BY matches_selected DESC, p.full_name ASC;
""",
    },
    {
        "id": "ops_penalties_fines",
        "title": "Penalties & Disciplinary Log",
        "category": "Tournaments & Squads",
        "page_key": "analytics_tournaments",
        "description": "Disciplinary actions with player, team, penalty type, fine amount, and reason.",
        "allowed_roles": OFFICIAL_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "table_only", "title": "Penalties & Fines"},
        "sql": """
SELECT
    p.full_name,
    COALESCE(tp.team_name, tl.team_name, '-') AS team_name,
    DATE(pen.penalty_date) AS penalty_date,
    pen.penalty_type,
    COALESCE(CAST(pen.fine_amount AS CHAR), '-') AS fine_amount,
    COALESCE(CAST(pen.runs_penalized AS CHAR), '-') AS runs_penalized,
    pen.reason
FROM Penalties pen
JOIN Players p     ON p.player_id = pen.player_id
LEFT JOIN Matches m ON m.match_id = pen.match_id
LEFT JOIN Seasons s ON s.season_id = m.season_id
LEFT JOIN Teams tp  ON tp.team_id = pen.team_id
LEFT JOIN Lineups l ON l.match_id = pen.match_id AND l.player_id = pen.player_id
LEFT JOIN Teams tl  ON tl.team_id = l.team_id
WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR pen.match_id = %(match_id)s)
ORDER BY pen.penalty_date DESC;
""",
    },
    {
        "id": "ops_coaches_directory",
        "title": "Coaching Staff Directory",
        "category": "Tournaments & Squads",
        "page_key": "analytics_tournaments",
        "description": "Every team's coaching staff, roles, hire date, and years of experience.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TEAM],
        "viz": {"type": "hbar", "x": "experience_years", "y": "full_name", "title": "Coaching Experience (Years)"},
        "sql": """
SELECT
    t.team_name,
    c.full_name,
    c.coach_role,
    c.experience_years,
    c.hired_on
FROM Coaches c
JOIN Teams t ON t.team_id = c.team_id
WHERE (%(team_id)s IS NULL OR t.team_id = %(team_id)s)
ORDER BY c.experience_years DESC, t.team_name ASC;
""",
    },
    {
        "id": "ops_monthly_schedule",
        "title": "Matches per Month",
        "category": "Tournaments & Squads",
        "page_key": "analytics_tournaments",
        "description": "Monthly match load showing scheduled games, completed games, and venues used.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "grouped_bar", "x": "month", "y": ["matches_scheduled", "completed"], "title": "Monthly Match Schedule"},
        "sql": """
SELECT
    DATE_FORMAT(m.match_date, '%Y-%m') AS month,
    COUNT(*) AS matches_scheduled,
    COUNT(DISTINCT m.venue_id) AS venues_used,
    SUM(m.status = 'completed') AS completed
FROM Matches m
JOIN Seasons s ON s.season_id = m.season_id
WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
GROUP BY DATE_FORMAT(m.match_date, '%Y-%m')
ORDER BY month ASC;
""",
    },
    {
        "id": "ops_unused_squad",
        "title": "Contracted Players Not Yet Selected",
        "category": "Tournaments & Squads",
        "page_key": "analytics_tournaments",
        "description": "Contracted squad players who have not appeared in any match lineup for the selected season.",
        "allowed_roles": MANAGEMENT_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_TEAM],
        "viz": {"type": "table_only", "title": "Unused Squad Members"},
        "sql": """
SELECT DISTINCT
    t.team_name,
    p.full_name,
    p.playing_role,
    pc.salary
FROM Teams t
JOIN PlayerContracts pc   ON pc.team_id = t.team_id
JOIN Players p            ON p.player_id = pc.player_id
JOIN TeamRegistrations tr ON tr.team_id = t.team_id
JOIN Seasons s            ON s.season_id = tr.season_id
WHERE (pc.end_date IS NULL OR pc.end_date >= CURDATE())
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR tr.season_id = %(season_id)s)
  AND (%(team_id)s IS NULL OR t.team_id = %(team_id)s)
  AND NOT EXISTS (
      SELECT 1
      FROM Lineups l
      JOIN Matches m ON m.match_id = l.match_id
      JOIN Seasons ms ON ms.season_id = m.season_id
      WHERE l.player_id = pc.player_id
        AND l.team_id = pc.team_id
        AND (%(tournament_id)s IS NULL OR ms.tournament_id = %(tournament_id)s)
        AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  )
ORDER BY t.team_name, p.full_name;
""",
    },
    {
        "id": "ops_expiring_contracts",
        "title": "Contracts Expiring Soon (6 Months)",
        "category": "Tournaments & Squads",
        "page_key": "analytics_tournaments",
        "description": "Player contracts ending within the next 6 months, ordered by renewal urgency.",
        "allowed_roles": MANAGEMENT_ROLES,
        "filters": [F_TEAM],
        "viz": {"type": "table_only", "title": "Upcoming Contract Expiries"},
        "sql": """
SELECT
    p.full_name,
    t.team_name,
    pc.end_date,
    DATEDIFF(pc.end_date, CURDATE()) AS days_remaining,
    pc.salary
FROM PlayerContracts pc
JOIN Players p ON p.player_id = pc.player_id
JOIN Teams t   ON t.team_id = pc.team_id
WHERE pc.end_date IS NOT NULL
  AND pc.end_date BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL 6 MONTH)
  AND (%(team_id)s IS NULL OR t.team_id = %(team_id)s)
ORDER BY pc.end_date ASC;
""",
    },

    # =========================================================================
    # ADVANCED INSIGHTS (12 Queries)
    # =========================================================================
    {
        "id": "adv_all_rounders",
        "title": "Top All-Rounders (Runs & Wickets)",
        "category": "Advanced Insights",
        "page_key": "analytics_advanced",
        "description": "Players contributing with both bat and ball, ranked by combined impact points.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "hbar", "x": "impact_points", "y": "full_name", "title": "Top All-Rounders (Impact Points)"},
        "sql": """
SELECT
    p.full_name,
    tm.team_name,
    SUM(pa.runs_scored) AS runs,
    SUM(pa.wickets_taken) AS wickets,
    (SUM(pa.runs_scored) + 20 * SUM(pa.wickets_taken)) AS impact_points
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
HAVING SUM(pa.runs_scored) > 0 AND SUM(pa.wickets_taken) > 0
ORDER BY impact_points DESC;
""",
    },
    {
        "id": "adv_u20_talent",
        "title": "Emerging Under-20 Performers",
        "category": "Advanced Insights",
        "page_key": "analytics_advanced",
        "description": "Top young players under 20 ranked by combined runs and wickets.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "grouped_bar", "x": "full_name", "y": ["runs", "wickets"], "title": "Under-20 Performers"},
        "sql": """
SELECT
    p.full_name,
    tm.team_name,
    TIMESTAMPDIFF(YEAR, p.date_of_birth, CURDATE()) AS age,
    COALESCE(SUM(perf.runs_scored), 0) AS runs,
    COALESCE(SUM(perf.wickets_taken), 0) AS wickets
FROM Players p
JOIN PlayerContracts pc ON pc.player_id = p.player_id
JOIN Teams tm           ON tm.team_id = pc.team_id
LEFT JOIN (
    SELECT l.player_id, l.team_id, pa.runs_scored, pa.wickets_taken
    FROM Lineups l
    JOIN Matches m            ON m.match_id = l.match_id
    JOIN Seasons s            ON s.season_id = m.season_id
    JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
    WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
) perf ON perf.player_id = p.player_id AND perf.team_id = pc.team_id
WHERE p.date_of_birth > DATE_SUB(CURDATE(), INTERVAL 20 YEAR)
GROUP BY p.player_id, p.full_name, p.date_of_birth, tm.team_id, tm.team_name
ORDER BY (COALESCE(SUM(perf.runs_scored), 0) + 20 * COALESCE(SUM(perf.wickets_taken), 0)) DESC;
""",
    },
    {
        "id": "adv_batting_positions",
        "title": "Scoring by Batting Position",
        "category": "Advanced Insights",
        "page_key": "analytics_advanced",
        "description": "Average runs, strike rate, and best score for every spot in the batting order (#1 to #11).",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TSM,
        "viz": {"type": "grouped_bar", "x": "position", "y": ["avg_runs", "best_score"], "title": "Scoring Output by Batting Position"},
        "sql": """
SELECT
    l.batting_order AS position,
    COUNT(*) AS innings,
    ROUND(AVG(pa.runs_scored), 1) AS avg_runs,
    ROUND(100.0 * SUM(pa.runs_scored) / NULLIF(SUM(pa.balls_faced), 0), 1) AS avg_strike_rate,
    MAX(pa.runs_scored) AS best_score
FROM Lineups l
JOIN Matches m            ON m.match_id = l.match_id
JOIN Seasons s            ON s.season_id = m.season_id
JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
WHERE l.batting_order IS NOT NULL
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
GROUP BY l.batting_order
ORDER BY l.batting_order;
""",
    },
    {
        "id": "adv_mvp_index",
        "title": "Most Valuable Player (MVP) Rankings",
        "category": "Advanced Insights",
        "page_key": "analytics_advanced",
        "description": "Blends batting runs, bowling wickets, and fielding dismissals into one overall MVP score.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_MATCH, F_LIMIT],
        "viz": {"type": "hbar", "x": "mvp_points", "y": "full_name", "title": "MVP Leaderboard"},
        "sql": """
WITH bat AS (
    SELECT l.player_id, SUM(pa.runs_scored) AS runs, SUM(pa.wickets_taken) AS wickets
    FROM Lineups l
    JOIN Matches m            ON m.match_id = l.match_id
    JOIN Seasons s            ON s.season_id = m.season_id
    JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
    WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
      AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
    GROUP BY l.player_id
),
fld AS (
    SELECT w.fielder_id AS player_id, COUNT(*) AS dismissals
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
    b.runs,
    b.wickets,
    COALESCE(f.dismissals, 0) AS fielding_dismissals,
    (b.runs + 25 * b.wickets + 10 * COALESCE(f.dismissals, 0)) AS mvp_points
FROM bat b
LEFT JOIN fld f ON f.player_id = b.player_id
JOIN Players p  ON p.player_id = b.player_id
ORDER BY mvp_points DESC, b.runs DESC
LIMIT %(limit)s;
""",
    },
    {
        "id": "adv_batting_wins_losses",
        "title": "Batting Impact in Wins vs Losses",
        "category": "Advanced Insights",
        "page_key": "analytics_advanced",
        "description": "Compares each batter's average runs in team victories versus team defeats.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "grouped_bar", "x": "full_name", "y": ["avg_runs_in_wins", "avg_runs_in_losses"], "title": "Average Runs in Wins vs Losses"},
        "sql": """
WITH apps AS (
    SELECT p.player_id, p.full_name,
           (m.winner_team_id = l.team_id) AS won,
           pa.runs_scored
    FROM Matches m
    JOIN Seasons s            ON s.season_id = m.season_id
    JOIN Lineups l            ON l.match_id = m.match_id
    JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
    JOIN Players p            ON p.player_id = l.player_id
    WHERE m.status = 'completed'
      AND m.winner_team_id IS NOT NULL
      AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
)
SELECT
    full_name,
    SUM(won) AS matches_won,
    SUM(NOT won) AS matches_lost,
    ROUND(AVG(CASE WHEN won THEN runs_scored END), 1) AS avg_runs_in_wins,
    ROUND(AVG(CASE WHEN NOT won THEN runs_scored END), 1) AS avg_runs_in_losses
FROM apps
GROUP BY player_id, full_name
ORDER BY matches_won DESC, avg_runs_in_wins DESC;
""",
    },
    {
        "id": "adv_batter_vs_bowler",
        "title": "Batter vs Bowler Matchups",
        "category": "Advanced Insights",
        "page_key": "analytics_advanced",
        "description": "Head-to-head ball-by-ball duels showing runs, boundaries, and dismissals between pairs.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_MATCH, F_PLAYER],
        "viz": {"type": "table_only", "title": "Batter vs Bowler Duels"},
        "sql": """
SELECT
    bat.full_name AS batter,
    bowl.full_name AS bowler,
    SUM(d.extras_type <> 'wide') AS balls_faced,
    SUM(d.runs_off_bat) AS runs_scored,
    SUM(d.is_boundary) AS boundaries,
    COUNT(w.wicket_id) AS times_dismissed
FROM Deliveries d
JOIN Innings i      ON i.innings_id = d.innings_id
JOIN Matches m      ON m.match_id = i.match_id
JOIN Seasons s      ON s.season_id = m.season_id
JOIN Players bat    ON bat.player_id = d.batter_id
JOIN Players bowl   ON bowl.player_id = d.bowler_id
LEFT JOIN Wickets w ON w.delivery_id = d.delivery_id AND w.batter_out_id = d.batter_id AND w.dismissal_type <> 'retired_hurt'
WHERE i.is_super_over = FALSE
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(match_id)s IS NULL OR m.match_id = %(match_id)s)
  AND (%(player_id)s IS NULL OR bat.player_id = %(player_id)s OR bowl.player_id = %(player_id)s)
GROUP BY bat.player_id, bat.full_name, bowl.player_id, bowl.full_name
HAVING balls_faced >= 1
ORDER BY runs_scored DESC, balls_faced DESC
LIMIT 25;
""",
    },
    {
        "id": "adv_salary_value",
        "title": "Best Value-for-Money Players",
        "category": "Advanced Insights",
        "page_key": "analytics_advanced",
        "description": "Ranks contracted players by lowest cost per impact point (runs + 20 per wicket).",
        "allowed_roles": MANAGEMENT_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "scatter", "x": "salary", "y": "impact_points", "text": "full_name", "title": "Salary vs Impact Points"},
        "sql": """
WITH perf AS (
    SELECT l.player_id,
           SUM(pa.runs_scored) AS runs,
           SUM(pa.wickets_taken) AS wickets
    FROM Lineups l
    JOIN Matches m            ON m.match_id = l.match_id
    JOIN Seasons s            ON s.season_id = m.season_id
    JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
    WHERE (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
    GROUP BY l.player_id
)
SELECT
    p.full_name,
    t.team_name,
    pc.salary,
    COALESCE(pf.runs, 0) AS runs,
    COALESCE(pf.wickets, 0) AS wickets,
    (COALESCE(pf.runs, 0) + 20 * COALESCE(pf.wickets, 0)) AS impact_points,
    ROUND(pc.salary / NULLIF(COALESCE(pf.runs, 0) + 20 * COALESCE(pf.wickets, 0), 0), 0) AS cost_per_impact_point
FROM PlayerContracts pc
JOIN Players p    ON p.player_id = pc.player_id
JOIN Teams t      ON t.team_id = pc.team_id
LEFT JOIN perf pf ON pf.player_id = pc.player_id
WHERE (pc.end_date IS NULL OR pc.end_date >= CURDATE())
ORDER BY (cost_per_impact_point IS NULL), cost_per_impact_point ASC;
""",
    },
    {
        "id": "adv_team_of_season",
        "title": "Top Leaders (Team of the Season)",
        "category": "Advanced Insights",
        "page_key": "analytics_advanced",
        "description": "Highlights the #1 batter, #1 bowler, and #1 fielder in a single summary table.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "table_only", "title": "Season Leaders"},
        "sql": """
WITH bat AS (
    SELECT p.full_name, tm.team_name, SUM(pa.runs_scored) AS stat_val
    FROM Tournaments t
    JOIN Seasons s            ON s.tournament_id = t.tournament_id
    JOIN Matches m            ON m.season_id = s.season_id
    JOIN Lineups l            ON l.match_id = m.match_id
    JOIN Teams tm             ON tm.team_id = l.team_id
    JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
    JOIN Players p            ON p.player_id = l.player_id
    WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
    GROUP BY p.player_id, p.full_name, tm.team_name
    ORDER BY stat_val DESC
    LIMIT 1
),
bowl AS (
    SELECT p.full_name, tm.team_name, SUM(pa.wickets_taken) AS stat_val
    FROM Tournaments t
    JOIN Seasons s            ON s.tournament_id = t.tournament_id
    JOIN Matches m            ON m.season_id = s.season_id
    JOIN Lineups l            ON l.match_id = m.match_id
    JOIN Teams tm             ON tm.team_id = l.team_id
    JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
    JOIN Players p            ON p.player_id = l.player_id
    WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
    GROUP BY p.player_id, p.full_name, tm.team_name
    ORDER BY stat_val DESC
    LIMIT 1
),
fld AS (
    SELECT p.full_name, tm.team_name, COUNT(*) AS stat_val
    FROM Tournaments t
    JOIN Seasons s    ON s.tournament_id = t.tournament_id
    JOIN Matches m    ON m.season_id = s.season_id
    JOIN Innings i    ON i.match_id = m.match_id
    JOIN Deliveries d ON d.innings_id = i.innings_id
    JOIN Wickets w    ON w.delivery_id = d.delivery_id
    JOIN Lineups l    ON l.match_id = m.match_id AND l.team_id = i.bowling_team_id AND l.player_id = w.fielder_id
    JOIN Teams tm     ON tm.team_id = l.team_id
    JOIN Players p    ON p.player_id = w.fielder_id
    WHERE w.fielder_id IS NOT NULL
      AND w.dismissal_type IN ('caught', 'run_out', 'stumped')
      AND (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
    GROUP BY p.player_id, p.full_name, tm.team_name
    ORDER BY stat_val DESC
    LIMIT 1
)
SELECT 'Leading Batter (Runs)' AS honor, full_name, team_name, stat_val AS value FROM bat
UNION ALL
SELECT 'Leading Bowler (Wickets)', full_name, team_name, stat_val FROM bowl
UNION ALL
SELECT 'Leading Fielder (Dismissals)', full_name, team_name, stat_val FROM fld;
""",
    },
    {
        "id": "adv_form_ranking",
        "title": "Form-Weighted Batter Rankings",
        "category": "Advanced Insights",
        "page_key": "analytics_advanced",
        "description": "Ranks batters giving higher weight to their most recent innings (up to last 10 games).",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "hbar", "x": "form_score", "y": "full_name", "title": "Form-Weighted Batting Score"},
        "sql": """
WITH bat AS (
    SELECT p.player_id, p.full_name, pa.runs_scored,
           ROW_NUMBER() OVER (PARTITION BY p.player_id ORDER BY m.match_date DESC, m.match_id DESC) AS recency
    FROM Tournaments t
    JOIN Seasons s            ON s.tournament_id = t.tournament_id
    JOIN Matches m            ON m.season_id = s.season_id
    JOIN Lineups l            ON l.match_id = m.match_id
    JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
    JOIN Players p            ON p.player_id = l.player_id
    WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
)
SELECT
    full_name,
    COUNT(*) AS innings,
    SUM(runs_scored) AS total_runs,
    ROUND(SUM(runs_scored * (11 - recency) / 10.0), 1) AS form_score
FROM bat
WHERE recency <= 10
GROUP BY player_id, full_name
ORDER BY form_score DESC;
""",
    },
    {
        "id": "adv_favourite_venues",
        "title": "Batter's Favourite Venues",
        "category": "Advanced Insights",
        "page_key": "analytics_advanced",
        "description": "Shows the stadium where each batter has scored their highest run total.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": SCOPE_TS,
        "viz": {"type": "hbar", "x": "runs", "y": "full_name", "title": "Top Runs at Favourite Ground"},
        "sql": """
WITH by_venue AS (
    SELECT p.player_id, p.full_name, v.venue_name,
           SUM(pa.runs_scored) AS runs,
           COUNT(*) AS innings
    FROM Tournaments t
    JOIN Seasons s            ON s.tournament_id = t.tournament_id
    JOIN Matches m            ON m.season_id = s.season_id
    JOIN Venues v             ON v.venue_id = m.venue_id
    JOIN Lineups l            ON l.match_id = m.match_id
    JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
    JOIN Players p            ON p.player_id = l.player_id
    WHERE (%(tournament_id)s IS NULL OR t.tournament_id = %(tournament_id)s)
      AND (%(season_id)s IS NULL OR s.season_id = %(season_id)s)
    GROUP BY p.player_id, p.full_name, v.venue_id, v.venue_name
),
best AS (
    SELECT player_id, full_name, venue_name, runs, innings,
           DENSE_RANK() OVER (PARTITION BY player_id ORDER BY runs DESC) AS rnk
    FROM by_venue
)
SELECT
    full_name,
    venue_name AS favourite_venue,
    runs,
    innings
FROM best
WHERE rnk = 1
ORDER BY runs DESC, full_name ASC;
""",
    },
    {
        "id": "adv_toss_by_venue",
        "title": "Toss Success by Venue & Pitch",
        "category": "Advanced Insights",
        "page_key": "analytics_advanced",
        "description": "Win rate when choosing to bat or field first at each venue and pitch type.",
        "allowed_roles": PUBLIC_ROLES,
        "filters": [F_TOURNAMENT, F_SEASON, F_VENUE],
        "viz": {"type": "grouped_bar", "x": "venue_name", "y": ["matches", "toss_winner_wins"], "title": "Toss Winner Wins by Venue"},
        "sql": """
SELECT
    v.venue_name,
    COALESCE(v.pitch_type, 'Unspecified') AS pitch_type,
    m.toss_decision,
    COUNT(*) AS matches,
    SUM(m.winner_team_id = m.toss_winner_team_id) AS toss_winner_wins,
    ROUND(100.0 * SUM(m.winner_team_id = m.toss_winner_team_id) / NULLIF(COUNT(*), 0), 1) AS success_pct
FROM Matches m
JOIN Seasons s ON s.season_id = m.season_id
JOIN Venues v  ON v.venue_id = m.venue_id
WHERE m.toss_winner_team_id IS NOT NULL
  AND m.winner_team_id IS NOT NULL
  AND (%(tournament_id)s IS NULL OR s.tournament_id = %(tournament_id)s)
  AND (%(season_id)s IS NULL OR m.season_id = %(season_id)s)
  AND (%(venue_id)s IS NULL OR v.venue_id = %(venue_id)s)
GROUP BY v.venue_id, v.venue_name, COALESCE(v.pitch_type, 'Unspecified'), m.toss_decision
ORDER BY success_pct DESC, matches DESC;
""",
    },
    {
        "id": "adv_data_quality_audit",
        "title": "League Data Quality Check",
        "category": "Advanced Insights",
        "page_key": "analytics_advanced",
        "description": "Checks for missing scorecards, completed matches without a winner, short lineups, and schedule issues.",
        "allowed_roles": ADMIN_ONLY,
        "filters": [],
        "viz": {"type": "hbar", "x": "rows_affected", "y": "check_item", "title": "Data Health Issues Found"},
        "sql": """
SELECT 'Innings without a scorecard' AS check_item, COUNT(*) AS rows_affected
FROM Innings i
LEFT JOIN Scorecards sc ON sc.innings_id = i.innings_id
WHERE sc.scorecard_id IS NULL
UNION ALL
SELECT 'Completed matches missing a winner', COUNT(*)
FROM Matches m
WHERE m.status = 'completed'
  AND COALESCE(m.result_type, 'runs') IN ('runs', 'wickets', 'super_over')
  AND m.winner_team_id IS NULL
UNION ALL
SELECT 'Playing XI with fewer than 11 players', COUNT(*)
FROM (
    SELECT match_id, team_id, SUM(is_playing_xi) AS xi_size
    FROM Lineups
    GROUP BY match_id, team_id
) x
WHERE x.xi_size < 11
UNION ALL
SELECT 'Scheduled matches in the past', COUNT(*)
FROM Matches m
WHERE m.status = 'scheduled' AND m.match_date < NOW()
UNION ALL
SELECT 'Seasons outside tournament dates', COUNT(*)
FROM Seasons s
JOIN Tournaments t ON t.tournament_id = s.tournament_id
WHERE s.start_date < t.start_date OR s.end_date > t.end_date;
""",
    },
]
