import pytest

from agentic.core import db as db_module
from agentic.core.db import Database


class FakeCursor:
    def __init__(self, rows=None, rowcount=0):
        self._rows = rows
        self.rowcount = rowcount

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows or [])


class FakeTransaction:
    def __init__(self, log):
        self._log = log

    def __enter__(self):
        self._log.append("begin")
        return self

    def __exit__(self, exc_type, exc, tb):
        self._log.append("rollback" if exc_type else "commit")
        return False  # never swallow the exception


class FakeConnection:
    def __init__(self, pool):
        self._pool = pool

    def execute(self, sql, params=()):
        self._pool.statements.append((sql, tuple(params)))
        return self._pool.next_cursor()

    def transaction(self):
        return FakeTransaction(self._pool.tx_log)


class FakePool:
    instances = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.opened = None
        self.closed = False
        self.statements = []
        self.tx_log = []
        self.released = 0
        self.responses = []
        FakePool.instances.append(self)

    def open(self, wait=False, timeout=None):
        self.opened = (wait, timeout)

    def close(self):
        self.closed = True

    def next_cursor(self):
        return self.responses.pop(0) if self.responses else FakeCursor()

    from contextlib import contextmanager as _cm

    @_cm
    def connection(self):
        conn = FakeConnection(self)
        try:
            yield conn
        finally:
            self.released += 1


@pytest.fixture
def database(monkeypatch):
    FakePool.instances = []
    monkeypatch.setattr(db_module, "ConnectionPool", FakePool)
    return Database("postgresql://u:p@h/db", min_size=2, max_size=5)


def test_pool_is_configured_with_bounds_and_dict_rows(database):
    pool = database.dsn_pool
    assert isinstance(pool, FakePool)
    assert pool.kwargs["conninfo"] == "postgresql://u:p@h/db"
    assert pool.kwargs["min_size"] == 2
    assert pool.kwargs["max_size"] == 5
    assert pool.kwargs["open"] is False
    assert "statement_timeout=10000" in pool.kwargs["kwargs"]["options"]


def test_open_waits_for_pool_and_close_closes_it(database):
    database.open()
    assert database.dsn_pool.opened == (True, 30)
    database.close()
    assert database.dsn_pool.closed is True


def test_ping_runs_select_and_returns_true(database):
    assert database.ping() is True
    assert database.dsn_pool.statements == [("SELECT 1", ())]
    assert database.dsn_pool.released == 1


def test_fetch_one_returns_first_row_or_none(database):
    pool = database.dsn_pool
    pool.responses = [FakeCursor(rows=[{"id": 1}, {"id": 2}])]
    assert database.fetch_one("SELECT * FROM t WHERE tenant_id = %s", ("t1",)) == {"id": 1}
    assert pool.statements[-1] == ("SELECT * FROM t WHERE tenant_id = %s", ("t1",))
    pool.responses = [FakeCursor(rows=[])]
    assert database.fetch_one("SELECT 1 WHERE false") is None


def test_fetch_all_returns_every_row(database):
    database.dsn_pool.responses = [FakeCursor(rows=[{"n": 1}, {"n": 2}])]
    assert database.fetch_all("SELECT n FROM t") == [{"n": 1}, {"n": 2}]


def test_execute_returns_rowcount(database):
    database.dsn_pool.responses = [FakeCursor(rowcount=3)]
    assert database.execute("DELETE FROM t WHERE tenant_id = %s", ["t1"]) == 3
    assert database.dsn_pool.statements[-1] == ("DELETE FROM t WHERE tenant_id = %s", ("t1",))


def test_transaction_commits_on_success(database):
    pool = database.dsn_pool
    with database.transaction() as conn:
        conn.execute("INSERT INTO t VALUES (1)")
    assert pool.tx_log == ["begin", "commit"]
    assert pool.statements == [("INSERT INTO t VALUES (1)", ())]
    assert pool.released == 1


def test_transaction_rolls_back_and_propagates_error(database):
    pool = database.dsn_pool
    with pytest.raises(RuntimeError, match="boom"):
        with database.transaction():
            raise RuntimeError("boom")
    assert pool.tx_log == ["begin", "rollback"]
    assert pool.released == 1
