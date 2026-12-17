"""Context-aware dependent dropdowns, Lineup Readiness Board, and Batch (+) entry callbacks.

Covers:
- Item 04: Toss decision disabled & cleared when toss winner is blank.
- Item 06: Match Lineup Readiness & Saved XIs Review Board with 1-click Edit.
- Item 11 & 12: Instant refresh of Batting & Bowling innings dropdowns + side-filtered players.
- Item 25: Strict acyclic dependent dropdowns across Matches, Lineups, Scorecards, Penalties, Awards.
- User Request: Batch Players (+) and Quick Playing XI Batch Builder (+).
"""

import datetime
import re

from dash import ALL, Input, Output, State, callback_context, ctx, dcc, html, no_update
import dash_bootstrap_components as dbc

from callbacks.form_callbacks import validate_date_of_birth, validate_person_name
from components.form_components import DYNAMIC_DROPDOWNS, _options
from components.icons import DANGER, INFO, SUCCESS, icon
from database import queries
from database.auth import can_write_form, get_current_user


def _alert(title, detail, color="info"):
    ic = SUCCESS if color == "success" else (DANGER if color == "danger" else INFO)
    ic_name = "check" if color == "success" else ("alert" if color == "danger" else "info")
    return (
        html.Div(
            [
                html.Div([icon(ic_name, 16, ic), html.Strong(title)], className="alert-line"),
                html.Small(detail, className="alert-note"),
            ]
        ),
        color,
        True,
    )


def _render_xi_batch_rows(count, player_opts, existing=None):
    existing = existing or []
    role_opts = [
        {"label": r, "value": r}
        for r in ["Opener", "Top Order", "Middle Order", "Finisher", "Bowler", "All-Rounder"]
    ]
    rows_ui = []
    for idx in range(count):
        prev = existing[idx] if idx < len(existing) else {}
        rows_ui.append(
            html.Div(
                dbc.Row(
                    [
                        dbc.Col(
                            dbc.Badge("#{}".format(idx + 1), color="primary", className="px-2 py-1 mt-2"),
                            lg=1, md=2, xs=2,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id={"type": "xib-player", "index": idx},
                                options=player_opts,
                                value=prev.get("player"),
                                placeholder="Select eligible contracted player...",
                                className="form-dropdown",
                            ),
                            lg=4, md=10, xs=10,
                        ),
                        dbc.Col(
                            dbc.Input(
                                id={"type": "xib-order", "index": idx},
                                type="text",
                                inputMode="numeric",
                                pattern="[0-9]*",
                                value="" if prev.get("batting_order", idx + 1) in (None, "") else str(prev.get("batting_order", idx + 1)),
                                placeholder="Order",
                                class_name="input-control integer-only-input",
                            ),
                            lg=1, md=3, xs=4,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id={"type": "xib-role", "index": idx},
                                options=role_opts,
                                value=prev.get("player_role", "Opener" if idx < 2 else ("Top Order" if idx < 4 else ("Middle Order" if idx < 7 else "Bowler"))),
                                clearable=False,
                                className="form-dropdown",
                            ),
                            lg=3, md=5, xs=8,
                        ),
                        dbc.Col(
                            dbc.Switch(
                                id={"type": "xib-cap", "index": idx},
                                label="C",
                                value=bool(prev.get("is_captain", False)),
                                className="mt-2 small",
                            ),
                            lg=1, md=2, xs=6,
                        ),
                        dbc.Col(
                            dbc.Switch(
                                id={"type": "xib-wk", "index": idx},
                                label="WK",
                                value=bool(prev.get("is_wicket_keeper", False)),
                                className="mt-2 small",
                            ),
                            lg=2, md=2, xs=6,
                        ),
                    ],
                    class_name="g-2 align-items-center",
                ),
                className="p-2 mb-2 rounded border bg-white",
            )
        )
    return html.Div(rows_ui)


