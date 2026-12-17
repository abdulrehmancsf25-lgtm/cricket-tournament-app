"""Callbacks for transactional live ball-by-ball cricket scoring, match lifecycle, and Over Batch (+) entry."""

import re

from dash import ALL, Input, Output, State, callback_context, dcc, html, no_update
import dash_bootstrap_components as dbc

from components.icons import DANGER, INFO, SUCCESS, icon
from database import queries
from database.auth import can_write_form, get_current_user
from database.scoring_service import (
    FIELDER_REQUIRED_DISMISSALS,
    complete_innings,
    complete_match,
    convert_innings_scoring_mode,
    get_innings_deliveries,
    get_innings_live_state,
    get_match_scoring_context,
    get_recent_deliveries,
    initialize_innings,
    recalculate_season_standings,
    record_deliveries_batch,
    record_delivery,
    reopen_innings,
    start_match,
    undo_last_delivery,
    update_delivery,
)
from pages.scorecards import DISMISSAL_OPTIONS, EXTRAS_OPTIONS


def _parse_strict_int(value, label, lo=0, hi=None, default=0):
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    text = str(value).strip()
    if not re.fullmatch(r"\d+", text):
        raise ValueError('{} must be a valid whole number using digits only (entered: "{}").'.format(label, text))
    num = int(text)
    if lo is not None and num < lo:
        raise ValueError("{} must be at least {} (entered: {}).".format(label, lo, num))
    if hi is not None and num > hi:
        raise ValueError("{} must not exceed {} (entered: {}).".format(label, hi, num))
    return num


def _alert_box(title, detail, color="info"):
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


def _render_over_batch_rows(row_count, bat_opts, bowl_opts, existing_rows=None, default_striker=None, default_non_striker=None):
    """Build ``row_count`` editable delivery rows for Over-by-Over batch entry (+ Add Ball)."""
    existing_rows = existing_rows or []
    rows_ui = []
    for idx in range(row_count):
        prev = existing_rows[idx] if idx < len(existing_rows) else {}
        s_val = prev.get("batter_id", default_striker if idx == 0 else None)
        ns_val = prev.get("non_striker_id", default_non_striker if idx == 0 else None)
        runs_val = prev.get("runs_off_bat", 0)
        bnd_val = bool(prev.get("is_boundary", runs_val in (4, 6)))
        ext_type_val = prev.get("extras_type", "none")
        ext_runs_val = prev.get("extras_runs", 0)
        dism_val = prev.get("dismissal_type", "none")
        bout_val = prev.get("batter_out_id", None)
        fld_val = prev.get("fielder_id", None)
        comm_val = prev.get("commentary", "")

        rows_ui.append(
            html.Div(
                dbc.Row(
                    [
                        dbc.Col(
                            html.Div(
                                dbc.Badge("Ball #{}".format(idx + 1), color="primary", className="px-2 py-1"),
                                className="pt-2",
                            ),
                            lg=1, md=2, xs=3,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id={"type": "ob-batter", "index": idx},
                                options=bat_opts,
                                value=s_val,
                                placeholder="Striker *",
                                className="form-dropdown",
                            ),
                            lg=2, md=5, xs=9,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id={"type": "ob-non-striker", "index": idx},
                                options=bat_opts,
                                value=ns_val,
                                placeholder="Non-Striker",
                                className="form-dropdown",
                            ),
                            lg=2, md=5, xs=6,
                        ),
                        dbc.Col(
                            dbc.Input(
                                id={"type": "ob-runs", "index": idx},
                                type="text",
                                inputMode="numeric",
                                pattern="[0-9]*",
                                value="0" if runs_val in (None, "") else str(runs_val),
                                placeholder="Runs",
                                class_name="input-control integer-only-input",
                            ),
                            lg=1, md=2, xs=4,
                        ),
                        dbc.Col(
                            dbc.Switch(
                                id={"type": "ob-boundary", "index": idx},
                                label="4/6",
                                value=bnd_val,
                                className="mt-2 small",
                            ),
                            lg=1, md=2, xs=4,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id={"type": "ob-extras-type", "index": idx},
                                options=EXTRAS_OPTIONS,
                                value=ext_type_val,
                                clearable=False,
                                className="form-dropdown",
                            ),
                            lg=2, md=4, xs=6,
                        ),
                        dbc.Col(
                            dbc.Input(
                                id={"type": "ob-extras-runs", "index": idx},
                                type="text",
                                inputMode="numeric",
                                pattern="[0-9]*",
                                value="0" if ext_runs_val in (None, "") else str(ext_runs_val),
                                placeholder="Ext",
                                class_name="input-control integer-only-input",
                            ),
                            lg=1, md=2, xs=4,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id={"type": "ob-dismissal", "index": idx},
                                options=DISMISSAL_OPTIONS,
                                value=dism_val,
                                clearable=False,
                                className="form-dropdown",
                            ),
                            lg=2, md=4, xs=6,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id={"type": "ob-batter-out", "index": idx},
                                options=bat_opts,
                                value=bout_val,
                                placeholder="Batter Out (default Striker)",
                                className="form-dropdown mt-1",
                            ),
                            lg=3, md=4, xs=6,
                        ),
                        dbc.Col(
                            dcc.Dropdown(
                                id={"type": "ob-fielder", "index": idx},
                                options=bowl_opts,
                                value=fld_val,
                                placeholder="Fielder (if applicable)",
                                className="form-dropdown mt-1",
                            ),
                            lg=3, md=4, xs=6,
                        ),
                        dbc.Col(
                            dbc.Input(
                                id={"type": "ob-commentary", "index": idx},
                                type="text",
                                value=comm_val,
                                placeholder="Optional ball commentary...",
                                class_name="input-control mt-1",
                                size="sm",
                            ),
                            lg=6, md=12,
                        ),
                    ],
                    class_name="g-2 align-items-center",
                ),
                className="p-2 mb-2 rounded border bg-white",
            )
        )
    return html.Div(rows_ui)


