"""Run a local PostgreSQL 16 without Docker, for development only.

python scripts/dev_db.py    (keep it open; Ctrl+C stops it, data stays in backend/.devdb)
"""

import signal
from pathlib import Path

import pixeltable_pgserver
from sqlalchemy.engine import make_url

DATA_DIR = Path(__file__).resolve().parent.parent / ".devdb"

if __name__ == "__main__":
    server = pixeltable_pgserver.get_server(DATA_DIR)
    url = make_url(server.get_uri()).set(drivername="postgresql+psycopg")
    print(f"PostgreSQL is running. Put this line in backend/.env:\n\nDATABASE_URL={url}\n")
    print("Press Ctrl+C to stop.", flush=True)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        signal.pause()
    except KeyboardInterrupt:
        server.cleanup()
        print("\nStopped.")
