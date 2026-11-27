# Budget domain: checks input, reads/writes the budgets table, and adds
# how much was spent (from the expenses service).

from datetime import datetime

import db
import expenses_client


def is_valid_month(month):
    if not isinstance(month, str) or len(month) != 7:
        return False
    try:
        datetime.strptime(month, "%Y-%m")
        return True
    except ValueError:
        return False


def validate_budget(category, amount, month):
    if not isinstance(category, str) or category.strip() == "":
        raise ValueError("category is required")
    if len(category) > 50:
        raise ValueError("category must be at most 50 characters")

    if isinstance(amount, bool) or not isinstance(amount, (int, float)):
        raise ValueError("amount must be a number")
    if amount <= 0:
        raise ValueError("amount must be greater than zero")
    if round(amount, 2) != amount:
        raise ValueError("amount can have at most 2 decimals")

    if not is_valid_month(month):
        raise ValueError("month must be in YYYY-MM format")


def add_budget(category, amount, month):
    # Same rule as Assignment 1: if this category already has a budget for
    # this month, change its amount instead of adding a second one.
    validate_budget(category, amount, month)

    connection = db.get_connection()
    try:
        cursor = connection.cursor()

        # 1. Try to update an existing budget.
        cursor.execute(
            """
            UPDATE budgets SET amount = %s
            OUTPUT INSERTED.id
            WHERE category = %s AND month = %s
            """,
            (amount, category, month),
        )
        row = cursor.fetchone()

        # 2. Insert new one if there is none.
        if row is None:
            cursor.execute(
                """
                INSERT INTO budgets (category, amount, month)
                OUTPUT INSERTED.id
                VALUES (%s, %s, %s)
                """,
                (category, amount, month),
            )
            row = cursor.fetchone()

        connection.commit()
    finally:
        connection.close()

    return {"id": row["id"], "category": category, "amount": amount, "month": month}


def get_budgets():
    connection = db.get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            "SELECT id, category, amount, month FROM budgets ORDER BY month DESC, category"
        )
        rows = cursor.fetchall()
    finally:
        connection.close()

    budgets = []
    for row in rows:
        budgets.append(
            {
                "id": row["id"],
                "category": row["category"],
                "amount": float(row["amount"]),
                "month": row["month"],
            }
        )
    return budgets


def calculate_remaining_budget(budget_amount, amount_spent):
    # round()
    return round(budget_amount - amount_spent, 2)


def get_budgets_with_spending():
    # Every budget, plus how much was spent and how much is left.
    #
    # We ask the expenses service ONCE PER MONTH, not once per budget:
    # 10 budgets in October = 1 HTTP call, not 10.
    #
    # If expenses is down, we still return the budgets, with spent and
    # remaining set to None, and spending_available set to False.
    budgets = get_budgets()

    totals_by_month = {}
    spending_available = True

    for budget in budgets:
        month = budget["month"]
        if month not in totals_by_month:
            try:
                totals_by_month[month] = expenses_client.get_monthly_totals(month)
            except expenses_client.ExpensesUnavailable as error:
                print(f"Spending unavailable: {error}")
                spending_available = False
                break  # expenses is down: no point asking again for other months

    for budget in budgets:
        if spending_available:
            totals = totals_by_month[budget["month"]]
            spent = totals.get(budget["category"], 0)
            budget["spent"] = spent
            budget["remaining"] = calculate_remaining_budget(budget["amount"], spent)
        else:
            budget["spent"] = None
            budget["remaining"] = None

    return {"budgets": budgets, "spending_available": spending_available}
