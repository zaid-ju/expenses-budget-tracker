# Tests for the routes, with a fake database instead of SQL Server.

from datetime import date

import pymssql
import pytest

import db
from app import app
from fakes import FakeConnection


@pytest.fixture
def fake_db(monkeypatch):
    # Every time the code asks for a connection, it gets this fake one.
    connection = FakeConnection()
    monkeypatch.setattr(db, "get_connection", lambda attempts=3: connection)
    monkeypatch.setattr(db, "open_connection", lambda: connection)
    return connection


@pytest.fixture
def client():
    return app.test_client()


def database_is_down(*args, **kwargs):
    raise pymssql.OperationalError("connection refused")


def test_create_expense_returns_201_with_id(client, fake_db):
    fake_db.results = [[{"id": 7}]]
    response = client.post(
        "/expenses",
        json={
            "description": "Lunch",
            "amount": 12.5,
            "category": "Food",
            "date": "2026-10-04",
        },
    )
    assert response.status_code == 201
    assert response.get_json() == {
        "id": 7,
        "description": "Lunch",
        "amount": 12.5,
        "category": "Food",
        "date": "2026-10-04",
    }
    assert fake_db.commits == 1
    assert fake_db.closed


def test_invalid_expense_returns_400_with_message(client, fake_db):
    response = client.post(
        "/expenses",
        json={
            "description": "Lunch",
            "amount": -5,
            "category": "Food",
            "date": "2026-10-04",
        },
    )
    assert response.status_code == 400
    assert response.get_json() == {"error": "amount must be greater than zero"}
    assert fake_db.executed == []  # nothing reached the database


def test_body_that_is_not_json_returns_400(client, fake_db):
    response = client.post("/expenses", data="hello")
    assert response.status_code == 400


def test_list_expenses(client, fake_db):
    fake_db.results = [
        [
            {
                "id": 1,
                "description": "Coffee",
                "amount": 4.5,
                "category": "Food",
                "date": date(2026, 10, 4),
            }
        ]
    ]
    response = client.get("/expenses")
    assert response.status_code == 200
    assert response.get_json() == [
        {
            "id": 1,
            "description": "Coffee",
            "amount": 4.5,
            "category": "Food",
            "date": "2026-10-04",
        }
    ]


def test_summary_returns_totals_per_category(client, fake_db):
    fake_db.results = [[{"category": "Food", "total": 30.0}]]
    response = client.get("/expenses/summary?month=2026-10")
    assert response.get_json() == {
        "month": "2026-10",
        "totals": [{"category": "Food", "total": 30.0}],
    }
    assert fake_db.executed[0][1] == (2026, 10)  # year and month sent to SQL


def test_summary_rejects_bad_month(client, fake_db):
    response = client.get("/expenses/summary?month=October")
    assert response.status_code == 400


def test_database_down_returns_503_not_500(client, monkeypatch):
    monkeypatch.setattr(db, "get_connection", database_is_down)
    response = client.get("/expenses")
    assert response.status_code == 503
    assert "starting up" in response.get_json()["error"]


def test_health_ok_when_database_reads_and_writes(client, fake_db, monkeypatch):
    monkeypatch.setenv("GIT_SHA", "abc123")
    fake_db.results = [[], [{"total": 3}]]
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "db": "ok", "version": "abc123"}
    assert fake_db.rollbacks == 1  # the test row is not kept


def test_health_503_when_database_down(client, monkeypatch):
    monkeypatch.setattr(db, "open_connection", database_is_down)
    response = client.get("/health")
    assert response.status_code == 503
    assert response.get_json()["db"] == "unavailable"


def test_unknown_route_is_json_404(client):
    response = client.get("/nope")
    assert response.status_code == 404
    assert "error" in response.get_json()


def test_cors_allows_only_the_ui_origin(client, fake_db):
    allowed = client.get("/expenses", headers={"Origin": "http://localhost:8080"})
    assert allowed.headers["Access-Control-Allow-Origin"] == "http://localhost:8080"

    other = client.get("/expenses", headers={"Origin": "https://evil.example"})
    assert "Access-Control-Allow-Origin" not in other.headers


def test_every_request_is_logged(client, fake_db, capsys):
    client.get("/expenses")
    assert "GET /expenses 200" in capsys.readouterr().out
