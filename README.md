# Cricket Tournament Management & Analytics System

Full-stack **Python Dash + MySQL 8.0+** database semester project covering tournament administration, role-based access control (RBAC), transactional ball-by-ball live scoring, and **80 live SQL analytical queries**.

## Features

- **Authentication & RBAC (`Users` table):** PBKDF2-HMAC-SHA256 (plus Werkzeug/bcrypt verification) with 4 roles (`admin`, `organiser`, `official`, `viewer`), enforcing `is_active` and route/form/query permissions.
- **Data-Entry Console (14+ Modules):** Tournaments (T10, T20, ODI, Test, Custom), Seasons, Venues, Teams & Season Registrations, Players, Coaches, Player Contracts (with jersey numbers), Matches (with `overs_per_innings` 1–100), Officials & Appointments, Playing XI Lineups, Scorecards, Awards, Penalties (`warning`, `fine`, `run_penalty`, `suspend`, `ban`), and Users.
- **Live Ball-by-Ball Scoring (`/scorecards` -> Live Scoring tab):** Transactional delivery & wicket recording (`database/scoring_service.py`), exact legal-ball overs calculation (`17 balls = 2.5 overs`), non-bowler dismissal rules, undo last delivery, innings completion, and season standings + NRR recalculation.
- **80 Analytical SQL Queries:** Interactive Plotly charts, sortable/filterable Dash DataTables, dynamic MySQL filter dropdowns, and CSV export across 15 analytics pages.

## Quick Start (Windows)

1. **Ensure MySQL 8.0 (`MySQL80`) is running** (run in Administrator PowerShell if stopped):
   ```powershell
   Start-Service MySQL80
   ```
2. **Import the database schema** (only if not already imported — use `database/schema_fixed.sql` for a clean reinstall):
   ```powershell
   mysql -u root -p < cricket_management/database/schema_fixed.sql
   ```
3. **Initialize demo user passwords** (replaces placeholder hashes only; never overwrites real hashes):
   ```powershell
   cd cricket_management
   python scripts/set_user_password.py --init-placeholders Cricket#2026
   ```
4. **Install dependencies & run the app:**
   ```powershell
   pip install -r requirements.txt
   python app.py
   ```
   Open **http://127.0.0.1:8050** in your browser.

## Verification

Run the 80-query schema & live MySQL validator:
```powershell
cd cricket_management
python scripts/verify_all_queries.py
```

## Project Documentation

- `PROJECT_STATUS.md` — Current milestone status, counts, and next steps
- `IMPLEMENTATION_PLAN.md` — Phased recovery and completion plan
- `QUERY_CATALOG.md` — Complete catalog of all 80 analytical SQL queries (`Q01`–`Q80`)
- `TEST_REPORT.md` — Root-cause diagnostics and verification test results
