"""Apply database/migrations/*.sql in order, each file exactly once.

Used by the Azure migration job (infrastructure/azure) where Compose's
docker-entrypoint-initdb.d mechanism is not available. Applied files are
recorded in schema_migrations; a failing file rolls back and stops the run.

Usage: DATABASE_URL=postgresql://... python scripts/migrate.py [migrations_dir]
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg

LOCK_KEY = 728_311_004  # arbitrary constant; serialises concurrent migrators
DEFAULT_DIR = Path(__file__).resolve().parent.parent / "database" / "migrations"


def pending_files(directory: Path, applied: set[str]) -> list[Path]:
    return [p for p in sorted(directory.glob("*.sql")) if p.name not in applied]


def migrate(database_url: str, directory: Path = DEFAULT_DIR) -> list[str]:
    applied_now: list[str] = []
    with psycopg.connect(database_url, autocommit=False) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_lock(%s)", (LOCK_KEY,))
            cur.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                " filename text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
            )
            conn.commit()
            cur.execute("SELECT filename FROM schema_migrations")
            applied = {row[0] for row in cur.fetchall()}
            try:
                for path in pending_files(directory, applied):
                    cur.execute(path.read_text(encoding="utf-8"))
                    cur.execute("INSERT INTO schema_migrations (filename) VALUES (%s)", (path.name,))
                    conn.commit()
                    applied_now.append(path.name)
            except Exception:
                conn.rollback()
                raise
            finally:
                cur.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))
                conn.commit()
    return applied_now


def main(argv: list[str]) -> int:
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is required", file=sys.stderr)
        return 2
    directory = Path(argv[1]) if len(argv) > 1 else DEFAULT_DIR
    done = migrate(url, directory)
    print(f"applied {len(done)} migration(s): {', '.join(done) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
