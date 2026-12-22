import os
import sys

import pytest

SRC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import app as app_module


class FakeCursor:
    def __init__(self, fetchone_values=None, fetchall_values=None, lastrowid=1, execute_error=None):
        self._fetchone_values = list(fetchone_values or [])
        self._fetchall_values = list(fetchall_values or [])
        self.lastrowid = lastrowid
        self.execute_error = execute_error
        self.executed = []
        self.closed = False

    def execute(self, sql, params=None):
        self.executed.append((sql, params))
        if self.execute_error is not None:
            raise self.execute_error

    def fetchone(self):
        if self._fetchone_values:
            return self._fetchone_values.pop(0)
        return None

    def fetchall(self):
        if self._fetchall_values:
            return self._fetchall_values.pop(0)
        return []

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self, cursor=None, commit_error=None):
        self.cursor_obj = cursor or FakeCursor()
        self.commit_error = commit_error
        self.committed = False
        self.rolled_back = False
        self.transaction_started = False
        self.closed = False

    def cursor(self, dictionary=False):
        return self.cursor_obj

    def start_transaction(self):
        self.transaction_started = True

    def commit(self):
        if self.commit_error:
            raise self.commit_error
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


@pytest.fixture
def flask_app():
    app_module.app.config.update(TESTING=True)
    return app_module.app


@pytest.fixture
def client(flask_app):
    return flask_app.test_client()


@pytest.fixture
def mock_db_factory():
    def _make(fetchone_values=None, fetchall_values=None, lastrowid=1, execute_error=None, commit_error=None):
        cursor = FakeCursor(fetchone_values, fetchall_values, lastrowid, execute_error)
        conn = FakeConnection(cursor=cursor, commit_error=commit_error)
        return conn, cursor

    return _make
