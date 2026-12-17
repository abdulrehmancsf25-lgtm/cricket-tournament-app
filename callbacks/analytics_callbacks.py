"""Manual Execute Query, strictly acyclic cascading filters, Reset, and CSV export callbacks."""

import csv
import io

from dash import ALL, MATCH, Input, Output, State, ctx, dcc, no_update

from components.analytics_components import (
    _build_report_description,
    build_filter_controls,
    render_query_results,
    render_ready_placeholder,
)
from database.analytics_queries import (
    QUERY_MAP,
    execute_admin_sql,
    execute_analytics_query,
    get_filter_options,
)
from database.auth import get_current_user
from pages.analytics_sql import (
    SAMPLE_SQL_QUERIES,
    render_admin_sql_results,
    render_sql_ready_placeholder,
)


def register_analytics_callbacks(app):
    """Register unified pattern-matching callbacks for all analytical workspaces."""

    # 1. Switch report inside a category -> update description & filters only (wait for Execute Query)
    @app.callback(
        [
            Output({"type": "aq-meta", "page": MATCH}, "children"),
            Output({"type": "aq-filters-wrap", "page": MATCH}, "children"),
            Output({"type": "aq-output", "page": MATCH}, "children"),
        ],
        Input({"type": "aq-select", "page": MATCH}, "value"),
        State({"type": "aq-select", "page": MATCH}, "id"),
        prevent_initial_call=True,
    )
    def on_report_selected(query_id, select_id):
        user = get_current_user()
        spec = QUERY_MAP.get(query_id)
        if not spec or not user:
            return no_update, no_update, no_update
        page_key = select_id["page"]
        return (
            _build_report_description(spec),
            build_filter_controls(page_key, spec),
            render_ready_placeholder(spec),
        )

    # 2a. Acyclic cascade: Tournament -> Season dropdown (does NOT run query)
    @app.callback(
        [
            Output({"type": "aq-filter", "page": MATCH, "filter": "season_id"}, "options"),
            Output({"type": "aq-filter", "page": MATCH, "filter": "season_id"}, "value"),
        ],
        Input({"type": "aq-filter", "page": MATCH, "filter": "tournament_id"}, "value"),
        State({"type": "aq-filter", "page": MATCH, "filter": "season_id"}, "value"),
        prevent_initial_call=True,
    )
    def cascade_seasons(tournament_id, current_season_id):
        opts = get_filter_options("seasons", context={"tournament_id": tournament_id})
        valid = {o["value"] for o in opts}
        new_val = current_season_id if current_season_id in valid else None
        return opts, new_val

    # 2b. Acyclic cascade: Tournament + Season -> Match dropdown (does NOT run query)
    @app.callback(
        [
            Output({"type": "aq-filter", "page": MATCH, "filter": "match_id"}, "options"),
            Output({"type": "aq-filter", "page": MATCH, "filter": "match_id"}, "value"),
        ],
        [
            Input({"type": "aq-filter", "page": MATCH, "filter": "tournament_id"}, "value"),
            Input({"type": "aq-filter", "page": MATCH, "filter": "season_id"}, "value"),
        ],
        State({"type": "aq-filter", "page": MATCH, "filter": "match_id"}, "value"),
        prevent_initial_call=True,
    )
    def cascade_matches(tournament_id, season_id, current_match_id):
        opts = get_filter_options(
            "matches",
            context={"tournament_id": tournament_id, "season_id": season_id},
        )
        valid = {o["value"] for o in opts}
        new_val = current_match_id if current_match_id in valid else None
        return opts, new_val

    # 2c. Acyclic cascade: Tournament + Season + Match -> Innings dropdown (does NOT run query)
    @app.callback(
        [
            Output({"type": "aq-filter", "page": MATCH, "filter": "innings_id"}, "options"),
            Output({"type": "aq-filter", "page": MATCH, "filter": "innings_id"}, "value"),
        ],
        [
            Input({"type": "aq-filter", "page": MATCH, "filter": "tournament_id"}, "value"),
            Input({"type": "aq-filter", "page": MATCH, "filter": "season_id"}, "value"),
            Input({"type": "aq-filter", "page": MATCH, "filter": "match_id"}, "value"),
        ],
        State({"type": "aq-filter", "page": MATCH, "filter": "innings_id"}, "value"),
        prevent_initial_call=True,
    )
    def cascade_innings(tournament_id, season_id, match_id, current_innings_id):
        opts = get_filter_options(
            "innings",
            context={
                "tournament_id": tournament_id,
                "season_id": season_id,
                "match_id": match_id,
            },
        )
        valid = {o["value"] for o in opts}
        new_val = current_innings_id if current_innings_id in valid else None
        return opts, new_val

    # 2d. Acyclic cascade: Tournament + Season -> Team dropdowns (retaining 'All' when blank, Item 25)
    @app.callback(
        [
            Output({"type": "aq-filter", "page": MATCH, "filter": "team_id"}, "options"),
            Output({"type": "aq-filter", "page": MATCH, "filter": "team_id"}, "value"),
        ],
        [
            Input({"type": "aq-filter", "page": MATCH, "filter": "tournament_id"}, "value"),
            Input({"type": "aq-filter", "page": MATCH, "filter": "season_id"}, "value"),
        ],
        State({"type": "aq-filter", "page": MATCH, "filter": "team_id"}, "value"),
        prevent_initial_call=True,
    )
    def cascade_teams(tournament_id, season_id, current_team_id):
        opts = get_filter_options(
            "all_teams",
            context={"tournament_id": tournament_id, "season_id": season_id},
        )
        valid = {o["value"] for o in opts}
        new_val = current_team_id if current_team_id in valid else None
        return opts, new_val

    @app.callback(
        [
            Output({"type": "aq-filter", "page": MATCH, "filter": "team1_id"}, "options"),
            Output({"type": "aq-filter", "page": MATCH, "filter": "team1_id"}, "value"),
            Output({"type": "aq-filter", "page": MATCH, "filter": "team2_id"}, "options"),
            Output({"type": "aq-filter", "page": MATCH, "filter": "team2_id"}, "value"),
        ],
        [
            Input({"type": "aq-filter", "page": MATCH, "filter": "tournament_id"}, "value"),
            Input({"type": "aq-filter", "page": MATCH, "filter": "season_id"}, "value"),
        ],
        [
            State({"type": "aq-filter", "page": MATCH, "filter": "team1_id"}, "value"),
            State({"type": "aq-filter", "page": MATCH, "filter": "team2_id"}, "value"),
        ],
        prevent_initial_call=True,
    )
    def cascade_h2h_teams(tournament_id, season_id, cur_t1, cur_t2):
        opts = get_filter_options(
            "all_teams",
            context={"tournament_id": tournament_id, "season_id": season_id},
        )
        valid = {o["value"] for o in opts}
        return (
            opts, cur_t1 if cur_t1 in valid else None,
            opts, cur_t2 if cur_t2 in valid else None,
        )

    @app.callback(
        [
            Output({"type": "aq-filter", "page": MATCH, "filter": "opponent_id"}, "options"),
            Output({"type": "aq-filter", "page": MATCH, "filter": "opponent_id"}, "value"),
        ],
        [
            Input({"type": "aq-filter", "page": MATCH, "filter": "tournament_id"}, "value"),
            Input({"type": "aq-filter", "page": MATCH, "filter": "season_id"}, "value"),
            Input({"type": "aq-filter", "page": MATCH, "filter": "match_id"}, "value"),
        ],
        State({"type": "aq-filter", "page": MATCH, "filter": "opponent_id"}, "value"),
        prevent_initial_call=True,
    )
    def cascade_opponents(tournament_id, season_id, match_id, cur_opp):
        opts = get_filter_options(
            "all_teams",
            context={"tournament_id": tournament_id, "season_id": season_id, "match_id": match_id},
        )
        valid = {o["value"] for o in opts}
        return opts, (cur_opp if cur_opp in valid else None)

    # 2e. Acyclic cascade: Tournament + Season (+ Match when present) -> Player dropdown (Item 25)
    @app.callback(
        [
            Output({"type": "aq-filter", "page": MATCH, "filter": "player_id"}, "options"),
            Output({"type": "aq-filter", "page": MATCH, "filter": "player_id"}, "value"),
        ],
        [
            Input({"type": "aq-filter", "page": MATCH, "filter": "tournament_id"}, "value"),
            Input({"type": "aq-filter", "page": MATCH, "filter": "season_id"}, "value"),
        ],
        State({"type": "aq-filter", "page": MATCH, "filter": "player_id"}, "value"),
        prevent_initial_call=True,
    )
    def cascade_players_ts(tournament_id, season_id, cur_player):
        opts = get_filter_options(
            "players",
            context={"tournament_id": tournament_id, "season_id": season_id},
        )
        valid = {o["value"] for o in opts}
        return opts, (cur_player if cur_player in valid else None)

    @app.callback(
        [
            Output({"type": "aq-filter", "page": MATCH, "filter": "player_id"}, "options", allow_duplicate=True),
            Output({"type": "aq-filter", "page": MATCH, "filter": "player_id"}, "value", allow_duplicate=True),
        ],
        Input({"type": "aq-filter", "page": MATCH, "filter": "match_id"}, "value"),
        [
            State({"type": "aq-filter", "page": MATCH, "filter": "tournament_id"}, "value"),
            State({"type": "aq-filter", "page": MATCH, "filter": "season_id"}, "value"),
            State({"type": "aq-filter", "page": MATCH, "filter": "player_id"}, "value"),
        ],
        prevent_initial_call=True,
    )
    def cascade_players_match(match_id, tournament_id, season_id, cur_player):
        opts = get_filter_options(
            "players",
            context={"tournament_id": tournament_id, "season_id": season_id, "match_id": match_id},
        )
        valid = {o["value"] for o in opts}
        return opts, (cur_player if cur_player in valid else None)

    # 3. Execute Query OR Reset Filters (ONLY runs query when Execute Query is clicked)
    @app.callback(
        [
            Output({"type": "aq-output", "page": MATCH}, "children", allow_duplicate=True),
            Output({"type": "aq-filters-wrap", "page": MATCH}, "children", allow_duplicate=True),
        ],
        [
            Input({"type": "aq-run", "page": MATCH}, "n_clicks"),
            Input({"type": "aq-reset", "page": MATCH}, "n_clicks"),
        ],
        [
            State({"type": "aq-select", "page": MATCH}, "value"),
            State({"type": "aq-select", "page": MATCH}, "id"),
            State({"type": "aq-filter", "page": MATCH, "filter": ALL}, "value"),
            State({"type": "aq-filter", "page": MATCH, "filter": ALL}, "id"),
        ],
        prevent_initial_call=True,
    )
    def on_execute_or_reset(run_clicks, reset_clicks, query_id, select_id, filter_vals, filter_ids):
        trig = ctx.triggered_id
        if not isinstance(trig, dict):
            return no_update, no_update

        trig_type = trig.get("type")
        if trig_type == "aq-reset":
            if not reset_clicks:
                return no_update, no_update
        elif trig_type == "aq-run":
            if not run_clicks:
                return no_update, no_update
        else:
            return no_update, no_update

        user = get_current_user()
        spec = QUERY_MAP.get(query_id)
        if not spec or not user:
            return no_update, no_update

        page_key = select_id["page"]

        if trig_type == "aq-reset":
            return (
                render_ready_placeholder(spec),
                build_filter_controls(page_key, spec),
            )

        params = {
            fid["filter"]: fval
            for fid, fval in zip(filter_ids or [], filter_vals or [])
        }
        result = execute_analytics_query(query_id, params, user)
        return render_query_results(spec, result, page_key, params), no_update

    # 4. Export current report dataset to CSV
    @app.callback(
        Output({"type": "aq-download", "page": MATCH}, "data"),
        Input({"type": "aq-export", "page": MATCH}, "n_clicks"),
        [
            State({"type": "aq-select", "page": MATCH}, "value"),
            State({"type": "aq-filter", "page": MATCH, "filter": ALL}, "value"),
            State({"type": "aq-filter", "page": MATCH, "filter": ALL}, "id"),
        ],
        prevent_initial_call=True,
    )
    def on_export_csv(n_clicks, query_id, filter_vals, filter_ids):
        if not n_clicks:
            return no_update
        user = get_current_user()
        spec = QUERY_MAP.get(query_id)
        if not spec or not user:
            return no_update

        params = {
            fid["filter"]: fval
            for fid, fval in zip(filter_ids or [], filter_vals or [])
        }
        result = execute_analytics_query(query_id, params, user)
        if result.get("error"):
            return no_update

        buf = io.StringIO()
        cols = result.get("columns", [])
        writer = csv.DictWriter(buf, fieldnames=cols)
        writer.writeheader()
        for row in result.get("rows", []):
            writer.writerow({c: row.get(c, "") for c in cols})

        filename = "{}.csv".format(query_id.lower())
        return dcc.send_string(buf.getvalue(), filename=filename)

    # ------------------------------------------------------------------
    # Admin-Only General SQL Query Console callbacks (/analytics/sql)
    # ------------------------------------------------------------------

    # 5. Populate starter SQL template into the editor (does NOT auto-execute)
    @app.callback(
        Output("admin-sql-input", "value", allow_duplicate=True),
        Input({"type": "admin-sql-sample", "key": ALL}, "n_clicks"),
        prevent_initial_call=True,
    )
    def on_admin_sql_sample(clicks):
        if not clicks or not any(c for c in clicks if c):
            return no_update
        user = get_current_user()
        if not user or user.get("role") != "admin":
            return no_update
        trig = ctx.triggered_id
        if isinstance(trig, dict) and trig.get("type") == "admin-sql-sample":
            sql = SAMPLE_SQL_QUERIES.get(trig.get("key"))
            if sql:
                return sql
        return no_update

    # 6. Execute SQL OR Clear editor (strictly requires explicit click + admin role)
    @app.callback(
        [
            Output("admin-sql-output", "children"),
            Output("admin-sql-input", "value", allow_duplicate=True),
        ],
        [
            Input("btn-admin-sql-run", "n_clicks"),
            Input("btn-admin-sql-clear", "n_clicks"),
        ],
        State("admin-sql-input", "value"),
        running=[(Output("btn-admin-sql-run", "disabled"), True, False)],
        prevent_initial_call=True,
    )
    def on_admin_sql_run_or_clear(run_clicks, clear_clicks, sql_text):
        trig = ctx.triggered_id
        if trig == "btn-admin-sql-clear":
            if not clear_clicks:
                return no_update, no_update
            return render_sql_ready_placeholder(), ""

        if trig == "btn-admin-sql-run":
            if not run_clicks:
                return no_update, no_update
            user = get_current_user()
            result = execute_admin_sql(sql_text, user=user)
            return render_admin_sql_results(result), no_update

        return no_update, no_update

    # 7. Export custom admin SQL result set to CSV
    @app.callback(
        Output("admin-sql-download", "data"),
        Input("btn-admin-sql-export", "n_clicks"),
        State("admin-sql-input", "value"),
        prevent_initial_call=True,
    )
    def on_admin_sql_export_csv(n_clicks, sql_text):
        if not n_clicks:
            return no_update
        user = get_current_user()
        if not user or user.get("role") != "admin":
            return no_update
        result = execute_admin_sql(sql_text, user=user)
        if result.get("error"):
            return no_update

        buf = io.StringIO()
        cols = result.get("columns", [])
        writer = csv.DictWriter(buf, fieldnames=cols)
        writer.writeheader()
        for row in result.get("rows", []):
            writer.writerow({c: row.get(c, "") for c in cols})
        return dcc.send_string(buf.getvalue(), filename="admin_sql_query_result.csv")
