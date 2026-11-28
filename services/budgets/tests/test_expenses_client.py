# Tests for the HTTP call to the expenses service. No real network is used:
# we replace requests.get with small fake functions.

import pytest
import requests

import expenses_client
from expenses_client import ExpensesUnavailable, get_monthly_totals


class FakeResponse:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self.body = body

    def json(self):
        if self.body is None:
            raise ValueError("not JSON")
        return self.body


def test_returns_totals_per_category(monkeypatch):
    calls = []

    def fake_get(url, params, timeout):
        calls.append((url, params, timeout))
        body = {
            "month": "2026-10",
            "totals": [{"category": "Food", "total": 30.0}, {"category": "Taxi", "total": 20.0}],
        }
        return FakeResponse(200, body)

    monkeypatch.setenv("EXPENSES_URL", "http://expenses:8000")
    monkeypatch.setattr(expenses_client.requests, "get", fake_get)

    assert get_monthly_totals("2026-10") == {"Food": 30.0, "Taxi": 20.0}
    # The right address, the month as a parameter, and a 2-second timeout.
    assert calls == [("http://expenses:8000/expenses/summary", {"month": "2026-10"}, 2)]


def test_expenses_down_raises_expenses_unavailable(monkeypatch):
    def fake_get(url, params, timeout):
        raise requests.ConnectionError("connection refused")

    monkeypatch.setattr(expenses_client.requests, "get", fake_get)
    with pytest.raises(ExpensesUnavailable):
        get_monthly_totals("2026-10")


def test_expenses_too_slow_raises_expenses_unavailable(monkeypatch):
    def fake_get(url, params, timeout):
        raise requests.Timeout("took longer than 2 seconds")

    monkeypatch.setattr(expenses_client.requests, "get", fake_get)
    with pytest.raises(ExpensesUnavailable):
        get_monthly_totals("2026-10")


def test_error_status_raises_expenses_unavailable(monkeypatch):
    def fake_get(url, params, timeout):
        return FakeResponse(503, {"error": "database starting up"})

    monkeypatch.setattr(expenses_client.requests, "get", fake_get)
    with pytest.raises(ExpensesUnavailable, match="503"):
        get_monthly_totals("2026-10")


def test_unreadable_answer_raises_expenses_unavailable(monkeypatch):
    def fake_get(url, params, timeout):
        return FakeResponse(200, None)

    monkeypatch.setattr(expenses_client.requests, "get", fake_get)
    with pytest.raises(ExpensesUnavailable):
        get_monthly_totals("2026-10")
