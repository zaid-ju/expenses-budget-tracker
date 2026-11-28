# Tests for the routes, with a fake database instead of SQL Server
# and a fake expenses service instead of real HTTP calls.

import pymssql
import pytest

import db
import expenses_client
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


def test_new_budget_is_inserted_and_returns_201(client, fake_db):
    # results: the UPDATE finds nothing, then the INSERT gives id 5
    fake_db.results = [[], [{"id": 5}]]
    response = client.post("/budgets", json={"category": "Food", "amount": 400, "month": "2026-10"})
    assert response.status_code == 201
    assert response.get_json() == {"id": 5, "category": "Food", "amount": 400, "month": "2026-10"}
    assert "INSERT INTO budgets" in fake_db.all_sql()[1]
    assert fake_db.commits == 1
    assert fake_db.closed


def test_existing_budget_is_updated_not_duplicated(client, fake_db):
    # results: the UPDATE finds budget 3, so no INSERT is needed
    fake_db.results = [[{"id": 3}]]
    response = client.post("/budgets", json={"category": "Food", "amount": 450, "month": "2026-10"})
    assert response.status_code == 201
    assert response.get_json()["id"] == 3
    assert len(fake_db.executed) == 1  # only the UPDATE ran


def test_invalid_budget_returns_400_with_message(client, fake_db):
    response = client.post("/budgets", json={"category": "Food", "amount": -5, "month": "2026-10"})
    assert response.status_code == 400
    assert response.get_json() == {"error": "amount must be greater than zero"}
    assert fake_db.executed == []  # nothing reached the database


def test_body_that_is_not_json_returns_400(client, fake_db):
    response = client.post("/budgets", data="hello")
    assert response.status_code == 400


def test_list_budgets_with_spending(client, fake_db, monkeypatch):
    fake_db.results = [[{"id": 1, "category": "Food", "amount": 400.0, "month": "2026-10"}]]
    monkeypatch.setattr(expenses_client, "get_monthly_totals", lambda month: {"Food": 30.0})
    response = client.get("/budgets")
    assert response.status_code == 200
    assert response.get_json() == {
        "budgets": [
            {
                "id": 1,
                "category": "Food",
                "amount": 400.0,
                "month": "2026-10",
                "spent": 30.0,
                "remaining": 370.0,
            }
        ],
        "spending_available": True,
    }


def test_list_budgets_still_200_when_expenses_is_down(client, fake_db, monkeypatch):
    def expenses_down(month):
        raise expenses_client.ExpensesUnavailable("connection refused")

    fake_db.results = [[{"id": 1, "category": "Food", "amount": 400.0, "month": "2026-10"}]]
    monkeypatch.setattr(expenses_client, "get_monthly_totals", expenses_down)
    response = client.get("/budgets")
    assert response.status_code == 200
    assert response.get_json()["spending_available"] is False


def test_database_down_returns_503_not_500(client, monkeypatch):
    monkeypatch.setattr(db, "get_connection", database_is_down)
    response = client.get("/budgets")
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


def test_cors_allows_only_the_ui_origin(client, fake_db, monkeypatch):
    monkeypatch.setattr(expenses_client, "get_monthly_totals", lambda month: {})
    allowed = client.get("/budgets", headers={"Origin": "http://localhost:8080"})
    assert allowed.headers["Access-Control-Allow-Origin"] == "http://localhost:8080"

    other = client.get("/budgets", headers={"Origin": "https://evil.example"})
    assert "Access-Control-Allow-Origin" not in other.headers


def test_every_request_is_logged(client, fake_db, capsys):
    client.get("/budgets")
    assert "GET /budgets 200" in capsys.readouterr().out
