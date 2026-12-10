"""Tests for the pandas analysis: normal summaries, filters, currency separation and boundaries.

Expected values were calculated by hand from data/sample_transactions.csv
(see the comments next to each number).
"""
from pathlib import Path

import pandas as pd
import pytest

from budget_manager import analysis
from budget_manager.models import Transaction
from budget_manager.storage import read_transactions_csv
from budget_manager.validation import check_frame, split_checked

DATA = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture
def sample():
    valid, invalid = split_checked(check_frame(read_transactions_csv(DATA / "sample_transactions.csv")))
    assert len(invalid) == 0
    return analysis.prepare(valid)


def small_frame(rows):
    """Build an analysis frame from (date, kind, category, amount, currency) tuples."""
    return analysis.frame_from_transactions([
        Transaction(f"T{i:03d}", date, kind, category, amount, currency)
        for i, (date, kind, category, amount, currency) in enumerate(rows, start=1)
    ])


# ---------- normal summary ----------

def test_overview_of_sample_file_is_correct_per_currency(sample):
    result = analysis.overview(sample).set_index("currency")
    # EUR: 20 rows; income 3 x 2500 + 120 = 7620; expenses 3 x 950 + food 339.35
    #      + leisure 225 + transport 90 + other 89.99 = 3594.34
    assert result.loc["EUR"].to_dict() == {
        "transactions": 20, "income": 7620.00, "expenses": 3594.34, "balance": 4025.66}
    # USD: income 400; expenses 150 + 42.60 + 25 = 217.60
    assert result.loc["USD"].to_dict() == {
        "transactions": 4, "income": 400.00, "expenses": 217.60, "balance": 182.40}
    assert result.loc["GBP"].to_dict() == {
        "transactions": 1, "income": 200.00, "expenses": 0.00, "balance": 200.00}


def test_monthly_summary_groups_by_currency_and_year_month(sample):
    result = analysis.monthly_summary(sample)
    assert list(result.columns) == ["currency", "month", "income", "expenses", "balance"]
    rows = [tuple(r) for r in result.itertuples(index=False)]
    assert rows == [
        ("EUR", "2026-09", 2620.00, 1107.80, 1512.20),   # 950 + 18.50 + 64.30 + 30 + 45
        ("EUR", "2026-10", 2500.00, 1317.49, 1182.51),   # 950 + 72.40 + 30 + 120 + 55.10 + 89.99
        ("EUR", "2026-11", 2500.00, 1169.05, 1330.95),   # 950 + 81.25 + 30 + 60 + 47.80
        ("GBP", "2026-11", 200.00, 0.00, 200.00),
        ("USD", "2026-10", 400.00, 192.60, 207.40),
        ("USD", "2026-11", 0.00, 25.00, -25.00),
    ]


def test_expense_ranking_and_percentages(sample):
    result = analysis.category_percentages(sample)
    eur = result[result["currency"] == "EUR"]
    assert list(eur["category"]) == ["housing", "food", "leisure", "transport", "other"]
    assert list(eur["total_spent"]) == [2850.00, 339.35, 225.00, 90.00, 89.99]
    assert set(eur["total_expenses"]) == {3594.34}          # the stated denominator
    assert list(eur["share_of_expenses_pct"]) == [
        "79.29", "9.44", "6.26", "2.50", "2.50"]             # e.g. 2850 / 3594.34 * 100
    usd = result[result["currency"] == "USD"]
    assert list(usd["share_of_expenses_pct"]) == ["68.93", "19.58", "11.49"]  # of 217.60


# ---------- currency separation ----------

def test_currencies_are_never_added_together():
    df = small_frame([
        ("2026-09-01", "expense", "food", 10.00, "EUR"),
        ("2026-09-02", "expense", "food", 30.00, "USD"),
    ])
    result = analysis.category_percentages(df).set_index("currency")
    # Each currency is 100% of its OWN expenses; 10 + 30 = 40 is never used.
    assert result.loc["EUR", "total_expenses"] == 10.00
    assert result.loc["USD", "total_expenses"] == 30.00
    assert result.loc["EUR", "share_of_expenses_pct"] == "100.00"
    assert result.loc["USD", "share_of_expenses_pct"] == "100.00"


# ---------- filter ----------

def test_filter_by_month_and_category(sample):
    result = analysis.filter_transactions(sample, month="2026-10", category="food")
    assert list(result["id"]) == ["T010", "T013", "T023"]
    totals = analysis.overview(result).set_index("currency")["expenses"].to_dict()
    assert totals == {"EUR": 127.50, "USD": 42.60}           # 72.40 + 55.10 ; 42.60


def test_filter_by_month_only(sample):
    result = analysis.filter_transactions(sample, month="2026-09")
    assert list(result["id"]) == ["T001", "T002", "T003", "T004", "T005", "T006", "T007"]


@pytest.mark.parametrize("month, category, message", [
    ("2026-13", None, "month '2026-13' must use the format YYYY-MM"),
    ("10/2026", None, "must use the format YYYY-MM"),
    (None, "crypto", "unknown category 'crypto'"),
])
def test_filter_rejects_invalid_arguments(sample, month, category, message):
    with pytest.raises(ValueError, match=message):
        analysis.filter_transactions(sample, month=month, category=category)


# ---------- boundary cases ----------

def test_zero_total_expenses_shows_na_instead_of_dividing_by_zero():
    df = small_frame([("2026-09-01", "income", "salary", 1000.00, "EUR")])
    result = analysis.category_percentages(df)
    assert len(result) == 1
    row = result.iloc[0]
    assert row["currency"] == "EUR"
    assert row["total_expenses"] == 0.0
    assert row["share_of_expenses_pct"] == "N/A"
    assert pd.isna(row["rank"])                              # no rank: nothing was spent


def test_month_with_only_expenses_has_zero_income_and_negative_balance():
    df = small_frame([("2026-11-30", "expense", "transport", 25.00, "USD")])
    rows = [tuple(r) for r in analysis.monthly_summary(df).itertuples(index=False)]
    assert rows == [("USD", "2026-11", 0.0, 25.0, -25.0)]


def test_empty_frame_gives_empty_reports():
    df = analysis.frame_from_transactions([])
    assert analysis.overview(df).empty
    assert analysis.monthly_summary(df).empty
    assert analysis.category_percentages(df).empty
    assert isinstance(analysis.filter_transactions(df, month="2026-09"), pd.DataFrame)
