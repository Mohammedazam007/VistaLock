"""Boot the disposable integration environment defined in compose.test.yml."""
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

import psycopg


def run(*args):
    subprocess.run([sys.executable, *args], check=True)


def main():
    if os.environ.get("DATABASE_URL") != "postgresql://postgres:local-test@127.0.0.1:5432/postgres":
        raise RuntimeError("Use compose.test.yml for integration checks")
    ready = Path("/tmp/ready")
    ready.unlink(missing_ok=True)
    for directory in ("tests", "/cv/tests"):
        run("-m", "pytest", "-q", "-p", "no:cacheprovider", directory)

    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        for script in ("schema.sql", "migration_add_users.sql", "seed.sql"):
            conn.execute((Path("/db") / script).read_text(encoding="utf-8-sig"))
    run("-m", "app.initialize", "--demo")
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app",
                               "--host", "0.0.0.0", "--no-access-log"])
    signal.signal(signal.SIGTERM, lambda *_: server.terminate())
    try:
        for _ in range(60):
            try:
                with urlopen("http://127.0.0.1:8000/health", timeout=2):
                    break
            except OSError:
                time.sleep(0.5)
        else:
            raise RuntimeError("Local API did not start")
        run("/cv/simulate.py")
        ready.touch()
        sys.exit(server.wait())
    finally:
        server.terminate()


if __name__ == "__main__":
    main()
