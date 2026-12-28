"""Apply backwards-compatible upgrades to an initialized VistaLock database."""
import argparse
import os

import psycopg

from .db import DATABASE_URL


def migrate(conn):
    # Preserve who recorded a movement even if the account is later deleted.
    conn.execute("""ALTER TABLE access_logs
                    ADD COLUMN IF NOT EXISTS operator_id UUID,
                    ADD COLUMN IF NOT EXISTS operator_email TEXT,
                    ADD COLUMN IF NOT EXISTS video_job_id UUID""")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="Set up missing local demo accounts")
    args = parser.parse_args()
    with psycopg.connect(DATABASE_URL) as conn:
        migrate(conn)
        if args.demo or os.getenv("VISTALOCK_DEMO", "").lower() == "true":
            from .seed_demo_users import SITE_ID, seed_missing
            if conn.execute("SELECT 1 FROM sites WHERE id = %s", (SITE_ID,)).fetchone():
                seed_missing(conn)
