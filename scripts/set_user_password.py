"""CLI utility to securely initialize or reset user passwords in MySQL `Users`.

Usage:
    # Set password for a single user (username or email):
    python scripts/set_user_password.py <username_or_email> <new_password>

    # Initialize ONLY accounts that still have placeholder bcrypt strings
    # (never overwrites existing valid password hashes):
    python scripts/set_user_password.py --init-placeholders <password>
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.auth import hash_password
from database.connection import get_connection


def set_password(identifier, plain_password):
    """Update password_hash for one user identified by username or email."""
    if not plain_password or len(plain_password) < 6:
        raise ValueError("Password must be at least 6 characters long.")
    hashed = hash_password(plain_password)
    conn = get_connection(bypass_backoff=True)
    cursor = conn.cursor()
    try:
        cursor.execute(
            "UPDATE Users SET password_hash = %s WHERE username = %s OR email = %s",
            (hashed, identifier, identifier),
        )
        conn.commit()
        return cursor.rowcount
    finally:
        cursor.close()
        conn.close()


def init_placeholder_passwords(plain_password):
    """Replace only schema placeholder hashes without touching valid accounts."""
    if not plain_password or len(plain_password) < 6:
        raise ValueError("Password must be at least 6 characters long.")
    conn = get_connection(bypass_backoff=True)
    cursor = conn.cursor(dictionary=True)
    updated_users = []
    try:
        cursor.execute(
            "SELECT user_id, username FROM Users WHERE password_hash LIKE '%REPLACE_WITH_REAL%'"
        )
        rows = cursor.fetchall()
        for row in rows:
            hashed = hash_password(plain_password)
            cursor.execute(
                "UPDATE Users SET password_hash = %s WHERE user_id = %s",
                (hashed, row["user_id"]),
            )
            updated_users.append(row["username"])
        conn.commit()
        return updated_users
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--init-placeholders":
        users = init_placeholder_passwords(sys.argv[2])
        if users:
            print("Initialized PBKDF2-SHA256 hashes for placeholder accounts: {}".format(", ".join(users)))
        else:
            print("No placeholder password hashes found. Existing valid credentials left untouched.")
        sys.exit(0)

    if len(sys.argv) != 3:
        print("Usage:")
        print("  python scripts/set_user_password.py <username_or_email> <new_password>")
        print("  python scripts/set_user_password.py --init-placeholders <new_password>")
        sys.exit(1)

    updated = set_password(sys.argv[1], sys.argv[2])
    if updated:
        print("Updated password hash for '{}' ({} row(s)).".format(sys.argv[1], updated))
    else:
        print("No matching user found for '{}'.".format(sys.argv[1]))
        sys.exit(2)
