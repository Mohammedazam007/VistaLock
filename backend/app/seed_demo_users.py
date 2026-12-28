"""Create or reset the three local dashboard demo accounts.

Run from the backend directory with: python -m app.seed_demo_users
Never use these credentials outside a local development database.
"""

import psycopg

from .auth import hash_password
from .db import DATABASE_URL

SITE_ID = "11111111-1111-1111-1111-111111111111"
DEMO_USERS = (
    ("admin@sunrise.test", "admin123", "admin", None, "Site Admin"),
    ("guard@sunrise.test", "guard123", "security", None, "Security Guard"),
    ("ravi@sunrise.test", "resident123", "resident", "A-101", "Ravi Kumar"),
)


def seed_missing(conn):
    for email, password, role, unit, full_name in DEMO_USERS:
        conn.execute(
            """INSERT INTO users (site_id, email, password_hash, role, unit, full_name)
               VALUES (%s, %s, %s, %s, %s, %s)
               ON CONFLICT (email) DO NOTHING""",
            (SITE_ID, email, hash_password(password), role, unit, full_name),
        )


def main():
    with psycopg.connect(DATABASE_URL) as conn:
        for email, password, role, unit, full_name in DEMO_USERS:
            conn.execute(
                """INSERT INTO users (site_id, email, password_hash, role, unit, full_name)
                   VALUES (%s, %s, %s, %s, %s, %s)
                   ON CONFLICT (email) DO UPDATE SET
                     site_id = EXCLUDED.site_id,
                     password_hash = EXCLUDED.password_hash,
                     role = EXCLUDED.role,
                     unit = EXCLUDED.unit,
                     full_name = EXCLUDED.full_name""",
                (SITE_ID, email, hash_password(password), role, unit, full_name),
            )
    print("Local demo accounts are ready (admin, security, resident).")


if __name__ == "__main__":
    main()
