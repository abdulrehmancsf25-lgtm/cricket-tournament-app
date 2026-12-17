"""Page-specific behaviours that go beyond the generic form handling.

- Player badge : the badge circle shows the cricket emblem by default
                 and switches to the player's initials + live name/role/jersey
                 preview as the user types.
- Penalties    : the Fine Amount / Suspension fields appear only when the
                 matching penalty type is selected.
"""

from dash import Input, Output

from components.icons import brand_mark


def register_custom_callbacks(app):
    """Register the small page-specific callbacks."""

    # ------------------------------------------------------------------
    # Player badge & live preview (players page)
    # ------------------------------------------------------------------
    @app.callback(
        [
            Output("player-badge-initials", "children"),
            Output("player-preview-name", "children"),
            Output("player-preview-role", "children"),
            Output("player-preview-jersey", "children"),
        ],
        [
            Input("form-players-full_name", "value"),
            Input("form-players-player_role", "value"),
            Input("form-players-jersey_number", "value"),
        ],
    )
    def update_player_badge(full_name, player_role, jersey_number):
        cleaned = str(full_name).strip() if full_name else ""
        if not cleaned:
            badge = brand_mark(48, plain=True)
            display_name = "Player Badge"
        else:
            parts = cleaned.split()
            badge = "".join(p[0] for p in parts[:2]).upper()
            display_name = cleaned

        role_text = player_role if player_role else "Role Unassigned"
        raw_jersey = str(jersey_number).strip() if jersey_number not in (None, "") else ""
        jersey_text = (
            "#{}".format(int(raw_jersey))
            if raw_jersey.isdigit()
            else "#--"
        )
        return badge, display_name, role_text, jersey_text

    # ------------------------------------------------------------------
    # Conditional penalty fields (penalties page)
    # ------------------------------------------------------------------
    @app.callback(
        [
            Output("penalties-fine-wrap", "style"),
            Output("penalties-currency-wrap", "style"),
            Output("penalties-runs-wrap", "style"),
            Output("penalties-run-innings-wrap", "style"),
            Output("penalties-suspension-wrap", "style"),
            Output("penalties-susp-start-wrap", "style"),
            Output("penalties-susp-end-wrap", "style"),
        ],
        Input("form-penalties-penalty_type", "value"),
    )
    def toggle_penalty_fields(penalty_type):
        show = {"display": "block"}
        hide = {"display": "none"}
        is_fine = penalty_type == "Fine"
        is_runs = penalty_type == "Run Penalty"
        is_susp = penalty_type in ("Suspension", "Ban")
        return (
            show if is_fine else hide,
            show if is_fine else hide,
            show if is_runs else hide,
            show if is_runs else hide,
            show if is_susp else hide,
            show if is_susp else hide,
            show if is_susp else hide,
        )
