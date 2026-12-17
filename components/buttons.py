"""
Reusable action buttons for every input form.

IDs (all prefixed with the module id so the generic callbacks in
callbacks/form_callbacks.py can find them):
    btn-<module>-save       Save      (INSERT via database.queries.save_record)
    btn-<module>-update     Update    (UPDATE via database.queries.update_record)
    btn-<module>-reset      Reset     (clears the form back to defaults)
    btn-<module>-cancel     Cancel    (discards changes = reset + notice)
"""

from dash import html
import dash_bootstrap_components as dbc


def action_bar(module_id: str):
    return html.Div(
        [
            dbc.Button(
                [html.I(className="bi bi-check2"), "Save"],
                id=f"btn-{module_id}-save",
                className="btn-crm-primary",
            ),
            dbc.Button(
                [html.I(className="bi bi-arrow-repeat"), "Update"],
                id=f"btn-{module_id}-update",
                className="btn-crm-outline",
            ),
            dbc.Button(
                [html.I(className="bi bi-arrow-counterclockwise"), "Reset"],
                id=f"btn-{module_id}-reset",
                className="btn-crm-outline",
            ),
            dbc.Button(
                [html.I(className="bi bi-x-lg"), "Cancel"],
                id=f"btn-{module_id}-cancel",
                className="btn-crm-ghost",
            ),
            html.Span(
                ["Fields marked with ", html.Span("*", className="req-star"),
                 " are required"],
                className="req-legend ms-auto",
            ),
        ],
        className="btn-action-bar",
    )
