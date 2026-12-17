"""Generate a clean, lightweight PDF reference of the CricketTournament MySQL schema.

Output:
    assets/database_schema_reference.pdf

Uses matplotlib's built-in PdfPages backend so no extra dependencies are needed.
"""

import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import FancyBboxPatch


PAGES = [
    {
        "section": "Page 1 of 3  |  Users, Competitions, Teams & Venues",
        "left": [
            (
                "Users",
                "Accounts & authentication roles",
                [
                    ("user_id", "INT UNSIGNED  [PK]"),
                    ("username", "VARCHAR(50)  [UQ]"),
                    ("full_name", "VARCHAR(100)"),
                    ("email", "VARCHAR(254)  [UQ]"),
                    ("phone", "VARCHAR(30)"),
                    ("password_hash", "VARCHAR(255)"),
                    ("role", "ENUM(admin,organiser,official,viewer)"),
                    ("is_active", "BOOLEAN"),
                    ("created_at", "TIMESTAMP"),
                ],
            ),
            (
                "OfficialProfiles",
                "Extended profile for official users",
                [
                    ("user_id", "INT UNSIGNED  [PK, FK->Users]"),
                    ("official_type", "VARCHAR(40)"),
                    ("nationality", "VARCHAR(50)"),
                    ("date_of_birth", "DATE"),
                    ("experience_years", "TINYINT UNSIGNED"),
                ],
            ),
            (
                "Tournaments",
                "Top-level cricket competitions",
                [
                    ("tournament_id", "INT UNSIGNED  [PK]"),
                    ("created_by", "INT UNSIGNED  [FK->Users]"),
                    ("tournament_name", "VARCHAR(100)  [UQ]"),
                    ("host_country", "VARCHAR(60)"),
                    ("format", "ENUM(T10,T20,ODI,Test,Custom)"),
                    ("start_date / end_date", "DATE"),
                    ("status", "ENUM(planned,ongoing,completed,cancelled)"),
                    ("description", "VARCHAR(500)"),
                    ("is_archived", "BOOLEAN"),
                ],
            ),
            (
                "TournamentRules",
                "Points & format rules per tournament",
                [
                    ("rule_id", "INT UNSIGNED  [PK]"),
                    ("tournament_id", "INT UNSIGNED  [UQ, FK->Tournaments]"),
                    ("win / tie / draw / no_result_points", "TINYINT UNSIGNED"),
                    ("max_overs_per_bowler", "TINYINT UNSIGNED"),
                    ("require_full_xi / allow_super_over", "BOOLEAN"),
                ],
            ),
        ],
        "right": [
            (
                "Seasons",
                "Tournament editions & calendar windows",
                [
                    ("season_id", "INT UNSIGNED  [PK]"),
                    ("tournament_id", "INT UNSIGNED  [FK->Tournaments]"),
                    ("season_label", "VARCHAR(20)"),
                    ("start_date / end_date", "DATE"),
                    ("status", "ENUM(upcoming,ongoing,completed,cancelled)"),
                    ("is_archived", "BOOLEAN"),
                ],
            ),
            (
                "Teams",
                "Clubs, franchises & squads",
                [
                    ("team_id", "INT UNSIGNED  [PK]"),
                    ("team_name", "VARCHAR(100)"),
                    ("category", "VARCHAR(50)  (Senior, U19, Women...)"),
                    ("is_active", "BOOLEAN"),
                    ("city", "VARCHAR(60)"),
                    ("home_venue_id", "INT UNSIGNED  [FK->Venues]"),
                    ("founded_year", "YEAR"),
                    ("description", "VARCHAR(500)"),
                ],
            ),
            (
                "TeamRegistrations",
                "Season entry approvals & groups",
                [
                    ("registration_id", "INT UNSIGNED  [PK]"),
                    ("season_id", "INT UNSIGNED  [FK->Seasons]"),
                    ("team_id", "INT UNSIGNED  [FK->Teams]"),
                    ("registered_on", "DATE"),
                    ("status", "ENUM(pending,approved,rejected,withdrawn)"),
                    ("group_name", "VARCHAR(30)"),
                ],
            ),
            (
                "Venues",
                "Stadiums, cities & pitch profiles",
                [
                    ("venue_id", "INT UNSIGNED  [PK]"),
                    ("venue_name", "VARCHAR(100)"),
                    ("city / country", "VARCHAR(60)"),
                    ("capacity", "INT UNSIGNED"),
                    ("pitch_type", "ENUM(dry,green,balanced,dusty,artificial,other)"),
                    ("is_active", "BOOLEAN"),
                    ("description", "VARCHAR(500)"),
                ],
            ),
        ],
    },
    {
        "section": "Page 2 of 3  |  Players, Staff, Matches & Scorecards",
        "left": [
            (
                "Players",
                "Registered player profiles",
                [
                    ("player_id", "INT UNSIGNED  [PK]"),
                    ("full_name", "VARCHAR(100)"),
                    ("date_of_birth", "DATE"),
                    ("nationality", "VARCHAR(50)"),
                    ("playing_role", "ENUM(batter,bowler,all-rounder,wicket-keeper)"),
                    ("batting_style", "ENUM(Right-hand bat,Left-hand bat)"),
                    ("bowling_style", "VARCHAR(40)"),
                    ("is_active / is_overseas", "BOOLEAN"),
                    ("availability_status", "VARCHAR(20)"),
                ],
            ),
            (
                "PlayerContracts",
                "Player-to-team contracts & jerseys",
                [
                    ("contract_id", "INT UNSIGNED  [PK]"),
                    ("player_id", "INT UNSIGNED  [FK->Players]"),
                    ("team_id", "INT UNSIGNED  [FK->Teams]"),
                    ("contract_type", "VARCHAR(30)"),
                    ("jersey_number", "TINYINT UNSIGNED  (1-99)"),
                    ("start_date / end_date", "DATE"),
                    ("salary", "DECIMAL(12,2)"),
                    ("status", "VARCHAR(20)"),
                ],
            ),
            (
                "Coaches",
                "Team coaching & support staff",
                [
                    ("coach_id", "INT UNSIGNED  [PK]"),
                    ("team_id", "INT UNSIGNED  [FK->Teams]"),
                    ("full_name", "VARCHAR(100)"),
                    ("coach_role", "VARCHAR(30)"),
                    ("nationality", "VARCHAR(50)"),
                    ("date_of_birth / hired_on", "DATE"),
                    ("experience_years", "TINYINT UNSIGNED"),
                    ("email / phone", "VARCHAR"),
                    ("is_active", "BOOLEAN"),
                ],
            ),
            (
                "MatchOfficials",
                "Officials appointed per match",
                [
                    ("match_official_id", "INT UNSIGNED  [PK]"),
                    ("match_id", "INT UNSIGNED  [FK->Matches]"),
                    ("user_id", "INT UNSIGNED  [FK->Users]"),
                    ("official_role", "ENUM(umpire,leg_umpire,third_umpire,match_referee,scorer)"),
                ],
            ),
        ],
        "right": [
            (
                "Matches",
                "Fixtures, toss, overs & outcomes",
                [
                    ("match_id", "INT UNSIGNED  [PK]"),
                    ("season_id / venue_id", "INT UNSIGNED  [FK]"),
                    ("home_team_id / away_team_id", "INT UNSIGNED  [FK->Teams]"),
                    ("match_date", "DATETIME"),
                    ("stage / match_no", "VARCHAR(40)"),
                    ("status", "ENUM(scheduled,live,completed,abandoned,postponed)"),
                    ("result_type", "ENUM(yet_to_play,runs,wickets,tie,draw,no_result,...)"),
                    ("overs_per_innings", "SMALLINT UNSIGNED  (1-100)"),
                    ("toss_winner_team_id", "INT UNSIGNED  [FK->Teams]"),
                    ("toss_decision", "ENUM(bat,field)"),
                    ("winner_team_id", "INT UNSIGNED  [FK->Teams]"),
                    ("result_summary / notes", "VARCHAR"),
                    ("is_super_over / is_archived", "BOOLEAN"),
                ],
            ),
            (
                "Lineups",
                "Playing XI, reserves, captain & WK",
                [
                    ("lineup_id", "INT UNSIGNED  [PK]"),
                    ("match_id / team_id / player_id", "INT UNSIGNED  [FK]"),
                    ("is_playing_xi", "BOOLEAN"),
                    ("batting_order", "TINYINT UNSIGNED  (1-11)"),
                    ("role_in_xi", "VARCHAR(40)"),
                    ("is_captain / is_wicket_keeper", "BOOLEAN"),
                ],
            ),
            (
                "Innings",
                "Innings breakdown per match",
                [
                    ("innings_id", "INT UNSIGNED  [PK]"),
                    ("match_id", "INT UNSIGNED  [FK->Matches]"),
                    ("innings_number", "TINYINT UNSIGNED  (1-20)"),
                    ("batting_team_id / bowling_team_id", "INT UNSIGNED  [FK->Teams]"),
                    ("is_super_over", "BOOLEAN"),
                    ("status", "ENUM(not_started,in_progress,completed,declared,forfeited)"),
                    ("scoring_mode", "ENUM(live,manual)"),
                ],
            ),
            (
                "Scorecards",
                "Innings team score totals",
                [
                    ("scorecard_id", "INT UNSIGNED  [PK]"),
                    ("innings_id", "INT UNSIGNED  [UQ, FK->Innings]"),
                    ("total_runs / extras", "INT UNSIGNED"),
                    ("wickets_lost", "TINYINT UNSIGNED  (0-10)"),
                    ("balls_played", "INT UNSIGNED"),
                ],
            ),
        ],
    },
    {
        "section": "Page 3 of 3  |  Deliveries, Stats, Standings, Governance & Views",
        "left": [
            (
                "Deliveries",
                "Ball-by-ball match events",
                [
                    ("delivery_id", "BIGINT UNSIGNED  [PK]"),
                    ("innings_id", "INT UNSIGNED  [FK->Innings]"),
                    ("delivery_number / over_number / ball_number", "INT/SMALLINT/TINYINT"),
                    ("batting_team_id", "INT UNSIGNED  [FK->Teams]"),
                    ("batter_id / non_striker_id / bowler_id", "INT UNSIGNED  [FK->Players]"),
                    ("runs_off_bat", "TINYINT UNSIGNED"),
                    ("extras_type / extras_runs", "ENUM(none,wide,no_ball,bye,leg_bye,penalty)"),
                    ("secondary_extras_type / _runs", "ENUM(none,bye,leg_bye,penalty)"),
                    ("is_legal_ball / is_boundary / is_free_hit", "BOOLEAN"),
                    ("commentary", "VARCHAR(250)"),
                ],
            ),
            (
                "Wickets",
                "Dismissals linked to deliveries",
                [
                    ("wicket_id", "BIGINT UNSIGNED  [PK]"),
                    ("delivery_id", "BIGINT UNSIGNED  [UQ, FK->Deliveries]"),
                    ("batter_out_id / fielder_id", "INT UNSIGNED  [FK->Players]"),
                    ("dismissal_type", "ENUM(bowled,caught,lbw,run_out,stumped,...)"),
                ],
            ),
            (
                "PlayerAppearances",
                "Match-level batting & bowling summary",
                [
                    ("appearance_id", "INT UNSIGNED  [PK]"),
                    ("lineup_id", "INT UNSIGNED  [UQ, FK->Lineups]"),
                    ("runs_scored / balls_faced / fours / sixes", "INT UNSIGNED"),
                    ("balls_bowled / runs_conceded / wickets_taken", "INT UNSIGNED"),
                ],
            ),
            (
                "InningsPlayerStats",
                "Per-innings batting & bowling detail",
                [
                    ("innings_stat_id", "INT UNSIGNED  [PK]"),
                    ("innings_id / player_id", "INT UNSIGNED  [FK]"),
                    ("batting_position / runs_scored / balls_faced", "INT"),
                    ("fours / sixes / dismissal_type", "INT / VARCHAR"),
                    ("balls_bowled / maidens / runs_conceded", "INT"),
                    ("wickets_taken / wides / no_balls / source_mode", "INT / ENUM"),
                ],
            ),
        ],
        "right": [
            (
                "Standings",
                "Season points table & NRR",
                [
                    ("standing_id", "INT UNSIGNED  [PK]"),
                    ("season_id / team_id", "INT UNSIGNED  [FK]"),
                    ("group_name / group_rank / rank_position", "VARCHAR / INT"),
                    ("matches_played / wins / losses / ties", "INT UNSIGNED"),
                    ("draws / no_results / points", "INT UNSIGNED"),
                    ("net_run_rate", "DECIMAL(7,3)"),
                ],
            ),
            (
                "Penalties",
                "Fines, run penalties & suspensions",
                [
                    ("penalty_id", "INT UNSIGNED  [PK]"),
                    ("match_id / player_id / team_id", "INT UNSIGNED  [FK]"),
                    ("penalty_type", "ENUM(warning,fine,run_penalty,suspend,ban)"),
                    ("penalty_date / status", "DATE / ENUM(pending,served,appealed,waived)"),
                    ("fine_amount / currency / runs_penalized", "DECIMAL / VARCHAR / TINYINT"),
                    ("suspension_matches / start / end_date", "TINYINT / DATE"),
                    ("run_penalty_innings_id / reason", "INT / VARCHAR(250)"),
                ],
            ),
            (
                "Awards",
                "Season & match honors (player OR team)",
                [
                    ("award_id", "INT UNSIGNED  [PK]"),
                    ("season_id / match_id", "INT UNSIGNED  [FK]"),
                    ("player_id / team_id", "INT UNSIGNED  [FK] (XOR)"),
                    ("award_name / awarded_on / description", "VARCHAR / DATE"),
                ],
            ),
            (
                "AuditLog",
                "Administrative action history",
                [
                    ("audit_id", "BIGINT UNSIGNED  [PK]"),
                    ("entity_type / entity_id / action", "VARCHAR / BIGINT"),
                    ("actor_user_id / details / created_at", "INT / VARCHAR / TIMESTAMP"),
                ],
            ),
            (
                "Reporting Views",
                "Pre-built read-only SQL views",
                [
                    ("vw_top_bowlers", "player_id, full_name, wickets"),
                    ("vw_player_batting_stats", "player_id, full_name, runs, balls_faced, fours, sixes"),
                    ("vw_team_standings", "season_id, team_id, team_name, points, net_run_rate, ..."),
                ],
            ),
        ],
    },
]


