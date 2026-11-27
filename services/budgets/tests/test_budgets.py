# Tests for checking budget input, the remaining amount, and joining budgets
# with the spending from the expenses service (no database or network needed).

import pytest

import budgets
import expenses_client
from budgets import calculate_remaining_budget, get_budgets_with_spending, validate_budget


def test_valid_budget_is_accepted():
    validate_budget("Food", 400, "2026-10")


@pytest.mark.parametrize("amount", [0, -100])
def test_amount_must_be_positive(amount):
    with pytest.raises(ValueError, match="greater than zero"):
        validate_budget("Food", amount, "2026-10")


@pytest.mark.parametrize("amount", ["400", None, True])
def test_amount_must_be_a_number(amount):
    with pytest.raises(ValueError, match="must be a number"):
        validate_budget("Food", amount, "2026-10")


def test_amount_has_at_most_two_decimals():
    with pytest.raises(ValueError, match="2 decimals"):
        validate_budget("Food", 400.123, "2026-10")


@pytest.mark.parametrize("category", ["", "   ", None])
def test_category_is_required(category):
    with pytest.raises(ValueError, match="category is required"):
        validate_budget(category, 400, "2026-10")


def test_category_has_a_maximum_length():
    with pytest.raises(ValueError, match="at most 50"):
        validate_budget("x" * 51, 400, "2026-10")


@pytest.mark.parametrize("month", ["2026-13", "2026-1", "October", "", None])
def test_month_must_be_yyyy_mm(month):
    with pytest.raises(ValueError, match="YYYY-MM"):
        validate_budget("Food", 400, month)


def test_remaining_budget_is_calculated_correctly():
    assert calculate_remaining_budget(400, 75) == 325


def test_remaining_budget_is_rounded():
    assert calculate_remaining_budget(400, 75.1) == 324.9


def fake_budgets():
    return [
        {"id": 1, "category": "Food", "amount": 400.0, "month": "2026-10"},
        {"id": 2, "category": "Taxi", "amount": 50.0, "month": "2026-10"},
        {"id": 3, "category": "Food", "amount": 300.0, "month": "2026-09"},
    ]


def test_spending_is_added_with_one_call_per_month(monkeypatch):
    asked_months = []

    def fake_totals(month):
        asked_months.append(month)
        if month == "2026-10":
            return {"Food": 30.0}  # nothing spent on Taxi in October
        return {"Food": 310.0}

    monkeypatch.setattr(budgets, "get_budgets", fake_budgets)
    monkeypatch.setattr(expenses_client, "get_monthly_totals", fake_totals)

    result = get_budgets_with_spending()

    assert asked_months == ["2026-10", "2026-09"]  # 3 budgets, but only 2 calls
    assert result["spending_available"] is True
    food_october, taxi_october, food_september = result["budgets"]
    assert food_october["spent"] == 30.0
    assert food_october["remaining"] == 370.0
    assert taxi_october["spent"] == 0
    assert taxi_october["remaining"] == 50.0
    assert food_september["remaining"] == -10.0  # over budget


def test_budgets_still_shown_when_expenses_is_down(monkeypatch):
    def expenses_down(month):
        raise expenses_client.ExpensesUnavailable("connection refused")

    monkeypatch.setattr(budgets, "get_budgets", fake_budgets)
    monkeypatch.setattr(expenses_client, "get_monthly_totals", expenses_down)

    result = get_budgets_with_spending()

    assert result["spending_available"] is False
    assert len(result["budgets"]) == 3
    for budget in result["budgets"]:
        assert budget["spent"] is None
        assert budget["remaining"] is None
