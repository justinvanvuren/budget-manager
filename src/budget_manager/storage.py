"""File input/output: read transaction CSVs, save the app's data file and export reports.

No calculations and no input()/print() in this module.
"""
import os
import shutil
import tempfile
from pathlib import Path

import pandas as pd

from budget_manager.models import FIELDS, Transaction
from budget_manager.validation import check_frame, missing_columns, split_checked


class DataFileError(Exception):
    """A transaction file cannot be used at all (missing, empty, unreadable or wrong columns)."""


def read_transactions_csv(path):
    """Read a CSV into a DataFrame where every value is text (blank cells become NaN).

    Raises DataFileError with a clear message if the file is missing, empty,
    not valid CSV, or lacks one of the six required columns.
    A file with only a header line is returned as an empty DataFrame.
    """
    path = Path(path)
    if not path.exists():
        raise DataFileError(f"File not found: '{path}'. Check the path and try again.")
    if not path.is_file():
        raise DataFileError(f"'{path}' is not a file.")
    try:
        raw = pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""],
                          skip_blank_lines=False)
    except pd.errors.EmptyDataError:
        raise DataFileError(f"'{path}' is empty. Expected a header line: {','.join(FIELDS)}")
    except (pd.errors.ParserError, UnicodeDecodeError) as error:
        raise DataFileError(f"'{path}' could not be read as a CSV file: {error}")

    raw.columns = [str(column).strip().lower() for column in raw.columns]
    missing = missing_columns(raw.columns)
    if missing:
        raise DataFileError(
            f"'{path}' is missing required column(s): {', '.join(missing)}. "
            f"Expected columns: {','.join(FIELDS)}"
        )
    # Ignore completely blank lines but keep the original index, so row numbers stay correct.
    return raw.dropna(how="all")


def load(path):
    """Load the app's data file.

    Returns (transactions, rejected_rows, errors):
    - transactions: list of valid Transaction objects
    - rejected_rows: the invalid rows exactly as they were in the file (dicts of text),
      so that ``save`` can write them back unchanged instead of deleting them
    - errors: one message per invalid row, e.g. "Row 4: amount must be > 0 (got -12.00)"
    """
    raw = read_transactions_csv(path)
    valid, invalid = split_checked(check_frame(raw))
    transactions = [
        Transaction(r.id, r.date, r.kind, r.category, float(r.amount), r.currency)
        for r in valid.itertuples()
    ]
    rejected_rows = raw.loc[invalid.index, FIELDS].fillna("").to_dict("records")
    errors = [f"Row {r.row}: {r.problems}." for r in invalid.itertuples()]
    return transactions, rejected_rows, errors


def save(path, transactions, rejected_rows=()):
    """Write valid transactions, then the rejected rows unchanged, to the CSV.

    The file is written to a temporary file first and then moved into place,
    so a crash while saving cannot leave a half-written data file.
    """
    rows = [tx.to_dict() for tx in transactions] + list(rejected_rows)
    frame = pd.DataFrame(rows, columns=FIELDS)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    os.close(handle)
    try:
        frame.to_csv(temp_name, index=False)
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.remove(temp_name)


def ensure_data_file(data_path, sample_path):
    """On first run, copy the sample file (byte for byte) to the app's data file."""
    data_path = Path(data_path)
    if data_path.exists():
        return False
    if not Path(sample_path).exists():
        raise DataFileError(f"Neither '{data_path}' nor the sample file '{sample_path}' exists.")
    data_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(sample_path, data_path)
    return True


REPORT_NAMES = ["monthly_summary", "category_ranking"]


def export_targets(out_dir, source_path, names=REPORT_NAMES):
    """Return {name: out_dir/<name>.csv}; raise DataFileError if one is the source file."""
    out_dir = Path(out_dir)
    source = Path(source_path).resolve()
    targets = {name: out_dir / f"{name}.csv" for name in names}
    for target in targets.values():
        if target.resolve() == source:
            raise DataFileError(
                f"Refusing to export to '{target}': that is the original transaction file. "
                "Choose another --out-dir."
            )
    return targets


def export_reports(reports, out_dir, source_path):
    """Write each report DataFrame to ``out_dir/<name>.csv`` and return the written paths.

    ``reports`` is a dict like {"monthly_summary": DataFrame, ...}.
    Refuses (DataFileError) to write over the source transaction file.
    """
    targets = export_targets(out_dir, source_path, list(reports))
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    for name, target in targets.items():
        reports[name].to_csv(target, index=False, float_format="%.2f")
    return list(targets.values())
