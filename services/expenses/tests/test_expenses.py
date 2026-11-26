# Tests for checking expense input (no database needed).

import pytest

from expenses import is_valid_month, validate_expense


def test_valid_expense_is_accepted():
    validate_expense("Lunch", 25, "Food", "2026-10-04")


def test_amount_with_two_decimals_is_accepted():
    validate_expense("Coffee", 4.57, "Food", "2026-10-04")


@pytest.mark.parametrize("amount", [0, -10])
def test_amount_must_be_positive(amount):
    with pytest.raises(ValueError, match="greater than zero"):
        validate_expense("Lunch", amount, "Food", "2026-10-04")


@pytest.mark.parametrize("amount", ["25", None, True])
def test_amount_must_be_a_number(amount):
    with pytest.raises(ValueError, match="must be a number"):
        validate_expense("Lunch", amount, "Food", "2026-10-04")


def test_amount_has_at_most_two_decimals():
    with pytest.raises(ValueError, match="2 decimals"):
        validate_expense("Lunch", 4.567, "Food", "2026-10-04")


@pytest.mark.parametrize("description", ["", "   ", None])
def test_description_is_required(description):
    with pytest.raises(ValueError, match="description is required"):
        validate_expense(description, 25, "Food", "2026-10-04")


def test_description_has_a_maximum_length():
    with pytest.raises(ValueError, match="at most 200"):
        validate_expense("x" * 201, 25, "Food", "2026-10-04")


def test_category_is_required():
    with pytest.raises(ValueError, match="category is required"):
        validate_expense("Lunch", 25, "", "2026-10-04")


@pytest.mark.parametrize("date", ["04/10/2026", "2026-13-01", "", None])
def test_date_must_be_yyyy_mm_dd(date):
    with pytest.raises(ValueError, match="date"):
        validate_expense("Lunch", 25, "Food", date)


def test_valid_months():
    assert is_valid_month("2026-10")
    assert is_valid_month("2026-12")


@pytest.mark.parametrize("month", ["2026-13", "2026-1", "October", "", None])
def test_invalid_months(month):
    assert not is_valid_month(month)
