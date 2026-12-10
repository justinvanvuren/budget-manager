"""Validation rules for raw transaction text, used at every entry point.

The same field checks are used for:
- one transaction typed by the user (``validate``), and
- a whole CSV file loaded with pandas (``check_frame``),
so both entry points follow exactly the same documented rules and messages.

Rules (see README "Validation rules"):
- id:       required, the letter T followed by digits (e.g. T001), unique in the file
- date:     required, ISO format YYYY-MM-DD and a real calendar date (2026-02-30 is rejected)
- kind:     expense or income (case and surrounding spaces are ignored)
- category: one of models.CATEGORIES (case and surrounding spaces are ignored)
- amount:   a finite number > 0, written with digits and at most 2 decimals (18.50)
- currency: one of models.CURRENCIES (case and surrounding spaces are ignored)
"""
import math
import re
from datetime import datetime

import pandas as pd

from budget_manager.models import CATEGORIES, CURRENCIES, FIELDS, KINDS, Transaction

ID_PATTERN = re.compile(r"^T\d+$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
AMOUNT_PATTERN = re.compile(r"^\d+(\.\d{1,2})?$")


# ---------- Normalising (only unambiguous changes: spaces and letter case) ----------

def normalise(field, text):
    """Strip spaces; lower-case kind/category; upper-case currency. Nothing else is changed."""
    text = str(text).strip()
    if field in ("kind", "category"):
        return text.lower()
    if field == "currency":
        return text.upper()
    return text


# ---------- One check per field: return a problem message, or None if the value is fine ----------

def id_problem(text):
    if text == "":
        return "id is missing"
    if not ID_PATTERN.match(text):
        return f"id '{text}' must be the letter T followed by digits, e.g. T001"
    return None


def date_problem(text):
    if text == "":
        return "date is missing"
    if not DATE_PATTERN.match(text):
        return f"date '{text}' must use the format YYYY-MM-DD, e.g. 2026-09-04"
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        return f"date '{text}' is not a real calendar date"
    return None


def kind_problem(text):
    if text == "":
        return "kind is missing"
    if text not in KINDS:
        return f"kind '{text}' must be expense or income"
    return None


def category_problem(text):
    if text == "":
        return "category is missing"
    if text not in CATEGORIES:
        return f"unknown category '{text}' (allowed: {', '.join(CATEGORIES)})"
    return None


def amount_problem(text):
    if text == "":
        return "amount is missing"
    try:
        value = float(text)
    except ValueError:
        return f"amount '{text}' is not a number (use digits and a '.' for decimals, e.g. 18.50)"
    if not math.isfinite(value):
        return f"amount '{text}' is not a finite number"
    if value <= 0:
        return f"amount must be > 0 (got {text})"
    if not AMOUNT_PATTERN.match(text):
        return f"amount '{text}' must be plain digits with at most 2 decimals, e.g. 18.50"
    return None


def currency_problem(text):
    if text == "":
        return "currency is missing"
    if text not in CURRENCIES:
        return f"currency '{text}' is not supported (allowed: {', '.join(CURRENCIES)})"
    return None


CHECKS = {
    "id": id_problem,
    "date": date_problem,
    "kind": kind_problem,
    "category": category_problem,
    "amount": amount_problem,
    "currency": currency_problem,
}


# ---------- Single transaction (typed input) ----------

def row_problems(raw):
    """Return every problem found in one raw row (a dict of text values)."""
    problems = []
    for field in FIELDS:
        value = raw.get(field)
        text = "" if value is None else normalise(field, value)
        problem = CHECKS[field](text)
        if problem:
            problems.append(problem)
    return problems


def validate(raw, where="Input"):
    """Return a Transaction built from raw text, or raise ValueError listing every problem."""
    problems = row_problems(raw)
    if problems:
        raise ValueError(where + ": " + "; ".join(problems) + ".")
    clean = {field: normalise(field, raw[field]) for field in FIELDS}
    return Transaction(clean["id"], clean["date"], clean["kind"], clean["category"],
                       float(clean["amount"]), clean["currency"])


# ---------- Whole file (pandas) ----------

def missing_columns(columns):
    """Return the required columns that are not in ``columns`` (in schema order)."""
    present = set(columns)
    return [field for field in FIELDS if field not in present]


def check_frame(raw):
    """Check every row of a raw (all-text) DataFrame.

    Returns a NEW DataFrame with the same index and the columns:
    row (line number in the CSV file), the six fields (normalised text) and
    problems ('' when the row is valid). The input DataFrame is not modified.
    """
    # Missing values (NaN) become '' so they are reported as "... is missing".
    text = raw[FIELDS].fillna("").astype(str)
    clean = pd.DataFrame({field: text[field].map(lambda v, f=field: normalise(f, v))
                          for field in FIELDS}, index=raw.index)

    # One column of messages per field (None where the value is fine).
    problems = pd.DataFrame({field: clean[field].map(CHECKS[field]) for field in FIELDS},
                            index=raw.index)

    # Row numbers as they appear in the file: header is line 1, first data row is line 2.
    row_numbers = pd.Series(raw.index + 2, index=raw.index)

    # Duplicate ids: every row sharing an id is flagged (we cannot know which one is right).
    has_id = clean["id"] != ""
    duplicated = has_id & clean["id"].duplicated(keep=False)
    rows_per_id = row_numbers[duplicated].groupby(clean["id"][duplicated]).agg(
        lambda rows: ", ".join(str(r) for r in rows))
    problems["duplicate"] = None
    problems.loc[duplicated, "duplicate"] = [
        f"duplicate id '{tx_id}' (rows {rows_per_id[tx_id]})" for tx_id in clean["id"][duplicated]
    ]

    result = clean.copy()
    result.insert(0, "row", row_numbers)
    # Join all messages of a row into one readable text ('' = valid row).
    result["problems"] = ["; ".join(m for m in messages if isinstance(m, str))
                          for messages in problems.itertuples(index=False)]
    return result


def split_checked(checked):
    """Split the output of check_frame into (valid rows, invalid rows)."""
    is_valid = checked["problems"] == ""
    return checked[is_valid], checked[~is_valid]
