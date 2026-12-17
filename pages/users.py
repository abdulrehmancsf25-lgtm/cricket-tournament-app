"""Users & Roles input module - user directory, password reset, user creation, and roles (tabs).

Covers:
- Users & Credentials Directory -> view all MySQL Users and stored password hashes (admin-only)
- Change / Reset Password       -> admin resets own or any other user's password in MySQL
- Add New User                  -> insert into Users table (with password confirmation)
- Roles                         -> fixed ENUM role reference
"""

from dash import dcc, html

import dash_bootstrap_components as dbc

from components.form_components import build_form, page_header, info_banner, page_footer
from components.icons import BLUE, INK, WHITE, icon
from database import queries

PAGE_KEY = "users"

USER_FIELDS = [
    {
        "type": "section",
        "title": "Account Identity",
        "subtitle": "User display name, login handle, email and access role",
    },
    {
        "id": "full_name", "label": "Full Name", "type": "text",
        "required": True, "name_only": True, "maxlength": 100, "col": 6,
        "placeholder": "e.g. Ahmed Raza",
    },
    {
        "id": "username", "label": "Username", "type": "text",
        "required": True, "username": True, "col": 3, "maxlength": 40,
        "placeholder": "e.g. ahmed.r", "help": "Used to log in (letters/digits, min 3 chars)",
    },
    {
        "id": "phone", "label": "Phone", "type": "text",
        "phone": True, "maxlength": 30, "col": 3,
        "placeholder": "+92 300 1234567",
    },
    {
        "id": "email", "label": "Email", "type": "email", "required": True,
        "maxlength": 254, "col": 6, "placeholder": "name@example.com",
    },
    {
        "id": "role", "label": "Role", "type": "select", "required": True,
        "col": 6, "options": queries.fetch_roles,
        "placeholder": "Select access role",
    },
    {
        "type": "section",
        "title": "Credentials & Access",
        "subtitle": "Password is hashed securely before storing in MySQL",
    },
    {
        "id": "password", "label": "Password", "type": "password",
        "required": True, "minlength": 6, "col": 6,
        "placeholder": "Enter password (min 6 characters)",
    },
    {
        "id": "confirm_password", "label": "Confirm Password",
        "type": "password", "required": True, "minlength": 6, "col": 6,
        "placeholder": "Re-enter password",
    },
    {
        "id": "status", "label": "Status", "type": "radio", "col": 6,
        "options": ["Active", "Inactive"], "default": "Active",
    },
]

ROLE_FIELDS = [
    {
        "type": "section",
        "title": "Role Definition",
        "subtitle": "Create a named access level for system users",
    },
    {
        "id": "role_name", "label": "Role Name", "type": "text",
        "required": True, "name_only": True, "maxlength": 50, "col": 6,
        "placeholder": "e.g. Tournament Organizer",
    },
    {
        "id": "description", "label": "Description", "type": "textarea",
        "col": 12, "placeholder": "What this role is allowed to do...",
    },
]

CHECKS = [
    {
        "type": "match", "fields": ["password", "confirm_password"],
        "message": "Passwords do not match.",
    },
]

FORMS = [
    {"key": "users", "record": "User",
     "title": "Add New User", "fields": USER_FIELDS,
     "checks": CHECKS},
    {"key": "roles", "record": "Role",
     "title": "Add New Role", "fields": ROLE_FIELDS},
]

def _build_users_directory_panel():
    """Admin-only table displaying all Users and their stored password hash details."""
    return dbc.Card(
        dbc.CardBody(
            [
                html.Div(
                    [
                        html.Div(
                            [
                                html.Span(icon("users", 18, BLUE), className="form-icon"),
                                html.Div(
                                    [
                                        html.H5("Users & Password Credentials Directory", className="mb-0 fw-bold"),
                                        html.P(
                                            "Inspect all registered accounts, roles, active status, and stored password hashes in MySQL.",
                                            className="text-muted small mb-0",
                                        ),
                                    ]
                                ),
                            ],
                            className="d-flex align-items-center gap-3",
                        ),
                        html.Div(
                            [
                                dbc.Switch(
                                    id="admin-pw-reveal-toggle",
                                    label="Reveal Stored Password Hashes",
                                    value=False,
                                    className="me-3 mb-0 small fw-semibold",
                                ),
                                dbc.Button(
                                    [icon("refresh", 14, INK), html.Span("Refresh")],
                                    id="admin-users-refresh-btn",
                                    color="light",
                                    size="sm",
                                    className="btn-reset",
                                    n_clicks=0,
                                ),
                            ],
                            className="d-flex align-items-center flex-wrap gap-2",
                        ),
                    ],
                    className="d-flex flex-wrap justify-content-between align-items-center gap-3 mb-3 pb-3 border-bottom",
                ),
                html.Div(
                    [
                        icon("shield", 15, BLUE),
                        html.Span(
                            " Security note: Passwords are stored in MySQL as one-way PBKDF2-SHA256 hashes (cannot be decrypted back to plaintext). "
                            "Toggle 'Reveal Stored Password Hashes' to inspect the raw database hash, or use the 'Change / Reset Password' tab to set a new password for any user.",
                            className="small text-muted ms-2",
                        ),
                    ],
                    className="d-flex align-items-start mb-3 p-2 rounded",
                    style={"background": "#F4F8FF", "border": "1px solid #DCE8FA"},
                ),
                html.Div(id="admin-users-table-wrap"),
            ]
        ),
        className="form-card",
    )