def _render_player_batch_rows(count, existing=None):
    existing = existing or []
    team_opts = queries.fetch_teams()
    country_opts = queries.fetch_countries()
    role_opts = [{"label": r, "value": r} for r in ["Batsman", "Bowler", "All-Rounder", "Wicket-Keeper"]]
    bat_opts = [{"label": r, "value": r} for r in ["Right-Handed", "Left-Handed"]]
    bowl_opts = [
        {"label": r, "value": r}
        for r in ["N/A", "Right-Arm Fast", "Right-Arm Medium", "Right-Arm Spin",
                  "Left-Arm Fast", "Left-Arm Medium", "Left-Arm Spin"]
    ]
    today_iso = datetime.date.today().isoformat()
    rows_ui = []
    for idx in range(count):
        prev = existing[idx] if idx < len(existing) else {}
        prev_jersey = prev.get("jersey_number")
        rows_ui.append(
            html.Div(
                dbc.Row(
                    [
                        dbc.Col(
                            dbc.Badge("P{}".format(idx + 1), color="primary", className="px-2 py-1 mt-2"),
                            lg=1, md=2, xs=2,
                        ),
                        dbc.Col(
                            dbc.Input(
                                id={"type": "pb-name", "index": idx},
                                type="text",
                                value=prev.get("full_name", ""),
                                placeholder="Full Name * (letters only)",
                                class_name="input-control",
                            ),
                            lg=3, md=5, xs=10,
                        ),
                        dbc.Col(
                            dbc.Input(
                                id={"type": "pb-dob", "index": idx},
                                type="date",
                                max=today_iso,
                                required=True,
                                value=prev.get("date_of_birth", ""),
                                class_name="input-control",
                            ),
                            lg=2, md=5, xs=6,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id={"type": "pb-country", "index": idx},
                                options=country_opts,
                                value=prev.get("country", "Pakistan"),
                                placeholder="Country",
                                className="form-dropdown",
                            ),
                            lg=2, md=4, xs=6,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id={"type": "pb-role", "index": idx},
                                options=role_opts,
                                value=prev.get("player_role", "Batsman"),
                                clearable=False,
                                className="form-dropdown",
                            ),
                            lg=2, md=4, xs=6,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id={"type": "pb-bat", "index": idx},
                                options=bat_opts,
                                value=prev.get("batting_style", "Right-Handed"),
                                clearable=False,
                                className="form-dropdown",
                            ),
                            lg=2, md=4, xs=6,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id={"type": "pb-bowl", "index": idx},
                                options=bowl_opts,
                                value=prev.get("bowling_style", "N/A"),
                                clearable=False,
                                className="form-dropdown",
                            ),
                            lg=4, md=5, xs=6,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id={"type": "pb-team", "index": idx},
                                options=team_opts,
                                value=prev.get("team"),
                                placeholder="Optional Team Contract",
                                className="form-dropdown",
                            ),
                            lg=5, md=5, xs=6,
                        ),
                        dbc.Col(
                            dbc.Input(
                                id={"type": "pb-jersey", "index": idx},
                                type="text",
                                inputMode="numeric",
                                pattern="[0-9]*",
                                value="" if prev_jersey in (None, "") else str(prev_jersey),
                                placeholder="Jersey # * (1–99)",
                                class_name="input-control integer-only-input",
                            ),
                            lg=3, md=2, xs=12,
                        ),
                    ],
                    class_name="g-2 align-items-center",
                ),
                className="p-2 mb-2 rounded border bg-white",
            )
        )
    return html.Div(rows_ui)


def _render_team_xi_table(team_name, rows):
    """Render one team's saved Playing XI & Reserves card with readiness status & 1-click Edit."""
    xi_rows = [r for r in rows if r.get("is_playing_xi")]
    res_rows = [r for r in rows if not r.get("is_playing_xi")]
    xi_count = len(xi_rows)
    occupied = {int(r["batting_order"]) for r in xi_rows if r.get("batting_order")}
    missing_pos = [str(i) for i in range(1, 12) if i not in occupied]
    has_cap = any(r.get("is_captain") for r in xi_rows)
    has_wk = any(r.get("is_wicket_keeper") for r in xi_rows)

    status_badge = dbc.Badge(
        "{}/11 Players {}".format(xi_count, "READY" if xi_count == 11 else "INCOMPLETE"),
        color="success" if xi_count == 11 else "warning",
        className="ms-auto",
    )

    meta_badges = [
        dbc.Badge("Captain: OK" if has_cap else "No Captain", color="info" if has_cap else "secondary", className="me-1"),
        dbc.Badge("WK: OK" if has_wk else "No WK", color="info" if has_wk else "secondary", className="me-1"),
    ]
    if res_rows:
        meta_badges.append(
            dbc.Badge("Reserves: {}".format(len(res_rows)), color="secondary", className="me-1")
        )
    if missing_pos:
        meta_badges.append(
            html.Span("Missing slots: {}".format(", ".join(missing_pos)), className="small text-muted ms-1")
        )

    if not rows:
        body = html.Div("No players entered yet for this team.", className="text-muted small py-2")
    else:
        tr_list = []
        for r in xi_rows + res_rows:
            is_xi = bool(r.get("is_playing_xi"))
            badges = []
            if not is_xi:
                badges.append(dbc.Badge("RESERVE", color="secondary", className="ms-1"))
            if r.get("is_captain"):
                badges.append(dbc.Badge("C", color="primary", className="ms-1"))
            if r.get("is_wicket_keeper"):
                badges.append(dbc.Badge("WK", color="info", className="ms-1"))
            slot_lbl = "#{}".format(r.get("batting_order") or "-") if is_xi else "RES"
            tr_list.append(
                html.Tr(
                    [
                        html.Td(slot_lbl, className="fw-semibold" if is_xi else "text-muted small fw-semibold"),
                        html.Td([html.Span(r["full_name"])] + badges),
                        html.Td(r.get("role_in_xi") or r.get("playing_role") or "-", className="small text-muted"),
                        html.Td(
                            dbc.Button(
                                "Edit",
                                id={"type": "lineup-quick-edit", "id": r["lineup_id"]},
                                color="primary",
                                outline=True,
                                size="sm",
                                n_clicks=0,
                            ),
                            className="text-end",
                        ),
                    ]
                )
            )
        body = dbc.Table(
            [
                html.Thead(html.Tr([html.Th("#"), html.Th("Player"), html.Th("Role"), html.Th("", className="text-end")])),
                html.Tbody(tr_list),
            ],
            size="sm",
            hover=True,
            responsive=True,
            className="mb-0 align-middle",
        )

    return dbc.Card(
        [
            html.Div(
                [html.Strong(team_name), status_badge],
                className="d-flex align-items-center p-2 px-3 bg-light border-bottom",
            ),
            dbc.CardBody(
                [
                    html.Div(meta_badges, className="d-flex flex-wrap align-items-center gap-1 mb-2"),
                    body,
                ],
                className="p-2 px-3",
            ),
        ],
        className="h-100 border",
    )