def _draw_table_card(ax, x, y_top, width, title, subtitle, cols):
    """Draw one schema table card and return the bottom y coordinate."""
    row_h = 0.0175
    head_h = 0.034
    pad_b = 0.010
    total_h = head_h + len(cols) * row_h + pad_b
    y_bottom = y_top - total_h

    # Outer card
    card = FancyBboxPatch(
        (x, y_bottom), width, total_h,
        boxstyle="round,pad=0.002,rounding_size=0.008",
        linewidth=0.8, edgecolor="#CBD5E1", facecolor="#FFFFFF",
    )
    ax.add_patch(card)

    # Header bar
    header = FancyBboxPatch(
        (x, y_top - head_h), width, head_h,
        boxstyle="round,pad=0.002,rounding_size=0.008",
        linewidth=0, facecolor="#10294D",
    )
    ax.add_patch(header)

    ax.text(
        x + 0.010, y_top - 0.014, title,
        fontsize=8.8, fontweight="bold", color="#FFFFFF", va="center", family="DejaVu Sans",
    )
    ax.text(
        x + width - 0.008, y_top - 0.014, subtitle,
        fontsize=6.3, color="#CBD5E1", va="center", ha="right", family="DejaVu Sans",
    )

    cy = y_top - head_h - 0.011
    for i, (cname, ctype) in enumerate(cols):
        if i % 2 == 1:
            bg = FancyBboxPatch(
                (x + 0.003, cy - 0.007), width - 0.006, row_h,
                boxstyle="square,pad=0", linewidth=0, facecolor="#F8FAFC",
            )
            ax.add_patch(bg)
        ax.text(
            x + 0.010, cy, cname,
            fontsize=6.8, fontweight="bold", color="#0F172A", va="center", family="DejaVu Sans Mono",
        )
        type_color = "#1D4ED8" if ("[PK" in ctype or "FK->" in ctype) else "#475569"
        ax.text(
            x + width - 0.008, cy, ctype,
            fontsize=6.2, color=type_color, va="center", ha="right", family="DejaVu Sans",
        )
        cy -= row_h

    return y_bottom - 0.016