def _build_admin_reset_password_panel():
    """Admin-only form to change the admin's own password or any other user's password."""
    return dbc.Card(
        dbc.CardBody(
            [
                html.Div(
                    [
                        html.Span(icon("lock", 18, BLUE), className="form-icon"),
                        html.Div(
                            [
                                html.H5("Change / Reset Any User Password", className="mb-0 fw-bold"),
                                html.P(
                                    "Select any account (including your own admin account) to assign a new password in MySQL.",
                                    className="text-muted small mb-0",
                                ),
                            ]
                        ),
                    ],
                    className="d-flex align-items-center gap-3 mb-4 pb-3 border-bottom",
                ),
                dbc.Row(
                    [
                        dbc.Col(
                            [
                                html.Label("Select User Account *", className="form-label"),
                                dcc.Dropdown(
                                    id="admin-reset-user-select",
                                    options=[],
                                    placeholder="Choose a user (admin, organiser, official, or viewer)...",
                                    className="form-dropdown",
                                ),
                            ],
                            lg=12,
                            class_name="mb-3",
                        ),
                        dbc.Col(
                            [
                                html.Label("New Password *", className="form-label"),
                                dbc.Input(
                                    id="admin-reset-new-pw",
                                    type="password",
                                    placeholder="Enter new password (min 6 characters)",
                                    class_name="input-control",
                                ),
                            ],
                            lg=6,
                            md=6,
                            class_name="mb-3",
                        ),
                        dbc.Col(
                            [
                                html.Label("Confirm New Password *", className="form-label"),
                                dbc.Input(
                                    id="admin-reset-confirm-pw",
                                    type="password",
                                    placeholder="Re-enter new password",
                                    class_name="input-control",
                                ),
                            ],
                            lg=6,
                            md=6,
                            class_name="mb-3",
                        ),
                    ]
                ),
                dbc.Switch(
                    id="admin-reset-show-pw",
                    label="Show password characters",
                    value=False,
                    className="mb-3 small",
                ),
                html.Div(
                    [
                        dbc.Button(
                            [icon("lock", 15, WHITE), html.Span("Update User Password")],
                            id="btn-admin-reset-pw",
                            color="primary",
                            className="btn-save",
                            n_clicks=0,
                        ),
                    ],
                    className="d-flex gap-2 mb-3",
                ),
                dbc.Alert(id="admin-reset-pw-alert", is_open=False, className="form-alert mb-0"),
            ]
        ),
        className="form-card",
    )


layout = html.Div(
    [
        dcc.Store(id="admin-pw-reset-signal", data=0),
        page_header(
            "Users & Roles", "View users, reset passwords, and manage system accounts", "users",
            badge="Admin Module",
        ),
        info_banner(
            "Administrators can view all registered accounts & password hashes, reset any user's password "
            "(including their own), and create new accounts. All passwords are hashed securely with PBKDF2-SHA256."
        ),
        dbc.Tabs(
            [
                dbc.Tab(
                    _build_users_directory_panel(),
                    label="Users & Passwords", tab_id="tab-users-directory",
                ),
                dbc.Tab(
                    _build_admin_reset_password_panel(),
                    label="Change / Reset Password", tab_id="tab-admin-reset-pw",
                ),
                dbc.Tab(
                    build_form(
                        "users", "Add New User",
                        "Login account with an access role", USER_FIELDS,
                        "users",
                    ),
                    label="Add New User", tab_id="tab-users",
                ),
                dbc.Tab(
                    build_form(
                        "roles", "Add New Role",
                        "Access level that can be assigned to users",
                        ROLE_FIELDS, "shield",
                    ),
                    label="Roles", tab_id="tab-roles",
                ),
            ],
            active_tab="tab-users-directory",
            className="form-tabs",
        ),
        page_footer(),
    ],
    className="page-inner",
)
