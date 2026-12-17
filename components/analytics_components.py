"""Clean, user-friendly analytics UI components: KPI cards, charts, tables, and report workspaces."""

import math

from dash import dash_table, dcc, html
import dash_bootstrap_components as dbc
import plotly.graph_objects as go

from components.form_components import page_header
from components.icons import BLUE, INFO, WHITE, icon
from database.analytics_queries import get_filter_options

PALETTE = ["#1D6FF2", "#0E6B3C", "#D97706", "#7C3AED", "#DC2626", "#0891B2", "#10294D"]


def format_col_label(col_name):
    """Turn snake_case SQL column names into clean Title Case headers."""
    return str(col_name).replace("_", " ").title()


def build_kpi_strip(items):
    """Render a responsive row of KPI cards from ``[{"label", "value", "sub", "tone"}]``."""
    cards = []
    for item in items:
        tone = item.get("tone", "blue")
        cards.append(
            html.Div(
                [
                    html.Div(item["label"], className="kpi-label"),
                    html.Div(str(item["value"]), className="kpi-value"),
                    html.Div(item.get("sub", ""), className="kpi-sub")
                    if item.get("sub") else None,
                ],
                className="kpi-card kpi-tone-{}".format(tone),
            )
        )
    return html.Div(cards, className="kpi-grid")


def _empty_figure(message="No data available for the selected filters."):
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        xref="paper", yref="paper", x=0.5, y=0.5,
        showarrow=False,
        font={"size": 14, "color": "#51648A", "family": "Segoe UI, sans-serif"},
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#F8FAFE",
        xaxis={"visible": False},
        yaxis={"visible": False},
        height=300,
        margin={"l": 20, "r": 20, "t": 36, "b": 20},
    )
    return fig


