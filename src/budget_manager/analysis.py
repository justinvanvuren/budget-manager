"""pandas analysis of VALID transactions. No input(), print() or files in this module.

Every monetary total and percentage is calculated per currency:
amounts in different currencies are never added together.
"""
import re

import pandas as pd

from budget_manager.models import CATEGORIES, FIELDS, KINDS

MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
NOT_AVAILABLE = "N/A"


def prepare(valid):
    """Turn valid text rows into typed columns and add the derived 'month' column (YYYY-MM)."""
    columns = [c for c in ["row"] + FIELDS if c in valid.columns]
    df = valid[columns].copy()
    df["date"] = pd.to_datetime(df["date"], format="%Y-%m-%d")
    df["amount"] = pd.to_numeric(df["amount"]).astype(float)
    df["month"] = df["date"].dt.to_period("M").astype(str)
    return df


def frame_from_transactions(transactions):
    """Build the analysis DataFrame from Transaction objects (used by the interactive app)."""
    return prepare(pd.DataFrame([tx.to_dict() for tx in transactions], columns=FIELDS))


def _income_expenses(df, keys):
    """Sum income and expenses per group of ``keys`` and add balance = income - expenses."""
    columns = keys + ["income", "expenses", "balance"]
    if df.empty:
        return pd.DataFrame(columns=columns)
    totals = (
        df.groupby(keys + ["kind"])["amount"].sum()
        .unstack("kind", fill_value=0.0)
        .reindex(columns=KINDS, fill_value=0.0)          # a group may have no income or no expenses
        .rename(columns={"expense": "expenses"})
    )
    totals["balance"] = totals["income"] - totals["expenses"]
    return totals.round(2).reset_index()[columns]


def overview(df):
    """Per currency: number of transactions, total income, total expenses and balance."""
    if df.empty:
        return pd.DataFrame(columns=["currency", "transactions", "income", "expenses", "balance"])
    counts = df.groupby("currency").size().rename("transactions").reset_index()
    return counts.merge(_income_expenses(df, ["currency"]), on="currency")


def monthly_summary(df):
    """Per currency and year-month: income, expenses and balance, in date order."""
    return _income_expenses(df, ["currency", "month"]).sort_values(
        ["currency", "month"], ignore_index=True)


def expense_ranking(df):
    """Per currency: total spending by category, highest first (ties sorted by name)."""
    columns = ["currency", "rank", "category", "total_spent"]
    expenses = df[df["kind"] == "expense"]
    if expenses.empty:
        return pd.DataFrame(columns=columns)
    ranking = (
        expenses.groupby(["currency", "category"], as_index=False)["amount"].sum()
        .rename(columns={"amount": "total_spent"})
        .sort_values(["currency", "total_spent", "category"], ascending=[True, False, True],
                     ignore_index=True)
    )
    ranking["total_spent"] = ranking["total_spent"].round(2)
    ranking["rank"] = ranking.groupby("currency").cumcount() + 1
    return ranking[columns]


def category_percentages(df):
    """Each category's share of total expenses, per currency.

    Denominator: the total of all expense transactions in the SAME currency
    (shown in the column 'total_expenses'). A currency that has transactions but
    zero expenses gets one row with share 'N/A' instead of dividing by zero.

    The share is text with exactly 2 decimals (e.g. "2.50"), so that a number and
    "N/A" can be shown in the same column in the same way on screen and in the CSV.
    """
    ranking = expense_ranking(df)
    totals = ranking.groupby("currency")["total_spent"].transform("sum")
    ranking["total_expenses"] = totals.round(2)
    shares = ranking["total_spent"] / totals * 100
    ranking["share_of_expenses_pct"] = shares.map(lambda share: f"{share:.2f}").astype(object)

    without_expenses = sorted(set(df["currency"]) - set(ranking["currency"]))
    na_rows = pd.DataFrame({
        "currency": without_expenses,
        "rank": [pd.NA] * len(without_expenses),
        "category": ["(no expenses)"] * len(without_expenses),
        "total_spent": [0.0] * len(without_expenses),
        "total_expenses": [0.0] * len(without_expenses),
        "share_of_expenses_pct": [NOT_AVAILABLE] * len(without_expenses),
    })
    parts = [part for part in (ranking, na_rows) if not part.empty]
    if not parts:
        return pd.DataFrame(columns=list(na_rows.columns))
    result = pd.concat(parts, ignore_index=True)
    result["rank"] = result["rank"].astype("Int64")
    return result.sort_values(["currency", "rank"], na_position="last", ignore_index=True)


def check_filters(month=None, category=None):
    """Return (month, category) cleaned, or raise ValueError with a clear message."""
    if month is not None:
        month = month.strip()
        if not MONTH_PATTERN.match(month):
            raise ValueError(f"month '{month}' must use the format YYYY-MM, e.g. 2026-10.")
    if category is not None:
        category = category.strip().lower()
        if category not in CATEGORIES:
            raise ValueError(f"unknown category '{category}' (allowed: {', '.join(CATEGORIES)}).")
    return month, category


def filter_transactions(df, month=None, category=None):
    """Return the transactions of the given year-month and/or category (None = no filter)."""
    month, category = check_filters(month, category)
    mask = pd.Series(True, index=df.index)
    if month is not None:
        mask &= df["month"] == month
    if category is not None:
        mask &= df["category"] == category
    return df[mask]
