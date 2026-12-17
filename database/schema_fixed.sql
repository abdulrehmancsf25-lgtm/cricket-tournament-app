-- ============================================================================
-- CRICKET TOURNAMENT MANAGEMENT SYSTEM - CORRECTED EDITION
-- MySQL 8.0.16+ (InnoDB; CHECK constraints must be enforced)
-- Supports T10, T20, ODI, Test and per-match custom limited-overs cricket.
-- Run this script in a development database. It recreates CricketTournament.
-- ============================================================================

CREATE DATABASE IF NOT EXISTS CricketTournament
  CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE CricketTournament;
SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

DROP VIEW IF EXISTS vw_top_bowlers;
DROP VIEW IF EXISTS vw_player_batting_stats;
DROP VIEW IF EXISTS vw_team_standings;
DROP TABLE IF EXISTS Awards, Penalties, Standings, PlayerAppearances, Wickets, Deliveries,
  Scorecards, Innings, Lineups, MatchOfficials, Matches, PlayerContracts,
  Players, Coaches, TeamRegistrations, Teams, Venues, Seasons, Tournaments, Users;
DROP PROCEDURE IF EXISTS run_negative_tests;
SET FOREIGN_KEY_CHECKS = 1;

-- 1. USERS / TOURNAMENTS / SEASONS
CREATE TABLE Users (
  user_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  username VARCHAR(50) NOT NULL,
  email VARCHAR(254) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('admin','organiser','official','viewer') NOT NULL DEFAULT 'viewer',
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (user_id),
  UNIQUE KEY uq_users_username (username),
  UNIQUE KEY uq_users_email (email),
  CONSTRAINT chk_users_username CHECK (CHAR_LENGTH(TRIM(username)) > 0),
  CONSTRAINT chk_users_email CHECK (CHAR_LENGTH(TRIM(email)) > 0),
  CONSTRAINT chk_users_password CHECK (CHAR_LENGTH(TRIM(password_hash)) > 0)
) ENGINE=InnoDB;

