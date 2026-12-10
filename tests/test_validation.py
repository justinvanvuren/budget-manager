"""Tests for data quality: invalid rows, duplicates, schema and file problems."""
from pathlib import Path

import pytest

from budget_manager.storage import DataFileError, read_transactions_csv
from budget_manager.validation import check_frame, split_checked, validate

DATA = Path(__file__).resolve().parents[1] / "data"


def raw_row(**changes):
    row = {"id": "T001", "date": "2026-09-04", "kind": "expense", "category": "food",
           "amount": "18.50", "currency": "EUR"}
    row.update(changes)
    return row


# ---------- single rows ----------

def test_valid_row_is_normalised_but_not_otherwise_changed():
    tx = validate(raw_row(kind=" Expense ", category="FOOD", currency="eur"))
    assert (tx.id, tx.date, tx.kind, tx.category, tx.amount, tx.currency) == (
        "T001", "2026-09-04", "expense", "food", 18.50, "EUR")


@pytest.mark.parametrize("changes, message", [
    ({"amount": "0"}, "Row 4: amount must be > 0 (got 0)."),                   # boundary
    ({"amount": "-12.00"}, "Row 4: amount must be > 0 (got -12.00)."),
    ({"amount": "nan"}, "Row 4: amount 'nan' is not a finite number."),
    ({"amount": "inf"}, "Row 4: amount 'inf' is not a finite number."),
    ({"amount": "12.345"}, "Row 4: amount '12.345' must be plain digits with at most 2 decimals, e.g. 18.50."),
    ({"date": "2026-02-30"}, "Row 4: date '2026-02-30' is not a real calendar date."),
    ({"date": "2026-9-4"}, "Row 4: date '2026-9-4' must use the format YYYY-MM-DD, e.g. 2026-09-04."),
    ({"category": "crypto"}, "Row 4: unknown category 'crypto' (allowed: food, transport, housing, leisure, salary, other)."),
    ({"currency": ""}, "Row 4: currency is missing."),
])
def test_invalid_values_are_rejected_with_actionable_messages(changes, message):
    with pytest.raises(ValueError) as error:
        validate(raw_row(**changes), "Row 4")
    assert str(error.value) == message


def test_leap_day_is_valid_only_in_leap_years():
    assert validate(raw_row(date="2028-02-29")).date == "2028-02-29"
    with pytest.raises(ValueError, match="not a real calendar date"):
        validate(raw_row(date="2026-02-29"))


def test_smallest_positive_amount_is_accepted():
    assert validate(raw_row(amount="0.01")).amount == 0.01


# ---------- the invalid sample file ----------

def test_invalid_sample_file_reports_every_bad_row():
    raw = read_transactions_csv(DATA / "invalid_transactions.csv")
    valid, invalid = split_checked(check_frame(raw))

    assert list(valid["id"]) == ["T001", "T002", "T016"]
    problems = dict(zip(invalid["row"], invalid["problems"]))
    assert problems == {
        4: "duplicate id 'T003' (rows 4, 5)",
        5: "duplicate id 'T003' (rows 4, 5)",
        6: "date '2026-02-30' is not a real calendar date",
        7: "date '09/06/2026' must use the format YYYY-MM-DD, e.g. 2026-09-04",
        8: "amount must be > 0 (got -12.00)",
        9: "amount 'abc' is not a number (use digits and a '.' for decimals, e.g. 18.50)",
        10: "amount must be > 0 (got 0)",
        11: "amount 'nan' is not a finite number",
        12: "unknown category 'crypto' (allowed: food, transport, housing, leisure, salary, other)",
        13: "kind 'refund' must be expense or income",
        14: "currency 'BTC' is not supported (allowed: EUR, USD, GBP)",
        15: "amount '1,200.00' is not a number (use digits and a '.' for decimals, e.g. 18.50)",
        16: "id is missing",
        17: "currency is missing",
    }


def test_checking_does_not_modify_the_loaded_data():
    raw = read_transactions_csv(DATA / "invalid_transactions.csv")
    before = raw.copy()
    check_frame(raw)
    assert raw.equals(before)


def test_all_rows_sharing_a_duplicate_id_are_invalid(tmp_path):
    path = tmp_path / "dups.csv"
    path.write_text("id,date,kind,category,amount,currency\n"
                    "T001,2026-09-01,income,salary,100.00,EUR\n"
                    "T002,2026-09-02,expense,food,5.00,EUR\n"
                    "T001,2026-09-03,expense,food,7.00,EUR\n")
    valid, invalid = split_checked(check_frame(read_transactions_csv(path)))
    assert list(valid["id"]) == ["T002"]
    assert list(invalid["row"]) == [2, 4]


# ---------- file problems ----------

def test_missing_file_gives_clear_message(tmp_path):
    with pytest.raises(DataFileError, match="File not found"):
        read_transactions_csv(tmp_path / "nope.csv")


def test_completely_empty_file_gives_clear_message(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_text("")
    with pytest.raises(DataFileError, match="is empty"):
        read_transactions_csv(path)


def test_header_only_file_is_an_empty_dataset():
    assert read_transactions_csv(DATA / "empty_transactions.csv").empty


def test_missing_columns_are_reported_by_name(tmp_path):
    path = tmp_path / "cols.csv"
    path.write_text("id,date,kind,amount\nT001,2026-09-01,income,5\n")
    with pytest.raises(DataFileError, match=r"missing required column\(s\): category, currency"):
        read_transactions_csv(path)