def build_chart_figure(query_spec, rows):
    """Build a styled Plotly figure matching ``query_spec['viz']`` and ``rows``."""
    viz = query_spec.get("viz", {})
    vtype = viz.get("type", "table_only")
    title = viz.get("title", query_spec.get("title", ""))

    if vtype in ("table_only", "kpi"):
        return None
    if not rows:
        return None

    fig = go.Figure()

    if vtype == "bar":
        x_col, y_col = viz["x"], viz["y"]
        fig.add_trace(
            go.Bar(
                x=[r.get(x_col) for r in rows],
                y=[r.get(y_col) for r in rows],
                marker_color=PALETTE[0],
                marker_line_width=0,
                text=[r.get(y_col) for r in rows],
                textposition="auto",
            )
        )

    elif vtype == "hbar":
        x_col, y_col = viz["x"], viz["y"]
        ordered = list(reversed(rows))
        fig.add_trace(
            go.Bar(
                x=[r.get(x_col) for r in ordered],
                y=[r.get(y_col) for r in ordered],
                orientation="h",
                marker_color=PALETTE[0],
                text=[r.get(x_col) for r in ordered],
                textposition="auto",
            )
        )

    elif vtype in ("grouped_bar", "stacked_bar"):
        x_col = viz["x"]
        y_cols = viz["y"] if isinstance(viz["y"], list) else [viz["y"]]
        for idx, y_col in enumerate(y_cols):
            fig.add_trace(
                go.Bar(
                    name=format_col_label(y_col),
                    x=[r.get(x_col) for r in rows],
                    y=[r.get(y_col) or 0 for r in rows],
                    marker_color=PALETTE[idx % len(PALETTE)],
                )
            )
        fig.update_layout(barmode="stack" if vtype == "stacked_bar" else "group")

    elif vtype == "line":
        x_col = viz["x"]
        color_col = viz.get("color")
        y_cols = viz["y"] if isinstance(viz["y"], list) else [viz["y"]]
        if color_col and len(y_cols) == 1:
            groups = {}
            for r in rows:
                g = str(r.get(color_col, "Series"))
                groups.setdefault(g, []).append(r)
            for idx, (gname, grows) in enumerate(groups.items()):
                fig.add_trace(
                    go.Scatter(
                        name=gname,
                        x=[r.get(x_col) for r in grows],
                        y=[r.get(y_cols[0]) for r in grows],
                        mode="lines+markers",
                        line={"width": 3, "color": PALETTE[idx % len(PALETTE)]},
                        marker={"size": 8},
                    )
                )
        else:
            for idx, y_col in enumerate(y_cols):
                fig.add_trace(
                    go.Scatter(
                        name=format_col_label(y_col),
                        x=[r.get(x_col) for r in rows],
                        y=[r.get(y_col) for r in rows],
                        mode="lines+markers",
                        line={"width": 3, "color": PALETTE[idx % len(PALETTE)]},
                        marker={"size": 8},
                    )
                )

    elif vtype in ("pie", "doughnut"):
        names_col = viz["names"]
        vals_col = viz["values"]
        fig.add_trace(
            go.Pie(
                labels=[r.get(names_col) for r in rows],
                values=[r.get(vals_col) or 0 for r in rows],
                hole=0.48 if vtype == "doughnut" else 0.0,
                marker={"colors": PALETTE},
                textinfo="label+percent",
            )
        )

    elif vtype == "scatter":
        x_col, y_col = viz["x"], viz["y"]
        size_col = viz.get("size")
        text_col = viz.get("text")
        sizes = [max(10, min(34, float(r.get(size_col) or 12) * 1.1)) for r in rows] if size_col else 14
        fig.add_trace(
            go.Scatter(
                x=[r.get(x_col) for r in rows],
                y=[r.get(y_col) for r in rows],
                text=[r.get(text_col, "") for r in rows] if text_col else None,
                mode="markers+text" if text_col else "markers",
                textposition="top center",
                marker={
                    "size": sizes,
                    "color": PALETTE[0],
                    "opacity": 0.85,
                    "line": {"width": 1.5, "color": "#FFFFFF"},
                },
            )
        )
        fig.update_xaxes(title_text=format_col_label(x_col))
        fig.update_yaxes(title_text=format_col_label(y_col))

    elif vtype == "heatmap":
        x_col, y_col, z_col = viz["x"], viz["y"], viz["z"]
        x_vals = list(dict.fromkeys(str(r.get(x_col)) for r in rows))
        y_vals = list(dict.fromkeys(str(r.get(y_col)) for r in rows))
        lookup = {(str(r.get(x_col)), str(r.get(y_col))): r.get(z_col) or 0 for r in rows}
        z_matrix = [[lookup.get((xv, yv), 0) for xv in x_vals] for yv in y_vals]
        fig.add_trace(
            go.Heatmap(
                x=x_vals,
                y=y_vals,
                z=z_matrix,
                colorscale="Blues",
                text=z_matrix,
                texttemplate="%{text}",
            )
        )

    # Item 16: Keep chart title cleanly separated from horizontal legends at all zoom levels.
    n_traces = len(fig.data)
    if vtype in ("pie", "doughnut"):
        n_legend_items = len(rows)
    elif n_traces > 1:
        n_legend_items = n_traces
    else:
        n_legend_items = 0

    if n_legend_items > 0:
        legend_rows = max(1, int(math.ceil(n_legend_items / 3.0)))
        extra_b = max(84, 54 + legend_rows * 24)
        chart_height = max(385, 345 + legend_rows * 24)
        legend_cfg = {
            "orientation": "h",
            "yanchor": "top",
            "y": -0.24 if vtype not in ("pie", "doughnut") else -0.14,
            "xanchor": "center",
            "x": 0.5,
            "font": {"size": 11},
            "tracegroupgap": 6,
        }
    else:
        extra_b = 52
        chart_height = 365
        legend_cfg = {
            "orientation": "h",
            "yanchor": "top",
            "y": -0.16,
            "xanchor": "center",
            "x": 0.5,
            "font": {"size": 11},
        }

    fig.update_layout(
        title={
            "text": title,
            "x": 0.01,
            "xanchor": "left",
            "y": 0.96,
            "yanchor": "top",
            "pad": {"b": 12},
            "font": {"size": 15, "color": "#13233F", "family": "Segoe UI, sans-serif"},
        },
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#F8FAFE",
        font={"color": "#43597E", "family": "Segoe UI, sans-serif", "size": 12},
        height=chart_height,
        margin={"l": 48, "r": 24, "t": 68, "b": extra_b},
        legend=legend_cfg,
    )
    fig.update_xaxes(showgrid=False, linecolor="#DCE6F5", automargin=True)
    fig.update_yaxes(gridcolor="#EAF0F9", zerolinecolor="#D4E0F0", automargin=True)
    return fig


