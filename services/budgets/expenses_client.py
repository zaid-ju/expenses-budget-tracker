# Ask the expenses service for he expenses.
#
# In Assignment 1, budgets.py read the expenses table directly with SQL.
# Now it asks over HTTPS because its in another databse:
#     GET <EXPENSES_URL>/expenses/summary?month=2026-10

import os

import requests

# Stop waiting if espenses takes longer than this to answer.
# Slow expenses service would make budgets slow too.
TIMEOUT_SECONDS = 2


class ExpensesUnavailable(Exception):
    # Raised when we can't get the totals: expenses is down, too slow,
    # or gave a bad answer. The caller decides what to show instead.
    pass


def get_monthly_totals(month):
    # Returns the total spent per category, for example {"Food": 30.0}.
    base_url = os.environ.get("EXPENSES_URL", "http://localhost:8000")
    url = base_url + "/expenses/summary"

    try:
        response = requests.get(url, params={"month": month}, timeout=TIMEOUT_SECONDS)
    except requests.RequestException as error:
        raise ExpensesUnavailable(f"could not reach the expenses service: {error}")

    if response.status_code != 200:
        raise ExpensesUnavailable(f"expenses service answered {response.status_code}")

    try:
        items = response.json()["totals"]
    except (ValueError, KeyError, TypeError):
        raise ExpensesUnavailable("expenses service sent an answer we could not read")

    totals = {}
    for item in items:
        totals[item["category"]] = item["total"]
    return totals