def register_dependent_callbacks(app):
    """Register all context-aware dependent dropdown, readiness board, and batch (+) callbacks."""

    # ==================================================================
    # 1. MATCHES: Season -> Approved Teams & Format Hint; Teams -> Toss/Winner; Toss Winner -> Toss Decision
    # ==================================================================
    @app.callback(
        [
            Output("form-matches-team_1", "options"),
            Output("form-matches-team_1", "value", allow_duplicate=True),
            Output("matches-season-hint", "children"),
        ],
        [
            Input("form-matches-season", "value"),
            Input("db-refresh-signal", "data"),
        ],
        State("form-matches-team_1", "value"),
        prevent_initial_call="initial_duplicate",
    )
    def filter_match_team1_and_hint(season_id, _sig, cur_t1):
        t1_opts = queries.fetch_approved_teams_for_season(season_id)
        valid_t1 = {o["value"] for o in t1_opts}
        next_t1 = no_update if (cur_t1 in (None, "") or cur_t1 in valid_t1) else None
        hint = html.Div()
        if season_id:
            meta = queries.fetch_season_meta(season_id)
            if meta:
                fmt = meta["format"]
                ov_note = (
                    "Custom format: Overs Per Innings (1–100) is required."
                    if fmt == "Custom"
                    else ("Test format: Leave Overs Per Innings blank." if fmt == "Test" else "{} standard format (blank = default overs).".format(fmt))
                )
                hint = dbc.Alert(
                    "Season window: {} to {} · {} · {} approved team(s).".format(
                        meta["start_date"], meta["end_date"], ov_note, len(t1_opts)
                    ),
                    color="info",
                    className="py-2 px-3 small mb-2",
                )
        return t1_opts, next_t1, hint

    @app.callback(
        [
            Output("form-matches-team_2", "options"),
            Output("form-matches-team_2", "value", allow_duplicate=True),
        ],
        [
            Input("form-matches-season", "value"),
            Input("form-matches-team_1", "value"),
            Input("db-refresh-signal", "data"),
        ],
        State("form-matches-team_2", "value"),
        prevent_initial_call="initial_duplicate",
    )
    def filter_match_team2(season_id, team_1, _sig, cur_t2):
        t2_opts = queries.fetch_approved_teams_for_season(season_id, exclude_team_id=team_1)
        valid_t2 = {o["value"] for o in t2_opts}
        next_t2 = no_update if (cur_t2 in (None, "") or cur_t2 in valid_t2) else None
        return t2_opts, next_t2

    @app.callback(
        [
            Output("form-matches-toss_winner", "options"),
            Output("form-matches-toss_winner", "value", allow_duplicate=True),
            Output("form-matches-winner_team", "options"),
            Output("form-matches-winner_team", "value", allow_duplicate=True),
        ],
        [
            Input("form-matches-team_1", "value"),
            Input("form-matches-team_2", "value"),
            Input("form-matches-season", "value"),
        ],
        [
            State("form-matches-toss_winner", "value"),
            State("form-matches-winner_team", "value"),
        ],
        prevent_initial_call="initial_duplicate",
    )
    def filter_match_participants(team_1, team_2, season_id, cur_toss_win, cur_win):
        all_t = queries.fetch_approved_teams_for_season(season_id) if season_id else queries.fetch_teams()
        chosen = {int(t) for t in (team_1, team_2) if t not in (None, "")}
        opts = [o for o in all_t if o["value"] in chosen] if chosen else []
        valid = {o["value"] for o in opts}
        next_tw = no_update if (cur_toss_win in (None, "") or cur_toss_win in valid) else None
        next_wt = no_update if (cur_win in (None, "") or cur_win in valid) else None
        return opts, next_tw, opts, next_wt

    # Item 04: Disable & clear toss_decision whenever toss_winner is blank
    @app.callback(
        [
            Output("form-matches-toss_decision", "disabled"),
            Output("form-matches-toss_decision", "value", allow_duplicate=True),
        ],
        Input("form-matches-toss_winner", "value"),
        State("form-matches-toss_decision", "value"),
        prevent_initial_call=True,
    )
    def toggle_match_toss_decision(toss_winner, cur_dec):
        if toss_winner in (None, ""):
            return True, None
        return False, cur_dec

    # ==================================================================
    # 2. LINEUPS: Match -> Teams + Readiness Board; Match+Team -> Eligible Contracted Players
    # ==================================================================
    @app.callback(
        Output("form-lineups-match", "options"),
        Input("db-refresh-signal", "data"),
        prevent_initial_call=True,
    )
    def refresh_lineup_matches(_sig):
        return queries.fetch_matches()

    @app.callback(
        [
            Output("form-lineups-team", "options"),
            Output("form-lineups-team", "value", allow_duplicate=True),
            Output("lineup-readiness-board", "children"),
        ],
        [
            Input("form-lineups-match", "value"),
            Input("xi-batch-match", "value"),
            Input("db-refresh-signal", "data"),
        ],
        State("form-lineups-team", "value"),
        prevent_initial_call="initial_duplicate",
    )
    def filter_lineup_teams_and_board(single_match_id, batch_match_id, _sig, cur_team):
        active_mid = single_match_id or batch_match_id
        team_opts = queries.fetch_match_teams(single_match_id) if single_match_id else []
        valid_teams = {o["value"] for o in team_opts}
        next_team = no_update if (cur_team in (None, "") or cur_team in valid_teams) else None
        if not active_mid:
            board = html.Div(
                "Select a Match in either tab above to review both teams' saved Playing XIs, Reserves, and readiness.",
                className="text-muted small",
            )
            return team_opts, next_team, board

        data = queries.fetch_lineups_for_match(active_mid)
        if not data:
            return team_opts, next_team, html.Div("Match not found.", className="text-muted small")

        m = data["match"]
        board = dbc.Row(
            [
                dbc.Col(_render_team_xi_table("{} (Home)".format(m["home_team"]), data["home"]), lg=6, md=12),
                dbc.Col(_render_team_xi_table("{} (Away)".format(m["away_team"]), data["away"]), lg=6, md=12),
            ],
            class_name="g-3",
        )
        return team_opts, next_team, board

    @app.callback(
        [
            Output("form-lineups-player", "options"),
            Output("form-lineups-player", "value", allow_duplicate=True),
        ],
        [
            Input("form-lineups-match", "value"),
            Input("form-lineups-team", "value"),
            Input("db-refresh-signal", "data"),
        ],
        State("form-lineups-player", "value"),
        prevent_initial_call="initial_duplicate",
    )
    def filter_lineup_players(match_id, team_id, _sig, cur_player):
        if match_id and team_id:
            opts = queries.fetch_eligible_players_for_match_team(match_id, team_id, include_player_id=cur_player)
        else:
            opts = []
        valid = {o["value"] for o in opts}
        next_p = no_update if (cur_player in (None, "") or cur_player in valid) else None
        return opts, next_p

    @app.callback(
        [
            Output("form-lineups-batting_order", "disabled"),
            Output("form-lineups-batting_order", "value", allow_duplicate=True),
            Output("form-lineups-is_captain", "disabled"),
            Output("form-lineups-is_captain", "value", allow_duplicate=True),
            Output("form-lineups-is_wicket_keeper", "disabled"),
            Output("form-lineups-is_wicket_keeper", "value", allow_duplicate=True),
        ],
        Input("form-lineups-is_playing_xi", "value"),
        prevent_initial_call=True,
    )
    def toggle_lineup_reserve_mode(is_playing_xi):
        if not is_playing_xi:
            return True, "", True, False, True, False
        return False, no_update, False, no_update, False, no_update

    # 1-Click Edit from the Lineup Readiness Board (Item 06)
    @app.callback(
        [
            Output("edit-select-lineups", "value", allow_duplicate=True),
            Output("lineups-main-tabs", "active_tab"),
        ],
        Input({"type": "lineup-quick-edit", "id": ALL}, "n_clicks"),
        prevent_initial_call=True,
    )
    def quick_edit_lineup_entry(clicks):
        if not clicks or not any(c for c in clicks if c):
            return no_update, no_update
        trig = ctx.triggered_id
        if isinstance(trig, dict) and trig.get("type") == "lineup-quick-edit":
            return int(trig["id"]), "tab-lineups-single"
        return no_update, no_update

    # ==================================================================
    # 3. QUICK XI BATCH BUILDER (+) on /lineups
    # ==================================================================
    @app.callback(
        Output("xi-batch-match", "options"),
        Input("db-refresh-signal", "data"),
        prevent_initial_call=True,
    )
    def refresh_xi_batch_matches(_sig):
        return queries.fetch_matches()

    @app.callback(
        [
            Output("xi-batch-team", "options"),
            Output("xi-batch-team", "value"),
        ],
        Input("xi-batch-match", "value"),
        State("xi-batch-team", "value"),
    )
    def filter_xi_batch_teams(match_id, cur_team):
        if not match_id:
            return [], None
        opts = queries.fetch_match_teams(match_id)
        valid = {o["value"] for o in opts}
        return opts, (cur_team if cur_team in valid else (opts[0]["value"] if opts else None))

    @app.callback(
        [
            Output("xi-batch-row-count", "data"),
            Output("xi-batch-rows-container", "children"),
        ],
        [
            Input("btn-xi-add-row", "n_clicks"),
            Input("btn-xi-fill-11", "n_clicks"),
            Input("btn-xi-remove-row", "n_clicks"),
            Input("xi-batch-match", "value"),
            Input("xi-batch-team", "value"),
            Input("db-refresh-signal", "data"),
        ],
        [
            State("xi-batch-row-count", "data"),
            State({"type": "xib-player", "index": ALL}, "value"),
            State({"type": "xib-order", "index": ALL}, "value"),
            State({"type": "xib-role", "index": ALL}, "value"),
            State({"type": "xib-cap", "index": ALL}, "value"),
            State({"type": "xib-wk", "index": ALL}, "value"),
        ],
    )
    def manage_xi_batch_rows(
        _add, _fill11, _rem, match_id, team_id, _sig, cur_count,
        p_vals, o_vals, r_vals, c_vals, wk_vals,
    ):
        trig = callback_context.triggered[0]["prop_id"].split(".")[0] if callback_context.triggered else ""
        count = int(cur_count or 5)
        existing = []
        if trig in ("btn-xi-add-row", "btn-xi-fill-11", "btn-xi-remove-row"):
            for i in range(len(p_vals or [])):
                existing.append({
                    "player": p_vals[i],
                    "batting_order": o_vals[i] if i < len(o_vals) else i + 1,
                    "player_role": r_vals[i] if i < len(r_vals) else "Top Order",
                    "is_captain": c_vals[i] if i < len(c_vals) else False,
                    "is_wicket_keeper": wk_vals[i] if i < len(wk_vals) else False,
                })
            if trig == "btn-xi-add-row":
                count = min(11, count + 1)
            elif trig == "btn-xi-fill-11":
                count = 11
            elif trig == "btn-xi-remove-row":
                count = max(1, count - 1)

        if not match_id or not team_id:
            return count, html.Div("Select both a Match and a Participating Team above to load eligible players.", className="text-muted small")

        player_opts = queries.fetch_eligible_players_for_match_team(match_id, team_id)
        return count, _render_xi_batch_rows(count, player_opts, existing=existing)

    @app.callback(
        [
            Output("xi-batch-alert", "children"),
            Output("xi-batch-alert", "color"),
            Output("xi-batch-alert", "is_open"),
            Output("db-refresh-signal", "data", allow_duplicate=True),
        ],
        Input("btn-xi-save-batch", "n_clicks"),
        [
            State("xi-batch-match", "value"),
            State("xi-batch-team", "value"),
            State({"type": "xib-player", "index": ALL}, "value"),
            State({"type": "xib-order", "index": ALL}, "value"),
            State({"type": "xib-role", "index": ALL}, "value"),
            State({"type": "xib-cap", "index": ALL}, "value"),
            State({"type": "xib-wk", "index": ALL}, "value"),
            State("db-refresh-signal", "data"),
        ],
        running=[(Output("btn-xi-save-batch", "disabled"), True, False)],
        prevent_initial_call=True,
    )
    def save_xi_batch(_clicks, match_id, team_id, p_vals, o_vals, r_vals, c_vals, wk_vals, sig):
        if not _clicks:
            return no_update, no_update, no_update, no_update
        user = get_current_user()
        if not user or not can_write_form(user.get("role"), "lineups"):
            msg, col, opn = _alert("Permission Denied", "Your role cannot enter match lineups.", "danger")
            return msg, col, opn, no_update
        rows = []
        for i in range(len(p_vals or [])):
            if p_vals[i]:
                rows.append({
                    "player": p_vals[i],
                    "batting_order": o_vals[i] if i < len(o_vals) else i + 1,
                    "player_role": r_vals[i] if i < len(r_vals) else "Top Order",
                    "is_captain": bool(c_vals[i]) if i < len(c_vals) else False,
                    "is_wicket_keeper": bool(wk_vals[i]) if i < len(wk_vals) else False,
                })
        try:
            ids = queries.insert_lineups_batch(match_id, team_id, rows, current_user=user)
            msg, col, opn = _alert(
                "Saved {} Lineup Entries Atomically".format(len(ids)),
                "Lineup IDs: {}. Readiness board updated below.".format(", ".join("#{}".format(i) for i in ids)),
                "success",
            )
            return msg, col, opn, (sig or 0) + 1
        except Exception as exc:
            msg, col, opn = _alert("Batch XI Error", queries.format_db_error(exc), "danger")
            return msg, col, opn, no_update

    # ==================================================================
    # 4. BATCH ADD PLAYERS (+) on /players
    # ==================================================================
    @app.callback(
        [
            Output("player-batch-row-count", "data"),
            Output("player-batch-rows-container", "children"),
        ],
        [
            Input("btn-player-add-row", "n_clicks"),
            Input("btn-player-remove-row", "n_clicks"),
            Input("players-main-tabs", "active_tab"),
        ],
        [
            State("player-batch-row-count", "data"),
            State({"type": "pb-name", "index": ALL}, "value"),
            State({"type": "pb-dob", "index": ALL}, "value"),
            State({"type": "pb-country", "index": ALL}, "value"),
            State({"type": "pb-role", "index": ALL}, "value"),
            State({"type": "pb-bat", "index": ALL}, "value"),
            State({"type": "pb-bowl", "index": ALL}, "value"),
            State({"type": "pb-team", "index": ALL}, "value"),
            State({"type": "pb-jersey", "index": ALL}, "value"),
        ],
    )
    def manage_player_batch_rows(
        _add, _rem, _tab, cur_count,
        names, dobs, countries, roles, bats, bowls, teams, jerseys,
    ):
        trig = callback_context.triggered[0]["prop_id"].split(".")[0] if callback_context.triggered else ""
        count = int(cur_count or 3)
        existing = []
        if trig in ("btn-player-add-row", "btn-player-remove-row"):
            for i in range(len(names or [])):
                existing.append({
                    "full_name": names[i],
                    "date_of_birth": dobs[i] if i < len(dobs) else "",
                    "country": countries[i] if i < len(countries) else "Pakistan",
                    "player_role": roles[i] if i < len(roles) else "Batsman",
                    "batting_style": bats[i] if i < len(bats) else "Right-Handed",
                    "bowling_style": bowls[i] if i < len(bowls) else "N/A",
                    "team": teams[i] if i < len(teams) else None,
                    "jersey_number": jerseys[i] if i < len(jerseys) else None,
                })
            if trig == "btn-player-add-row":
                count = min(15, count + 1)
            elif trig == "btn-player-remove-row":
                count = max(1, count - 1)
        return count, _render_player_batch_rows(count, existing=existing)

    @app.callback(
        [
            Output("player-batch-alert", "children"),
            Output("player-batch-alert", "color"),
            Output("player-batch-alert", "is_open"),
            Output("db-refresh-signal", "data", allow_duplicate=True),
        ],
        Input("btn-player-save-batch", "n_clicks"),
        [
            State({"type": "pb-name", "index": ALL}, "value"),
            State({"type": "pb-dob", "index": ALL}, "value"),
            State({"type": "pb-country", "index": ALL}, "value"),
            State({"type": "pb-role", "index": ALL}, "value"),
            State({"type": "pb-bat", "index": ALL}, "value"),
            State({"type": "pb-bowl", "index": ALL}, "value"),
            State({"type": "pb-team", "index": ALL}, "value"),
            State({"type": "pb-jersey", "index": ALL}, "value"),
            State("db-refresh-signal", "data"),
        ],
        running=[(Output("btn-player-save-batch", "disabled"), True, False)],
        prevent_initial_call=True,
    )
    def save_player_batch(_clicks, names, dobs, countries, roles, bats, bowls, teams, jerseys, sig):
        if not _clicks:
            return no_update, no_update, no_update, no_update
        user = get_current_user()
        if not user or not can_write_form(user.get("role"), "players"):
            msg, col, opn = _alert("Permission Denied", "Your role cannot register players.", "danger")
            return msg, col, opn, no_update
        rows = []
        val_errors = []
        seen_team_jersey = set()
        for i in range(len(names or [])):
            raw_name = names[i] if i < len(names) else ""
            raw_dob = dobs[i] if i < len(dobs) else ""
            raw_country = countries[i] if i < len(countries) else None
            raw_role = roles[i] if i < len(roles) else None
            raw_team = teams[i] if i < len(teams) else None
            raw_jersey = jerseys[i] if i < len(jerseys) else ""
            has_any = any(
                v is not None and str(v).strip() != ""
                for v in (raw_name, raw_dob, raw_team, raw_jersey)
            )
            if not has_any:
                continue

            row_tag = "Row P{}".format(i + 1)
            name_err = validate_person_name(raw_name, "{} Full Name".format(row_tag))
            if name_err:
                val_errors.append(name_err)

            dob_err = validate_date_of_birth(raw_dob, "{} Date of Birth".format(row_tag))
            if dob_err:
                val_errors.append(dob_err)

            if not raw_country or not str(raw_country).strip():
                val_errors.append('"{} Country" is required.'.format(row_tag))

            if not raw_role or not str(raw_role).strip():
                val_errors.append('"{} Player Role" is required.'.format(row_tag))

            jersey_str = str(raw_jersey or "").strip()
            if not jersey_str:
                val_errors.append('"{} Jersey Number" is required.'.format(row_tag))
                parsed_jersey = None
            elif not re.fullmatch(r"\d+", jersey_str):
                val_errors.append(
                    '"{} Jersey Number" must be a whole number using digits only (entered: "{}").'.format(
                        row_tag, jersey_str
                    )
                )
                parsed_jersey = None
            else:
                parsed_jersey = int(jersey_str)
                if parsed_jersey < 1 or parsed_jersey > 99:
                    val_errors.append(
                        '"{} Jersey Number" must be between 1 and 99 (entered: {}).'.format(
                            row_tag, parsed_jersey
                        )
                    )
                elif raw_team not in (None, ""):
                    tj_key = (str(raw_team), parsed_jersey)
                    if tj_key in seen_team_jersey:
                        val_errors.append(
                            '"{} Jersey Number" (#{}) duplicates another row assigned to the same team in this batch.'.format(
                                row_tag, parsed_jersey
                            )
                        )
                    else:
                        seen_team_jersey.add(tj_key)

            rows.append({
                "full_name": raw_name,
                "date_of_birth": raw_dob,
                "country": raw_country,
                "player_role": raw_role,
                "batting_style": bats[i] if i < len(bats) else "Right-Handed",
                "bowling_style": bowls[i] if i < len(bowls) else "N/A",
                "team": raw_team,
                "jersey_number": parsed_jersey,
            })

        if val_errors:
            err_box = html.Div(
                [
                    html.Div(
                        [icon("alert", 16, DANGER),
                         html.Strong("Batch Validation — {} issue{} found".format(
                             len(val_errors), "" if len(val_errors) == 1 else "s"))],
                        className="alert-line",
                    ),
                    html.Ul([html.Li(e) for e in val_errors], className="mb-0 mt-1"),
                ]
            )
            return err_box, "danger", True, no_update

        if not rows:
            msg, col, opn = _alert(
                "No Players Entered",
                "Enter at least one player row (Full Name, Date of Birth, and Jersey Number) before saving.",
                "danger",
            )
            return msg, col, opn, no_update

        try:
            ids = queries.insert_players_batch(rows, current_user=user)
            msg, col, opn = _alert(
                "Registered {} Players Atomically".format(len(ids)),
                "Created Player IDs: {}.".format(", ".join("#{}".format(i) for i in ids)),
                "success",
            )
            return msg, col, opn, (sig or 0) + 1
        except Exception as exc:
            msg, col, opn = _alert("Batch Player Registration Error", queries.format_db_error(exc), "danger")
            return msg, col, opn, no_update

    # ==================================================================
    # 5. SCORECARDS: Refresh Innings & Match dropdowns + Side-Filtered Players (Items 11, 12, 25)
    # ==================================================================
    @app.callback(
        [
            Output("form-scorecards-match", "options"),
            Output("form-batting-scorecard", "options"),
            Output("form-bowling-scorecard", "options"),
        ],
        [
            Input("db-refresh-signal", "data"),
            Input("scorecards-main-tabs", "active_tab"),
        ],
    )
    def refresh_scorecard_dropdowns(_sig, _tab):
        return queries.fetch_matches(), queries.fetch_innings(), queries.fetch_innings()

    @app.callback(
        [
            Output("form-scorecards-batting_team", "options"),
            Output("form-scorecards-batting_team", "value", allow_duplicate=True),
        ],
        Input("form-scorecards-match", "value"),
        State("form-scorecards-batting_team", "value"),
        prevent_initial_call="initial_duplicate",
    )
    def filter_innings_batting_teams(match_id, cur_team):
        opts = queries.fetch_match_teams(match_id) if match_id else []
        valid = {o["value"] for o in opts}
        next_t = no_update if (cur_team in (None, "") or cur_team in valid) else None
        return opts, next_t

    @app.callback(
        [
            Output("form-batting-player", "options"),
            Output("form-batting-player", "value", allow_duplicate=True),
        ],
        [
            Input("form-batting-scorecard", "value"),
            Input("db-refresh-signal", "data"),
        ],
        State("form-batting-player", "value"),
        prevent_initial_call="initial_duplicate",
    )
    def filter_manual_batting_players(innings_id, _sig, cur_player):
        opts = queries.fetch_innings_players(innings_id, side="batting") if innings_id else []
        valid = {o["value"] for o in opts}
        next_p = no_update if (cur_player in (None, "") or cur_player in valid) else None
        return opts, next_p

    @app.callback(
        [
            Output("form-bowling-player", "options"),
            Output("form-bowling-player", "value", allow_duplicate=True),
        ],
        [
            Input("form-bowling-scorecard", "value"),
            Input("db-refresh-signal", "data"),
        ],
        State("form-bowling-player", "value"),
        prevent_initial_call="initial_duplicate",
    )
    def filter_manual_bowling_players(innings_id, _sig, cur_player):
        opts = queries.fetch_innings_players(innings_id, side="bowling") if innings_id else []
        valid = {o["value"] for o in opts}
        next_p = no_update if (cur_player in (None, "") or cur_player in valid) else None
        return opts, next_p

    # ==================================================================
    # 6. PENALTIES: Match -> Teams + Innings + Default Date; Match + Team -> Lineup Players (Items 23, 25, 41)
    # ==================================================================
    @app.callback(
        Output("form-penalties-match", "options"),
        Input("db-refresh-signal", "data"),
        prevent_initial_call=True,
    )
    def refresh_penalty_matches(_sig):
        return queries.fetch_matches()

    @app.callback(
        [
            Output("form-penalties-team", "options"),
            Output("form-penalties-team", "value", allow_duplicate=True),
            Output("form-penalties-player", "options"),
            Output("form-penalties-player", "value", allow_duplicate=True),
            Output("form-penalties-run_penalty_innings", "options"),
            Output("form-penalties-run_penalty_innings", "value", allow_duplicate=True),
            Output("form-penalties-penalty_date", "value", allow_duplicate=True),
        ],
        [
            Input("form-penalties-match", "value"),
            Input("form-penalties-team", "value"),
            Input("db-refresh-signal", "data"),
        ],
        [
            State("form-penalties-player", "value"),
            State("form-penalties-run_penalty_innings", "value"),
            State("form-penalties-penalty_date", "value"),
            State("edit-id-penalties", "data"),
        ],
        prevent_initial_call="initial_duplicate",
    )
    def filter_penalty_context(match_id, team_id, _sig, cur_player, cur_inn, cur_date, edit_id):
        if not match_id:
            return [], None, [], None, [], None, no_update
        team_opts = queries.fetch_match_teams(match_id)
        valid_teams = {o["value"] for o in team_opts}
        eff_team = team_id if team_id in valid_teams else None
        next_team = no_update if (team_id in (None, "") or team_id in valid_teams) else None

        player_opts = queries.fetch_match_lineup_players(match_id, team_id=eff_team)
        valid_players = {o["value"] for o in player_opts}
        next_player = no_update if (cur_player in (None, "") or cur_player in valid_players) else None

        inn_opts = queries.fetch_innings(match_id=match_id)
        valid_inns = {o["value"] for o in inn_opts}
        next_inn = no_update if (cur_inn in (None, "") or cur_inn in valid_inns) else None

        # Pre-fill match date only when creating a new penalty (not overwriting an edited record)
        new_date = no_update
        trig = callback_context.triggered[0]["prop_id"].split(".")[0] if callback_context.triggered else ""
        if trig == "form-penalties-match" and not edit_id:
            mrec = queries.get_record("matches", match_id)
            if mrec and mrec.get("match_date"):
                new_date = mrec["match_date"]
        return team_opts, next_team, player_opts, next_player, inn_opts, next_inn, new_date

    # ==================================================================
    # 7. AWARDS: Season <-> Match -> Approved Teams, Season/Match Players (Items 24 & 25)
    # ==================================================================
    @app.callback(
        [
            Output("form-awards-match", "options"),
            Output("form-awards-match", "value", allow_duplicate=True),
            Output("form-awards-team", "options"),
            Output("form-awards-team", "value", allow_duplicate=True),
            Output("form-awards-player", "options"),
            Output("form-awards-player", "value", allow_duplicate=True),
            Output("form-awards-season", "value", allow_duplicate=True),
            Output("form-awards-award_date", "value", allow_duplicate=True),
        ],
        [
            Input("form-awards-season", "value"),
            Input("form-awards-match", "value"),
            Input("db-refresh-signal", "data"),
        ],
        [
            State("form-awards-team", "value"),
            State("form-awards-player", "value"),
            State("form-awards-award_date", "value"),
            State("edit-id-awards", "data"),
        ],
        prevent_initial_call="initial_duplicate",
    )
    def filter_award_context(season_id, match_id, _sig, cur_team, cur_player, cur_date, edit_id):
        trig = callback_context.triggered[0]["prop_id"].split(".")[0] if callback_context.triggered else ""
        next_season = no_update
        next_date = no_update
        eff_season = season_id
        eff_match = match_id

        # If user selected a Match first, auto-align Season (and pre-fill Award Date if blank in Create mode)
        if trig == "form-awards-match" and match_id:
            mrec = queries.get_record("matches", match_id)
            if mrec:
                if mrec.get("season") and mrec["season"] != season_id:
                    eff_season = mrec["season"]
                    next_season = eff_season
                if not edit_id and not cur_date and mrec.get("match_date"):
                    next_date = mrec["match_date"]

        m_opts = queries.fetch_matches(season_id=eff_season) if eff_season else queries.fetch_matches()
        valid_matches = {o["value"] for o in m_opts}
        if eff_match and eff_match not in valid_matches:
            eff_match = None
            next_match = None
        else:
            next_match = no_update

        if eff_match:
            t_opts = queries.fetch_match_teams(eff_match)
            p_opts = queries.fetch_match_lineup_players(eff_match)
        elif eff_season:
            t_opts = queries.fetch_approved_teams_for_season(eff_season)
            p_opts = queries.fetch_season_players(eff_season)
        else:
            t_opts = queries.fetch_teams()
            p_opts = queries.fetch_players()

        valid_t = {o["value"] for o in t_opts}
        valid_p = {o["value"] for o in p_opts}
        next_t = no_update if (cur_team in (None, "") or cur_team in valid_t) else None
        next_p = no_update if (cur_player in (None, "") or cur_player in valid_p) else None
        return m_opts, next_match, t_opts, next_t, p_opts, next_p, next_season, next_date

    # ==================================================================
    # 8. GLOBAL REFRESH: Keep all remaining top-level dynamic dropdowns synced on db-refresh-signal (Items 25 & 44)
    # ==================================================================
    already_managed = {
        "form-matches-team_1",
        "form-matches-team_2",
        "form-matches-toss_winner",
        "form-matches-winner_team",
        "form-lineups-match",
        "form-lineups-team",
        "form-lineups-player",
        "xi-batch-match",
        "xi-batch-team",
        "form-scorecards-match",
        "form-scorecards-batting_team",
        "form-batting-scorecard",
        "form-batting-player",
        "form-bowling-scorecard",
        "form-bowling-player",
        "form-penalties-match",
        "form-penalties-team",
        "form-penalties-player",
        "form-penalties-run_penalty_innings",
        "form-awards-match",
        "form-awards-team",
        "form-awards-player",
        "live-match-select",
    }
    seen_cids = set()
    for cid, loader in DYNAMIC_DROPDOWNS:
        if cid.startswith("edit-select-") or cid in already_managed or cid in seen_cids:
            continue
        seen_cids.add(cid)

        @app.callback(
            Output(cid, "options"),
            Input("db-refresh-signal", "data"),
            prevent_initial_call=True,
        )
        def _refresh_top_dd(_sig, _fn=loader):
            return _options(_fn)

        _refresh_top_dd.__name__ = "refresh_dd_{}".format(cid.replace("-", "_"))