def build_data_table(rows, columns, table_id):
    """Build a clean, sortable Dash DataTable without noisy per-column filter inputs."""
    if not rows:
        return html.Div(
            [
                icon("info", 18, INFO),
                html.Span("No matching records found for the selected filters."),
            ],
            className="empty-state-box",
        )

    col_defs = [{"name": format_col_label(c), "id": c} for c in columns]
    return dash_table.DataTable(
        id=table_id,
        columns=col_defs,
        data=rows,
        page_size=12,
        sort_action="native",
        filter_action="none",
        style_table={"overflowX": "auto", "borderRadius": "12px", "border": "1px solid #DFE8F5"},
        style_header={
            "backgroundColor": "#10294D",
            "color": "#FFFFFF",
            "fontWeight": "700",
            "fontSize": "12px",
            "textTransform": "uppercase",
            "letterSpacing": "0.04em",
            "padding": "11px 14px",
            "border": "none",
        },
        style_cell={
            "textAlign": "left",
            "padding": "10px 14px",
            "fontFamily": "Segoe UI, system-ui, sans-serif",
            "fontSize": "13px",
            "color": "#13233F",
            "borderBottom": "1px solid #EDF3FB",
            "whiteSpace": "normal",
            "maxWidth": "280px",
        },
        style_data_conditional=[
            {"if": {"row_index": "odd"}, "backgroundColor": "#F8FAFE"},
            {"if": {"state": "selected"}, "backgroundColor": "#EAF2FF", "border": "1px solid #3E8EF7"},
        ],
    )


def _describe_active_scope(query_spec, params):
    """Build a short human-readable scope badge (e.g., 'Overall' or 'Filtered by Season')."""
    if not params:
        return "Overall"
    active = []
    label_map = {f["name"]: f["label"] for f in query_spec.get("filters", [])}
    for key in ("tournament_id", "season_id", "match_id", "innings_id", "team_id", "team1_id", "team2_id", "opponent_id", "player_id", "venue_id", "format", "match_status", "season_status", "playing_role"):
        if params.get(key) not in (None, ""):
            active.append(label_map.get(key, key.replace("_", " ").title()))
    if not active:
        return "Overall"
    return "Filtered by " + " · ".join(active)


def render_query_results(query_spec, result, page_key, params=None):
    """Render clean KPI summary (for KPI reports), chart, and sortable DataTable."""
    if result.get("error"):
        return dbc.Alert(
            [
                html.Div([icon("alert", 16, "#B42318"), html.Strong("Could not load report")], className="alert-line"),
                html.Small(result["error"], className="alert-note"),
            ],
            color="danger",
            className="form-alert mt-0",
        )

    rows = result.get("rows", [])
    columns = result.get("columns", [])
    viz_type = query_spec.get("viz", {}).get("type", "table_only")
    scope_text = _describe_active_scope(query_spec, params)

    children = []

    # True KPI card view for summary reports
    if viz_type == "kpi" and rows:
        first = rows[0]
        kpi_items = [
            {
                "label": format_col_label(col),
                "value": first[col] if first[col] is not None else 0,
                "tone": "green" if "completed" in col or "approved" in col else (
                    "amber" if "upcoming" in col or "pending" in col else "blue"
                ),
            }
            for col in columns
        ]
        children.append(build_kpi_strip(kpi_items))

    fig = build_chart_figure(query_spec, rows)
    if fig is not None:
        children.append(
            dbc.Card(
                dbc.CardBody(
                    dcc.Graph(
                        figure=fig,
                        config={"displayModeBar": False, "responsive": True},
                    ),
                    className="p-2",
                ),
                className="analytics-chart-card mb-3",
            )
        )

    children.append(
        dbc.Card(
            [
                html.Div(
                    [
                        html.Span(icon("layers", 16, BLUE), className="me-2"),
                        html.Strong(query_spec["title"]),
                        html.Span(" · {} {}".format(len(rows), "row" if len(rows) == 1 else "rows"), className="text-muted ms-1 small"),
                        html.Span(scope_text, className="scope-pill ms-auto"),
                    ],
                    className="analytics-subhead",
                ),
                dbc.CardBody(
                    build_data_table(rows, columns, "table-{}".format(page_key)),
                    className="p-3",
                ),
            ],
            className="analytics-table-card",
        )
    )
    return html.Div(children)


def build_filter_controls(page_key, query_spec, current_values=None):
    """Build clean, uniform dropdown filter controls for ``query_spec['filters']``."""
    filters = query_spec.get("filters", [])
    current_values = current_values or {}
    if not filters:
        return html.Div(
            "Showing overall results across the entire database.",
            className="text-muted small py-1",
        )

    cols = []
    has_scope = any(f["name"] in ("tournament_id", "season_id", "match_id") for f in filters)
    for flt in filters:
        fname = flt["name"]
        val = current_values.get(fname, flt.get("default"))
        cid = {"type": "aq-filter", "page": page_key, "filter": fname}
        opts = get_filter_options(flt["options_key"], context=current_values)

        ctrl = dcc.Dropdown(
            id=cid,
            options=opts,
            value=val,
            placeholder=flt.get("placeholder", "All"),
            clearable=flt.get("default") is None,
            searchable=True,
            className="form-dropdown",
        )

        col_lg = 3 if len(filters) >= 4 else (4 if len(filters) == 3 else 6)
        cols.append(
            dbc.Col(
                [html.Label(flt["label"], className="form-label"), ctrl],
                lg=col_lg, md=6, xs=12,
                class_name="mb-2",
            )
        )

    items = [dbc.Row(cols, class_name="g-3")]
    if has_scope:
        items.append(
            html.Div(
                "Tip: Leave filters empty for overall stats, or pick a Tournament, Season, or Match to filter down.",
                className="filter-hint mt-1",
            )
        )
    return html.Div(items)