CREATE TABLE Tournaments (
  tournament_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  created_by INT UNSIGNED NOT NULL,
  tournament_name VARCHAR(100) NOT NULL,
  format ENUM('T10','T20','ODI','Test','Custom') NOT NULL,
  start_date DATE NOT NULL,
  end_date DATE NOT NULL,
  status ENUM('planned','ongoing','completed','cancelled') NOT NULL DEFAULT 'planned',
  PRIMARY KEY (tournament_id),
  UNIQUE KEY uq_tournaments_name (tournament_name),
  CONSTRAINT fk_tournaments_creator FOREIGN KEY (created_by) REFERENCES Users(user_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT chk_tournament_name CHECK (CHAR_LENGTH(TRIM(tournament_name)) > 0),
  CONSTRAINT chk_tournament_dates CHECK (end_date >= start_date)
) ENGINE=InnoDB;

CREATE TABLE Seasons (
  season_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  tournament_id INT UNSIGNED NOT NULL,
  season_label VARCHAR(20) NOT NULL,
  start_date DATE NOT NULL,
  end_date DATE NOT NULL,
  status ENUM('upcoming','ongoing','completed','cancelled') NOT NULL DEFAULT 'upcoming',
  PRIMARY KEY (season_id),
  UNIQUE KEY uq_season_label (tournament_id, season_label),
  CONSTRAINT fk_seasons_tournament FOREIGN KEY (tournament_id) REFERENCES Tournaments(tournament_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT chk_season_label CHECK (CHAR_LENGTH(TRIM(season_label)) > 0),
  CONSTRAINT chk_season_dates CHECK (end_date >= start_date)
) ENGINE=InnoDB;

-- 2. TEAMS / REGISTRATIONS / PEOPLE / CONTRACTS
CREATE TABLE Teams (
  team_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  team_name VARCHAR(100) NOT NULL,
  category VARCHAR(50) NOT NULL DEFAULT 'Senior',
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  city VARCHAR(60) NULL,
  founded_year YEAR NULL,
  PRIMARY KEY (team_id),
  UNIQUE KEY uq_team_name_category (team_name, category),
  CONSTRAINT chk_team_name CHECK (CHAR_LENGTH(TRIM(team_name)) > 0),
  CONSTRAINT chk_team_category CHECK (CHAR_LENGTH(TRIM(category)) > 0)
) ENGINE=InnoDB;

CREATE TABLE TeamRegistrations (
  registration_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  season_id INT UNSIGNED NOT NULL,
  team_id INT UNSIGNED NOT NULL,
  registered_on DATE NOT NULL,
  status ENUM('pending','approved','rejected','withdrawn') NOT NULL DEFAULT 'pending',
  group_name VARCHAR(30) NULL,
  PRIMARY KEY (registration_id),
  UNIQUE KEY uq_registration_season_team (season_id, team_id),
  CONSTRAINT fk_registration_season FOREIGN KEY (season_id) REFERENCES Seasons(season_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_registration_team FOREIGN KEY (team_id) REFERENCES Teams(team_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT chk_group_name CHECK (group_name IS NULL OR CHAR_LENGTH(TRIM(group_name)) > 0)
) ENGINE=InnoDB;

CREATE TABLE Coaches (
  coach_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  team_id INT UNSIGNED NOT NULL,
  full_name VARCHAR(100) NOT NULL,
  coach_role VARCHAR(30) NOT NULL DEFAULT 'head coach',
  experience_years TINYINT UNSIGNED NULL,
  hired_on DATE NULL,
  PRIMARY KEY (coach_id),
  CONSTRAINT fk_coach_team FOREIGN KEY (team_id) REFERENCES Teams(team_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT chk_coach_name CHECK (CHAR_LENGTH(TRIM(full_name)) > 0),
  CONSTRAINT chk_coach_experience CHECK (experience_years IS NULL OR experience_years <= 60),
  CONSTRAINT chk_coach_role CHECK (CHAR_LENGTH(TRIM(coach_role)) > 0)
) ENGINE=InnoDB;

CREATE TABLE Players (
  player_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  full_name VARCHAR(100) NOT NULL,
  date_of_birth DATE NULL,
  nationality VARCHAR(50) NULL,
  playing_role ENUM('batter','bowler','all-rounder','wicket-keeper') NULL,
  batting_style ENUM('Right-hand bat','Left-hand bat') NULL,
  bowling_style VARCHAR(40) NULL,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  PRIMARY KEY (player_id),
  CONSTRAINT chk_player_name CHECK (CHAR_LENGTH(TRIM(full_name)) > 0),
  CONSTRAINT chk_player_nationality CHECK (nationality IS NULL OR CHAR_LENGTH(TRIM(nationality)) > 0),
  CONSTRAINT chk_player_bowling_style CHECK (bowling_style IS NULL OR CHAR_LENGTH(TRIM(bowling_style)) > 0)
) ENGINE=InnoDB;

CREATE TABLE PlayerContracts (
  contract_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  player_id INT UNSIGNED NOT NULL,
  team_id INT UNSIGNED NOT NULL,
  jersey_number TINYINT UNSIGNED NULL,
  start_date DATE NOT NULL,
  end_date DATE NULL,
  salary DECIMAL(12,2) NULL,
  PRIMARY KEY (contract_id),
  UNIQUE KEY uq_contract_player_team_start (player_id, team_id, start_date),
  KEY ix_contract_team_dates (team_id, start_date, end_date),
  KEY ix_contract_player_dates (player_id, start_date, end_date),
  CONSTRAINT fk_contract_player FOREIGN KEY (player_id) REFERENCES Players(player_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_contract_team FOREIGN KEY (team_id) REFERENCES Teams(team_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT chk_contract_dates CHECK (end_date IS NULL OR end_date >= start_date),
  CONSTRAINT chk_contract_salary CHECK (salary IS NULL OR salary >= 0),
  CONSTRAINT chk_jersey_number CHECK (jersey_number IS NULL OR jersey_number BETWEEN 1 AND 99)
) ENGINE=InnoDB;

-- 3. VENUES / MATCHES / OFFICIALS / LINEUPS
CREATE TABLE Venues (
  venue_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  venue_name VARCHAR(100) NOT NULL,
  city VARCHAR(60) NULL,
  country VARCHAR(60) NULL,
  capacity INT UNSIGNED NULL,
  pitch_type ENUM('dry','green','balanced','dusty','artificial','other') NULL,
  PRIMARY KEY (venue_id),
  UNIQUE KEY uq_venue_name_city (venue_name, city),
  CONSTRAINT chk_venue_name CHECK (CHAR_LENGTH(TRIM(venue_name)) > 0),
  CONSTRAINT chk_venue_capacity CHECK (capacity IS NULL OR capacity > 0)
) ENGINE=InnoDB;

CREATE TABLE Matches (
  match_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  season_id INT UNSIGNED NOT NULL,
  venue_id INT UNSIGNED NOT NULL,
  home_team_id INT UNSIGNED NOT NULL,
  away_team_id INT UNSIGNED NOT NULL,
  match_date DATETIME NOT NULL,
  stage VARCHAR(40) NOT NULL DEFAULT 'League',
  status ENUM('scheduled','live','completed','abandoned','postponed') NOT NULL DEFAULT 'scheduled',
  -- NULL uses the standard format limit (or unlimited for Test); Custom requires a value.
  overs_per_innings SMALLINT UNSIGNED NULL,
  result_summary VARCHAR(250) NULL,
  toss_winner_team_id INT UNSIGNED NULL,
  toss_decision ENUM('bat','field') NULL,
  winner_team_id INT UNSIGNED NULL,
  is_super_over BOOLEAN NOT NULL DEFAULT FALSE,
  PRIMARY KEY (match_id),
  KEY ix_matches_season_date (season_id, match_date),
  KEY ix_matches_home (home_team_id),
  KEY ix_matches_away (away_team_id),
  CONSTRAINT fk_match_season FOREIGN KEY (season_id) REFERENCES Seasons(season_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_match_venue FOREIGN KEY (venue_id) REFERENCES Venues(venue_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_match_home FOREIGN KEY (home_team_id) REFERENCES Teams(team_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_match_away FOREIGN KEY (away_team_id) REFERENCES Teams(team_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_match_toss_winner FOREIGN KEY (toss_winner_team_id) REFERENCES Teams(team_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_match_winner FOREIGN KEY (winner_team_id) REFERENCES Teams(team_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT chk_match_stage CHECK (CHAR_LENGTH(TRIM(stage)) > 0),
  CONSTRAINT chk_match_overs_positive CHECK (overs_per_innings IS NULL OR overs_per_innings BETWEEN 1 AND 100)
) ENGINE=InnoDB;

CREATE TABLE MatchOfficials (
  match_official_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  match_id INT UNSIGNED NOT NULL,
  user_id INT UNSIGNED NOT NULL,
  official_role ENUM('umpire','leg_umpire','third_umpire','match_referee','scorer') NOT NULL,
  PRIMARY KEY (match_official_id),
  UNIQUE KEY uq_match_official_user (match_id, user_id),
  CONSTRAINT fk_official_match FOREIGN KEY (match_id) REFERENCES Matches(match_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_official_user FOREIGN KEY (user_id) REFERENCES Users(user_id)
    ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB;

CREATE TABLE Lineups (
  lineup_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  match_id INT UNSIGNED NOT NULL,
  team_id INT UNSIGNED NOT NULL,
  player_id INT UNSIGNED NOT NULL,
  is_playing_xi BOOLEAN NOT NULL DEFAULT TRUE,
  batting_order TINYINT UNSIGNED NULL,
  PRIMARY KEY (lineup_id),
  UNIQUE KEY uq_lineup_match_team_player (match_id, team_id, player_id),
  UNIQUE KEY uq_lineup_batting_order (match_id, team_id, batting_order),
  KEY ix_lineup_team (team_id),
  CONSTRAINT fk_lineup_match FOREIGN KEY (match_id) REFERENCES Matches(match_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_lineup_team FOREIGN KEY (team_id) REFERENCES Teams(team_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_lineup_player FOREIGN KEY (player_id) REFERENCES Players(player_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT chk_batting_order CHECK (batting_order IS NULL OR batting_order BETWEEN 1 AND 11)
) ENGINE=InnoDB;

-- 4. INNINGS / BALL-BY-BALL EVENTS
-- delivery_number is the unique chronological sequence within an innings.
-- ball_number is the displayed ball position (1..6); wides/no-balls do not
-- consume a legal ball, so the next delivery can repeat that displayed ball.
CREATE TABLE Innings (
  innings_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  match_id INT UNSIGNED NOT NULL,
  innings_number TINYINT UNSIGNED NOT NULL,
  batting_team_id INT UNSIGNED NOT NULL,
  bowling_team_id INT UNSIGNED NOT NULL,
  is_super_over BOOLEAN NOT NULL DEFAULT FALSE,
  status ENUM('not_started','in_progress','completed','declared','forfeited') NOT NULL DEFAULT 'not_started',
  PRIMARY KEY (innings_id),
  UNIQUE KEY uq_match_innings (match_id, innings_number),
  CONSTRAINT fk_innings_match FOREIGN KEY (match_id) REFERENCES Matches(match_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_innings_batting_team FOREIGN KEY (batting_team_id) REFERENCES Teams(team_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_innings_bowling_team FOREIGN KEY (bowling_team_id) REFERENCES Teams(team_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT chk_innings_number CHECK (innings_number BETWEEN 1 AND 20)
) ENGINE=InnoDB;

CREATE TABLE Deliveries (
  delivery_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  innings_id INT UNSIGNED NOT NULL,
  delivery_number INT UNSIGNED NOT NULL,
  over_number SMALLINT UNSIGNED NOT NULL,
  ball_number TINYINT UNSIGNED NOT NULL,
  batting_team_id INT UNSIGNED NOT NULL,
  batter_id INT UNSIGNED NOT NULL,
  non_striker_id INT UNSIGNED NULL,
  bowler_id INT UNSIGNED NOT NULL,
  runs_off_bat TINYINT UNSIGNED NOT NULL DEFAULT 0,
  extras_type ENUM('none','wide','no_ball','bye','leg_bye','penalty') NOT NULL DEFAULT 'none',
  extras_runs TINYINT UNSIGNED NOT NULL DEFAULT 0,
  is_legal_ball BOOLEAN NOT NULL DEFAULT TRUE,
  is_boundary BOOLEAN NOT NULL DEFAULT FALSE,
  commentary VARCHAR(250) NULL,
  PRIMARY KEY (delivery_id),
  UNIQUE KEY uq_innings_delivery_number (innings_id, delivery_number),
  KEY ix_delivery_over (innings_id, over_number, ball_number),
  CONSTRAINT fk_delivery_innings FOREIGN KEY (innings_id) REFERENCES Innings(innings_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_delivery_batting_team FOREIGN KEY (batting_team_id) REFERENCES Teams(team_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_delivery_batter FOREIGN KEY (batter_id) REFERENCES Players(player_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_delivery_non_striker FOREIGN KEY (non_striker_id) REFERENCES Players(player_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_delivery_bowler FOREIGN KEY (bowler_id) REFERENCES Players(player_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT chk_delivery_position CHECK (delivery_number > 0 AND over_number >= 1 AND ball_number BETWEEN 1 AND 6),
  CONSTRAINT chk_delivery_extras CHECK (
    (extras_type = 'none' AND extras_runs = 0) OR
    (extras_type <> 'none' AND extras_runs > 0)
  ),
  CONSTRAINT chk_delivery_legal CHECK (
    (extras_type IN ('wide','no_ball') AND is_legal_ball = FALSE) OR
    (extras_type NOT IN ('wide','no_ball') AND is_legal_ball = TRUE)
  )
) ENGINE=InnoDB;

CREATE TABLE Wickets (
  wicket_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  delivery_id BIGINT UNSIGNED NOT NULL,
  batter_out_id INT UNSIGNED NOT NULL,
  fielder_id INT UNSIGNED NULL,
  dismissal_type ENUM('bowled','caught','lbw','run_out','stumped','hit_wicket','retired_hurt','retired_out','obstructing_the_field','timed_out') NOT NULL,
  PRIMARY KEY (wicket_id),
  KEY ix_wicket_delivery (delivery_id),
  CONSTRAINT fk_wicket_delivery FOREIGN KEY (delivery_id) REFERENCES Deliveries(delivery_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_wicket_batter FOREIGN KEY (batter_out_id) REFERENCES Players(player_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_wicket_fielder FOREIGN KEY (fielder_id) REFERENCES Players(player_id)
    ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB;

CREATE TABLE PlayerAppearances (
  appearance_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  lineup_id INT UNSIGNED NOT NULL,
  runs_scored INT UNSIGNED NOT NULL DEFAULT 0,
  balls_faced INT UNSIGNED NOT NULL DEFAULT 0,
  fours INT UNSIGNED NOT NULL DEFAULT 0,
  sixes INT UNSIGNED NOT NULL DEFAULT 0,
  balls_bowled INT UNSIGNED NOT NULL DEFAULT 0,
  runs_conceded INT UNSIGNED NOT NULL DEFAULT 0,
  wickets_taken INT UNSIGNED NOT NULL DEFAULT 0,
  PRIMARY KEY (appearance_id),
  UNIQUE KEY uq_appearance_lineup (lineup_id),
  CONSTRAINT fk_appearance_lineup FOREIGN KEY (lineup_id) REFERENCES Lineups(lineup_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT chk_appearance_boundaries CHECK (runs_scored >= (fours * 4) + (sixes * 6)),
  CONSTRAINT chk_appearance_balls CHECK (balls_faced >= 0 AND balls_bowled >= 0)
) ENGINE=InnoDB;

-- 5. SCORECARDS / STANDINGS / PENALTIES / AWARDS
CREATE TABLE Scorecards (
  scorecard_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  innings_id INT UNSIGNED NOT NULL,
  total_runs INT UNSIGNED NOT NULL DEFAULT 0,
  wickets_lost TINYINT UNSIGNED NOT NULL DEFAULT 0,
  balls_played INT UNSIGNED NOT NULL DEFAULT 0,
  extras INT UNSIGNED NOT NULL DEFAULT 0,
  PRIMARY KEY (scorecard_id),
  UNIQUE KEY uq_scorecard_innings (innings_id),
  CONSTRAINT fk_scorecard_innings FOREIGN KEY (innings_id) REFERENCES Innings(innings_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT chk_scorecard_wickets CHECK (wickets_lost <= 10),
  CONSTRAINT chk_scorecard_runs CHECK (total_runs >= extras)
) ENGINE=InnoDB;

CREATE TABLE Standings (
  standing_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  season_id INT UNSIGNED NOT NULL,
  team_id INT UNSIGNED NOT NULL,
  matches_played INT UNSIGNED NOT NULL DEFAULT 0,
  wins INT UNSIGNED NOT NULL DEFAULT 0,
  losses INT UNSIGNED NOT NULL DEFAULT 0,
  ties INT UNSIGNED NOT NULL DEFAULT 0,
  no_results INT UNSIGNED NOT NULL DEFAULT 0,
  points INT UNSIGNED NOT NULL DEFAULT 0,
  net_run_rate DECIMAL(7,3) NULL,
  rank_position INT UNSIGNED NULL,
  PRIMARY KEY (standing_id),
  UNIQUE KEY uq_standing_season_team (season_id, team_id),
  UNIQUE KEY uq_standing_season_rank (season_id, rank_position),
  CONSTRAINT fk_standing_season FOREIGN KEY (season_id) REFERENCES Seasons(season_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_standing_team FOREIGN KEY (team_id) REFERENCES Teams(team_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT chk_standing_totals CHECK (matches_played >= wins + losses + ties + no_results)
) ENGINE=InnoDB;

CREATE TABLE Penalties (
  penalty_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  match_id INT UNSIGNED NOT NULL,
  player_id INT UNSIGNED NOT NULL,
  penalty_type ENUM('warning','fine','run_penalty','suspend','ban') NOT NULL,
  penalty_date DATE NOT NULL,
  reason VARCHAR(250) NULL,
  fine_amount DECIMAL(12,2) NULL,
  runs_penalized TINYINT UNSIGNED NULL,
  PRIMARY KEY (penalty_id),
  CONSTRAINT fk_penalty_match FOREIGN KEY (match_id) REFERENCES Matches(match_id)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT fk_penalty_player FOREIGN KEY (player_id) REFERENCES Players(player_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT chk_penalty_fine CHECK (fine_amount IS NULL OR fine_amount >= 0),
  CONSTRAINT chk_penalty_runs CHECK (runs_penalized IS NULL OR runs_penalized > 0),
  CONSTRAINT chk_penalty_fields CHECK (
    (penalty_type = 'fine' AND fine_amount IS NOT NULL AND runs_penalized IS NULL) OR
    (penalty_type = 'run_penalty' AND runs_penalized IS NOT NULL AND fine_amount IS NULL) OR
    (penalty_type NOT IN ('fine','run_penalty') AND fine_amount IS NULL AND runs_penalized IS NULL)
  )
) ENGINE=InnoDB;

CREATE TABLE Awards (
  award_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  season_id INT UNSIGNED NOT NULL,
  player_id INT UNSIGNED NULL,
  team_id INT UNSIGNED NULL,
  award_name VARCHAR(80) NOT NULL,
  awarded_on DATE NOT NULL,
  PRIMARY KEY (award_id),
  CONSTRAINT fk_award_season FOREIGN KEY (season_id) REFERENCES Seasons(season_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_award_player FOREIGN KEY (player_id) REFERENCES Players(player_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT fk_award_team FOREIGN KEY (team_id) REFERENCES Teams(team_id)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  CONSTRAINT chk_award_name CHECK (CHAR_LENGTH(TRIM(award_name)) > 0)
) ENGINE=InnoDB;

-- 6. TRIGGERS: cross-table business rules
DELIMITER $$

CREATE TRIGGER trg_tournament_creator_bi BEFORE INSERT ON Tournaments
FOR EACH ROW
BEGIN
  IF NOT EXISTS (SELECT 1 FROM Users WHERE user_id=NEW.created_by AND role IN ('admin','organiser') AND is_active=TRUE) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Tournament creator must be an active admin or organiser';
  END IF;
END$$
CREATE TRIGGER trg_tournament_creator_bu BEFORE UPDATE ON Tournaments
FOR EACH ROW
BEGIN
  IF NOT EXISTS (SELECT 1 FROM Users WHERE user_id=NEW.created_by AND role IN ('admin','organiser') AND is_active=TRUE) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Tournament creator must be an active admin or organiser';
  END IF;
END$$

CREATE TRIGGER trg_season_dates_bi BEFORE INSERT ON Seasons
FOR EACH ROW
BEGIN
  IF NOT EXISTS (SELECT 1 FROM Tournaments t WHERE t.tournament_id=NEW.tournament_id AND NEW.start_date>=t.start_date AND NEW.end_date<=t.end_date) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Season dates must be within tournament dates';
  END IF;
END$$
CREATE TRIGGER trg_season_dates_bu BEFORE UPDATE ON Seasons
FOR EACH ROW
BEGIN
  IF NOT EXISTS (SELECT 1 FROM Tournaments t WHERE t.tournament_id=NEW.tournament_id AND NEW.start_date>=t.start_date AND NEW.end_date<=t.end_date) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Season dates must be within tournament dates';
  END IF;
END$$

CREATE TRIGGER trg_registration_bi BEFORE INSERT ON TeamRegistrations
FOR EACH ROW
BEGIN
  DECLARE v_active BOOLEAN;
  SELECT is_active INTO v_active FROM Teams WHERE team_id=NEW.team_id;
  IF NEW.status='approved' AND v_active=FALSE THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='An inactive team cannot be approved for a season';
  END IF;
END$$
CREATE TRIGGER trg_registration_bu BEFORE UPDATE ON TeamRegistrations
FOR EACH ROW
BEGIN
  DECLARE v_active BOOLEAN;
  SELECT is_active INTO v_active FROM Teams WHERE team_id=NEW.team_id;
  IF NEW.status='approved' AND v_active=FALSE THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='An inactive team cannot be approved for a season';
  END IF;
END$$

CREATE TRIGGER trg_contract_overlap_bi BEFORE INSERT ON PlayerContracts
FOR EACH ROW
BEGIN
  IF EXISTS (
    SELECT 1 FROM PlayerContracts pc
    WHERE pc.player_id=NEW.player_id
      AND pc.start_date <= COALESCE(NEW.end_date,'9999-12-31')
      AND NEW.start_date <= COALESCE(pc.end_date,'9999-12-31')
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Player has an overlapping contract';
  END IF;
  IF NEW.jersey_number IS NOT NULL AND EXISTS (
    SELECT 1 FROM PlayerContracts pc
    WHERE pc.team_id=NEW.team_id AND pc.jersey_number=NEW.jersey_number
      AND pc.start_date <= COALESCE(NEW.end_date,'9999-12-31')
      AND NEW.start_date <= COALESCE(pc.end_date,'9999-12-31')
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Jersey number is already assigned during this contract period';
  END IF;
END$$
CREATE TRIGGER trg_contract_overlap_bu BEFORE UPDATE ON PlayerContracts
FOR EACH ROW
BEGIN
  IF EXISTS (
    SELECT 1 FROM PlayerContracts pc
    WHERE pc.contract_id<>NEW.contract_id AND pc.player_id=NEW.player_id
      AND pc.start_date <= COALESCE(NEW.end_date,'9999-12-31')
      AND NEW.start_date <= COALESCE(pc.end_date,'9999-12-31')
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Player has an overlapping contract';
  END IF;
  IF NEW.jersey_number IS NOT NULL AND EXISTS (
    SELECT 1 FROM PlayerContracts pc
    WHERE pc.contract_id<>NEW.contract_id AND pc.team_id=NEW.team_id AND pc.jersey_number=NEW.jersey_number
      AND pc.start_date <= COALESCE(NEW.end_date,'9999-12-31')
      AND NEW.start_date <= COALESCE(pc.end_date,'9999-12-31')
  ) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Jersey number is already assigned during this contract period';
  END IF;
END$$

CREATE TRIGGER trg_match_bi BEFORE INSERT ON Matches
FOR EACH ROW
BEGIN
  DECLARE v_start DATE; DECLARE v_end DATE;
  IF NEW.home_team_id = NEW.away_team_id THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Home and away teams must be different';
  END IF;
  IF (NEW.toss_winner_team_id IS NULL) <> (NEW.toss_decision IS NULL) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Toss winner and toss decision must both be set or both be NULL';
  END IF;
  IF NEW.status <> 'completed' AND NEW.winner_team_id IS NOT NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Winner can only be set when match status is completed';
  END IF;
  SELECT start_date,end_date INTO v_start,v_end FROM Seasons WHERE season_id=NEW.season_id;
  IF DATE(NEW.match_date)<v_start OR DATE(NEW.match_date)>v_end THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Match date must fall within the season dates';
  END IF;
  IF (SELECT t.format FROM Seasons s JOIN Tournaments t ON t.tournament_id=s.tournament_id WHERE s.season_id=NEW.season_id)='Custom' AND (NEW.overs_per_innings IS NULL OR NEW.overs_per_innings<1) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Custom-format matches must define overs_per_innings (1 to 100)';
  END IF;
  IF (SELECT t.format FROM Seasons s JOIN Tournaments t ON t.tournament_id=s.tournament_id WHERE s.season_id=NEW.season_id)='Test' AND NEW.overs_per_innings IS NOT NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Test matches must leave overs_per_innings NULL';
  END IF;
  IF NEW.toss_winner_team_id IS NOT NULL AND NEW.toss_winner_team_id NOT IN (NEW.home_team_id,NEW.away_team_id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Toss winner must be one of the two participating teams';
  END IF;
  IF NEW.winner_team_id IS NOT NULL AND NEW.winner_team_id NOT IN (NEW.home_team_id,NEW.away_team_id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Winner must be one of the two participating teams';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM TeamRegistrations r WHERE r.season_id=NEW.season_id AND r.team_id=NEW.home_team_id AND r.status='approved')
     OR NOT EXISTS (SELECT 1 FROM TeamRegistrations r WHERE r.season_id=NEW.season_id AND r.team_id=NEW.away_team_id AND r.status='approved') THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Both teams must have approved registrations in this season';
  END IF;
END$$
CREATE TRIGGER trg_match_bu BEFORE UPDATE ON Matches
FOR EACH ROW
BEGIN
  DECLARE v_start DATE; DECLARE v_end DATE;
  IF NEW.home_team_id = NEW.away_team_id THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Home and away teams must be different';
  END IF;
  IF (NEW.toss_winner_team_id IS NULL) <> (NEW.toss_decision IS NULL) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Toss winner and toss decision must both be set or both be NULL';
  END IF;
  IF NEW.status <> 'completed' AND NEW.winner_team_id IS NOT NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Winner can only be set when match status is completed';
  END IF;
  SELECT start_date,end_date INTO v_start,v_end FROM Seasons WHERE season_id=NEW.season_id;
  IF DATE(NEW.match_date)<v_start OR DATE(NEW.match_date)>v_end THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Match date must fall within the season dates';
  END IF;
  IF (SELECT t.format FROM Seasons s JOIN Tournaments t ON t.tournament_id=s.tournament_id WHERE s.season_id=NEW.season_id)='Custom' AND (NEW.overs_per_innings IS NULL OR NEW.overs_per_innings<1) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Custom-format matches must define overs_per_innings (1 to 100)';
  END IF;
  IF (SELECT t.format FROM Seasons s JOIN Tournaments t ON t.tournament_id=s.tournament_id WHERE s.season_id=NEW.season_id)='Test' AND NEW.overs_per_innings IS NOT NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Test matches must leave overs_per_innings NULL';
  END IF;
  IF NEW.toss_winner_team_id IS NOT NULL AND NEW.toss_winner_team_id NOT IN (NEW.home_team_id,NEW.away_team_id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Toss winner must be one of the two participating teams';
  END IF;
  IF NEW.winner_team_id IS NOT NULL AND NEW.winner_team_id NOT IN (NEW.home_team_id,NEW.away_team_id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Winner must be one of the two participating teams';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM TeamRegistrations r WHERE r.season_id=NEW.season_id AND r.team_id=NEW.home_team_id AND r.status='approved')
     OR NOT EXISTS (SELECT 1 FROM TeamRegistrations r WHERE r.season_id=NEW.season_id AND r.team_id=NEW.away_team_id AND r.status='approved') THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Both teams must have approved registrations in this season';
  END IF;
END$$

CREATE TRIGGER trg_official_bi BEFORE INSERT ON MatchOfficials
FOR EACH ROW
BEGIN
  IF NOT EXISTS (SELECT 1 FROM Users WHERE user_id=NEW.user_id AND role='official' AND is_active=TRUE) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Assigned match official must be an active official user';
  END IF;
END$$
CREATE TRIGGER trg_official_bu BEFORE UPDATE ON MatchOfficials
FOR EACH ROW
BEGIN
  IF NOT EXISTS (SELECT 1 FROM Users WHERE user_id=NEW.user_id AND role='official' AND is_active=TRUE) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Assigned match official must be an active official user';
  END IF;
END$$

CREATE TRIGGER trg_lineup_bi BEFORE INSERT ON Lineups
FOR EACH ROW
BEGIN
  DECLARE v_date DATE;
  SELECT DATE(match_date) INTO v_date FROM Matches WHERE match_id=NEW.match_id;
  IF NOT EXISTS (SELECT 1 FROM Matches m WHERE m.match_id=NEW.match_id AND NEW.team_id IN (m.home_team_id,m.away_team_id)) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Lineup team must participate in this match';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM PlayerContracts pc WHERE pc.player_id=NEW.player_id AND pc.team_id=NEW.team_id AND pc.start_date<=v_date AND (pc.end_date IS NULL OR pc.end_date>=v_date)) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Player must have a valid contract with the lineup team on match date';
  END IF;
  IF NEW.is_playing_xi=TRUE AND (SELECT COUNT(*) FROM Lineups l WHERE l.match_id=NEW.match_id AND l.team_id=NEW.team_id AND l.is_playing_xi=TRUE)>=11 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='A team cannot have more than 11 playing XI players';
  END IF;
END$$
CREATE TRIGGER trg_lineup_bu BEFORE UPDATE ON Lineups
FOR EACH ROW
BEGIN
  DECLARE v_date DATE;
  SELECT DATE(match_date) INTO v_date FROM Matches WHERE match_id=NEW.match_id;
  IF NOT EXISTS (SELECT 1 FROM Matches m WHERE m.match_id=NEW.match_id AND NEW.team_id IN (m.home_team_id,m.away_team_id)) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Lineup team must participate in this match';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM PlayerContracts pc WHERE pc.player_id=NEW.player_id AND pc.team_id=NEW.team_id AND pc.start_date<=v_date AND (pc.end_date IS NULL OR pc.end_date>=v_date)) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Player must have a valid contract with the lineup team on match date';
  END IF;
  IF NEW.is_playing_xi=TRUE AND (SELECT COUNT(*) FROM Lineups l WHERE l.match_id=NEW.match_id AND l.team_id=NEW.team_id AND l.is_playing_xi=TRUE AND l.lineup_id<>OLD.lineup_id)>=11 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='A team cannot have more than 11 playing XI players';
  END IF;
END$$

CREATE TRIGGER trg_innings_bi BEFORE INSERT ON Innings
FOR EACH ROW
BEGIN
  DECLARE v_home INT UNSIGNED; DECLARE v_away INT UNSIGNED;
  DECLARE v_format VARCHAR(10); DECLARE v_count INT DEFAULT 0;
  SELECT m.home_team_id,m.away_team_id,t.format INTO v_home,v_away,v_format
    FROM Matches m JOIN Seasons s ON s.season_id=m.season_id
    JOIN Tournaments t ON t.tournament_id=s.tournament_id
    WHERE m.match_id=NEW.match_id;
  IF NEW.batting_team_id NOT IN (v_home,v_away) OR NEW.bowling_team_id NOT IN (v_home,v_away) OR NEW.batting_team_id=NEW.bowling_team_id THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Innings teams must be the two opposing teams in the match';
  END IF;
  SELECT COUNT(*) INTO v_count FROM Innings WHERE match_id=NEW.match_id AND is_super_over=NEW.is_super_over;
  IF NEW.is_super_over=FALSE AND v_format<>'Test' AND v_count>=2 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Limited-overs match cannot have more than two regulation innings';
  END IF;
  IF NEW.is_super_over=FALSE AND v_format='Test' AND v_count>=4 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Test match cannot have more than four regulation innings';
  END IF;
  IF NEW.is_super_over=TRUE AND NEW.innings_number<5 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Super-over innings must use innings number 5 or greater';
  END IF;
END$$
CREATE TRIGGER trg_innings_bu BEFORE UPDATE ON Innings
FOR EACH ROW
BEGIN
  DECLARE v_home INT UNSIGNED; DECLARE v_away INT UNSIGNED;
  SELECT home_team_id,away_team_id INTO v_home,v_away FROM Matches WHERE match_id=NEW.match_id;
  IF NEW.batting_team_id NOT IN (v_home,v_away) OR NEW.bowling_team_id NOT IN (v_home,v_away) OR NEW.batting_team_id=NEW.bowling_team_id THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Innings teams must be the two opposing teams in the match';
  END IF;
END$$

CREATE TRIGGER trg_delivery_bi BEFORE INSERT ON Deliveries
FOR EACH ROW
BEGIN
  DECLARE v_batting INT UNSIGNED; DECLARE v_bowling INT UNSIGNED; DECLARE v_match INT UNSIGNED; DECLARE v_date DATE;
  DECLARE v_format VARCHAR(10); DECLARE v_super BOOLEAN; DECLARE v_max_overs INT; DECLARE v_match_overs INT;
  SELECT i.batting_team_id,i.bowling_team_id,i.match_id,DATE(m.match_date),t.format,i.is_super_over,m.overs_per_innings
    INTO v_batting,v_bowling,v_match,v_date,v_format,v_super,v_match_overs
    FROM Innings i JOIN Matches m ON m.match_id=i.match_id
    JOIN Seasons s ON s.season_id=m.season_id
    JOIN Tournaments t ON t.tournament_id=s.tournament_id
    WHERE i.innings_id=NEW.innings_id;
  SET v_max_overs = CASE WHEN v_super=TRUE THEN 1 WHEN v_match_overs IS NOT NULL THEN v_match_overs WHEN v_format='T10' THEN 10 WHEN v_format='T20' THEN 20 WHEN v_format='ODI' THEN 50 ELSE NULL END;
  IF v_max_overs IS NOT NULL AND NEW.over_number>v_max_overs THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Delivery exceeds the configured overs limit for this match';
  END IF;
  IF NEW.batting_team_id<>v_batting THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Delivery batting team must match innings batting team'; END IF;
  IF NEW.batter_id=NEW.bowler_id OR (NEW.non_striker_id IS NOT NULL AND (NEW.batter_id=NEW.non_striker_id OR NEW.non_striker_id=NEW.bowler_id)) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Batter, non-striker, and bowler must be distinct players';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id=v_match AND l.team_id=v_batting AND l.player_id=NEW.batter_id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Batter must be included in batting team lineup';
  END IF;
  IF NEW.non_striker_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id=v_match AND l.team_id=v_batting AND l.player_id=NEW.non_striker_id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Non-striker must be included in batting team lineup';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id=v_match AND l.team_id=v_bowling AND l.player_id=NEW.bowler_id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Bowler must be included in bowling team lineup';
  END IF;
  IF NEW.extras_type IN ('wide','no_ball') AND NEW.is_legal_ball=TRUE THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Wide and no-ball deliveries are not legal balls'; END IF;
  IF NEW.extras_type NOT IN ('wide','no_ball') AND NEW.is_legal_ball=FALSE THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Only wide and no-ball are configured as illegal deliveries'; END IF;
END$$

CREATE TRIGGER trg_wicket_bi BEFORE INSERT ON Wickets
FOR EACH ROW
BEGIN
  DECLARE v_batter INT UNSIGNED; DECLARE v_innings INT UNSIGNED; DECLARE v_match INT UNSIGNED; DECLARE v_fielding_team INT UNSIGNED;
  SELECT d.batter_id,d.innings_id,i.match_id,i.bowling_team_id
    INTO v_batter,v_innings,v_match,v_fielding_team
    FROM Deliveries d JOIN Innings i ON i.innings_id=d.innings_id
    WHERE d.delivery_id=NEW.delivery_id;
  IF (NEW.dismissal_type IN ('caught','run_out','stumped') AND NEW.fielder_id IS NULL)
     OR (NEW.dismissal_type NOT IN ('caught','run_out','stumped') AND NEW.fielder_id IS NOT NULL) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Fielder is required for caught, run_out, and stumped, and must be NULL otherwise';
  END IF;
  IF NEW.dismissal_type NOT IN ('run_out','retired_hurt','retired_out','obstructing_the_field','timed_out') AND NEW.batter_out_id<>v_batter THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='For this dismissal, batter_out must be the striker on the delivery';
  END IF;
  IF NEW.fielder_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id=v_match AND l.team_id=v_fielding_team AND l.player_id=NEW.fielder_id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Fielder must be in the fielding team lineup';
  END IF;
  IF NEW.dismissal_type IN ('bowled','lbw','stumped','hit_wicket') AND EXISTS (SELECT 1 FROM Deliveries d WHERE d.delivery_id=NEW.delivery_id AND d.extras_type IN ('wide','no_ball')) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='This dismissal type is not valid on a wide or no-ball';
  END IF;
END$$

CREATE TRIGGER trg_penalty_bi BEFORE INSERT ON Penalties
FOR EACH ROW
BEGIN
  DECLARE v_date DATE;
  SELECT DATE(match_date) INTO v_date FROM Matches WHERE match_id=NEW.match_id;
  IF NEW.penalty_date<>v_date THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Penalty date must match the match date'; END IF;
  IF NOT EXISTS (SELECT 1 FROM Lineups l WHERE l.match_id=NEW.match_id AND l.player_id=NEW.player_id) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Penalized player must be in a match lineup';
  END IF;
END$$

CREATE TRIGGER trg_award_bi BEFORE INSERT ON Awards
FOR EACH ROW
BEGIN
  DECLARE v_start DATE; DECLARE v_end DATE;
  SELECT start_date,end_date INTO v_start,v_end FROM Seasons WHERE season_id=NEW.season_id;
  IF (NEW.player_id IS NULL AND NEW.team_id IS NULL)
     OR (NEW.player_id IS NOT NULL AND NEW.team_id IS NOT NULL) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Award must specify either a player or a team, not both or neither';
  END IF;
  IF NEW.awarded_on<v_start OR NEW.awarded_on>v_end THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Award date must be within the season'; END IF;
  IF NEW.team_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM TeamRegistrations r WHERE r.season_id=NEW.season_id AND r.team_id=NEW.team_id AND r.status='approved') THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Awarded team must be approved in this season';
  END IF;
  IF NEW.player_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM Lineups l JOIN Matches m ON m.match_id=l.match_id
    WHERE m.season_id=NEW.season_id AND l.player_id=NEW.player_id
  ) THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Awarded player must have appeared in a match lineup in this season'; END IF;
END$$

DELIMITER ;

-- 7. REPORTING VIEWS
CREATE OR REPLACE VIEW vw_top_bowlers AS
SELECT p.player_id,p.full_name,
       SUM(CASE WHEN w.dismissal_type NOT IN ('run_out','retired_hurt','retired_out','obstructing_the_field','timed_out') THEN 1 ELSE 0 END) AS wickets
FROM Players p
LEFT JOIN Deliveries d ON d.bowler_id=p.player_id
LEFT JOIN Wickets w ON w.delivery_id=d.delivery_id
GROUP BY p.player_id,p.full_name;

CREATE OR REPLACE VIEW vw_player_batting_stats AS
SELECT p.player_id,p.full_name,
       COALESCE(SUM(pa.runs_scored),0) AS runs,
       COALESCE(SUM(pa.balls_faced),0) AS balls_faced,
       COALESCE(SUM(pa.fours),0) AS fours,
       COALESCE(SUM(pa.sixes),0) AS sixes
FROM Players p
LEFT JOIN Lineups l ON l.player_id=p.player_id
LEFT JOIN PlayerAppearances pa ON pa.lineup_id=l.lineup_id
GROUP BY p.player_id,p.full_name;

CREATE OR REPLACE VIEW vw_team_standings AS
SELECT s.season_id,t.team_id,t.team_name,s.matches_played,s.wins,s.losses,s.ties,
       s.no_results,s.points,s.net_run_rate,s.rank_position
FROM Standings s JOIN Teams t ON t.team_id=s.team_id;

-- 8. SAMPLE DATA
INSERT INTO Users(user_id,username,email,password_hash,role) VALUES
(1,'sys_admin','admin@cricketdb.example','$2b$12$REPLACE_WITH_REAL_BCRYPT_HASH_1','admin'),
(2,'sara_k','sara@cricketdb.example','$2b$12$REPLACE_WITH_REAL_BCRYPT_HASH_2','organiser'),
(3,'bilal_h','bilal@cricketdb.example','$2b$12$REPLACE_WITH_REAL_BCRYPT_HASH_3','organiser'),
(4,'aleem_dar','aleem@cricketdb.example','$2b$12$REPLACE_WITH_REAL_BCRYPT_HASH_4','official'),
(5,'maria_e','maria@cricketdb.example','$2b$12$REPLACE_WITH_REAL_BCRYPT_HASH_5','official'),
(6,'public_v','viewer@cricketdb.example','$2b$12$REPLACE_WITH_REAL_BCRYPT_HASH_6','viewer');

INSERT INTO Tournaments(tournament_id,created_by,tournament_name,format,start_date,end_date,status) VALUES
(1,2,'National T10 Cup','T10','2026-03-01','2026-03-20','ongoing'),
(2,2,'National T20 Cup','T20','2026-04-01','2026-04-30','planned'),
(3,3,'National ODI Cup','ODI','2026-06-01','2026-07-15','planned'),
(4,3,'National Test Championship','Test','2026-08-01','2026-12-15','planned'),
(5,2,'Community Custom Overs Cup','Custom','2026-09-01','2026-09-30','planned');

INSERT INTO Seasons(season_id,tournament_id,season_label,start_date,end_date,status) VALUES
(1,1,'2026','2026-03-01','2026-03-20','ongoing'),
(2,2,'2026','2026-04-01','2026-04-30','upcoming'),
(3,3,'2026','2026-06-01','2026-07-15','upcoming'),
(4,4,'2026','2026-08-01','2026-12-15','upcoming'),
(5,5,'2026','2026-09-01','2026-09-30','upcoming');

INSERT INTO Teams(team_id,team_name,category,is_active,city,founded_year) VALUES
(1,'Blue Star CC','Senior',TRUE,'Lahore',1998),
(2,'Riverside Rangers','Senior',TRUE,'Karachi',2005),
(3,'City Strikers','Under-19',TRUE,'Lahore',2010),
(4,'Harbor Hawks','Senior',TRUE,'Karachi',1975),
(5,'Desert Vipers','Under-16',TRUE,'Multan',2015),
(6,'Highland Lions','Senior',FALSE,'Islamabad',1969);

INSERT INTO TeamRegistrations(registration_id,season_id,team_id,registered_on,status,group_name) VALUES
(1,1,1,'2026-02-20','approved','Group A'),(2,1,2,'2026-02-20','approved','Group A'),
(3,1,3,'2026-02-20','approved','Group B'),(4,1,4,'2026-02-20','approved','Group B'),
(5,2,1,'2026-03-20','approved','Group A'),(6,2,2,'2026-03-20','approved','Group A'),
(7,3,3,'2026-05-20','approved','Group A'),(8,3,4,'2026-05-20','approved','Group A'),
(9,4,1,'2026-07-20','approved',NULL),(10,4,4,'2026-07-20','approved',NULL),
(11,5,1,'2026-08-20','approved','Custom Group'),(12,5,2,'2026-08-20','approved','Custom Group');

INSERT INTO Coaches(coach_id,team_id,full_name,coach_role,experience_years,hired_on) VALUES
(1,1,'Imran Baig','head coach',15,'2020-01-15'),
(2,1,'Nadeem Iqbal','bowling coach',9,'2022-04-01'),
(3,2,'Tariq Mehmood','head coach',12,'2019-08-01'),
(4,3,'Sajjad Hussain','head coach',10,'2021-06-20');

INSERT INTO Players(player_id,full_name,date_of_birth,nationality,playing_role,batting_style,bowling_style) VALUES
(1,'Ahmed Raza','2001-03-14','Pakistani','batter','Right-hand bat',NULL),
(2,'Faizan Ali','1998-07-22','Pakistani','all-rounder','Right-hand bat','Right-arm medium'),
(3,'Usman Ghani','1999-01-05','Pakistani','bowler','Right-hand bat','Right-arm fast'),
(4,'Hamza Sheikh','2002-11-30','Pakistani','wicket-keeper','Right-hand bat',NULL),
(5,'Zain Abbas','2000-05-17','Pakistani','batter','Left-hand bat',NULL),
(6,'Bilal Aslam','1997-09-09','Pakistani','bowler','Right-hand bat','Right-arm off-spin'),
(7,'Omar Farooq','2000-02-11','Pakistani','batter','Right-hand bat',NULL),
(8,'Danish Iqbal','1999-06-19','Pakistani','wicket-keeper','Right-hand bat',NULL),
(9,'Taimur Khan','2001-08-03','Pakistani','batter','Right-hand bat',NULL),
(10,'Shahzad Aziz','1997-12-25','Pakistani','all-rounder','Right-hand bat','Right-arm leg-spin'),
(11,'Kamran Sadiq','2002-04-08','Pakistani','bowler','Right-hand bat','Left-arm fast'),
(12,'Fahad Masood','1998-10-16','Pakistani','bowler','Right-hand bat','Right-arm medium'),
(13,'Hassan Javed','2006-01-20','Pakistani','batter','Right-hand bat',NULL),
(14,'Ali Raza','2007-05-12','Pakistani','all-rounder','Right-hand bat','Right-arm medium'),
(15,'Noor Hassan','2006-09-27','Pakistani','bowler','Right-hand bat','Right-arm fast'),
(16,'Saad Bin Zafar','2007-02-14','Pakistani','wicket-keeper','Right-hand bat',NULL),
(17,'Umar Amin','2006-07-07','Pakistani','batter','Left-hand bat',NULL),
(18,'Irfan Liaqat','2007-11-02','Pakistani','bowler','Right-hand bat','Right-arm off-spin'),
(19,'Yasir Nawaz','1996-03-09','Pakistani','batter','Right-hand bat',NULL),
(20,'Sohail Malik','1998-08-21','Pakistani','all-rounder','Right-hand bat','Right-arm medium'),
(21,'Tanveer Bhatti','1997-01-17','Pakistani','bowler','Right-hand bat','Right-arm fast-medium'),
(22,'Rizwan Qureshi','2000-06-30','Pakistani','wicket-keeper','Right-hand bat',NULL),
(23,'Adeel Sharif','1999-04-04','Pakistani','batter','Left-hand bat',NULL),
(24,'Naveed Chaudhry','1996-12-12','Pakistani','bowler','Right-hand bat','Left-arm orthodox');

-- Active contracts; dates cover the example matches in March 2026.
INSERT INTO PlayerContracts(contract_id,player_id,team_id,jersey_number,start_date,end_date,salary) VALUES
(1,1,1,7,'2025-10-01',NULL,45000),(2,2,1,19,'2025-10-01',NULL,52000),
(3,3,1,11,'2025-10-01',NULL,48000),(4,4,1,5,'2025-10-01',NULL,39000),
(5,5,1,23,'2025-10-01',NULL,41000),(6,6,1,3,'2025-10-01',NULL,46000),
(7,7,2,9,'2025-10-03',NULL,44000),(8,8,2,4,'2025-10-03',NULL,38000),
(9,9,2,14,'2025-10-03',NULL,42000),(10,10,2,27,'2025-10-03',NULL,55000),
(11,11,2,6,'2025-10-03',NULL,47000),(12,12,2,12,'2025-10-03',NULL,49000),
(13,13,3,8,'2025-10-05',NULL,18000),(14,14,3,21,'2025-10-05',NULL,20000),
(15,15,3,10,'2025-10-05',NULL,19000),(16,16,3,2,'2025-10-05',NULL,16000),
(17,17,3,17,'2025-10-05',NULL,17000),(18,18,3,25,'2025-10-05',NULL,18500),
(19,19,4,15,'2025-10-07',NULL,50000),(20,20,4,32,'2025-10-07',NULL,53000),
(21,21,4,1,'2025-10-07',NULL,51000),(22,22,4,18,'2025-10-07',NULL,43000),
(23,23,4,29,'2025-10-07',NULL,45000),(24,24,4,13,'2025-10-07',NULL,47000);

INSERT INTO Venues(venue_id,venue_name,city,country,capacity,pitch_type) VALUES
(1,'City Cricket Ground','Lahore','Pakistan',15000,'dry'),
(2,'Riverside Arena','Karachi','Pakistan',22000,'balanced'),
(3,'Central Stadium','Multan','Pakistan',18000,'green');

-- Standard-format fixtures plus custom 5-, 6- and 7-over examples.
-- Match 101 is populated as a completed T10 sample match (3 overs per side) with
-- ball-by-ball deliveries, wickets, scorecards, player appearances, standings,
-- a penalty, and a Player of the Match award for live dashboard & analytics testing.
INSERT INTO Matches(match_id,season_id,venue_id,home_team_id,away_team_id,match_date,stage,status,overs_per_innings,result_summary,toss_winner_team_id,toss_decision,winner_team_id) VALUES
(101,1,1,1,2,'2026-03-05 18:30:00','League','completed',NULL,'Blue Star CC won by 8 runs',1,'bat',1),
(201,2,2,1,2,'2026-04-05 14:00:00','League','scheduled',NULL,NULL,NULL,NULL,NULL),
(301,3,3,3,4,'2026-06-10 10:00:00','League','scheduled',NULL,NULL,NULL,NULL,NULL),
(401,4,1,1,4,'2026-08-10 10:00:00','Test','scheduled',NULL,NULL,NULL,NULL,NULL),
(501,5,1,1,2,'2026-09-05 10:00:00','5-Over Exhibition','scheduled',5,NULL,NULL,NULL,NULL),
(502,5,2,1,2,'2026-09-10 10:00:00','6-Over Exhibition','scheduled',6,NULL,NULL,NULL,NULL),
(503,5,3,1,2,'2026-09-15 10:00:00','7-Over Exhibition','scheduled',7,NULL,NULL,NULL,NULL);

INSERT INTO MatchOfficials(match_id,user_id,official_role) VALUES
(101,4,'umpire'),(101,5,'third_umpire'),(201,4,'umpire'),(301,5,'umpire');

-- Small valid sample lineups (six players per side). Production match validation
-- can require a full XI before changing match status to live.
INSERT INTO Lineups(match_id,team_id,player_id,is_playing_xi,batting_order) VALUES
(101,1,1,TRUE,1),(101,1,2,TRUE,2),(101,1,3,TRUE,3),(101,1,4,TRUE,4),(101,1,5,TRUE,5),(101,1,6,TRUE,6),
(101,2,7,TRUE,1),(101,2,8,TRUE,2),(101,2,9,TRUE,3),(101,2,10,TRUE,4),(101,2,11,TRUE,5),(101,2,12,TRUE,6),
(201,1,1,TRUE,1),(201,1,2,TRUE,2),(201,2,7,TRUE,1),(201,2,10,TRUE,2),
(301,3,13,TRUE,1),(301,3,14,TRUE,2),(301,4,19,TRUE,1),(301,4,20,TRUE,2),
(401,1,1,TRUE,1),(401,1,2,TRUE,2),(401,4,19,TRUE,1),(401,4,20,TRUE,2),
-- Custom-over fixtures reuse the same contracted players for a compact demo.
(501,1,1,TRUE,1),(501,1,2,TRUE,2),(501,2,7,TRUE,1),(501,2,8,TRUE,2),
(502,1,1,TRUE,1),(502,1,2,TRUE,2),(502,2,7,TRUE,1),(502,2,8,TRUE,2),
(503,1,1,TRUE,1),(503,1,2,TRUE,2),(503,2,7,TRUE,1),(503,2,8,TRUE,2);

-- Sample innings and scorecards. Match 101 is completed with full ball-by-ball
-- deliveries, wickets, appearances, standings, penalty, and award below;
-- custom-over fixtures (501-503) remain scheduled at zero for live scoring tests.
INSERT INTO Innings(innings_id,match_id,innings_number,batting_team_id,bowling_team_id,status) VALUES
(1,101,1,1,2,'completed'),(2,101,2,2,1,'completed'),
(3,501,1,1,2,'not_started'),(4,501,2,2,1,'not_started'),
(5,502,1,1,2,'not_started'),(6,502,2,2,1,'not_started'),
(7,503,1,1,2,'not_started'),(8,503,2,2,1,'not_started');

INSERT INTO Deliveries(delivery_id,innings_id,delivery_number,over_number,ball_number,batting_team_id,batter_id,non_striker_id,bowler_id,runs_off_bat,extras_type,extras_runs,is_legal_ball,is_boundary,commentary) VALUES
-- Match 101, Innings 1: Blue Star CC (43/3 in 3.0 overs)
(1,1,1,1,1,1,1,2,11,4,'none',0,TRUE,TRUE,'Crisp cover drive by Ahmed Raza for four'),
(2,1,2,1,2,1,1,2,11,0,'none',0,TRUE,FALSE,'Good length ball defended to mid-off'),
(3,1,3,1,3,1,1,2,11,0,'wide',1,FALSE,FALSE,'Wide down the leg side'),
(4,1,4,1,3,1,1,2,11,6,'none',0,TRUE,TRUE,'Massive six pulled over deep mid-wicket'),
(5,1,5,1,4,1,1,2,11,1,'none',0,TRUE,FALSE,'Nudged into the gap for a single'),
(6,1,6,1,5,1,2,1,11,4,'none',0,TRUE,TRUE,'Faizan Ali punches through point for four'),
(7,1,7,1,6,1,2,1,11,0,'none',0,TRUE,FALSE,'Clean bowled! Off stump knocked back by Kamran Sadiq'),
(8,1,8,2,1,1,1,3,12,2,'none',0,TRUE,FALSE,'Worked off the pads for two runs'),
(9,1,9,2,2,1,1,3,12,4,'none',0,TRUE,TRUE,'Driven straight down the ground for four'),
(10,1,10,2,3,1,1,3,12,1,'none',0,TRUE,FALSE,'Tucked to square leg for a single'),
(11,1,11,2,4,1,3,1,12,0,'leg_bye',1,TRUE,FALSE,'Off the thigh pad for a leg-bye'),
(12,1,12,2,5,1,1,3,12,0,'none',0,TRUE,FALSE,'Edged behind and caught by wicket-keeper Danish Iqbal'),
(13,1,13,2,6,1,4,3,12,2,'none',0,TRUE,FALSE,'Hamza Sheikh opens his account with a couple to mid-on'),
(14,1,14,3,1,1,3,4,10,1,'none',0,TRUE,FALSE,'Pushed to long-on for a single'),
(15,1,15,3,2,1,4,3,10,4,'none',0,TRUE,TRUE,'Swept cleanly behind square for four'),
(16,1,16,3,3,1,4,3,10,0,'none',0,TRUE,FALSE,'Beaten in flight and stumped by Danish Iqbal'),
(17,1,17,3,4,1,5,3,10,6,'none',0,TRUE,TRUE,'Zain Abbas launches his first ball over long-off for six'),
(18,1,18,3,5,1,5,3,10,2,'none',0,TRUE,FALSE,'Driven into the deep for two'),
(19,1,19,3,6,1,5,3,10,4,'none',0,TRUE,TRUE,'Finishes the innings with a boundary through extra cover'),
-- Match 101, Innings 2: Riverside Rangers (35/3 in 3.0 overs)
(20,2,1,1,1,2,7,8,3,4,'none',0,TRUE,TRUE,'Omar Farooq flicks off his toes for four'),
(21,2,2,1,2,2,7,8,3,0,'none',0,TRUE,FALSE,'Sharp bouncer ducked under'),
(22,2,3,1,3,2,7,8,3,1,'none',0,TRUE,FALSE,'Guided to third man for one'),
(23,2,4,1,4,2,8,7,3,2,'none',0,TRUE,FALSE,'Danish Iqbal pushes past cover for two'),
(24,2,5,1,5,2,8,7,3,0,'none',0,TRUE,FALSE,'Trapped plumb in front! LBW by Usman Ghani'),
(25,2,6,1,6,2,9,7,3,1,'none',0,TRUE,FALSE,'Taimur Khan gets off the mark with a quick single'),
(26,2,7,2,1,2,9,7,6,6,'none',0,TRUE,TRUE,'Taimur Khan dances down and lofts Bilal Aslam for six'),
(27,2,8,2,2,2,9,7,6,0,'no_ball',1,FALSE,FALSE,'Overstepped! No-ball called by umpire Aleem Dar'),
(28,2,9,2,2,2,9,7,6,4,'none',0,TRUE,TRUE,'Free hit smashed through mid-wicket for four'),
(29,2,10,2,3,2,9,7,6,1,'none',0,TRUE,FALSE,'Single taken to deep point'),
(30,2,11,2,4,2,7,9,6,0,'none',0,TRUE,FALSE,'Mix-up in the middle and Omar Farooq is run out by Hamza Sheikh'),
(31,2,12,2,5,2,10,9,6,2,'none',0,TRUE,FALSE,'Shahzad Aziz pulls for a couple'),
(32,2,13,2,6,2,10,9,6,1,'none',0,TRUE,FALSE,'Punched to long-off for one'),
(33,2,14,3,1,2,10,9,2,4,'none',0,TRUE,TRUE,'Shahzad Aziz drives over mid-off for four'),
(34,2,15,3,2,2,10,9,2,1,'none',0,TRUE,FALSE,'Single to deep mid-wicket'),
(35,2,16,3,3,2,9,10,2,0,'none',0,TRUE,FALSE,'Slower ball deceives Taimur Khan, caught at long-on by Zain Abbas'),
(36,2,17,3,4,2,11,10,2,1,'none',0,TRUE,FALSE,'Kamran Sadiq taps into the off side for one'),
(37,2,18,3,5,2,10,11,2,2,'none',0,TRUE,FALSE,'Forced down to long-on for two'),
(38,2,19,3,6,2,10,11,2,4,'none',0,TRUE,TRUE,'Boundary off the final ball, Blue Star CC win by 8 runs');

INSERT INTO Wickets(wicket_id,delivery_id,batter_out_id,fielder_id,dismissal_type) VALUES
(1,7,2,NULL,'bowled'),
(2,12,1,8,'caught'),
(3,16,4,8,'stumped'),
(4,24,8,NULL,'lbw'),
(5,30,7,4,'run_out'),
(6,35,9,5,'caught');

INSERT INTO PlayerAppearances(lineup_id,runs_scored,balls_faced,fours,sixes,balls_bowled,runs_conceded,wickets_taken) VALUES
((SELECT lineup_id FROM Lineups WHERE match_id=101 AND player_id=1),18,8,2,1,0,0,0),
((SELECT lineup_id FROM Lineups WHERE match_id=101 AND player_id=2),4,2,1,0,6,12,1),
((SELECT lineup_id FROM Lineups WHERE match_id=101 AND player_id=3),1,2,0,0,6,8,1),
((SELECT lineup_id FROM Lineups WHERE match_id=101 AND player_id=4),6,3,1,0,0,0,0),
((SELECT lineup_id FROM Lineups WHERE match_id=101 AND player_id=5),12,3,1,1,0,0,0),
((SELECT lineup_id FROM Lineups WHERE match_id=101 AND player_id=6),0,0,0,0,6,15,0),
((SELECT lineup_id FROM Lineups WHERE match_id=101 AND player_id=7),5,4,1,0,0,0,0),
((SELECT lineup_id FROM Lineups WHERE match_id=101 AND player_id=8),2,2,0,0,0,0,0),
((SELECT lineup_id FROM Lineups WHERE match_id=101 AND player_id=9),12,6,1,1,0,0,0),
((SELECT lineup_id FROM Lineups WHERE match_id=101 AND player_id=10),14,6,2,0,6,17,1),
((SELECT lineup_id FROM Lineups WHERE match_id=101 AND player_id=11),1,1,0,0,6,16,1),
((SELECT lineup_id FROM Lineups WHERE match_id=101 AND player_id=12),0,0,0,0,6,9,1);

INSERT INTO Scorecards(innings_id,total_runs,wickets_lost,balls_played,extras) VALUES
(1,43,3,18,2),(2,35,3,18,1),(3,0,0,0,0),(4,0,0,0,0),
(5,0,0,0,0),(6,0,0,0,0),(7,0,0,0,0),(8,0,0,0,0);

INSERT INTO Standings(season_id,team_id,matches_played,wins,losses,ties,no_results,points,net_run_rate,rank_position) VALUES
(1,1,1,1,0,0,0,2,2.667,1),
(1,2,1,0,1,0,0,0,-2.667,2);

INSERT INTO Penalties(penalty_id,match_id,player_id,penalty_type,penalty_date,reason,fine_amount,runs_penalized) VALUES
(1,101,11,'fine','2026-03-05','Excessive appealing during over 1',5000.00,NULL);

INSERT INTO Awards(award_id,season_id,player_id,team_id,award_name,awarded_on) VALUES
(1,1,1,NULL,'Player of the Match','2026-03-05');

-- 9. NEGATIVE TESTS
-- Each test attempts one invalid operation. Expected errors are caught and
-- reported as PASS. These tests do not leave successful test rows behind.
DELIMITER $$
CREATE PROCEDURE run_negative_tests()
BEGIN
  DECLARE v_rejected INT DEFAULT 0;
  DECLARE v_passed INT DEFAULT 0;

  -- Test 1: duplicate username (UNIQUE)
  SET v_rejected=0;
  BEGIN
    DECLARE CONTINUE HANDLER FOR SQLEXCEPTION SET v_rejected=1;
    INSERT INTO Users(username,email,password_hash,role)
    VALUES('sys_admin','duplicate@cricketdb.example','test-hash','viewer');
  END;
  IF v_rejected=1 THEN SET v_passed=v_passed+1; SELECT 'PASS: duplicate username rejected' AS test_result;
  ELSE SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='FAIL: duplicate username was accepted'; END IF;

  -- Test 2: nonexistent foreign key
  SET v_rejected=0;
  BEGIN
    DECLARE CONTINUE HANDLER FOR SQLEXCEPTION SET v_rejected=1;
    INSERT INTO Tournaments(created_by,tournament_name,format,start_date,end_date)
    VALUES(99999,'Invalid FK Cup','T20','2026-01-01','2026-01-10');
  END;
  IF v_rejected=1 THEN SET v_passed=v_passed+1; SELECT 'PASS: nonexistent creator FK rejected' AS test_result;
  ELSE SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='FAIL: invalid foreign key was accepted'; END IF;

  -- Test 3: negative salary (CHECK)
  SET v_rejected=0;
  BEGIN
    DECLARE CONTINUE HANDLER FOR SQLEXCEPTION SET v_rejected=1;
    INSERT INTO PlayerContracts(player_id,team_id,start_date,salary)
    VALUES(1,1,'2027-01-01',-100);
  END;
  IF v_rejected=1 THEN SET v_passed=v_passed+1; SELECT 'PASS: negative salary rejected' AS test_result;
  ELSE SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='FAIL: negative salary was accepted'; END IF;

  -- Test 4: same team on both sides (CHECK)
  SET v_rejected=0;
  BEGIN
    DECLARE CONTINUE HANDLER FOR SQLEXCEPTION SET v_rejected=1;
    INSERT INTO Matches(season_id,venue_id,home_team_id,away_team_id,match_date)
    VALUES(1,1,1,1,'2026-03-06 10:00:00');
  END;
  IF v_rejected=1 THEN SET v_passed=v_passed+1; SELECT 'PASS: identical home/away teams rejected' AS test_result;
  ELSE SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='FAIL: identical teams were accepted'; END IF;

  -- Test 5: toss winner is not a participant (TRIGGER)
  SET v_rejected=0;
  BEGIN
    DECLARE CONTINUE HANDLER FOR SQLEXCEPTION SET v_rejected=1;
    INSERT INTO Matches(season_id,venue_id,home_team_id,away_team_id,match_date,toss_winner_team_id,toss_decision)
    VALUES(1,1,1,2,'2026-03-06 10:00:00',3,'bat');
  END;
  IF v_rejected=1 THEN SET v_passed=v_passed+1; SELECT 'PASS: unrelated toss winner rejected' AS test_result;
  ELSE SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='FAIL: unrelated toss winner was accepted'; END IF;

  -- Test 6: winner on a scheduled match (TRIGGER)
  SET v_rejected=0;
  BEGIN
    DECLARE CONTINUE HANDLER FOR SQLEXCEPTION SET v_rejected=1;
    UPDATE Matches SET winner_team_id=1 WHERE match_id=201;
  END;
  IF v_rejected=1 THEN SET v_passed=v_passed+1; SELECT 'PASS: scheduled match winner rejected' AS test_result;
  ELSE SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='FAIL: scheduled match winner was accepted'; END IF;

  -- Test 7: non-official user assigned as umpire (TRIGGER)
  SET v_rejected=0;
  BEGIN
    DECLARE CONTINUE HANDLER FOR SQLEXCEPTION SET v_rejected=1;
    INSERT INTO MatchOfficials(match_id,user_id,official_role) VALUES(101,6,'umpire');
  END;
  IF v_rejected=1 THEN SET v_passed=v_passed+1; SELECT 'PASS: viewer assigned as official rejected' AS test_result;
  ELSE SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='FAIL: viewer was accepted as official'; END IF;

  -- Test 8: team not participating in match added to lineup (TRIGGER)
  SET v_rejected=0;
  BEGIN
    DECLARE CONTINUE HANDLER FOR SQLEXCEPTION SET v_rejected=1;
    INSERT INTO Lineups(match_id,team_id,player_id,is_playing_xi,batting_order)
    VALUES(101,3,13,TRUE,1);
  END;
  IF v_rejected=1 THEN SET v_passed=v_passed+1; SELECT 'PASS: unrelated lineup team rejected' AS test_result;
  ELSE SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='FAIL: unrelated lineup team was accepted'; END IF;

  SELECT CONCAT('Negative tests passed: ',v_passed,' / 8') AS summary;
END$$
DELIMITER ;

CALL run_negative_tests();
DROP PROCEDURE run_negative_tests;

-- 10. USEFUL VERIFICATION QUERIES
SELECT * FROM vw_team_standings ORDER BY season_id,rank_position;
SELECT * FROM vw_top_bowlers ORDER BY wickets DESC,full_name;
SELECT * FROM vw_player_batting_stats ORDER BY runs DESC,full_name;

-- ============================================================================
-- IMPLEMENTATION NOTES / IMPORTANT LIMITATIONS
-- 1) Replace demo password_hash values with real bcrypt/Argon2 hashes generated
--    by the Python authentication backend. The strings above are placeholders.
-- 2) The demo lineups intentionally contain fewer than 11 players. Add a
--    before-live validation in the backend/transaction to require a complete XI.
-- 3) The trigger prevents >11 playing-XI entries, but MySQL row triggers alone
--    cannot safely enforce every aggregate scoring rule under concurrent writes.
--    Use transactions and lock the parent match/innings row during lineup edits.
-- 4) Over allocation, format-specific innings limits, follow-ons, declarations,
--    batting-order progression, bowler over limits, strike changes, run-outs,
--    penalty runs, and score reconciliation require a scoring service or stored
--    procedures that process a complete ball event transactionally.
-- 5) Standard formats use T10=10, T20=20, ODI=50 and Test=unlimited overs.
--    For a Custom tournament, every match must set Matches.overs_per_innings.
--    This is a PER-INNINGS limit: values 5, 6 and 7 are demonstrated above.
--    The delivery trigger enforces this configured value. Super overs remain
--    limited to one over and are modelled as extra innings (5+ here).
-- 6) This schema supports the core entities and integrity rules. For production
--    scoring, consider adding a TournamentRules table for configurable points,
--    overs limits, playing conditions, substitutions and tie-break rules.
-- ============================================================================
