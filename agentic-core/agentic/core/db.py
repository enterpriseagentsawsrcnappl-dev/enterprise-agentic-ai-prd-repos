"""PostgreSQL access with a bounded connection pool (PRD-015 / PRD-007 requirement).

Raw SQL is used on purpose: the schema is owned by database/migrations and every
query carries an explicit tenant_id predicate (tenant isolation at the data layer).
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator, Sequence

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


class Database:
    def __init__(self, dsn: str, min_size: int = 1, max_size: int = 10) -> None:
        self._pool = ConnectionPool(
            conninfo=dsn,
            min_size=min_size,
            max_size=max_size,
            timeout=5,
            kwargs={"row_factory": dict_row, "options": "-c statement_timeout=10000"},
            open=False,
        )

    def open(self) -> None:
        self._pool.open(wait=True, timeout=30)

    def close(self) -> None:
        self._pool.close()

    def ping(self) -> bool:
        with self._pool.connection() as conn:
            conn.execute("SELECT 1")
        return True

    def fetch_one(self, sql: str, params: Sequence[Any] = ()) -> dict[str, Any] | None:
        with self._pool.connection() as conn:
            return conn.execute(sql, params).fetchone()

    def fetch_all(self, sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
        with self._pool.connection() as conn:
            return conn.execute(sql, params).fetchall()

    def execute(self, sql: str, params: Sequence[Any] = ()) -> int:
        with self._pool.connection() as conn:
            return conn.execute(sql, params).rowcount

    @contextmanager
    def transaction(self) -> Iterator[Any]:
        """Yields a connection inside one transaction; commits on success, rolls back on error."""
        with self._pool.connection() as conn:
            with conn.transaction():
                yield conn

    @property
    def dsn_pool(self) -> ConnectionPool:
        return self._pool
