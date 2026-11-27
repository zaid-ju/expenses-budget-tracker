# Tests for reading DATABASE_URL and retrying the connection (no real database is used).

import pymssql
import pytest

import db


def test_read_database_url(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "mssql://user:p%40ss@sqlserver:1433/mydb")
    assert db.read_database_url() == {
        "server": "sqlserver",
        "port": 1433,
        "user": "user",
        "password": "p@ss",
        "database": "mydb",
    }


def test_port_defaults_to_1433(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "mssql://u:p@host/mydb")
    assert db.read_database_url()["port"] == 1433


def test_rejects_other_databases(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@host/mydb")
    with pytest.raises(RuntimeError):
        db.read_database_url()


def test_retries_with_longer_waits_then_succeeds(monkeypatch):
    attempts = []
    waits = []

    def fails_twice():
        attempts.append(1)
        if len(attempts) < 3:
            raise pymssql.OperationalError("40613: database is resuming")
        return "connection"

    monkeypatch.setattr(db, "open_connection", fails_twice)
    monkeypatch.setattr(db.time, "sleep", waits.append)
    assert db.get_connection(attempts=5) == "connection"
    assert waits == [2, 4]


def test_gives_up_after_the_last_attempt(monkeypatch):
    def always_down():
        raise pymssql.OperationalError("down")

    monkeypatch.setattr(db, "open_connection", always_down)
    monkeypatch.setattr(db.time, "sleep", lambda seconds: None)
    with pytest.raises(pymssql.Error):
        db.get_connection(attempts=3)
