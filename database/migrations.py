"""Idempotent, non-destructive MySQL schema migration for Cricket Hub.

Adds missing domain columns, per-innings player stats, tournament rules,
audit log, historical-data-safe foreign keys, cricket-accurate triggers
(both INSERT and UPDATE, including parent-mutation guards), and refreshed
reporting views WITHOUT ever dropping, truncating, or deleting existing rows.

Run standalone:
    python -m database.migrations
Or invoked automatically once per process via ``ensure_migrations_applied()``.
"""

import threading
import time

from database.connection import get_connection

_MIGRATION_LOCK = threading.Lock()
_MIGRATIONS_APPLIED = False
_LAST_MIGRATION_FAIL_TS = 0.0
_MIGRATION_RETRY_COOLDOWN_SEC = 60.0
_SCHEMA_VERSION = "2026.12.17.1"


def _load_schema_cache(cursor):
    """Load existing database metadata in 5 bulk queries to avoid ~55 round-trips."""
    cursor.execute("SELECT LOWER(TABLE_NAME) FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = DATABASE()")
    tables = {row[0] for row in cursor.fetchall()}

    cursor.execute(
        "SELECT LOWER(TABLE_NAME), LOWER(COLUMN_NAME) FROM INFORMATION_SCHEMA.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE()"
    )
    columns = {(row[0], row[1]) for row in cursor.fetchall()}

    cursor.execute(
        "SELECT LOWER(TABLE_NAME), LOWER(INDEX_NAME) FROM INFORMATION_SCHEMA.STATISTICS "
        "WHERE TABLE_SCHEMA = DATABASE()"
    )
    indexes = {(row[0], row[1]) for row in cursor.fetchall()}

    cursor.execute(
        "SELECT LOWER(TABLE_NAME), LOWER(CONSTRAINT_NAME) FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS "
        "WHERE TABLE_SCHEMA = DATABASE()"
    )
    constraints = {(row[0], row[1]) for row in cursor.fetchall()}

    cursor.execute(
        "SELECT LOWER(TABLE_NAME), LOWER(CONSTRAINT_NAME), DELETE_RULE "
        "FROM INFORMATION_SCHEMA.REFERENTIAL_CONSTRAINTS "
        "WHERE CONSTRAINT_SCHEMA = DATABASE()"
    )
    fk_rules = {(row[0], row[1]): row[2] for row in cursor.fetchall()}

    return {
        "tables": tables,
        "columns": columns,
        "indexes": indexes,
        "constraints": constraints,
        "fk_rules": fk_rules,
    }


def _column_exists(cursor, table_name, column_name, cache=None):
    if cache is not None:
        return (table_name.lower(), column_name.lower()) in cache["columns"]
    cursor.execute(
        "SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND LOWER(TABLE_NAME) = LOWER(%s) "
        "AND LOWER(COLUMN_NAME) = LOWER(%s)",
        (table_name, column_name),
    )
    return cursor.fetchone()[0] > 0


def _table_exists(cursor, table_name, cache=None):
    if cache is not None:
        return table_name.lower() in cache["tables"]
    cursor.execute(
        "SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE() AND LOWER(TABLE_NAME) = LOWER(%s)",
        (table_name,),
    )
    return cursor.fetchone()[0] > 0


def _index_exists(cursor, table_name, index_name, cache=None):
    if cache is not None:
        return (table_name.lower(), index_name.lower()) in cache["indexes"]
    cursor.execute(
        "SELECT COUNT(*) FROM INFORMATION_SCHEMA.STATISTICS "
        "WHERE TABLE_SCHEMA = DATABASE() AND LOWER(TABLE_NAME) = LOWER(%s) "
        "AND LOWER(INDEX_NAME) = LOWER(%s)",
        (table_name, index_name),
    )
    return cursor.fetchone()[0] > 0


def _constraint_exists(cursor, table_name, constraint_name, cache=None):
    if cache is not None:
        return (table_name.lower(), constraint_name.lower()) in cache["constraints"]
    cursor.execute(
        "SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS "
        "WHERE TABLE_SCHEMA = DATABASE() AND LOWER(TABLE_NAME) = LOWER(%s) "
        "AND LOWER(CONSTRAINT_NAME) = LOWER(%s)",
        (table_name, constraint_name),
    )
    return cursor.fetchone()[0] > 0


def _fk_delete_rule(cursor, table_name, constraint_name, cache=None):
    if cache is not None:
        return cache["fk_rules"].get((table_name.lower(), constraint_name.lower()))
    cursor.execute(
        "SELECT DELETE_RULE FROM INFORMATION_SCHEMA.REFERENTIAL_CONSTRAINTS "
        "WHERE CONSTRAINT_SCHEMA = DATABASE() AND LOWER(TABLE_NAME) = LOWER(%s) "
        "AND LOWER(CONSTRAINT_NAME) = LOWER(%s)",
        (table_name, constraint_name),
    )
    row = cursor.fetchone()
    return row[0] if row else None


def _add_column_if_missing(cursor, table_name, column_name, ddl, cache=None):
    if not _column_exists(cursor, table_name, column_name, cache=cache):
        cursor.execute("ALTER TABLE `{}` ADD COLUMN `{}` {}".format(table_name, column_name, ddl))
        if cache is not None:
            cache["columns"].add((table_name.lower(), column_name.lower()))
        return True
    return False


def _drop_trigger_if_exists(cursor, trigger_name):
    cursor.execute("DROP TRIGGER IF EXISTS `{}`".format(trigger_name))


def _ensure_fk_restrict(cursor, table_name, constraint_name, col_name, ref_table, ref_col, changes, cache=None):
    """Convert historical-erasing ON DELETE CASCADE foreign keys to ON DELETE RESTRICT safely (Item 43)."""
    rule = _fk_delete_rule(cursor, table_name, constraint_name, cache=cache)
    if rule == "CASCADE":
        cursor.execute("ALTER TABLE `{}` DROP FOREIGN KEY `{}`".format(table_name, constraint_name))
        cursor.execute(
            "ALTER TABLE `{}` ADD CONSTRAINT `{}` FOREIGN KEY (`{}`) "
            "REFERENCES `{}`(`{}`) ON DELETE RESTRICT ON UPDATE CASCADE".format(
                table_name, constraint_name, col_name, ref_table, ref_col
            )
        )
        if cache is not None:
            cache["fk_rules"][(table_name.lower(), constraint_name.lower())] = "RESTRICT"
        changes.append("{}.{}=RESTRICT".format(table_name, constraint_name))


def record_audit_event(cursor, entity_type, entity_id, action, actor_user_id=None, details=None):
    """Write a non-destructive audit trail entry inside the caller's transaction (Items 29, 41, 43)."""
    try:
        cursor.execute(
            "INSERT INTO AuditLog (entity_type, entity_id, action, actor_user_id, details) "
            "VALUES (%s, %s, %s, %s, %s)",
            (
                str(entity_type)[:50],
                int(entity_id) if entity_id is not None else None,
                str(action)[:60],
                int(actor_user_id) if actor_user_id else None,
                str(details)[:1000] if details else None,
            ),
        )
    except Exception:
        # Never break primary business transaction if AuditLog has not been migrated yet
        pass


def ensure_migrations_applied():
    """Ensure additive schema migrations have been applied once in this Python process."""
    global _MIGRATIONS_APPLIED, _LAST_MIGRATION_FAIL_TS
    import os

    if _MIGRATIONS_APPLIED:
        return True
    if (os.getenv("CRICKET_SKIP_STARTUP_MIGRATIONS", "") or "").strip().lower() in ("1", "true", "yes"):
        _MIGRATIONS_APPLIED = True
        return True

    with _MIGRATION_LOCK:
        if _MIGRATIONS_APPLIED:
            return True
        now = time.monotonic()
        if _LAST_MIGRATION_FAIL_TS and (now - _LAST_MIGRATION_FAIL_TS) < _MIGRATION_RETRY_COOLDOWN_SEC:
            return False
        try:
            apply_migrations(verbose=False, force=False)
            _MIGRATIONS_APPLIED = True
            _LAST_MIGRATION_FAIL_TS = 0.0
            return True
        except Exception:
            _LAST_MIGRATION_FAIL_TS = time.monotonic()
            return False


def _is_schema_current(cursor):
    """Return True if SchemaMeta already records the current _SCHEMA_VERSION."""
    try:
        cursor.execute("SELECT meta_value FROM SchemaMeta WHERE meta_key = 'migration_version' LIMIT 1")
        row = cursor.fetchone()
        return bool(row and row[0] == _SCHEMA_VERSION)
    except Exception:
        return False