def register_scoring_callbacks(app):
    """Register live ball-by-ball scoring, match lifecycle, undo, over batch (+), and standings callbacks."""

    # 0. Keep live-match-select options synced with DB writes
    @app.callback(
        Output("live-match-select", "options"),
        Input("db-refresh-signal", "data"),
        prevent_initial_call=True,
    )
    def refresh_live_matches(_sig):
        return queries.fetch_matches()

    # 1. Load match scoring context (innings list, toss controls, lineup readiness banner)
    @app.callback(
        [
            Output("live-innings-select", "options"),
            Output("live-innings-select", "value"),
            Output("live-match-banner", "children"),
            Output("live-toss-winner", "options"),
            Output("live-toss-winner", "value"),
            Output("live-toss-decision", "value"),
        ],
        [
            Input("live-match-select", "value"),
            Input("db-refresh-signal", "data"),
            Input("live-score-tick", "data"),
        ],
        State("live-innings-select", "value"),
    )
    def load_match_context(match_id, _sig, _tick, current_innings_id):
        if not match_id:
            return (
                [],
                None,
                html.Div(
                    "Select a match above to view lineup readiness, record toss / start match, initialize innings, and score live.",
                    className="text-muted small",
                ),
                [],
                None,
                None,
            )
        try:
            ctx = get_match_scoring_context(match_id)
        except Exception as exc:
            return [], None, dbc.Alert(queries.format_db_error(exc), color="danger", className="mb-0 py-2"), [], None, None

        if not ctx:
            return [], None, html.Div("Match not found.", className="text-muted small"), [], None, None

        m = ctx["match"]
        overs_txt = "{} overs/inn".format(m["effective_overs"]) if m["effective_overs"] else "Unlimited (Test)"
        home_xi = ctx["home_xi_count"]
        away_xi = ctx["away_xi_count"]

        toss_str = "Toss pending"
        if m.get("toss_winner_team_id") and m.get("toss_decision"):
            tw_name = m["home_team"] if m["toss_winner_team_id"] == m["home_team_id"] else m["away_team"]
            toss_str = "Toss: {} chose to {}".format(tw_name, "bat" if m["toss_decision"] == "bat" else "bowl/field")

        status_col = "success" if m["status"] == "live" else ("secondary" if m["status"] == "completed" else "primary")
        banner = html.Div(
            [
                html.Div(
                    [
                        html.Strong("{} vs {}".format(m["home_team"], m["away_team"]), className="me-2"),
                        dbc.Badge(m["status"].upper(), color=status_col, className="me-2"),
                        dbc.Badge("{}: {}/11 XI".format(m["home_team"], home_xi), color="success" if home_xi == 11 else "warning", className="me-1"),
                        dbc.Badge("{}: {}/11 XI".format(m["away_team"], away_xi), color="success" if away_xi == 11 else "warning", className="me-2"),
                    ],
                    className="d-flex flex-wrap align-items-center gap-1 mb-1",
                ),
                html.Div(
                    "{} ({}) · {} · {}".format(m["tournament_name"], m["tournament_format"], overs_txt, toss_str),
                    className="text-muted small",
                ),
                html.Div(
                    "No innings initialized yet — use 'Start Match & Init 1st Innings' or 'Initialize Next Innings' below.",
                    className="text-warning small fw-semibold mt-1",
                ) if not ctx["innings"] else None,
            ],
            className="p-2 px-3 rounded border bg-white",
        )

        inn_opts = [
            {
                "label": "Inn {} ({}): {} — {}/{} ({} ov) [{}]".format(
                    inn["innings_number"],
                    "Super Over" if inn["is_super_over"] else "Reg",
                    inn["batting_team"],
                    inn["total_runs"],
                    inn["wickets_lost"],
                    inn["overs_display"],
                    inn["status"],
                ),
                "value": inn["innings_id"],
            }
            for inn in ctx["innings"]
        ]
        valid_inn_ids = {o["value"] for o in inn_opts}
        if current_innings_id in valid_inn_ids:
            chosen_inn = current_innings_id
        else:
            # Prefer an active / not_started innings if one exists
            active_inn = next((i["innings_id"] for i in ctx["innings"] if i["status"] in ("in_progress", "not_started")), None)
            chosen_inn = active_inn or (inn_opts[-1]["value"] if inn_opts else None)

        team_opts = [
            {"label": "{} (Home)".format(m["home_team"]), "value": m["home_team_id"]},
            {"label": "{} (Away)".format(m["away_team"]), "value": m["away_team_id"]},
        ]
        return inn_opts, chosen_inn, banner, team_opts, m.get("toss_winner_team_id"), m.get("toss_decision")

    # 1b. Item 04: Disable & clear live-toss-decision whenever live-toss-winner is blank
    @app.callback(
        [
            Output("live-toss-decision", "disabled"),
            Output("live-toss-decision", "value", allow_duplicate=True),
        ],
        Input("live-toss-winner", "value"),
        State("live-toss-decision", "value"),
        prevent_initial_call=True,
    )
    def toggle_live_toss_decision(toss_winner, cur_dec):
        if toss_winner in (None, ""):
            return True, None
        return False, cur_dec

    # 2. Populate batter / non-striker / bowler / fielder / batter-out dropdowns, scoreboard, strike rotation, Over Batch & Edit Delivery UI
    @app.callback(
        [
            Output("live-batter", "options"),
            Output("live-batter", "value"),
            Output("live-non-striker", "options"),
            Output("live-non-striker", "value"),
            Output("live-bowler", "options"),
            Output("live-bowler", "value"),
            Output("live-fielder", "options"),
            Output("live-batter-out", "options"),
            Output("over-batch-bowler", "options"),
            Output("over-batch-bowler", "value"),
            Output("edit-delivery-select", "options"),
            Output("edit-ball-batter", "options"),
            Output("edit-ball-non-striker", "options"),
            Output("edit-ball-bowler", "options"),
            Output("edit-ball-batter-out", "options"),
            Output("edit-ball-fielder", "options"),
            Output("live-score-summary", "children"),
            Output("live-recent-balls", "children"),
        ],
        [
            Input("live-innings-select", "value"),
            Input("live-score-tick", "data"),
        ],
        [
            State("live-match-select", "value"),
            State("live-bowler", "value"),
        ],
    )
    def load_innings_state(innings_id, _tick, match_id, current_bowler):
        empty = (
            [], None, [], None, [], None, [], [], [], None,
            [], [], [], [], [], [],
            html.Div("Select an innings (or start match / initialize innings above) to score live.", className="text-muted small"),
            html.Div(),
        )
        if not innings_id or not match_id:
            return empty

        try:
            ctx = get_match_scoring_context(match_id)
            recent = get_recent_deliveries(innings_id, limit=18)
            all_delivs = get_innings_deliveries(innings_id)
            live_st = get_innings_live_state(innings_id)
        except Exception as exc:
            return (
                [], None, [], None, [], None, [], [], [], None,
                [], [], [], [], [], [],
                dbc.Alert(queries.format_db_error(exc), color="danger", className="mb-0 py-2"),
                html.Div(),
            )

        inn = next((i for i in ctx["innings"] if i["innings_id"] == int(innings_id)), None)
        if not inn:
            return empty

        dismissed = live_st.get("dismissed_ids", set())
        bowler_balls = live_st.get("bowler_legal_balls", {})
        last_over_bowler = live_st.get("last_over_bowler")

        # Exclude dismissed batters from Striker / Non-Striker (Item 37)
        bat_opts = []
        all_bat_opts = []
        for l in ctx["lineups"]:
            if l["team_id"] == inn["batting_team_id"]:
                lbl = "{} (#{})".format(l["full_name"], l["batting_order"] or "-")
                if l.get("is_captain"):
                    lbl += " [C]"
                if l.get("is_wicket_keeper"):
                    lbl += " [WK]"
                all_bat_opts.append({"label": lbl, "value": l["player_id"]})
                if l["player_id"] not in dismissed:
                    bat_opts.append({"label": lbl, "value": l["player_id"]})

        bowl_opts = []
        for l in ctx["lineups"]:
            if l["team_id"] == inn["bowling_team_id"]:
                bb = bowler_balls.get(l["player_id"], 0)
                ov_str = "{}.{}".format(bb // 6, bb % 6)
                lbl = "{} ({} ov)".format(l["full_name"], ov_str)
                if last_over_bowler == l["player_id"] and live_st.get("next_ball", 1) == 1:
                    lbl += " [Prev Over]"
                bowl_opts.append({"label": lbl, "value": l["player_id"]})

        # Suggested striker / non-striker from strike rotation
        sug_s = live_st.get("suggested_striker")
        sug_ns = live_st.get("suggested_non_striker")
        valid_bat_ids = {o["value"] for o in bat_opts}
        if sug_s not in valid_bat_ids:
            sug_s = bat_opts[0]["value"] if bat_opts else None
        if sug_ns not in valid_bat_ids or sug_ns == sug_s:
            sug_ns = next((o["value"] for o in bat_opts if o["value"] != sug_s), None)

        # Suggested bowler: keep current over bowler mid-over, else clear at over boundary
        cur_ov_bowler = live_st.get("current_over_bowler")
        valid_bowl_ids = {o["value"] for o in bowl_opts}
        if cur_ov_bowler in valid_bowl_ids:
            sug_bowler = cur_ov_bowler
        elif current_bowler in valid_bowl_ids and current_bowler != last_over_bowler:
            sug_bowler = current_bowler
        else:
            sug_bowler = next((o["value"] for o in bowl_opts if o["value"] != last_over_bowler), None) or (bowl_opts[0]["value"] if bowl_opts else None)

        balls = int(inn["balls_played"] or 0)
        runs = int(inn["total_runs"] or 0)
        crr = "{:.2f}".format((runs / (balls / 6.0))) if balls > 0 else "0.00"
        limit_txt = " / {}".format(inn["max_overs"]) if inn["max_overs"] else ""

        sc_mode = (inn.get("scoring_mode") or "live").upper()
        badges = [
            dbc.Badge("Next: Over {}.{}".format(live_st.get("next_over", 1) - 1, live_st.get("next_ball", 1)), color="primary", className="me-2"),
            dbc.Badge("Status: {}".format(inn["status"].replace("_", " ").title()),
                      color="success" if inn["status"] in ("in_progress", "not_started") else "secondary", className="me-2"),
            dbc.Badge("Mode: {}".format(sc_mode), color="info" if sc_mode == "LIVE" else "warning", className="me-2"),
        ]
        if live_st.get("is_free_hit_next"):
            badges.append(dbc.Badge("FREE HIT NEXT BALL", color="danger", className="me-2"))
        if live_st.get("target_runs") is not None:
            need = max(0, live_st["target_runs"] - runs)
            badges.append(dbc.Badge("Target: {} (Need {})".format(live_st["target_runs"], need), color="info", className="me-2"))

        summary = html.Div(
            [
                html.Div(
                    "{}: {}/{} ({}{} ov)".format(
                        inn["batting_team"], runs, inn["wickets_lost"], inn["overs_display"], limit_txt
                    ),
                    className="fs-4 fw-bold text-primary",
                ),
                html.Div(
                    "Extras: {} · Run Rate: {} · Dismissed: {}".format(
                        inn["extras"], crr, len(dismissed)
                    ),
                    className="small text-muted mb-2",
                ),
                html.Div(badges, className="d-flex flex-wrap gap-1"),
            ],
            className="p-3 bg-light rounded border",
        )

        if not recent:
            balls_view = html.Div("No deliveries recorded in this innings yet.", className="text-muted small")
        else:
            rows = []
            for d in recent:
                desc = "{} off bat".format(d["runs_off_bat"])
                if d.get("is_boundary"):
                    desc += " [BOUNDARY]"
                if d["extras_type"] != "none":
                    desc += " + {} ({})".format(d["extras_runs"], d["extras_type"])
                if d.get("secondary_extras_type") and d["secondary_extras_type"] != "none":
                    desc += " + {} ({})".format(d["secondary_extras_runs"], d["secondary_extras_type"])
                if d.get("is_free_hit"):
                    desc += " [FREE HIT]"
                if d["dismissal_type"]:
                    desc += " · WICKET ({} — {}{})".format(
                        d["dismissal_type"],
                        d["batter_out"] or d["batter"],
                        " by {}".format(d["fielder"]) if d["fielder"] else "",
                    )
                if d.get("commentary"):
                    desc += ' — "{}"'.format(d["commentary"])
                rows.append(
                    html.Li(
                        "#{}: Ov {}.{} — {} to {}: {}".format(
                            d["delivery_number"],
                            d["over_number"] - 1,
                            d["ball_number"],
                            d["bowler"],
                            d["batter"],
                            desc,
                        ),
                        className="small mb-1",
                    )
                )
            balls_view = html.Ul(rows, className="mb-0 ps-3")

        edit_deliv_opts = [
            {
                "label": "#{}: Ov {}.{} — {} to {} ({} runs{}{})".format(
                    d["delivery_number"],
                    d["over_number"] - 1,
                    d["ball_number"],
                    d["bowler"],
                    d["batter"],
                    d["runs_off_bat"],
                    ", {} {}".format(d["extras_runs"], d["extras_type"]) if d["extras_type"] != "none" else "",
                    ", WKT: {}".format(d["dismissal_type"]) if d.get("dismissal_type") else "",
                ),
                "value": d["delivery_id"],
            }
            for d in all_delivs
        ]

        return (
            bat_opts, sug_s,
            bat_opts, sug_ns,
            bowl_opts, sug_bowler,
            bowl_opts,
            bat_opts,
            bowl_opts, sug_bowler,
            edit_deliv_opts,
            all_bat_opts,
            all_bat_opts,
            bowl_opts,
            all_bat_opts,
            bowl_opts,
            summary, balls_view,
        )

    # 2a. Load selected earlier delivery into Edit Earlier Delivery controls (Item 28)
    @app.callback(
        [
            Output("edit-ball-batter", "value"),
            Output("edit-ball-non-striker", "value"),
            Output("edit-ball-bowler", "value"),
            Output("edit-ball-runs", "value"),
            Output("edit-ball-boundary", "value"),
            Output("edit-ball-extras-type", "value"),
            Output("edit-ball-extras-runs", "value"),
            Output("edit-ball-sec-extras-type", "value"),
            Output("edit-ball-sec-extras-runs", "value"),
            Output("edit-ball-dismissal", "value"),
            Output("edit-ball-batter-out", "value"),
            Output("edit-ball-fielder", "value"),
            Output("edit-ball-commentary", "value"),
        ],
        Input("edit-delivery-select", "value"),
        State("live-innings-select", "value"),
        prevent_initial_call=True,
    )
    def load_selected_delivery_for_edit(delivery_id, innings_id):
        if not delivery_id or not innings_id:
            return None, None, None, "0", False, "none", "0", "none", "0", "none", None, None, ""
        delivs = get_innings_deliveries(innings_id)
        d = next((x for x in delivs if x["delivery_id"] == int(delivery_id)), None)
        if not d:
            return [no_update] * 13
        dism = d.get("dismissal_type") or "none"
        if dism == "caught" and d.get("fielder_id") and d.get("fielder_id") == d.get("bowler_id"):
            dism = "caught_and_bowled"
        return (
            d.get("batter_id"),
            d.get("non_striker_id"),
            d.get("bowler_id"),
            str(int(d.get("runs_off_bat") or 0)),
            bool(d.get("is_boundary")),
            d.get("extras_type") or "none",
            str(int(d.get("extras_runs") or 0)),
            d.get("secondary_extras_type") or "none",
            str(int(d.get("secondary_extras_runs") or 0)),
            dism,
            d.get("batter_out_id"),
            d.get("fielder_id"),
            d.get("commentary") or "",
        )

    # 2b. Auto-check Boundary switch when Runs Off Bat is 4 or 6 (still user-overridable for all-run 4!)
    @app.callback(
        Output("live-is-boundary", "value"),
        Input("live-runs-bat", "value"),
        prevent_initial_call=True,
    )
    def auto_boundary_flag(runs):
        return str(runs).strip() in ("4", "6")

    # 2c. Manage Over Batch (+) row count and render rows while preserving existing entries!
    @app.callback(
        [
            Output("over-batch-row-count", "data"),
            Output("over-batch-rows-container", "children"),
        ],
        [
            Input("btn-over-add-ball", "n_clicks"),
            Input("btn-over-remove-ball", "n_clicks"),
            Input("live-innings-select", "value"),
            Input("live-score-tick", "data"),
        ],
        [
            State("over-batch-row-count", "data"),
            State("live-batter", "options"),
            State("live-bowler", "options"),
            State("live-batter", "value"),
            State("live-non-striker", "value"),
            State({"type": "ob-batter", "index": ALL}, "value"),
            State({"type": "ob-non-striker", "index": ALL}, "value"),
            State({"type": "ob-runs", "index": ALL}, "value"),
            State({"type": "ob-boundary", "index": ALL}, "value"),
            State({"type": "ob-extras-type", "index": ALL}, "value"),
            State({"type": "ob-extras-runs", "index": ALL}, "value"),
            State({"type": "ob-dismissal", "index": ALL}, "value"),
            State({"type": "ob-batter-out", "index": ALL}, "value"),
            State({"type": "ob-fielder", "index": ALL}, "value"),
            State({"type": "ob-commentary", "index": ALL}, "value"),
        ],
    )
    def manage_over_batch_rows(
        _add, _rem, innings_id, _tick, cur_count,
        bat_opts, bowl_opts, def_s, def_ns,
        b_vals, ns_vals, r_vals, bnd_vals, et_vals, er_vals, d_vals, bout_vals, f_vals, c_vals,
    ):
        trig = callback_context.triggered[0]["prop_id"].split(".")[0] if callback_context.triggered else ""
        count = int(cur_count or 6)
        existing = []

        if trig in ("btn-over-add-ball", "btn-over-remove-ball"):
            n_prev = len(b_vals or [])
            for i in range(n_prev):
                rv = r_vals[i] if i < len(r_vals) else 0
                existing.append({
                    "batter_id": b_vals[i],
                    "non_striker_id": ns_vals[i] if i < len(ns_vals) else None,
                    "runs_off_bat": rv,
                    "is_boundary": bool(bnd_vals[i]) if i < len(bnd_vals) else (rv in (4, 6)),
                    "extras_type": et_vals[i] if i < len(et_vals) else "none",
                    "extras_runs": er_vals[i] if i < len(er_vals) else 0,
                    "dismissal_type": d_vals[i] if i < len(d_vals) else "none",
                    "batter_out_id": bout_vals[i] if i < len(bout_vals) else None,
                    "fielder_id": f_vals[i] if i < len(f_vals) else None,
                    "commentary": c_vals[i] if i < len(c_vals) else "",
                })
            if trig == "btn-over-add-ball":
                count = min(15, count + 1)
            elif trig == "btn-over-remove-ball":
                count = max(1, count - 1)
        elif trig in ("live-innings-select", "live-score-tick"):
            count = 6
            existing = []

        if not innings_id:
            return count, html.Div("Select a match and innings above to enter an over.", className="text-muted small")

        return count, _render_over_batch_rows(
            count, bat_opts or [], bowl_opts or [],
            existing_rows=existing, default_striker=def_s, default_non_striker=def_ns,
        )

    # 3. All Transactional Scoring & Match Lifecycle Actions
    @app.callback(
        [
            Output("live-scoring-alert", "children"),
            Output("live-scoring-alert", "color"),
            Output("live-scoring-alert", "is_open"),
            Output("live-score-tick", "data"),
            Output("db-refresh-signal", "data", allow_duplicate=True),
            Output("live-runs-bat", "value"),
            Output("live-extras-type", "value"),
            Output("live-extras-runs", "value"),
            Output("live-sec-extras-type", "value"),
            Output("live-sec-extras-runs", "value"),
            Output("live-dismissal-type", "value"),
            Output("live-batter-out", "value"),
            Output("live-fielder", "value"),
            Output("live-commentary", "value"),
        ],
        [
            Input("btn-record-delivery", "n_clicks"),
            Input("btn-save-over-batch", "n_clicks"),
            Input("btn-update-delivery", "n_clicks"),
            Input("btn-undo-delivery", "n_clicks"),
            Input("btn-complete-innings", "n_clicks"),
            Input("btn-declare-innings", "n_clicks"),
            Input("btn-convert-live-mode", "n_clicks"),
            Input("btn-recalc-standings", "n_clicks"),
            Input("btn-start-match", "n_clicks"),
            Input("btn-init-next-innings", "n_clicks"),
            Input("btn-init-super-over", "n_clicks"),
            Input("btn-reopen-innings", "n_clicks"),
            Input("btn-complete-match", "n_clicks"),
        ],
        [
            State("live-match-select", "value"),
            State("live-innings-select", "value"),
            State("live-batter", "value"),
            State("live-non-striker", "value"),
            State("live-bowler", "value"),
            State("live-runs-bat", "value"),
            State("live-is-boundary", "value"),
            State("live-extras-type", "value"),
            State("live-extras-runs", "value"),
            State("live-sec-extras-type", "value"),
            State("live-sec-extras-runs", "value"),
            State("live-dismissal-type", "value"),
            State("live-batter-out", "value"),
            State("live-fielder", "value"),
            State("live-commentary", "value"),
            State("live-toss-winner", "value"),
            State("live-toss-decision", "value"),
            State("live-allow-reduced-xi", "value"),
            State("live-follow-on", "value"),
            State("live-match-result-type", "value"),
            State("over-batch-bowler", "value"),
            State({"type": "ob-batter", "index": ALL}, "value"),
            State({"type": "ob-non-striker", "index": ALL}, "value"),
            State({"type": "ob-runs", "index": ALL}, "value"),
            State({"type": "ob-boundary", "index": ALL}, "value"),
            State({"type": "ob-extras-type", "index": ALL}, "value"),
            State({"type": "ob-extras-runs", "index": ALL}, "value"),
            State({"type": "ob-dismissal", "index": ALL}, "value"),
            State({"type": "ob-batter-out", "index": ALL}, "value"),
            State({"type": "ob-fielder", "index": ALL}, "value"),
            State({"type": "ob-commentary", "index": ALL}, "value"),
            State("edit-delivery-select", "value"),
            State("edit-ball-batter", "value"),
            State("edit-ball-non-striker", "value"),
            State("edit-ball-bowler", "value"),
            State("edit-ball-runs", "value"),
            State("edit-ball-boundary", "value"),
            State("edit-ball-extras-type", "value"),
            State("edit-ball-extras-runs", "value"),
            State("edit-ball-sec-extras-type", "value"),
            State("edit-ball-sec-extras-runs", "value"),
            State("edit-ball-dismissal", "value"),
            State("edit-ball-batter-out", "value"),
            State("edit-ball-fielder", "value"),
            State("edit-ball-commentary", "value"),
            State("live-score-tick", "data"),
            State("db-refresh-signal", "data"),
        ],
        running=[
            (Output("btn-record-delivery", "disabled"), True, False),
            (Output("btn-save-over-batch", "disabled"), True, False),
            (Output("btn-update-delivery", "disabled"), True, False),
            (Output("btn-start-match", "disabled"), True, False),
            (Output("btn-complete-match", "disabled"), True, False),
        ],
        prevent_initial_call=True,
    )
    def handle_scoring_action(
        _rec, _save_over, _upd_deliv, _undo, _comp, _decl, _conv_live, _recalc,
        _start_m, _init_next, _init_so, _reopen, _comp_m,
        match_id, innings_id, batter_id, non_striker_id, bowler_id,
        runs_bat, is_boundary, extras_type, extras_runs, sec_ext_type, sec_ext_runs,
        dismissal_type, batter_out_id, fielder_id, commentary,
        toss_winner, toss_decision, allow_reduced_xi, follow_on, match_result_type,
        ob_bowler, ob_batters, ob_ns, ob_runs, ob_bnd, ob_et, ob_er, ob_dism, ob_bout, ob_fld, ob_comm,
        ed_deliv_id, ed_batter, ed_ns, ed_bowler, ed_runs, ed_bnd, ed_et, ed_er, ed_set, ed_ser, ed_dism, ed_bout, ed_fld, ed_comm,
        tick, db_sig,
    ):
        no_reset = [no_update] * 9
        reset_ball_inputs = ["0", "none", "0", "none", "0", "none", None, None, ""]

        if not callback_context.triggered:
            return [no_update] * 14
        trig_entry = callback_context.triggered[0]
        if not trig_entry.get("value"):
            return [no_update] * 14

        user = get_current_user()
        if not user or not can_write_form(user.get("role"), "scorecards"):
            msg, col, opn = _alert_box("Permission Denied", "Your role cannot perform match scoring or lifecycle actions.", "danger")
            return [msg, col, opn, no_update, no_update] + no_reset

        trig = callback_context.triggered[0]["prop_id"].split(".")[0]
        next_tick = (tick or 0) + 1
        next_sig = (db_sig or 0) + 1

        try:
            # --- Start Match & Init 1st Innings (Items 05, 08, 26) ---
            if trig == "btn-start-match":
                if not match_id:
                    raise ValueError("Select a Match above first.")
                res = start_match(
                    match_id=match_id,
                    toss_winner_team_id=toss_winner,
                    toss_decision=toss_decision,
                    current_user=user,
                    allow_reduced_xi=bool(allow_reduced_xi),
                )
                msg, col, opn = _alert_box(
                    "Match #{} Started (Live)".format(res["match_id"]),
                    "Toss recorded and 1st Innings (ID #{}) initialized for live ball-by-ball scoring.".format(res["innings_id"]),
                    "success",
                )
                return [msg, col, opn, next_tick, next_sig] + no_reset

            # --- Initialize Next Regulation Innings (Items 08, 26, 40) ---
            if trig == "btn-init-next-innings":
                if not match_id:
                    raise ValueError("Select a Match above first.")
                res = initialize_innings(
                    match_id=match_id,
                    is_super_over=False,
                    follow_on=bool(follow_on),
                    current_user=user,
                )
                msg, col, opn = _alert_box(
                    "Innings #{} Initialized (ID #{})".format(res["innings_number"], res["innings_id"]),
                    "Ready for live scoring with status 'Not Started'.",
                    "success",
                )
                return [msg, col, opn, next_tick, next_sig] + no_reset

            # --- Declare Innings (Test Cricket, Item 40) ---
            if trig == "btn-declare-innings":
                if not innings_id:
                    raise ValueError("Choose a Test innings to declare.")
                complete_innings(innings_id, status="declared", current_user=user)
                msg, col, opn = _alert_box(
                    "Innings #{} Declared".format(innings_id),
                    "Innings closed as Declared. You may now initialize the next Test innings.",
                    "info",
                )
                return [msg, col, opn, next_tick, next_sig] + no_reset

            # --- Audited Manual -> Live Mode Conversion (Item 29) ---
            if trig == "btn-convert-live-mode":
                if not innings_id:
                    raise ValueError("Select an Innings first.")
                convert_innings_scoring_mode(
                    innings_id,
                    "live",
                    current_user=user,
                    reason="Official converted manual summary innings to live ball-by-ball mode",
                )
                msg, col, opn = _alert_box(
                    "Innings #{} Converted to Live Mode".format(innings_id),
                    "Scoring mode updated to 'live' and logged in AuditLog.",
                    "info",
                )
                return [msg, col, opn, next_tick, next_sig] + no_reset

            # --- Edit Earlier Delivery & Full Reconciliation (Item 28) ---
            if trig == "btn-update-delivery":
                if not ed_deliv_id:
                    raise ValueError("Select a delivery to edit under 'Edit Earlier Delivery'.")
                if not ed_batter or not ed_bowler:
                    raise ValueError("Striker and Bowler are required when editing a delivery.")
                if ed_dism in FIELDER_REQUIRED_DISMISSALS and not ed_fld:
                    raise ValueError("Select a fielder for '{}' dismissals.".format(ed_dism))
                res = update_delivery(
                    delivery_id=ed_deliv_id,
                    batter_id=ed_batter,
                    bowler_id=ed_bowler,
                    runs_off_bat=_parse_strict_int(ed_runs, "Runs Off Bat", lo=0, hi=7, default=0),
                    extras_type=ed_et or "none",
                    extras_runs=_parse_strict_int(ed_er, "Extras Runs", lo=0, hi=10, default=0),
                    secondary_extras_type=ed_set or "none",
                    secondary_extras_runs=_parse_strict_int(ed_ser, "2nd Extras Runs", lo=0, hi=6, default=0),
                    non_striker_id=ed_ns,
                    is_boundary=bool(ed_bnd),
                    dismissal_type=ed_dism,
                    batter_out_id=ed_bout,
                    fielder_id=ed_fld,
                    commentary=ed_comm,
                    current_user=user,
                )
                msg, col, opn = _alert_box(
                    "Delivery #{} Updated (Over {})".format(res["delivery_number"], res["over_ball"]),
                    "Chronological over sequence, free-hit chain, Scorecard, InningsPlayerStats, and PlayerAppearances reconciled.",
                    "success",
                )
                return [msg, col, opn, next_tick, next_sig] + no_reset

            # --- Initialize Super Over (Item 40) ---
            if trig == "btn-init-super-over":
                if not match_id:
                    raise ValueError("Select a Match above first.")
                res = initialize_innings(match_id=match_id, is_super_over=True, current_user=user)
                msg, col, opn = _alert_box(
                    "Super Over Innings #{} Initialized (ID #{})".format(res["innings_number"], res["innings_id"]),
                    "1-over, max-2-wickets Super Over is ready for live scoring.",
                    "success",
                )
                return [msg, col, opn, next_tick, next_sig] + no_reset

            # --- Reopen Completed Innings (Item 09) ---
            if trig == "btn-reopen-innings":
                if not innings_id:
                    raise ValueError("Select an Innings to reopen.")
                new_st = reopen_innings(innings_id, current_user=user)
                msg, col, opn = _alert_box(
                    "Innings #{} Reopened".format(innings_id),
                    "Innings status restored to '{}' so live scoring can proceed.".format(new_st),
                    "info",
                )
                return [msg, col, opn, next_tick, next_sig] + no_reset

            # --- Complete Match & Recalculate Standings (Items 17, 26, 33) ---
            if trig == "btn-complete-match":
                if not match_id:
                    raise ValueError("Select a Match above first.")
                res = complete_match(match_id=match_id, result_type=match_result_type or "auto", current_user=user)
                msg, col, opn = _alert_box(
                    "Match #{} Finalized ({})".format(res["match_id"], res["status"].title()),
                    "{} — Season standings and NRR recalculated automatically.".format(
                        res.get("result_summary") or res["result_type"]
                    ),
                    "success",
                )
                return [msg, col, opn, next_tick, next_sig] + no_reset

            # --- Record Single Delivery ---
            if trig == "btn-record-delivery":
                if not innings_id or not batter_id or not bowler_id:
                    raise ValueError("Please select an Innings, Striker, and Bowler before recording a delivery.")
                if dismissal_type in FIELDER_REQUIRED_DISMISSALS and not fielder_id:
                    raise ValueError("Select a fielder for '{}' dismissals.".format(dismissal_type))

                res = record_delivery(
                    innings_id=innings_id,
                    batter_id=batter_id,
                    bowler_id=bowler_id,
                    runs_off_bat=_parse_strict_int(runs_bat, "Runs Off Bat", lo=0, hi=7, default=0),
                    extras_type=extras_type or "none",
                    extras_runs=_parse_strict_int(extras_runs, "Extras Runs", lo=0, hi=10, default=0),
                    secondary_extras_type=sec_ext_type or "none",
                    secondary_extras_runs=_parse_strict_int(sec_ext_runs, "2nd Extras Runs", lo=0, hi=6, default=0),
                    non_striker_id=non_striker_id,
                    is_boundary=bool(is_boundary),
                    dismissal_type=dismissal_type,
                    batter_out_id=batter_out_id,
                    fielder_id=fielder_id,
                    commentary=commentary,
                    current_user=user,
                )
                extra_note = " · Innings auto-completed: {}".format(res["auto_completed_reason"]) if res.get("auto_completed_reason") else ""
                msg, col, opn = _alert_box(
                    "Delivery #{} Recorded (Over {})".format(res["delivery_number"], res["over_ball"]),
                    "Scorecard, InningsPlayerStats, and PlayerAppearances reconciled atomically.{}".format(extra_note),
                    "success",
                )
                return [msg, col, opn, next_tick, next_sig] + reset_ball_inputs

            # --- Record Full Over Batch (+ Add Ball) ---
            if trig == "btn-save-over-batch":
                if not innings_id:
                    raise ValueError("Select an Innings first.")
                if not ob_bowler:
                    raise ValueError("Select the Over Bowler before saving the over.")
                balls_payload = []
                n_rows = len(ob_batters or [])
                for i in range(n_rows):
                    b_id = ob_batters[i]
                    if not b_id:
                        continue
                    r_val = _parse_strict_int(ob_runs[i] if i < len(ob_runs) else 0, "Ball #{} Runs Off Bat".format(i + 1), lo=0, hi=7, default=0)
                    e_val = _parse_strict_int(ob_er[i] if i < len(ob_er) else 0, "Ball #{} Extras Runs".format(i + 1), lo=0, hi=10, default=0)
                    bnd_flag = bool(ob_bnd[i]) if i < len(ob_bnd) else (r_val in (4, 6))
                    balls_payload.append({
                        "batter_id": b_id,
                        "non_striker_id": ob_ns[i] if i < len(ob_ns) else None,
                        "bowler_id": ob_bowler,
                        "runs_off_bat": r_val,
                        "is_boundary": bnd_flag,
                        "extras_type": ob_et[i] if i < len(ob_et) else "none",
                        "extras_runs": e_val,
                        "dismissal_type": ob_dism[i] if i < len(ob_dism) else "none",
                        "batter_out_id": ob_bout[i] if i < len(ob_bout) else None,
                        "fielder_id": ob_fld[i] if i < len(ob_fld) else None,
                        "commentary": ob_comm[i] if i < len(ob_comm) else None,
                    })
                if not balls_payload:
                    raise ValueError("Select at least one Striker row in the over batch grid before saving.")
                results = record_deliveries_batch(innings_id, balls_payload, current_user=user)
                msg, col, opn = _alert_box(
                    "{} Deliveries Saved Atomically".format(len(results)),
                    "Recorded deliveries #{}–#{} and reconciled Scorecard + Player Stats.".format(
                        results[0]["delivery_number"], results[-1]["delivery_number"]
                    ),
                    "success",
                )
                return [msg, col, opn, next_tick, next_sig] + no_reset

            # --- Undo Last Ball ---
            if trig == "btn-undo-delivery":
                if not innings_id:
                    raise ValueError("Choose an innings to undo its last delivery.")
                del_no = undo_last_delivery(innings_id, current_user=user)
                msg, col, opn = _alert_box(
                    "Delivery #{} Undone".format(del_no),
                    "Removed last delivery, reverted completion if applicable, and reconciled all stats.",
                    "info",
                )
                return [msg, col, opn, next_tick, next_sig] + no_reset

            # --- Complete Innings ---
            if trig == "btn-complete-innings":
                if not innings_id:
                    raise ValueError("Choose an innings to mark completed.")
                complete_innings(innings_id, status="completed", current_user=user)
                msg, col, opn = _alert_box("Innings Completed", "Innings status updated to completed.", "success")
                return [msg, col, opn, next_tick, next_sig] + no_reset

            # --- Recalculate Standings ---
            if trig == "btn-recalc-standings":
                if not match_id:
                    raise ValueError("Select a match to recalculate its season standings.")
                ctx = get_match_scoring_context(match_id)
                if not ctx:
                    raise ValueError("Match not found.")
                n_teams = recalculate_season_standings(ctx["match"]["season_id"])
                msg, col, opn = _alert_box(
                    "Standings Recalculated",
                    "Updated season standings (wins, losses, ties, draws, NRR) for {} approved teams.".format(n_teams),
                    "success",
                )
                return [msg, col, opn, next_tick, next_sig] + no_reset

        except Exception as exc:
            msg, col, opn = _alert_box("Scoring / Lifecycle Error", queries.format_db_error(exc), "danger")
            return [msg, col, opn, no_update, no_update] + no_reset

        return [no_update] * 14