def _build_report_description(q):
    """Simple 1-line description of what the selected report shows."""
    return html.P(
        q.get("description", ""),
        className="report-desc-line mb-0",
    )


def render_ready_placeholder(q):
    """Clean prompt shown before the user clicks Execute Query."""
    return dbc.Card(
        dbc.CardBody(
            [
                html.Div(
                    icon("bar-chart", 28, BLUE),
                    className="mb-2 d-flex justify-content-center",
                ),
                html.H6(
                    q["title"],
                    className="fw-bold text-dark mb-1",
                ),
                html.P(
                    "Choose your filters above (or leave them blank for overall results) and click Execute Query.",
                    className="text-muted small mb-0",
                ),
            ],
            className="text-center py-5",
        ),
        className="form-card",
    )


def build_query_workspace(page_meta, queries_for_page, user):
    """Build a clean analytics workspace that runs only when Execute Query is clicked."""
    if not queries_for_page:
        return html.Div(
            [
                page_header(page_meta["title"], page_meta["desc"], page_meta["icon"], badge="Restricted"),
                dbc.Alert("No reports are available for your role in this section.", color="warning"),
            ],
            className="page-inner",
        )

    first_q = queries_for_page[0]
    page_key = page_meta["key"]

    query_options = [
        {"label": q["title"], "value": q["id"]}
        for q in queries_for_page
    ]

    return html.Div(
        [
            page_header(
                page_meta["title"],
                page_meta["desc"],
                page_meta["icon"],
                badge="{} Reports".format(len(queries_for_page)),
            ),
            dbc.Card(
                dbc.CardBody(
                    [
                        dbc.Row(
                            [
                                dbc.Col(
                                    [
                                        html.Label("Choose Report", className="form-label"),
                                        dcc.Dropdown(
                                            id={"type": "aq-select", "page": page_key},
                                            options=query_options,
                                            value=first_q["id"],
                                            clearable=False,
                                            searchable=True,
                                            className="form-dropdown",
                                        ),
                                    ],
                                    lg=7, md=12,
                                ),
                                dbc.Col(
                                    [
                                        html.Label("Actions", className="form-label"),
                                        html.Div(
                                            [
                                                dbc.Button(
                                                    [icon("filter", 14, WHITE), html.Span("Execute Query")],
                                                    id={"type": "aq-run", "page": page_key},
                                                    color="primary",
                                                    className="btn-save",
                                                    n_clicks=0,
                                                ),
                                                dbc.Button(
                                                    [icon("refresh", 14, "#495F84"), html.Span("Reset")],
                                                    id={"type": "aq-reset", "page": page_key},
                                                    color="secondary",
                                                    outline=True,
                                                    className="btn-reset",
                                                    n_clicks=0,
                                                ),
                                                dbc.Button(
                                                    [icon("download", 14, BLUE), html.Span("CSV")],
                                                    id={"type": "aq-export", "page": page_key},
                                                    color="primary",
                                                    outline=True,
                                                    className="btn-update",
                                                    n_clicks=0,
                                                ),
                                            ],
                                            className="d-flex gap-2 flex-wrap",
                                        ),
                                    ],
                                    lg=5, md=12,
                                ),
                            ],
                            class_name="g-3 mb-2",
                        ),
                        html.Div(
                            id={"type": "aq-meta", "page": page_key},
                            children=_build_report_description(first_q),
                            className="mb-3",
                        ),
                        html.Div(
                            id={"type": "aq-filters-wrap", "page": page_key},
                            children=build_filter_controls(page_key, first_q),
                            className="analytics-filter-box",
                        ),
                    ],
                    className="p-4",
                ),
                className="form-card mb-4",
            ),
            dcc.Download(id={"type": "aq-download", "page": page_key}),
            dcc.Loading(
                html.Div(
                    id={"type": "aq-output", "page": page_key},
                    children=render_ready_placeholder(first_q),
                ),
                type="dot",
                color=BLUE,
            ),
        ],
        className="page-inner analytics-page-inner",
    )