def apply_migrations(verbose=False, force=True):
    """Apply all non-destructive additive migrations to the live MySQL DB."""
    global _MIGRATIONS_APPLIED
    conn = get_connection(bypass_backoff=True)
    cursor = conn.cursor()
    changes = []

    try:
        if not force and _is_schema_current(cursor):
            _MIGRATIONS_APPLIED = True
            return changes

        cursor.execute("SET SESSION lock_wait_timeout = 3")
        cache = _load_schema_cache(cursor)

        # ------------------------------------------------------------------
        # 1. Matches metadata & soft-archive flag (Items 17, 19, 43)
        # ------------------------------------------------------------------
        if _add_column_if_missing(cursor, "Matches", "match_no", "VARCHAR(40) NULL AFTER stage", cache=cache):
            changes.append("Matches.match_no")
        if _add_column_if_missing(
            cursor, "Matches", "result_type",
            "ENUM('yet_to_play','runs','wickets','tie','draw','no_result','abandoned','super_over') "
            "NOT NULL DEFAULT 'yet_to_play' AFTER status",
            cache=cache,
        ):
            changes.append("Matches.result_type")
            cursor.execute(
                "UPDATE Matches SET result_type = CASE "
                "WHEN status = 'abandoned' THEN 'abandoned' "
                "WHEN status = 'completed' AND is_super_over = 1 THEN 'super_over' "
                "WHEN status = 'completed' AND LOWER(COALESCE(result_summary, '')) LIKE '%wicket%' THEN 'wickets' "
                "WHEN status = 'completed' AND LOWER(COALESCE(result_summary, '')) LIKE '%run%' THEN 'runs' "
                "WHEN status = 'completed' AND LOWER(COALESCE(result_summary, '')) LIKE '%tie%' THEN 'tie' "
                "WHEN status = 'completed' AND LOWER(COALESCE(result_summary, '')) LIKE '%draw%' THEN 'draw' "
                "WHEN status = 'completed' AND winner_team_id IS NOT NULL THEN 'runs' "
                "WHEN status = 'completed' THEN 'no_result' "
                "ELSE 'yet_to_play' END"
            )
        if _add_column_if_missing(cursor, "Matches", "notes", "VARCHAR(500) NULL AFTER result_summary", cache=cache):
            changes.append("Matches.notes")
        _add_column_if_missing(cursor, "Matches", "is_archived", "BOOLEAN NOT NULL DEFAULT FALSE AFTER is_super_over", cache=cache)

        # ------------------------------------------------------------------
        # 2. Lineups leadership & match role (Item 20)
        # ------------------------------------------------------------------
        if _add_column_if_missing(cursor, "Lineups", "role_in_xi", "VARCHAR(40) NULL AFTER batting_order", cache=cache):
            changes.append("Lineups.role_in_xi")
        if _add_column_if_missing(cursor, "Lineups", "is_captain", "BOOLEAN NOT NULL DEFAULT FALSE AFTER role_in_xi", cache=cache):
            changes.append("Lineups.is_captain")
        if _add_column_if_missing(cursor, "Lineups", "is_wicket_keeper", "BOOLEAN NOT NULL DEFAULT FALSE AFTER is_captain", cache=cache):
            changes.append("Lineups.is_wicket_keeper")

        # ------------------------------------------------------------------
        # 3. Innings scoring mode (Item 29)
        # ------------------------------------------------------------------
        if _add_column_if_missing(
            cursor, "Innings", "scoring_mode",
            "ENUM('live','manual') NOT NULL DEFAULT 'live' AFTER status",
            cache=cache,
        ):
            changes.append("Innings.scoring_mode")
            cursor.execute(
                "UPDATE Innings i "
                "LEFT JOIN (SELECT innings_id, COUNT(*) AS cnt FROM Deliveries GROUP BY innings_id) d "
                "  ON d.innings_id = i.innings_id "
                "LEFT JOIN Scorecards sc ON sc.innings_id = i.innings_id "
                "SET i.scoring_mode = CASE "
                "  WHEN COALESCE(d.cnt, 0) > 0 THEN 'live' "
                "  WHEN i.status IN ('completed','declared','forfeited') "
                "       AND (COALESCE(sc.total_runs, 0) > 0 OR COALESCE(sc.balls_played, 0) > 0 OR COALESCE(sc.wickets_lost, 0) > 0) "
                "       THEN 'manual' "
                "  ELSE 'live' END"
            )

        # ------------------------------------------------------------------
        # 4. Deliveries secondary extras & free-hit flag (Items 38 & 39)
        # ------------------------------------------------------------------
        if _add_column_if_missing(
            cursor, "Deliveries", "secondary_extras_type",
            "ENUM('none','bye','leg_bye','penalty') NOT NULL DEFAULT 'none' AFTER extras_runs",
            cache=cache,
        ):
            changes.append("Deliveries.secondary_extras_type")
        if _add_column_if_missing(
            cursor, "Deliveries", "secondary_extras_runs",
            "TINYINT UNSIGNED NOT NULL DEFAULT 0 AFTER secondary_extras_type",
            cache=cache,
        ):
            changes.append("Deliveries.secondary_extras_runs")
        if _add_column_if_missing(
            cursor, "Deliveries", "is_free_hit",
            "BOOLEAN NOT NULL DEFAULT FALSE AFTER is_boundary",
            cache=cache,
        ):
            changes.append("Deliveries.is_free_hit")

        # ------------------------------------------------------------------
        # 5. Penalties team, status, suspension, currency, run_penalty_innings (Items 23 & 41)
        # ------------------------------------------------------------------
        if _add_column_if_missing(cursor, "Penalties", "team_id", "INT UNSIGNED NULL AFTER player_id", cache=cache):
            changes.append("Penalties.team_id")
            cursor.execute(
                "UPDATE Penalties p "
                "JOIN Lineups l ON l.match_id = p.match_id AND l.player_id = p.player_id "
                "SET p.team_id = l.team_id WHERE p.team_id IS NULL"
            )
        if _add_column_if_missing(
            cursor, "Penalties", "status",
            "ENUM('pending','served','appealed','waived') NOT NULL DEFAULT 'pending' AFTER penalty_date",
            cache=cache,
        ):
            changes.append("Penalties.status")
        if _add_column_if_missing(cursor, "Penalties", "suspension_matches", "TINYINT UNSIGNED NULL AFTER runs_penalized", cache=cache):
            changes.append("Penalties.suspension_matches")
        if _add_column_if_missing(cursor, "Penalties", "currency", "VARCHAR(10) NOT NULL DEFAULT 'PKR' AFTER fine_amount", cache=cache):
            changes.append("Penalties.currency")
        if _add_column_if_missing(cursor, "Penalties", "suspension_start_date", "DATE NULL AFTER suspension_matches", cache=cache):
            changes.append("Penalties.suspension_start_date")
        if _add_column_if_missing(cursor, "Penalties", "suspension_end_date", "DATE NULL AFTER suspension_start_date", cache=cache):
            changes.append("Penalties.suspension_end_date")
        if _add_column_if_missing(cursor, "Penalties", "run_penalty_innings_id", "INT UNSIGNED NULL AFTER suspension_end_date", cache=cache):
            changes.append("Penalties.run_penalty_innings_id")

        if not _constraint_exists(cursor, "Penalties", "fk_penalty_team", cache=cache):
            cursor.execute(
                "ALTER TABLE Penalties ADD CONSTRAINT fk_penalty_team "
                "FOREIGN KEY (team_id) REFERENCES Teams(team_id) ON DELETE RESTRICT ON UPDATE CASCADE"
            )
            changes.append("Penalties.fk_penalty_team")
        if not _constraint_exists(cursor, "Penalties", "fk_penalty_innings", cache=cache):
            cursor.execute(
                "ALTER TABLE Penalties ADD CONSTRAINT fk_penalty_innings "
                "FOREIGN KEY (run_penalty_innings_id) REFERENCES Innings(innings_id) ON DELETE SET NULL ON UPDATE CASCADE"
            )
            changes.append("Penalties.fk_penalty_innings")

        # ------------------------------------------------------------------
        # 6. Awards match_id & description (Item 24)
        # ------------------------------------------------------------------
        if _add_column_if_missing(cursor, "Awards", "match_id", "INT UNSIGNED NULL AFTER season_id", cache=cache):
            changes.append("Awards.match_id")
        if _add_column_if_missing(cursor, "Awards", "description", "VARCHAR(500) NULL AFTER awarded_on", cache=cache):
            changes.append("Awards.description")
        if not _constraint_exists(cursor, "Awards", "fk_award_match", cache=cache):
            cursor.execute(
                "ALTER TABLE Awards ADD CONSTRAINT fk_award_match "
                "FOREIGN KEY (match_id) REFERENCES Matches(match_id) ON DELETE SET NULL ON UPDATE CASCADE"
            )
            changes.append("Awards.fk_award_match")

        # ------------------------------------------------------------------
        # 7. Standings draws, group rankings, tied-rank support & exact CHECK (Items 33, 43, 44)
        # ------------------------------------------------------------------
        if _add_column_if_missing(cursor, "Standings", "draws", "INT UNSIGNED NOT NULL DEFAULT 0 AFTER ties", cache=cache):
            changes.append("Standings.draws")
        if _add_column_if_missing(cursor, "Standings", "group_name", "VARCHAR(30) NULL AFTER team_id", cache=cache):
            changes.append("Standings.group_name")
            cursor.execute(
                "UPDATE Standings st "
                "JOIN TeamRegistrations tr ON tr.season_id = st.season_id AND tr.team_id = st.team_id "
                "SET st.group_name = tr.group_name WHERE st.group_name IS NULL"
            )
        if _add_column_if_missing(cursor, "Standings", "group_rank", "INT UNSIGNED NULL AFTER rank_position", cache=cache):
            changes.append("Standings.group_rank")

        # Drop uq_standing_season_rank so genuinely tied teams can share the same rank_position (Item 44)
        if _index_exists(cursor, "Standings", "uq_standing_season_rank", cache=cache):
            cursor.execute("ALTER TABLE Standings DROP INDEX uq_standing_season_rank")
            changes.append("DROP Standings.uq_standing_season_rank (allow tied ranks)")

        # Tighten chk_standing_totals from >= to exact = once verified clean (Item 33)
        cursor.execute(
            "SELECT COUNT(*) FROM Standings WHERE matches_played <> (wins + losses + ties + draws + no_results)"
        )
        if cursor.fetchone()[0] == 0:
            if _constraint_exists(cursor, "Standings", "chk_standing_totals", cache=cache):
                cursor.execute("ALTER TABLE Standings DROP CHECK chk_standing_totals")
            cursor.execute(
                "ALTER TABLE Standings ADD CONSTRAINT chk_standing_totals "
                "CHECK (matches_played = wins + losses + ties + draws + no_results)"
            )

        # ------------------------------------------------------------------
        # 8. Supporting metadata columns across remaining entities (no discarded UI inputs)
        # ------------------------------------------------------------------
        _add_column_if_missing(cursor, "Tournaments", "host_country", "VARCHAR(60) NULL AFTER tournament_name", cache=cache)
        _add_column_if_missing(cursor, "Tournaments", "description", "VARCHAR(500) NULL AFTER status", cache=cache)
        _add_column_if_missing(cursor, "Tournaments", "is_archived", "BOOLEAN NOT NULL DEFAULT FALSE AFTER description", cache=cache)

        _add_column_if_missing(cursor, "Seasons", "is_archived", "BOOLEAN NOT NULL DEFAULT FALSE AFTER status", cache=cache)

        _add_column_if_missing(cursor, "Venues", "is_active", "BOOLEAN NOT NULL DEFAULT TRUE AFTER pitch_type", cache=cache)
        _add_column_if_missing(cursor, "Venues", "description", "VARCHAR(500) NULL AFTER is_active", cache=cache)
        # Item 43: Unconditional candidate key on Venues even when city IS NULL
        if _add_column_if_missing(
            cursor, "Venues", "city_norm",
            "VARCHAR(60) GENERATED ALWAYS AS (COALESCE(LOWER(TRIM(city)), '')) VIRTUAL AFTER city",
            cache=cache,
        ):
            changes.append("Venues.city_norm")
        if not _index_exists(cursor, "Venues", "uq_venue_name_city_norm", cache=cache):
            cursor.execute(
                "SELECT COUNT(*) FROM ("
                "  SELECT LOWER(TRIM(venue_name)) vn, COALESCE(LOWER(TRIM(city)), '') ct "
                "  FROM Venues GROUP BY vn, ct HAVING COUNT(*) > 1"
                ") dup"
            )
            if cursor.fetchone()[0] == 0:
                cursor.execute("ALTER TABLE Venues ADD UNIQUE KEY uq_venue_name_city_norm (venue_name, city_norm)")
                changes.append("Venues.uq_venue_name_city_norm")

        _add_column_if_missing(cursor, "Teams", "home_venue_id", "INT UNSIGNED NULL AFTER city", cache=cache)
        _add_column_if_missing(cursor, "Teams", "description", "VARCHAR(500) NULL AFTER founded_year", cache=cache)

        _add_column_if_missing(cursor, "Players", "is_overseas", "BOOLEAN NOT NULL DEFAULT FALSE AFTER is_active", cache=cache)
        _add_column_if_missing(cursor, "Players", "availability_status", "VARCHAR(20) NOT NULL DEFAULT 'Active' AFTER is_overseas", cache=cache)

        _add_column_if_missing(cursor, "Coaches", "nationality", "VARCHAR(50) NULL AFTER coach_role", cache=cache)
        _add_column_if_missing(cursor, "Coaches", "date_of_birth", "DATE NULL AFTER nationality", cache=cache)
        _add_column_if_missing(cursor, "Coaches", "email", "VARCHAR(254) NULL AFTER hired_on", cache=cache)
        _add_column_if_missing(cursor, "Coaches", "phone", "VARCHAR(30) NULL AFTER email", cache=cache)
        _add_column_if_missing(cursor, "Coaches", "is_active", "BOOLEAN NOT NULL DEFAULT TRUE AFTER phone", cache=cache)

        _add_column_if_missing(cursor, "PlayerContracts", "contract_type", "VARCHAR(30) NOT NULL DEFAULT 'Seasonal' AFTER team_id", cache=cache)
        _add_column_if_missing(cursor, "PlayerContracts", "status", "VARCHAR(20) NOT NULL DEFAULT 'Active' AFTER salary", cache=cache)

        # Avoid exclusive metadata lock on Users if an external GUI holds a read transaction;
        # official profile fields live in OfficialProfiles below.
        try:
            _add_column_if_missing(cursor, "Users", "full_name", "VARCHAR(100) NULL AFTER username", cache=cache)
            _add_column_if_missing(cursor, "Users", "phone", "VARCHAR(30) NULL AFTER email", cache=cache)
        except Exception:
            pass

        if not _table_exists(cursor, "OfficialProfiles", cache=cache):
            cursor.execute(
                """
                CREATE TABLE OfficialProfiles (
                  user_id INT UNSIGNED NOT NULL,
                  official_type VARCHAR(40) NULL,
                  nationality VARCHAR(50) NULL,
                  date_of_birth DATE NULL,
                  experience_years TINYINT UNSIGNED NULL,
                  PRIMARY KEY (user_id)
                ) ENGINE=InnoDB
                """
            )
            changes.append("TABLE OfficialProfiles")
        elif _add_column_if_missing(cursor, "OfficialProfiles", "experience_years", "TINYINT UNSIGNED NULL AFTER date_of_birth", cache=cache):
            changes.append("OfficialProfiles.experience_years")

        # ------------------------------------------------------------------
        # 9. InningsPlayerStats table (Items 21 & 22: per-innings batting/bowling + maidens/wides/no-balls/dismissal)
        # ------------------------------------------------------------------
        if not _table_exists(cursor, "InningsPlayerStats", cache=cache):
            cursor.execute(
                """
                CREATE TABLE InningsPlayerStats (
                  innings_stat_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
                  innings_id INT UNSIGNED NOT NULL,
                  player_id INT UNSIGNED NOT NULL,
                  batting_position TINYINT UNSIGNED NULL,
                  runs_scored INT UNSIGNED NOT NULL DEFAULT 0,
                  balls_faced INT UNSIGNED NOT NULL DEFAULT 0,
                  fours INT UNSIGNED NOT NULL DEFAULT 0,
                  sixes INT UNSIGNED NOT NULL DEFAULT 0,
                  dismissal_type VARCHAR(40) NULL DEFAULT 'not_out',
                  balls_bowled INT UNSIGNED NOT NULL DEFAULT 0,
                  maidens TINYINT UNSIGNED NOT NULL DEFAULT 0,
                  runs_conceded INT UNSIGNED NOT NULL DEFAULT 0,
                  wickets_taken TINYINT UNSIGNED NOT NULL DEFAULT 0,
                  wides TINYINT UNSIGNED NOT NULL DEFAULT 0,
                  no_balls TINYINT UNSIGNED NOT NULL DEFAULT 0,
                  source_mode ENUM('live','manual') NOT NULL DEFAULT 'live',
                  PRIMARY KEY (innings_stat_id),
                  UNIQUE KEY uq_ips_innings_player (innings_id, player_id),
                  CONSTRAINT fk_ips_innings FOREIGN KEY (innings_id) REFERENCES Innings(innings_id)
                    ON DELETE CASCADE ON UPDATE CASCADE,
                  CONSTRAINT fk_ips_player FOREIGN KEY (player_id) REFERENCES Players(player_id)
                    ON DELETE RESTRICT ON UPDATE CASCADE,
                  CONSTRAINT chk_ips_boundaries CHECK (runs_scored >= (fours * 4) + (sixes * 6)),
                  CONSTRAINT chk_ips_bat_pos CHECK (batting_position IS NULL OR batting_position BETWEEN 1 AND 11)
                ) ENGINE=InnoDB
                """
            )
            changes.append("TABLE InningsPlayerStats")

        # ------------------------------------------------------------------
        # 10. TournamentRules table (Items 33, 36, 40)
        # ------------------------------------------------------------------
        if not _table_exists(cursor, "TournamentRules", cache=cache):
            cursor.execute(
                """
                CREATE TABLE TournamentRules (
                  rule_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
                  tournament_id INT UNSIGNED NOT NULL,
                  win_points TINYINT UNSIGNED NOT NULL DEFAULT 2,
                  tie_points TINYINT UNSIGNED NOT NULL DEFAULT 1,
                  draw_points TINYINT UNSIGNED NOT NULL DEFAULT 1,
                  no_result_points TINYINT UNSIGNED NOT NULL DEFAULT 1,
                  max_overs_per_bowler TINYINT UNSIGNED NULL,
                  require_full_xi BOOLEAN NOT NULL DEFAULT TRUE,
                  allow_super_over BOOLEAN NOT NULL DEFAULT TRUE,
                  PRIMARY KEY (rule_id),
                  UNIQUE KEY uq_rules_tournament (tournament_id),
                  CONSTRAINT fk_rules_tournament FOREIGN KEY (tournament_id) REFERENCES Tournaments(tournament_id)
                    ON DELETE CASCADE ON UPDATE CASCADE
                ) ENGINE=InnoDB
                """
            )
            changes.append("TABLE TournamentRules")

        # ------------------------------------------------------------------
        # 11. AuditLog table for corrections, mode switches & disciplinary history (Items 29, 41, 43)
        # ------------------------------------------------------------------
        if not _table_exists(cursor, "AuditLog", cache=cache):
            cursor.execute(
                """
                CREATE TABLE AuditLog (
                  audit_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                  entity_type VARCHAR(50) NOT NULL,
                  entity_id BIGINT UNSIGNED NULL,
                  action VARCHAR(60) NOT NULL,
                  actor_user_id INT UNSIGNED NULL,
                  details VARCHAR(1000) NULL,
                  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                  PRIMARY KEY (audit_id),
                  KEY ix_audit_entity (entity_type, entity_id),
                  KEY ix_audit_actor (actor_user_id)
                ) ENGINE=InnoDB
                """
            )
            changes.append("TABLE AuditLog")

        # ------------------------------------------------------------------
        # 12. Protect historical match & squad records from parent CASCADE deletion (Item 43)
        # ------------------------------------------------------------------
        _ensure_fk_restrict(cursor, "Seasons", "fk_seasons_tournament", "tournament_id", "Tournaments", "tournament_id", changes, cache=cache)
        _ensure_fk_restrict(cursor, "Matches", "fk_match_season", "season_id", "Seasons", "season_id", changes, cache=cache)
        _ensure_fk_restrict(cursor, "TeamRegistrations", "fk_registration_season", "season_id", "Seasons", "season_id", changes, cache=cache)
        _ensure_fk_restrict(cursor, "TeamRegistrations", "fk_registration_team", "team_id", "Teams", "team_id", changes, cache=cache)
        _ensure_fk_restrict(cursor, "PlayerContracts", "fk_contract_player", "player_id", "Players", "player_id", changes, cache=cache)
        _ensure_fk_restrict(cursor, "PlayerContracts", "fk_contract_team", "team_id", "Teams", "team_id", changes, cache=cache)
        _ensure_fk_restrict(cursor, "Coaches", "fk_coach_team", "team_id", "Teams", "team_id", changes, cache=cache)

        # ------------------------------------------------------------------
        # 13. Unique wicket per delivery & active fixture business key (Items 03, 39, 43)
        # ------------------------------------------------------------------
        if not _index_exists(cursor, "Wickets", "uq_wicket_delivery", cache=cache):
            cursor.execute(
                "SELECT COUNT(*) FROM ("
                "  SELECT delivery_id FROM Wickets GROUP BY delivery_id HAVING COUNT(*) > 1"
                ") dup"
            )
            if cursor.fetchone()[0] == 0:
                cursor.execute("ALTER TABLE Wickets ADD UNIQUE KEY uq_wicket_delivery (delivery_id)")
                changes.append("Wickets.uq_wicket_delivery")

        # Virtual generated columns for active fixture uniqueness (NULL when postponed/abandoned so rescheduling works)
        if _add_column_if_missing(
            cursor, "Matches", "active_pair_key",
            "VARCHAR(64) GENERATED ALWAYS AS ("
            "  CASE WHEN status IN ('postponed','abandoned') THEN NULL "
            "       ELSE CONCAT(season_id, ':', LEAST(home_team_id, away_team_id), ':', GREATEST(home_team_id, away_team_id), ':', DATE_FORMAT(match_date, '%Y-%m-%d %H:%i:%s')) "
            "  END"
            ") VIRTUAL AFTER is_archived",
            cache=cache,
        ):
            changes.append("Matches.active_pair_key")
        if not _index_exists(cursor, "Matches", "uq_matches_active_fixture", cache=cache):
            cursor.execute(
                "SELECT COUNT(*) FROM ("
                "  SELECT active_pair_key FROM Matches WHERE active_pair_key IS NOT NULL "
                "  GROUP BY active_pair_key HAVING COUNT(*) > 1"
                ") dup"
            )
            if cursor.fetchone()[0] == 0:
                cursor.execute("ALTER TABLE Matches ADD UNIQUE KEY uq_matches_active_fixture (active_pair_key)")
                changes.append("Matches.uq_matches_active_fixture")

        # ------------------------------------------------------------------
        # 14. Updated & Missing Triggers (Items 03, 17, 20, 30-42)
        # ------------------------------------------------------------------
        _install_triggers(cursor)
        changes.append("Triggers refreshed")

        # ------------------------------------------------------------------
        # 15. Refresh reporting views (Items 33, 40, 44)
        # ------------------------------------------------------------------
        # vw_top_bowlers aggregates from PlayerAppearances (which stores regulation-innings wickets
        # for BOTH live-scored and manual-scorecard matches, excluding super-over shootouts).
        cursor.execute(
            """
            CREATE OR REPLACE VIEW vw_top_bowlers AS
            SELECT p.player_id, p.full_name,
                   COALESCE(SUM(pa.wickets_taken), 0) AS wickets
            FROM Players p
            LEFT JOIN Lineups l ON l.player_id = p.player_id
            LEFT JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
            GROUP BY p.player_id, p.full_name
            """
        )
        cursor.execute(
            """
            CREATE OR REPLACE VIEW vw_player_batting_stats AS
            SELECT p.player_id, p.full_name,
                   COALESCE(SUM(pa.runs_scored), 0) AS runs,
                   COALESCE(SUM(pa.balls_faced), 0) AS balls_faced,
                   COALESCE(SUM(pa.fours), 0) AS fours,
                   COALESCE(SUM(pa.sixes), 0) AS sixes
            FROM Players p
            LEFT JOIN Lineups l ON l.player_id = p.player_id
            LEFT JOIN PlayerAppearances pa ON pa.lineup_id = l.lineup_id
            GROUP BY p.player_id, p.full_name
            """
        )
        cursor.execute(
            """
            CREATE OR REPLACE VIEW vw_team_standings AS
            SELECT s.season_id, t.team_id, t.team_name, s.group_name, s.matches_played,
                   s.wins, s.losses, s.ties, s.draws, s.no_results, s.points,
                   s.net_run_rate, s.rank_position, s.group_rank
            FROM Standings s
            JOIN Teams t ON t.team_id = s.team_id
            """
        )
        changes.append("Views refreshed")

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS SchemaMeta (
              meta_key VARCHAR(64) NOT NULL,
              meta_value VARCHAR(128) NOT NULL,
              updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
              PRIMARY KEY (meta_key)
            ) ENGINE=InnoDB
            """
        )
        cursor.execute(
            "INSERT INTO SchemaMeta (meta_key, meta_value) VALUES ('migration_version', %s) "
            "ON DUPLICATE KEY UPDATE meta_value = VALUES(meta_value)",
            (_SCHEMA_VERSION,),
        )

        conn.commit()
        _MIGRATIONS_APPLIED = True
        if verbose:
            print("Migration applied successfully. Updates:", ", ".join(changes))
        return changes
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        try:
            cursor.close()
        except Exception:
            pass
        try:
            conn.close()
        except Exception:
            pass


def _install_triggers(cursor):
    """Recreate business-rule triggers with full INSERT + UPDATE + Parent-Mutation coverage."""
    triggers = [
        # ---------------- Tournaments BI & BU (Item 42) ----------------
        ("trg_tournament_creator_bi", """
        CREATE TRIGGER trg_tournament_creator_bi BEFORE INSERT ON Tournaments
        FOR EACH ROW
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM Users WHERE user_id = NEW.created_by AND role IN ('admin','organiser') AND is_active = TRUE) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Tournament creator must be an active admin or organiser';
          END IF;
        END
        """),
        ("trg_tournament_creator_bu", """
        CREATE TRIGGER trg_tournament_creator_bu BEFORE UPDATE ON Tournaments
        FOR EACH ROW
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM Users WHERE user_id = NEW.created_by AND role IN ('admin','organiser') AND is_active = TRUE) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Tournament creator must be an active admin or organiser';
          END IF;
          IF EXISTS (
            SELECT 1 FROM Seasons s
            WHERE s.tournament_id = NEW.tournament_id
              AND (s.start_date < NEW.start_date OR s.end_date > NEW.end_date)
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Cannot narrow tournament dates outside existing child season dates';
          END IF;
        END
        """),

        # ---------------- Seasons BI & BU (Item 42) ----------------
        ("trg_season_dates_bi", """
        CREATE TRIGGER trg_season_dates_bi BEFORE INSERT ON Seasons
        FOR EACH ROW
        BEGIN
          IF NOT EXISTS (
            SELECT 1 FROM Tournaments t
            WHERE t.tournament_id = NEW.tournament_id
              AND NEW.start_date >= t.start_date
              AND NEW.end_date <= t.end_date
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Season dates must be within tournament dates';
          END IF;
        END
        """),
        ("trg_season_dates_bu", """
        CREATE TRIGGER trg_season_dates_bu BEFORE UPDATE ON Seasons
        FOR EACH ROW
        BEGIN
          IF NOT EXISTS (
            SELECT 1 FROM Tournaments t
            WHERE t.tournament_id = NEW.tournament_id
              AND NEW.start_date >= t.start_date
              AND NEW.end_date <= t.end_date
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Season dates must be within tournament dates';
          END IF;
          IF EXISTS (
            SELECT 1 FROM Matches m
            WHERE m.season_id = NEW.season_id
              AND (DATE(m.match_date) < NEW.start_date OR DATE(m.match_date) > NEW.end_date)
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Cannot change season dates outside already-scheduled match dates';
          END IF;
          IF EXISTS (
            SELECT 1 FROM Awards a
            WHERE a.season_id = NEW.season_id
              AND (a.awarded_on < NEW.start_date OR a.awarded_on > NEW.end_date)
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Cannot change season dates outside existing season award dates';
          END IF;
        END
        """),

        # ---------------- TeamRegistrations BI & BU (Item 42) ----------------
        ("trg_registration_bi", """
        CREATE TRIGGER trg_registration_bi BEFORE INSERT ON TeamRegistrations
        FOR EACH ROW
        BEGIN
          DECLARE v_active BOOLEAN;
          SELECT is_active INTO v_active FROM Teams WHERE team_id = NEW.team_id;
          IF NEW.status = 'approved' AND v_active = FALSE THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='An inactive team cannot be approved for a season';
          END IF;
        END
        """),
        ("trg_registration_bu", """
        CREATE TRIGGER trg_registration_bu BEFORE UPDATE ON TeamRegistrations
        FOR EACH ROW
        BEGIN
          DECLARE v_active BOOLEAN;
          SELECT is_active INTO v_active FROM Teams WHERE team_id = NEW.team_id;
          IF NEW.status = 'approved' AND v_active = FALSE THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='An inactive team cannot be approved for a season';
          END IF;
          IF (OLD.status = 'approved' AND NEW.status <> 'approved')
             OR OLD.season_id <> NEW.season_id
             OR OLD.team_id <> NEW.team_id THEN
            IF EXISTS (
              SELECT 1 FROM Matches m
              WHERE m.season_id = OLD.season_id
                AND (m.home_team_id = OLD.team_id OR m.away_team_id = OLD.team_id)
            ) THEN
              SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Cannot revoke or move an approved team registration while matches exist for that team in this season';
            END IF;
          END IF;
        END
        """),

        # ---------------- PlayerContracts BI & BU (Item 35) ----------------
        # Scoped overlap rule: only ACTIVE non-Loan contracts within the same team or same team
        # category collide, allowing expired/terminated history and distinct club vs age-group/loan commitments.
        ("trg_contract_overlap_bi", """
        CREATE TRIGGER trg_contract_overlap_bi BEFORE INSERT ON PlayerContracts
        FOR EACH ROW
        BEGIN
          DECLARE v_cat VARCHAR(50);
          SELECT category INTO v_cat FROM Teams WHERE team_id = NEW.team_id;
          IF COALESCE(NEW.status, 'Active') = 'Active' AND COALESCE(NEW.contract_type, 'Seasonal') <> 'Loan' AND EXISTS (
            SELECT 1 FROM PlayerContracts pc
            JOIN Teams t ON t.team_id = pc.team_id
            WHERE pc.player_id = NEW.player_id
              AND COALESCE(pc.status, 'Active') = 'Active'
              AND COALESCE(pc.contract_type, 'Seasonal') <> 'Loan'
              AND (pc.team_id = NEW.team_id OR t.category = v_cat)
              AND pc.start_date <= COALESCE(NEW.end_date, '9999-12-31')
              AND NEW.start_date <= COALESCE(pc.end_date, '9999-12-31')
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Player already has an overlapping active contract in this competition category';
          END IF;
          IF COALESCE(NEW.status, 'Active') = 'Active' AND NEW.jersey_number IS NOT NULL AND EXISTS (
            SELECT 1 FROM PlayerContracts pc
            WHERE pc.team_id = NEW.team_id
              AND COALESCE(pc.status, 'Active') = 'Active'
              AND pc.jersey_number = NEW.jersey_number
              AND pc.start_date <= COALESCE(NEW.end_date, '9999-12-31')
              AND NEW.start_date <= COALESCE(pc.end_date, '9999-12-31')
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Jersey number is already assigned to an active player on this team during this period';
          END IF;
        END
        """),
        ("trg_contract_overlap_bu", """
        CREATE TRIGGER trg_contract_overlap_bu BEFORE UPDATE ON PlayerContracts
        FOR EACH ROW
        BEGIN
          DECLARE v_cat VARCHAR(50);
          SELECT category INTO v_cat FROM Teams WHERE team_id = NEW.team_id;
          IF COALESCE(NEW.status, 'Active') = 'Active' AND COALESCE(NEW.contract_type, 'Seasonal') <> 'Loan' AND EXISTS (
            SELECT 1 FROM PlayerContracts pc
            JOIN Teams t ON t.team_id = pc.team_id
            WHERE pc.contract_id <> OLD.contract_id
              AND pc.player_id = NEW.player_id
              AND COALESCE(pc.status, 'Active') = 'Active'
              AND COALESCE(pc.contract_type, 'Seasonal') <> 'Loan'
              AND (pc.team_id = NEW.team_id OR t.category = v_cat)
              AND pc.start_date <= COALESCE(NEW.end_date, '9999-12-31')
              AND NEW.start_date <= COALESCE(pc.end_date, '9999-12-31')
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Player already has an overlapping active contract in this competition category';
          END IF;
          IF COALESCE(NEW.status, 'Active') = 'Active' AND NEW.jersey_number IS NOT NULL AND EXISTS (
            SELECT 1 FROM PlayerContracts pc
            WHERE pc.contract_id <> OLD.contract_id
              AND pc.team_id = NEW.team_id
              AND COALESCE(pc.status, 'Active') = 'Active'
              AND pc.jersey_number = NEW.jersey_number
              AND pc.start_date <= COALESCE(NEW.end_date, '9999-12-31')
              AND NEW.start_date <= COALESCE(pc.end_date, '9999-12-31')
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Jersey number is already assigned to an active player on this team during this period';
          END IF;
        END
        """),

        # ---------------- Matches BI & BU (Items 03, 17, 34, 42) ----------------
        ("trg_match_bi", """
        CREATE TRIGGER trg_match_bi BEFORE INSERT ON Matches
        FOR EACH ROW
        BEGIN
          DECLARE v_start DATE; DECLARE v_end DATE; DECLARE v_fmt VARCHAR(10); DECLARE v_clash_mins INT;
          IF NEW.home_team_id = NEW.away_team_id THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Home and away teams must be different';
          END IF;
          IF (NEW.toss_winner_team_id IS NULL) <> (NEW.toss_decision IS NULL) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Toss winner and toss decision must both be set or both be NULL';
          END IF;
          IF NEW.status <> 'completed' AND NEW.winner_team_id IS NOT NULL THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Winner can only be set when match status is completed';
          END IF;
          IF NEW.status = 'completed' AND NEW.result_type IN ('tie','draw','no_result','abandoned') AND NEW.winner_team_id IS NOT NULL THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Tie, draw, no-result, and abandoned matches must not have a winner';
          END IF;
          IF NEW.status = 'completed' AND NEW.result_type IN ('runs','wickets','super_over') AND NEW.winner_team_id IS NULL THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='A decisive completed match (runs, wickets, or super_over) requires a winning team';
          END IF;
          SELECT s.start_date, s.end_date, t.format INTO v_start, v_end, v_fmt
            FROM Seasons s JOIN Tournaments t ON t.tournament_id = s.tournament_id
            WHERE s.season_id = NEW.season_id;
          IF DATE(NEW.match_date) < v_start OR DATE(NEW.match_date) > v_end THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Match date must fall within the season dates';
          END IF;
          IF v_fmt = 'Custom' AND (NEW.overs_per_innings IS NULL OR NEW.overs_per_innings < 1 OR NEW.overs_per_innings > 100) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Custom-format matches must define overs_per_innings (1 to 100)';
          END IF;
          IF v_fmt = 'Test' AND NEW.overs_per_innings IS NOT NULL THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Test matches must leave overs_per_innings NULL';
          END IF;
          IF v_fmt = 'T10' AND NEW.overs_per_innings IS NOT NULL AND NEW.overs_per_innings > 10 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='T10 matches cannot exceed 10 overs per innings (use 1-10 for reduced-overs conditions or leave NULL)';
          END IF;
          IF v_fmt = 'T20' AND NEW.overs_per_innings IS NOT NULL AND NEW.overs_per_innings > 20 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='T20 matches cannot exceed 20 overs per innings (use 1-20 for reduced-overs conditions or leave NULL)';
          END IF;
          IF v_fmt = 'ODI' AND NEW.overs_per_innings IS NOT NULL AND NEW.overs_per_innings > 50 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='ODI matches cannot exceed 50 overs per innings (use 1-50 for reduced-overs conditions or leave NULL)';
          END IF;
          IF NEW.toss_winner_team_id IS NOT NULL AND NEW.toss_winner_team_id NOT IN (NEW.home_team_id, NEW.away_team_id) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Toss winner must be one of the two participating teams';
          END IF;
          IF NEW.winner_team_id IS NOT NULL AND NEW.winner_team_id NOT IN (NEW.home_team_id, NEW.away_team_id) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Winner must be one of the two participating teams';
          END IF;
          IF NOT EXISTS (SELECT 1 FROM TeamRegistrations r WHERE r.season_id = NEW.season_id AND r.team_id = NEW.home_team_id AND r.status = 'approved')
             OR NOT EXISTS (SELECT 1 FROM TeamRegistrations r WHERE r.season_id = NEW.season_id AND r.team_id = NEW.away_team_id AND r.status = 'approved') THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Both teams must have approved registrations in this season';
          END IF;
          IF NEW.status NOT IN ('postponed','abandoned') AND EXISTS (
            SELECT 1 FROM Matches m
            WHERE m.season_id = NEW.season_id
              AND m.match_date = NEW.match_date
              AND m.status NOT IN ('postponed','abandoned')
              AND ((m.home_team_id = NEW.home_team_id AND m.away_team_id = NEW.away_team_id)
                   OR (m.home_team_id = NEW.away_team_id AND m.away_team_id = NEW.home_team_id))
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Duplicate fixture: these two teams are already scheduled at this exact date and time';
          END IF;
          SET v_clash_mins = CASE WHEN v_fmt = 'Test' THEN 5760 WHEN v_fmt = 'ODI' THEN 480 ELSE 180 END;
          IF NEW.status NOT IN ('postponed','abandoned') AND EXISTS (
            SELECT 1 FROM Matches m
            WHERE m.venue_id = NEW.venue_id
              AND m.status NOT IN ('postponed','abandoned')
              AND ABS(TIMESTAMPDIFF(MINUTE, m.match_date, NEW.match_date)) < v_clash_mins
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Venue scheduling conflict: another match is scheduled at this venue within the format window';
          END IF;
          IF NEW.status NOT IN ('postponed','abandoned') AND EXISTS (
            SELECT 1 FROM Matches m
            WHERE m.status NOT IN ('postponed','abandoned')
              AND ABS(TIMESTAMPDIFF(MINUTE, m.match_date, NEW.match_date)) < v_clash_mins
              AND (m.home_team_id IN (NEW.home_team_id, NEW.away_team_id)
                   OR m.away_team_id IN (NEW.home_team_id, NEW.away_team_id))
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Team scheduling conflict: one of the teams already has a match within the format window';
          END IF;
        END
        """),
        ("trg_match_bu", """
        CREATE TRIGGER trg_match_bu BEFORE UPDATE ON Matches
        FOR EACH ROW
        BEGIN
          DECLARE v_start DATE; DECLARE v_end DATE; DECLARE v_fmt VARCHAR(10); DECLARE v_clash_mins INT;
          IF NEW.home_team_id = NEW.away_team_id THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Home and away teams must be different';
          END IF;
          IF (NEW.toss_winner_team_id IS NULL) <> (NEW.toss_decision IS NULL) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Toss winner and toss decision must both be set or both be NULL';
          END IF;
          IF NEW.status <> 'completed' AND NEW.winner_team_id IS NOT NULL THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Winner can only be set when match status is completed';
          END IF;
          IF NEW.status = 'completed' AND NEW.result_type IN ('tie','draw','no_result','abandoned') AND NEW.winner_team_id IS NOT NULL THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Tie, draw, no-result, and abandoned matches must not have a winner';
          END IF;
          IF NEW.status = 'completed' AND NEW.result_type IN ('runs','wickets','super_over') AND NEW.winner_team_id IS NULL THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='A decisive completed match (runs, wickets, or super_over) requires a winning team';
          END IF;
          -- Item 42: Protect dependent rows on parent Match updates
          IF (OLD.home_team_id <> NEW.home_team_id OR OLD.away_team_id <> NEW.away_team_id) AND (
            EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id = OLD.match_id)
            OR EXISTS (SELECT 1 FROM Innings i WHERE i.match_id = OLD.match_id)
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Cannot change participating teams on a match that already has saved lineups or innings';
          END IF;
          IF OLD.season_id <> NEW.season_id AND (
            EXISTS (SELECT 1 FROM Innings i WHERE i.match_id = OLD.match_id)
            OR EXISTS (SELECT 1 FROM Awards a WHERE a.match_id = OLD.match_id)
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Cannot move a match to another season once innings or match awards exist';
          END IF;
          SELECT s.start_date, s.end_date, t.format INTO v_start, v_end, v_fmt
            FROM Seasons s JOIN Tournaments t ON t.tournament_id = s.tournament_id
            WHERE s.season_id = NEW.season_id;
          IF DATE(NEW.match_date) < v_start OR DATE(NEW.match_date) > v_end THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Match date must fall within the season dates';
          END IF;
          IF v_fmt = 'Custom' AND (NEW.overs_per_innings IS NULL OR NEW.overs_per_innings < 1 OR NEW.overs_per_innings > 100) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Custom-format matches must define overs_per_innings (1 to 100)';
          END IF;
          IF v_fmt = 'Test' AND NEW.overs_per_innings IS NOT NULL THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Test matches must leave overs_per_innings NULL';
          END IF;
          IF v_fmt = 'T10' AND NEW.overs_per_innings IS NOT NULL AND NEW.overs_per_innings > 10 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='T10 matches cannot exceed 10 overs per innings';
          END IF;
          IF v_fmt = 'T20' AND NEW.overs_per_innings IS NOT NULL AND NEW.overs_per_innings > 20 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='T20 matches cannot exceed 20 overs per innings';
          END IF;
          IF v_fmt = 'ODI' AND NEW.overs_per_innings IS NOT NULL AND NEW.overs_per_innings > 50 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='ODI matches cannot exceed 50 overs per innings';
          END IF;
          IF NEW.toss_winner_team_id IS NOT NULL AND NEW.toss_winner_team_id NOT IN (NEW.home_team_id, NEW.away_team_id) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Toss winner must be one of the two participating teams';
          END IF;
          IF NEW.winner_team_id IS NOT NULL AND NEW.winner_team_id NOT IN (NEW.home_team_id, NEW.away_team_id) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Winner must be one of the two participating teams';
          END IF;
          IF NOT EXISTS (SELECT 1 FROM TeamRegistrations r WHERE r.season_id = NEW.season_id AND r.team_id = NEW.home_team_id AND r.status = 'approved')
             OR NOT EXISTS (SELECT 1 FROM TeamRegistrations r WHERE r.season_id = NEW.season_id AND r.team_id = NEW.away_team_id AND r.status = 'approved') THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Both teams must have approved registrations in this season';
          END IF;
          IF NEW.status NOT IN ('postponed','abandoned') AND EXISTS (
            SELECT 1 FROM Matches m
            WHERE m.match_id <> OLD.match_id
              AND m.season_id = NEW.season_id
              AND m.match_date = NEW.match_date
              AND m.status NOT IN ('postponed','abandoned')
              AND ((m.home_team_id = NEW.home_team_id AND m.away_team_id = NEW.away_team_id)
                   OR (m.home_team_id = NEW.away_team_id AND m.away_team_id = NEW.home_team_id))
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Duplicate fixture: these two teams are already scheduled at this exact date and time';
          END IF;
          SET v_clash_mins = CASE WHEN v_fmt = 'Test' THEN 5760 WHEN v_fmt = 'ODI' THEN 480 ELSE 180 END;
          IF NEW.status NOT IN ('postponed','abandoned') AND EXISTS (
            SELECT 1 FROM Matches m
            WHERE m.match_id <> OLD.match_id
              AND m.venue_id = NEW.venue_id
              AND m.status NOT IN ('postponed','abandoned')
              AND ABS(TIMESTAMPDIFF(MINUTE, m.match_date, NEW.match_date)) < v_clash_mins
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Venue scheduling conflict: another match is scheduled at this venue within the format window';
          END IF;
          IF NEW.status NOT IN ('postponed','abandoned') AND EXISTS (
            SELECT 1 FROM Matches m
            WHERE m.match_id <> OLD.match_id
              AND m.status NOT IN ('postponed','abandoned')
              AND ABS(TIMESTAMPDIFF(MINUTE, m.match_date, NEW.match_date)) < v_clash_mins
              AND (m.home_team_id IN (NEW.home_team_id, NEW.away_team_id)
                   OR m.away_team_id IN (NEW.home_team_id, NEW.away_team_id))
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Team scheduling conflict: one of the teams already has a match within the format window';
          END IF;
        END
        """),

        # ---------------- Lineups BI & BU (Items 06, 20, 35, 41, 42) ----------------
        ("trg_lineup_bi", """
        CREATE TRIGGER trg_lineup_bi BEFORE INSERT ON Lineups
        FOR EACH ROW
        BEGIN
          DECLARE v_date DATE;
          SELECT DATE(match_date) INTO v_date FROM Matches WHERE match_id = NEW.match_id;
          IF NOT EXISTS (SELECT 1 FROM Matches m WHERE m.match_id = NEW.match_id AND NEW.team_id IN (m.home_team_id, m.away_team_id)) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Lineup team must participate in this match';
          END IF;
          IF NOT EXISTS (
            SELECT 1 FROM Players p
            WHERE p.player_id = NEW.player_id
              AND p.is_active = TRUE
              AND COALESCE(p.availability_status, 'Active') NOT IN ('Retired', 'Unavailable')
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Selected player is inactive or unavailable and cannot be added to a lineup';
          END IF;
          IF NOT EXISTS (
            SELECT 1 FROM PlayerContracts pc
            WHERE pc.player_id = NEW.player_id
              AND pc.team_id = NEW.team_id
              AND COALESCE(pc.status, 'Active') = 'Active'
              AND pc.start_date <= v_date
              AND (pc.end_date IS NULL OR pc.end_date >= v_date)
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Player must have an active contract with the lineup team on match date';
          END IF;
          -- Item 41: Enforce disciplinary ban/suspension eligibility
          IF EXISTS (
            SELECT 1 FROM Penalties pen
            WHERE pen.player_id = NEW.player_id
              AND pen.penalty_type IN ('suspend', 'ban')
              AND pen.status IN ('pending', 'served')
              AND pen.match_id <> NEW.match_id
              AND pen.penalty_date <= v_date
              AND (
                pen.penalty_type = 'ban'
                OR (pen.suspension_end_date IS NOT NULL AND pen.suspension_end_date >= v_date)
                OR (pen.suspension_end_date IS NULL AND COALESCE(pen.suspension_matches, 1) > (
                  SELECT COUNT(*) FROM Matches m2
                  WHERE DATE(m2.match_date) > pen.penalty_date
                    AND DATE(m2.match_date) < v_date
                    AND m2.status = 'completed'
                    AND (m2.home_team_id = NEW.team_id OR m2.away_team_id = NEW.team_id)
                ))
              )
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Player is currently serving an active disciplinary suspension or ban on this match date';
          END IF;
          IF NEW.is_playing_xi = FALSE THEN
            SET NEW.batting_order = NULL;
            IF NEW.is_captain = TRUE OR NEW.is_wicket_keeper = TRUE THEN
              SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Designated captain and wicket-keeper must be in the Playing XI (not a reserve)';
            END IF;
          END IF;
          IF NEW.is_playing_xi = TRUE AND (SELECT COUNT(*) FROM Lineups l WHERE l.match_id = NEW.match_id AND l.team_id = NEW.team_id AND l.is_playing_xi = TRUE) >= 11 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='A team cannot have more than 11 playing XI players';
          END IF;
          IF NEW.is_captain = TRUE AND EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id = NEW.match_id AND l.team_id = NEW.team_id AND l.is_captain = TRUE) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='A team can have only one designated captain per match';
          END IF;
          IF NEW.is_wicket_keeper = TRUE AND EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id = NEW.match_id AND l.team_id = NEW.team_id AND l.is_wicket_keeper = TRUE) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='A team can have only one designated wicket-keeper per match';
          END IF;
        END
        """),
        ("trg_lineup_bu", """
        CREATE TRIGGER trg_lineup_bu BEFORE UPDATE ON Lineups
        FOR EACH ROW
        BEGIN
          DECLARE v_date DATE;
          SELECT DATE(match_date) INTO v_date FROM Matches WHERE match_id = NEW.match_id;
          -- Item 42: Protect dependent ball-by-ball / penalty rows
          IF (OLD.match_id <> NEW.match_id OR OLD.team_id <> NEW.team_id OR OLD.player_id <> NEW.player_id
              OR (OLD.is_playing_xi = TRUE AND NEW.is_playing_xi = FALSE)) AND (
            EXISTS (
              SELECT 1 FROM Deliveries d JOIN Innings i ON i.innings_id = d.innings_id
              WHERE i.match_id = OLD.match_id
                AND (d.batter_id = OLD.player_id OR d.non_striker_id = OLD.player_id OR d.bowler_id = OLD.player_id)
            )
            OR EXISTS (
              SELECT 1 FROM Wickets w JOIN Deliveries d ON d.delivery_id = w.delivery_id JOIN Innings i ON i.innings_id = d.innings_id
              WHERE i.match_id = OLD.match_id
                AND (w.batter_out_id = OLD.player_id OR w.fielder_id = OLD.player_id)
            )
            OR EXISTS (SELECT 1 FROM Penalties p WHERE p.match_id = OLD.match_id AND p.player_id = OLD.player_id)
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Cannot remove or reassign a lineup player who already has recorded match deliveries, wickets, or penalties';
          END IF;
          IF NOT EXISTS (SELECT 1 FROM Matches m WHERE m.match_id = NEW.match_id AND NEW.team_id IN (m.home_team_id, m.away_team_id)) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Lineup team must participate in this match';
          END IF;
          IF NOT EXISTS (
            SELECT 1 FROM Players p
            WHERE p.player_id = NEW.player_id
              AND p.is_active = TRUE
              AND COALESCE(p.availability_status, 'Active') NOT IN ('Retired', 'Unavailable')
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Selected player is inactive or unavailable and cannot be in a lineup';
          END IF;
          IF NOT EXISTS (
            SELECT 1 FROM PlayerContracts pc
            WHERE pc.player_id = NEW.player_id
              AND pc.team_id = NEW.team_id
              AND COALESCE(pc.status, 'Active') = 'Active'
              AND pc.start_date <= v_date
              AND (pc.end_date IS NULL OR pc.end_date >= v_date)
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Player must have an active contract with the lineup team on match date';
          END IF;
          IF EXISTS (
            SELECT 1 FROM Penalties pen
            WHERE pen.player_id = NEW.player_id
              AND pen.penalty_type IN ('suspend', 'ban')
              AND pen.status IN ('pending', 'served')
              AND pen.match_id <> NEW.match_id
              AND pen.penalty_date <= v_date
              AND (
                pen.penalty_type = 'ban'
                OR (pen.suspension_end_date IS NOT NULL AND pen.suspension_end_date >= v_date)
                OR (pen.suspension_end_date IS NULL AND COALESCE(pen.suspension_matches, 1) > (
                  SELECT COUNT(*) FROM Matches m2
                  WHERE DATE(m2.match_date) > pen.penalty_date
                    AND DATE(m2.match_date) < v_date
                    AND m2.status = 'completed'
                    AND (m2.home_team_id = NEW.team_id OR m2.away_team_id = NEW.team_id)
                ))
              )
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Player is currently serving an active disciplinary suspension or ban on this match date';
          END IF;
          IF NEW.is_playing_xi = FALSE THEN
            SET NEW.batting_order = NULL;
            IF NEW.is_captain = TRUE OR NEW.is_wicket_keeper = TRUE THEN
              SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Designated captain and wicket-keeper must be in the Playing XI (not a reserve)';
            END IF;
          END IF;
          IF NEW.is_playing_xi = TRUE AND (SELECT COUNT(*) FROM Lineups l WHERE l.match_id = NEW.match_id AND l.team_id = NEW.team_id AND l.is_playing_xi = TRUE AND l.lineup_id <> OLD.lineup_id) >= 11 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='A team cannot have more than 11 playing XI players';
          END IF;
          IF NEW.is_captain = TRUE AND EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id = NEW.match_id AND l.team_id = NEW.team_id AND l.is_captain = TRUE AND l.lineup_id <> OLD.lineup_id) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='A team can have only one designated captain per match';
          END IF;
          IF NEW.is_wicket_keeper = TRUE AND EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id = NEW.match_id AND l.team_id = NEW.team_id AND l.is_wicket_keeper = TRUE AND l.lineup_id <> OLD.lineup_id) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='A team can have only one designated wicket-keeper per match';
          END IF;
        END
        """),

        # ---------------- Innings BI & BU (Items 31, 40, 42) ----------------
        ("trg_innings_bi", """
        CREATE TRIGGER trg_innings_bi BEFORE INSERT ON Innings
        FOR EACH ROW
        BEGIN
          DECLARE v_home INT UNSIGNED; DECLARE v_away INT UNSIGNED;
          DECLARE v_tw INT UNSIGNED; DECLARE v_td VARCHAR(10);
          DECLARE v_format VARCHAR(10); DECLARE v_count INT DEFAULT 0;
          DECLARE v_expected_bat1 INT UNSIGNED;
          SELECT m.home_team_id, m.away_team_id, m.toss_winner_team_id, m.toss_decision, t.format
            INTO v_home, v_away, v_tw, v_td, v_format
            FROM Matches m JOIN Seasons s ON s.season_id = m.season_id
            JOIN Tournaments t ON t.tournament_id = s.tournament_id
            WHERE m.match_id = NEW.match_id;
          IF NEW.batting_team_id = v_home THEN
            SET NEW.bowling_team_id = v_away;
          ELSEIF NEW.batting_team_id = v_away THEN
            SET NEW.bowling_team_id = v_home;
          ELSE
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Innings teams must be the two opposing teams in the match';
          END IF;
          -- Item 40: Toss alignment on 1st innings when toss is already recorded
          IF NEW.innings_number = 1 AND NEW.is_super_over = FALSE AND v_tw IS NOT NULL AND v_td IS NOT NULL THEN
            SET v_expected_bat1 = CASE WHEN v_td = 'bat' THEN v_tw WHEN v_tw = v_home THEN v_away ELSE v_home END;
            IF NEW.batting_team_id <> v_expected_bat1 THEN
              SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='1st Innings batting team must align with the recorded match toss decision';
            END IF;
          END IF;
          IF NEW.is_super_over = FALSE AND NEW.innings_number > 1 AND NOT EXISTS (
            SELECT 1 FROM Innings i2 WHERE i2.match_id = NEW.match_id AND i2.innings_number = NEW.innings_number - 1
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Regulation innings must be created in sequential order (create previous innings first)';
          END IF;
          IF NEW.is_super_over = TRUE AND v_format = 'Test' THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Test matches do not use Super Over tie-breakers';
          END IF;
          IF NEW.status IN ('declared', 'forfeited') AND v_format <> 'Test' THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Innings declarations and forfeitures are only permitted in Test matches';
          END IF;
          SELECT COUNT(*) INTO v_count FROM Innings WHERE match_id = NEW.match_id AND is_super_over = NEW.is_super_over;
          IF NEW.is_super_over = FALSE AND v_format <> 'Test' AND v_count >= 2 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Limited-overs match cannot have more than two regulation innings';
          END IF;
          IF NEW.is_super_over = FALSE AND v_format = 'Test' AND v_count >= 4 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Test match cannot have more than four regulation innings';
          END IF;
          IF NEW.is_super_over = TRUE AND NEW.innings_number < 5 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Super-over innings must use innings number 5 or greater';
          END IF;
          IF NEW.is_super_over = FALSE AND v_format <> 'Test' AND NEW.innings_number > 2 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Limited-overs regulation innings must be 1 or 2';
          END IF;
        END
        """),
        ("trg_innings_bu", """
        CREATE TRIGGER trg_innings_bu BEFORE UPDATE ON Innings
        FOR EACH ROW
        BEGIN
          DECLARE v_home INT UNSIGNED; DECLARE v_away INT UNSIGNED;
          DECLARE v_tw INT UNSIGNED; DECLARE v_td VARCHAR(10);
          DECLARE v_format VARCHAR(10); DECLARE v_count INT DEFAULT 0;
          DECLARE v_expected_bat1 INT UNSIGNED;
          IF (OLD.match_id <> NEW.match_id OR OLD.batting_team_id <> NEW.batting_team_id)
             AND EXISTS (SELECT 1 FROM Deliveries d WHERE d.innings_id = OLD.innings_id) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Cannot change match or batting team on an innings that already has recorded deliveries';
          END IF;
          SELECT m.home_team_id, m.away_team_id, m.toss_winner_team_id, m.toss_decision, t.format
            INTO v_home, v_away, v_tw, v_td, v_format
            FROM Matches m JOIN Seasons s ON s.season_id = m.season_id
            JOIN Tournaments t ON t.tournament_id = s.tournament_id
            WHERE m.match_id = NEW.match_id;
          IF NEW.batting_team_id = v_home THEN
            SET NEW.bowling_team_id = v_away;
          ELSEIF NEW.batting_team_id = v_away THEN
            SET NEW.bowling_team_id = v_home;
          ELSE
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Innings teams must be the two opposing teams in the match';
          END IF;
          IF NEW.innings_number = 1 AND NEW.is_super_over = FALSE AND v_tw IS NOT NULL AND v_td IS NOT NULL THEN
            SET v_expected_bat1 = CASE WHEN v_td = 'bat' THEN v_tw WHEN v_tw = v_home THEN v_away ELSE v_home END;
            IF NEW.batting_team_id <> v_expected_bat1 THEN
              SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='1st Innings batting team must align with the recorded match toss decision';
            END IF;
          END IF;
          IF NEW.is_super_over = TRUE AND v_format = 'Test' THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Test matches do not use Super Over tie-breakers';
          END IF;
          IF NEW.status IN ('declared', 'forfeited') AND v_format <> 'Test' THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Innings declarations and forfeitures are only permitted in Test matches';
          END IF;
          SELECT COUNT(*) INTO v_count FROM Innings WHERE match_id = NEW.match_id AND is_super_over = NEW.is_super_over AND innings_id <> OLD.innings_id;
          IF NEW.is_super_over = FALSE AND v_format <> 'Test' AND v_count >= 2 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Limited-overs match cannot have more than two regulation innings';
          END IF;
          IF NEW.is_super_over = FALSE AND v_format = 'Test' AND v_count >= 4 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Test match cannot have more than four regulation innings';
          END IF;
          IF NEW.is_super_over = TRUE AND NEW.innings_number < 5 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Super-over innings must use innings number 5 or greater';
          END IF;
          IF NEW.is_super_over = FALSE AND v_format <> 'Test' AND NEW.innings_number > 2 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Limited-overs regulation innings must be 1 or 2';
          END IF;
        END
        """),

        # ---------------- Scorecards BI & BU (Item 40: Super Over max 2 wickets & overs cap) ----------------
        ("trg_scorecard_bi", """
        CREATE TRIGGER trg_scorecard_bi BEFORE INSERT ON Scorecards
        FOR EACH ROW
        BEGIN
          DECLARE v_super BOOLEAN;
          SELECT is_super_over INTO v_super FROM Innings WHERE innings_id = NEW.innings_id;
          IF v_super = TRUE AND NEW.wickets_lost > 2 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='A Super Over innings ends at 2 wickets lost (maximum 2 wickets allowed)';
          END IF;
          IF v_super = TRUE AND NEW.balls_played > 6 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='A Super Over innings cannot exceed 6 legal balls (1.0 over)';
          END IF;
        END
        """),
        ("trg_scorecard_bu", """
        CREATE TRIGGER trg_scorecard_bu BEFORE UPDATE ON Scorecards
        FOR EACH ROW
        BEGIN
          DECLARE v_super BOOLEAN;
          SELECT is_super_over INTO v_super FROM Innings WHERE innings_id = NEW.innings_id;
          IF v_super = TRUE AND NEW.wickets_lost > 2 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='A Super Over innings ends at 2 wickets lost (maximum 2 wickets allowed)';
          END IF;
          IF v_super = TRUE AND NEW.balls_played > 6 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='A Super Over innings cannot exceed 6 legal balls (1.0 over)';
          END IF;
        END
        """),

        # ---------------- Standings BI & BU (Items 33, 42) ----------------
        ("trg_standing_bi", """
        CREATE TRIGGER trg_standing_bi BEFORE INSERT ON Standings
        FOR EACH ROW
        BEGIN
          IF NOT EXISTS (
            SELECT 1 FROM TeamRegistrations tr
            WHERE tr.season_id = NEW.season_id AND tr.team_id = NEW.team_id AND tr.status = 'approved'
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Standings team must hold an approved registration in the season';
          END IF;
        END
        """),
        ("trg_standing_bu", """
        CREATE TRIGGER trg_standing_bu BEFORE UPDATE ON Standings
        FOR EACH ROW
        BEGIN
          IF NOT EXISTS (
            SELECT 1 FROM TeamRegistrations tr
            WHERE tr.season_id = NEW.season_id AND tr.team_id = NEW.team_id AND tr.status = 'approved'
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Standings team must hold an approved registration in the season';
          END IF;
        END
        """),

        # ---------------- Deliveries BI & BU (Items 30, 36, 37, 38, 42) ----------------
        ("trg_delivery_bi", """
        CREATE TRIGGER trg_delivery_bi BEFORE INSERT ON Deliveries
        FOR EACH ROW
        BEGIN
          DECLARE v_batting INT UNSIGNED; DECLARE v_bowling INT UNSIGNED; DECLARE v_match INT UNSIGNED;
          DECLARE v_format VARCHAR(10); DECLARE v_super BOOLEAN; DECLARE v_max_overs INT; DECLARE v_match_overs INT;
          SELECT i.batting_team_id, i.bowling_team_id, i.match_id, t.format, i.is_super_over, m.overs_per_innings
            INTO v_batting, v_bowling, v_match, v_format, v_super, v_match_overs
            FROM Innings i JOIN Matches m ON m.match_id = i.match_id
            JOIN Seasons s ON s.season_id = m.season_id
            JOIN Tournaments t ON t.tournament_id = s.tournament_id
            WHERE i.innings_id = NEW.innings_id;
          SET v_max_overs = CASE WHEN v_super = TRUE THEN 1 WHEN v_match_overs IS NOT NULL THEN v_match_overs WHEN v_format = 'T10' THEN 10 WHEN v_format = 'T20' THEN 20 WHEN v_format = 'ODI' THEN 50 ELSE NULL END;
          IF v_max_overs IS NOT NULL AND NEW.over_number > v_max_overs THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Delivery exceeds the configured overs limit for this match';
          END IF;
          -- Item 30: Auto-derive batting_team_id when omitted, enforce match with Innings when supplied
          IF NEW.batting_team_id IS NULL OR NEW.batting_team_id = 0 THEN
            SET NEW.batting_team_id = v_batting;
          ELSEIF NEW.batting_team_id <> v_batting THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Delivery batting team must match innings batting team';
          END IF;
          IF NEW.extras_type = 'wide' AND NEW.runs_off_bat > 0 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Runs off the bat cannot be scored on a wide delivery';
          END IF;
          IF NEW.extras_type IN ('bye','leg_bye') AND NEW.runs_off_bat > 0 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Runs off the bat cannot be combined with bye or leg-bye extras';
          END IF;
          IF (NEW.secondary_extras_type = 'none' AND NEW.secondary_extras_runs <> 0)
             OR (NEW.secondary_extras_type <> 'none' AND (NEW.secondary_extras_runs = 0 OR NEW.extras_type <> 'no_ball')) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Secondary extras require runs > 0 and can only combine with a no_ball primary extra';
          END IF;
          IF NEW.batter_id = NEW.bowler_id OR (NEW.non_striker_id IS NOT NULL AND (NEW.batter_id = NEW.non_striker_id OR NEW.non_striker_id = NEW.bowler_id)) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Batter, non-striker, and bowler must be distinct players';
          END IF;
          IF NOT EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id = v_match AND l.team_id = v_batting AND l.player_id = NEW.batter_id AND l.is_playing_xi = TRUE) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Batter must be in the batting team Playing XI';
          END IF;
          IF NEW.non_striker_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id = v_match AND l.team_id = v_batting AND l.player_id = NEW.non_striker_id AND l.is_playing_xi = TRUE) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Non-striker must be in the batting team Playing XI';
          END IF;
          IF NOT EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id = v_match AND l.team_id = v_bowling AND l.player_id = NEW.bowler_id AND l.is_playing_xi = TRUE) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Bowler must be in the bowling team Playing XI';
          END IF;
          IF NEW.extras_type IN ('wide','no_ball') AND NEW.is_legal_ball = TRUE THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Wide and no-ball deliveries are not legal balls';
          END IF;
          IF NEW.extras_type NOT IN ('wide','no_ball') AND NEW.is_legal_ball = FALSE THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Only wide and no-ball are configured as illegal deliveries';
          END IF;
        END
        """),
        ("trg_delivery_bu", """
        CREATE TRIGGER trg_delivery_bu BEFORE UPDATE ON Deliveries
        FOR EACH ROW
        BEGIN
          DECLARE v_batting INT UNSIGNED; DECLARE v_bowling INT UNSIGNED; DECLARE v_match INT UNSIGNED;
          DECLARE v_format VARCHAR(10); DECLARE v_super BOOLEAN; DECLARE v_max_overs INT; DECLARE v_match_overs INT;
          SELECT i.batting_team_id, i.bowling_team_id, i.match_id, t.format, i.is_super_over, m.overs_per_innings
            INTO v_batting, v_bowling, v_match, v_format, v_super, v_match_overs
            FROM Innings i JOIN Matches m ON m.match_id = i.match_id
            JOIN Seasons s ON s.season_id = m.season_id
            JOIN Tournaments t ON t.tournament_id = s.tournament_id
            WHERE i.innings_id = NEW.innings_id;
          SET v_max_overs = CASE WHEN v_super = TRUE THEN 1 WHEN v_match_overs IS NOT NULL THEN v_match_overs WHEN v_format = 'T10' THEN 10 WHEN v_format = 'T20' THEN 20 WHEN v_format = 'ODI' THEN 50 ELSE NULL END;
          IF v_max_overs IS NOT NULL AND NEW.over_number > v_max_overs THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Delivery exceeds the configured overs limit for this match';
          END IF;
          IF NEW.batting_team_id IS NULL OR NEW.batting_team_id = 0 THEN
            SET NEW.batting_team_id = v_batting;
          ELSEIF NEW.batting_team_id <> v_batting THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Delivery batting team must match innings batting team';
          END IF;
          IF NEW.extras_type = 'wide' AND NEW.runs_off_bat > 0 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Runs off the bat cannot be scored on a wide delivery';
          END IF;
          IF NEW.extras_type IN ('bye','leg_bye') AND NEW.runs_off_bat > 0 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Runs off the bat cannot be combined with bye or leg-bye extras';
          END IF;
          IF (NEW.secondary_extras_type = 'none' AND NEW.secondary_extras_runs <> 0)
             OR (NEW.secondary_extras_type <> 'none' AND (NEW.secondary_extras_runs = 0 OR NEW.extras_type <> 'no_ball')) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Secondary extras require runs > 0 and can only combine with a no_ball primary extra';
          END IF;
          IF NEW.batter_id = NEW.bowler_id OR (NEW.non_striker_id IS NOT NULL AND (NEW.batter_id = NEW.non_striker_id OR NEW.non_striker_id = NEW.bowler_id)) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Batter, non-striker, and bowler must be distinct players';
          END IF;
          IF NOT EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id = v_match AND l.team_id = v_batting AND l.player_id = NEW.batter_id AND l.is_playing_xi = TRUE) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Batter must be in the batting team Playing XI';
          END IF;
          IF NEW.non_striker_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id = v_match AND l.team_id = v_batting AND l.player_id = NEW.non_striker_id AND l.is_playing_xi = TRUE) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Non-striker must be in the batting team Playing XI';
          END IF;
          IF NOT EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id = v_match AND l.team_id = v_bowling AND l.player_id = NEW.bowler_id AND l.is_playing_xi = TRUE) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Bowler must be in the bowling team Playing XI';
          END IF;
          IF NEW.extras_type IN ('wide','no_ball') AND NEW.is_legal_ball = TRUE THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Wide and no-ball deliveries are not legal balls';
          END IF;
          IF NEW.extras_type NOT IN ('wide','no_ball') AND NEW.is_legal_ball = FALSE THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Only wide and no-ball are configured as illegal deliveries';
          END IF;
        END
        """),

        # ---------------- Wickets BI & BU (Items 39, 42) ----------------
        ("trg_wicket_bi", """
        CREATE TRIGGER trg_wicket_bi BEFORE INSERT ON Wickets
        FOR EACH ROW
        BEGIN
          DECLARE v_batter INT UNSIGNED; DECLARE v_non_striker INT UNSIGNED;
          DECLARE v_innings INT UNSIGNED; DECLARE v_match INT UNSIGNED;
          DECLARE v_batting_team INT UNSIGNED; DECLARE v_fielding_team INT UNSIGNED;
          DECLARE v_extras VARCHAR(20); DECLARE v_free_hit BOOLEAN;
          SELECT d.batter_id, d.non_striker_id, d.innings_id, i.match_id,
                 i.batting_team_id, i.bowling_team_id, d.extras_type, d.is_free_hit
            INTO v_batter, v_non_striker, v_innings, v_match, v_batting_team, v_fielding_team, v_extras, v_free_hit
            FROM Deliveries d JOIN Innings i ON i.innings_id = d.innings_id
            WHERE d.delivery_id = NEW.delivery_id;
          IF (NEW.dismissal_type IN ('caught','run_out','stumped') AND NEW.fielder_id IS NULL)
             OR (NEW.dismissal_type NOT IN ('caught','run_out','stumped') AND NEW.fielder_id IS NOT NULL) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Fielder is required for caught, run_out, and stumped, and must be NULL otherwise';
          END IF;
          IF NOT EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id = v_match AND l.team_id = v_batting_team AND l.player_id = NEW.batter_out_id AND l.is_playing_xi = TRUE) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Dismissed batter must be in the batting team Playing XI';
          END IF;
          IF NEW.dismissal_type NOT IN ('run_out','retired_hurt','retired_out','obstructing_the_field','timed_out') AND NEW.batter_out_id <> v_batter THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='For this dismissal, batter_out must be the striker on the delivery';
          END IF;
          IF NEW.dismissal_type = 'run_out' AND NEW.batter_out_id <> v_batter AND (v_non_striker IS NULL OR NEW.batter_out_id <> v_non_striker) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Run-out batter must be either the striker or the non-striker on the delivery';
          END IF;
          IF NEW.fielder_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id = v_match AND l.team_id = v_fielding_team AND l.player_id = NEW.fielder_id) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Fielder must be in the fielding team lineup';
          END IF;
          IF v_extras = 'wide' AND NEW.dismissal_type IN ('bowled','lbw','caught') THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Bowled, LBW, and Caught dismissals are not valid on a wide ball';
          END IF;
          IF v_extras = 'no_ball' AND NEW.dismissal_type IN ('bowled','caught','lbw','stumped','hit_wicket') THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Bowled, Caught, LBW, Stumped, and Hit Wicket are not valid on a no-ball';
          END IF;
          IF v_free_hit = TRUE AND NEW.dismissal_type IN ('bowled','caught','lbw','stumped','hit_wicket') THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='On a Free Hit delivery, a batter can only be dismissed via run-out or obstructing the field';
          END IF;
          IF NEW.dismissal_type <> 'retired_hurt' AND EXISTS (
            SELECT 1 FROM Wickets w JOIN Deliveries d2 ON d2.delivery_id = w.delivery_id
            WHERE d2.innings_id = v_innings AND w.batter_out_id = NEW.batter_out_id AND w.dismissal_type <> 'retired_hurt'
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='This batter has already been dismissed in this innings';
          END IF;
        END
        """),
        ("trg_wicket_bu", """
        CREATE TRIGGER trg_wicket_bu BEFORE UPDATE ON Wickets
        FOR EACH ROW
        BEGIN
          DECLARE v_batter INT UNSIGNED; DECLARE v_non_striker INT UNSIGNED;
          DECLARE v_innings INT UNSIGNED; DECLARE v_match INT UNSIGNED;
          DECLARE v_batting_team INT UNSIGNED; DECLARE v_fielding_team INT UNSIGNED;
          DECLARE v_extras VARCHAR(20); DECLARE v_free_hit BOOLEAN;
          SELECT d.batter_id, d.non_striker_id, d.innings_id, i.match_id,
                 i.batting_team_id, i.bowling_team_id, d.extras_type, d.is_free_hit
            INTO v_batter, v_non_striker, v_innings, v_match, v_batting_team, v_fielding_team, v_extras, v_free_hit
            FROM Deliveries d JOIN Innings i ON i.innings_id = d.innings_id
            WHERE d.delivery_id = NEW.delivery_id;
          IF (NEW.dismissal_type IN ('caught','run_out','stumped') AND NEW.fielder_id IS NULL)
             OR (NEW.dismissal_type NOT IN ('caught','run_out','stumped') AND NEW.fielder_id IS NOT NULL) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Fielder is required for caught, run_out, and stumped, and must be NULL otherwise';
          END IF;
          IF NOT EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id = v_match AND l.team_id = v_batting_team AND l.player_id = NEW.batter_out_id AND l.is_playing_xi = TRUE) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Dismissed batter must be in the batting team Playing XI';
          END IF;
          IF NEW.dismissal_type NOT IN ('run_out','retired_hurt','retired_out','obstructing_the_field','timed_out') AND NEW.batter_out_id <> v_batter THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='For this dismissal, batter_out must be the striker on the delivery';
          END IF;
          IF NEW.dismissal_type = 'run_out' AND NEW.batter_out_id <> v_batter AND (v_non_striker IS NULL OR NEW.batter_out_id <> v_non_striker) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Run-out batter must be either the striker or the non-striker on the delivery';
          END IF;
          IF NEW.fielder_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id = v_match AND l.team_id = v_fielding_team AND l.player_id = NEW.fielder_id) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Fielder must be in the fielding team lineup';
          END IF;
          IF v_extras = 'wide' AND NEW.dismissal_type IN ('bowled','lbw','caught') THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Bowled, LBW, and Caught dismissals are not valid on a wide ball';
          END IF;
          IF v_extras = 'no_ball' AND NEW.dismissal_type IN ('bowled','caught','lbw','stumped','hit_wicket') THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Bowled, Caught, LBW, Stumped, and Hit Wicket are not valid on a no-ball';
          END IF;
          IF v_free_hit = TRUE AND NEW.dismissal_type IN ('bowled','caught','lbw','stumped','hit_wicket') THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='On a Free Hit delivery, a batter can only be dismissed via run-out or obstructing the field';
          END IF;
          IF NEW.dismissal_type <> 'retired_hurt' AND EXISTS (
            SELECT 1 FROM Wickets w JOIN Deliveries d2 ON d2.delivery_id = w.delivery_id
            WHERE d2.innings_id = v_innings AND w.batter_out_id = NEW.batter_out_id
              AND w.dismissal_type <> 'retired_hurt' AND w.wicket_id <> OLD.wicket_id
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='This batter has already been dismissed in this innings';
          END IF;
        END
        """),

        # ---------------- Penalties BI & BU (Items 23, 41, 42) ----------------
        ("trg_penalty_bi", """
        CREATE TRIGGER trg_penalty_bi BEFORE INSERT ON Penalties
        FOR EACH ROW
        BEGIN
          DECLARE v_date DATE; DECLARE v_fmt VARCHAR(10); DECLARE v_max_days INT;
          DECLARE v_lineup_team INT UNSIGNED;
          SELECT DATE(m.match_date), t.format INTO v_date, v_fmt
            FROM Matches m JOIN Seasons s ON s.season_id = m.season_id
            JOIN Tournaments t ON t.tournament_id = s.tournament_id
            WHERE m.match_id = NEW.match_id;
          SET v_max_days = CASE WHEN v_fmt = 'Test' THEN 5 ELSE 1 END;
          IF NEW.penalty_date < v_date OR NEW.penalty_date > DATE_ADD(v_date, INTERVAL v_max_days DAY) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Penalty date must fall within the match dates (match day, or within 5 days for Test matches)';
          END IF;
          SELECT l.team_id INTO v_lineup_team FROM Lineups l WHERE l.match_id = NEW.match_id AND l.player_id = NEW.player_id LIMIT 1;
          IF v_lineup_team IS NULL THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Penalized player must be in a match lineup';
          END IF;
          IF NEW.team_id IS NULL THEN
            SET NEW.team_id = v_lineup_team;
          ELSEIF NEW.team_id <> v_lineup_team THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Selected team does not match the penalized player lineup team for this match';
          END IF;
          IF NEW.run_penalty_innings_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM Innings i WHERE i.innings_id = NEW.run_penalty_innings_id AND i.match_id = NEW.match_id
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Run-penalty target innings must belong to the selected match';
          END IF;
          IF NEW.suspension_start_date IS NOT NULL AND NEW.suspension_end_date IS NOT NULL
             AND NEW.suspension_end_date < NEW.suspension_start_date THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Suspension end date must be on or after suspension start date';
          END IF;
        END
        """),
        ("trg_penalty_bu", """
        CREATE TRIGGER trg_penalty_bu BEFORE UPDATE ON Penalties
        FOR EACH ROW
        BEGIN
          DECLARE v_date DATE; DECLARE v_fmt VARCHAR(10); DECLARE v_max_days INT;
          DECLARE v_lineup_team INT UNSIGNED;
          SELECT DATE(m.match_date), t.format INTO v_date, v_fmt
            FROM Matches m JOIN Seasons s ON s.season_id = m.season_id
            JOIN Tournaments t ON t.tournament_id = s.tournament_id
            WHERE m.match_id = NEW.match_id;
          SET v_max_days = CASE WHEN v_fmt = 'Test' THEN 5 ELSE 1 END;
          IF NEW.penalty_date < v_date OR NEW.penalty_date > DATE_ADD(v_date, INTERVAL v_max_days DAY) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Penalty date must fall within the match dates (match day, or within 5 days for Test matches)';
          END IF;
          SELECT l.team_id INTO v_lineup_team FROM Lineups l WHERE l.match_id = NEW.match_id AND l.player_id = NEW.player_id LIMIT 1;
          IF v_lineup_team IS NULL THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Penalized player must be in a match lineup';
          END IF;
          IF NEW.team_id IS NULL THEN
            SET NEW.team_id = v_lineup_team;
          ELSEIF NEW.team_id <> v_lineup_team THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Selected team does not match the penalized player lineup team for this match';
          END IF;
          IF NEW.run_penalty_innings_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM Innings i WHERE i.innings_id = NEW.run_penalty_innings_id AND i.match_id = NEW.match_id
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Run-penalty target innings must belong to the selected match';
          END IF;
          IF NEW.suspension_start_date IS NOT NULL AND NEW.suspension_end_date IS NOT NULL
             AND NEW.suspension_end_date < NEW.suspension_start_date THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Suspension end date must be on or after suspension start date';
          END IF;
        END
        """),

        # ---------------- Awards BI & BU (Items 24, 42) ----------------
        ("trg_award_bi", """
        CREATE TRIGGER trg_award_bi BEFORE INSERT ON Awards
        FOR EACH ROW
        BEGIN
          DECLARE v_start DATE; DECLARE v_end DATE;
          SELECT start_date, end_date INTO v_start, v_end FROM Seasons WHERE season_id = NEW.season_id;
          IF (NEW.player_id IS NULL AND NEW.team_id IS NULL)
             OR (NEW.player_id IS NOT NULL AND NEW.team_id IS NOT NULL) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Award must specify either a player or a team, not both or neither';
          END IF;
          IF NEW.awarded_on < v_start OR NEW.awarded_on > v_end THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Award date must be within the season';
          END IF;
          IF NEW.team_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM TeamRegistrations r WHERE r.season_id = NEW.season_id AND r.team_id = NEW.team_id AND r.status = 'approved') THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Awarded team must be approved in this season';
          END IF;
          IF NEW.player_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM Lineups l JOIN Matches m ON m.match_id = l.match_id
            WHERE m.season_id = NEW.season_id AND l.player_id = NEW.player_id
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Awarded player must have appeared in a match lineup in this season';
          END IF;
          IF LOWER(NEW.award_name) IN ('man of the match', 'player of the match') AND NEW.match_id IS NULL THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Match-specific award (Player / Man of the Match) requires a Match reference';
          END IF;
          IF NEW.match_id IS NOT NULL THEN
            IF NOT EXISTS (SELECT 1 FROM Matches m WHERE m.match_id = NEW.match_id AND m.season_id = NEW.season_id) THEN
              SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Selected match does not belong to the selected season';
            END IF;
            IF NEW.player_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id = NEW.match_id AND l.player_id = NEW.player_id) THEN
              SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Awarded player did not appear in the selected match';
            END IF;
            IF NEW.team_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM Matches m WHERE m.match_id = NEW.match_id AND NEW.team_id IN (m.home_team_id, m.away_team_id)) THEN
              SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Awarded team did not participate in the selected match';
            END IF;
          END IF;
        END
        """),
        ("trg_award_bu", """
        CREATE TRIGGER trg_award_bu BEFORE UPDATE ON Awards
        FOR EACH ROW
        BEGIN
          DECLARE v_start DATE; DECLARE v_end DATE;
          SELECT start_date, end_date INTO v_start, v_end FROM Seasons WHERE season_id = NEW.season_id;
          IF (NEW.player_id IS NULL AND NEW.team_id IS NULL)
             OR (NEW.player_id IS NOT NULL AND NEW.team_id IS NOT NULL) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Award must specify either a player or a team, not both or neither';
          END IF;
          IF NEW.awarded_on < v_start OR NEW.awarded_on > v_end THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Award date must be within the season';
          END IF;
          IF NEW.team_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM TeamRegistrations r WHERE r.season_id = NEW.season_id AND r.team_id = NEW.team_id AND r.status = 'approved') THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Awarded team must be approved in this season';
          END IF;
          IF NEW.player_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM Lineups l JOIN Matches m ON m.match_id = l.match_id
            WHERE m.season_id = NEW.season_id AND l.player_id = NEW.player_id
          ) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Awarded player must have appeared in a match lineup in this season';
          END IF;
          IF LOWER(NEW.award_name) IN ('man of the match', 'player of the match') AND NEW.match_id IS NULL THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Match-specific award (Player / Man of the Match) requires a Match reference';
          END IF;
          IF NEW.match_id IS NOT NULL THEN
            IF NOT EXISTS (SELECT 1 FROM Matches m WHERE m.match_id = NEW.match_id AND m.season_id = NEW.season_id) THEN
              SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Selected match does not belong to the selected season';
            END IF;
            IF NEW.player_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id = NEW.match_id AND l.player_id = NEW.player_id) THEN
              SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Awarded player did not appear in the selected match';
            END IF;
            IF NEW.team_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM Matches m WHERE m.match_id = NEW.match_id AND NEW.team_id IN (m.home_team_id, m.away_team_id)) THEN
              SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Awarded team did not participate in the selected match';
            END IF;
          END IF;
        END
        """),
    ]

    for name, sql in triggers:
        _drop_trigger_if_exists(cursor, name)
        cursor.execute(sql)


if __name__ == "__main__":
    apply_migrations(verbose=True)