def generate_pdf(out_path):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with PdfPages(out_path) as pdf:
        for page in PAGES:
            fig = plt.figure(figsize=(8.27, 11.69))  # A4 portrait
            ax = fig.add_axes([0, 0, 1, 1])
            ax.set_xlim(0, 1)
            ax.set_ylim(0, 1)
            ax.axis("off")
            fig.patch.set_facecolor("#F1F5F9")

            # Top navy banner
            banner = FancyBboxPatch(
                (0.03, 0.925), 0.94, 0.055,
                boxstyle="round,pad=0.002,rounding_size=0.010",
                linewidth=0, facecolor="#0B1F3A",
            )
            ax.add_patch(banner)
            ax.text(
                0.05, 0.960, "Cricket Hub  —  MySQL Database Schema Reference",
                fontsize=12.5, fontweight="bold", color="#FFFFFF", va="center", family="DejaVu Sans",
            )
            ax.text(
                0.05, 0.938, "Database: crickettournament   |   " + page["section"],
                fontsize=7.8, color="#93C5FD", va="center", family="DejaVu Sans",
            )

            col_w = 0.458
            y_left = 0.908
            for title, subtitle, cols in page["left"]:
                y_left = _draw_table_card(ax, 0.03, y_left, col_w, title, subtitle, cols)

            y_right = 0.908
            for title, subtitle, cols in page["right"]:
                y_right = _draw_table_card(ax, 0.512, y_right, col_w, title, subtitle, cols)

            # Footer note
            ax.text(
                0.03, 0.018,
                "Tip: Use SHOW TABLES; or DESCRIBE <table_name>; in the SQL Query Console for live column details.  "
                "[PK] = Primary Key, [FK] = Foreign Key, [UQ] = Unique.",
                fontsize=6.8, color="#475569", va="center", family="DejaVu Sans",
            )

            pdf.savefig(fig, facecolor=fig.get_facecolor())
            plt.close(fig)


if __name__ == "__main__":
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    target = os.path.join(root, "assets", "database_schema_reference.pdf")
    generate_pdf(target)
    print("Generated:", target, "({} bytes)".format(os.path.getsize(target)))
