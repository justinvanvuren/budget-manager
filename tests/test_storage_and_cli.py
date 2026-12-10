"""Tests for exports, the app's data file (Practice 1 fixes) and the CLI commands."""
import shutil
from pathlib import Path

import pandas as pd
import pytest

from budget_manager import cli
from budget_manager.models import Transaction
from budget_manager.services import add_transaction, next_id
from budget_manager.storage import DataFileError, export_reports, load, save

DATA = Path(__file__).resolve().parents[1] / "data"


# ---------- export / read-back ----------

def test_export_then_read_back(tmp_path, capsys):
    source = tmp_path / "transactions.csv"
    shutil.copyfile(DATA / "sample_transactions.csv", source)
    original = source.read_bytes()

    assert cli.main(["export", str(source), "--out-dir", str(tmp_path / "out")]) == 0

    monthly = pd.read_csv(tmp_path / "out" / "monthly_summary.csv")
    assert list(monthly.columns) == ["currency", "month", "income", "expenses", "balance"]
    first = monthly.iloc[0]
    assert (first["currency"], first["month"], first["income"], first["expenses"],
            first["balance"]) == ("EUR", "2026-09", 2620.00, 1107.80, 1512.20)

    # keep_default_na=False: pandas would otherwise read the text "N/A" back as a missing value.
    # Read everything as text so the file content is compared exactly.
    ranking = pd.read_csv(tmp_path / "out" / "category_ranking.csv", keep_default_na=False,
                          dtype=str)
    assert list(ranking.columns) == ["currency", "rank", "category", "total_spent",
                                     "total_expenses", "share_of_expenses_pct"]
    assert ranking.iloc[0].tolist() == ["EUR", "1", "housing", "2850.00", "3594.34", "79.29"]
    assert ranking.iloc[3]["share_of_expenses_pct"] == "2.50"   # 2 decimals, not "2.5"
    gbp = ranking[ranking["currency"] == "GBP"].iloc[0]
    assert (gbp["rank"], gbp["share_of_expenses_pct"]) == ("", "N/A")

    assert source.read_bytes() == original        # the input file is untouched


def test_export_refuses_to_overwrite_the_source_file(tmp_path):
    source = tmp_path / "monthly_summary.csv"
    shutil.copyfile(DATA / "sample_transactions.csv", source)
    original = source.read_bytes()
    with pytest.raises(DataFileError, match="Refusing to export"):
        export_reports({"monthly_summary": pd.DataFrame()}, tmp_path, source)
    assert cli.main(["export", str(source), "--out-dir", str(tmp_path)]) == 1
    assert source.read_bytes() == original


# ---------- Practice 1 fixes: data file, ids ----------

def test_saving_keeps_rows_that_failed_to_load(tmp_path):
    path = tmp_path / "app.csv"
    shutil.copyfile(DATA / "invalid_transactions.csv", path)
    transactions, rejected, errors = load(path)
    assert [tx.id for tx in transactions] == ["T001", "T002", "T016"]
    assert len(rejected) == len(errors) == 14

    save(path, transactions, rejected)
    _, rejected_again, errors_again = load(path)
    assert rejected_again == rejected                 # identical text, nothing deleted
    assert len(errors_again) == 14
    assert '"1,200.00"' in path.read_text()           # kept exactly, not "corrected"


def test_next_id_uses_highest_id_not_row_count():
    assert next_id(["T001", "T002", "T007"]) == "T008"
    assert next_id([]) == "T001"
    assert next_id(["", "bad", "T010"]) == "T011"


def test_adding_a_duplicate_id_is_refused():
    transactions = [Transaction("T001", "2026-09-01", "income", "salary", 10.0, "EUR")]
    duplicate = Transaction("T001", "2026-09-02", "expense", "food", 5.0, "EUR")
    with pytest.raises(ValueError, match="id T001 already exists"):
        add_transaction(transactions, duplicate)
    with pytest.raises(ValueError, match="id T009 already exists"):
        add_transaction([], Transaction("T009", "2026-09-02", "expense", "food", 5.0, "EUR"),
                        reserved_ids=["T009"])      # id of a rejected row is also taken


def test_cli_add_and_undo_update_the_data_file(tmp_path, capsys):
    path = tmp_path / "app.csv"
    shutil.copyfile(DATA / "sample_transactions.csv", path)
    code = cli.main(["add", "--date", "2026-12-01", "--kind", "expense", "--category", "food",
                     "--amount", "12.50", "--currency", "EUR", "--data", str(path)])
    assert code == 0
    assert path.read_text().splitlines()[-1] == "T026,2026-12-01,expense,food,12.50,EUR"

    assert cli.main(["undo", "--data", str(path)]) == 0
    assert "Removed T026" in capsys.readouterr().out
    assert len(load(path)[0]) == 25


def test_cli_add_rejects_impossible_date(tmp_path, capsys):
    path = tmp_path / "app.csv"
    shutil.copyfile(DATA / "sample_transactions.csv", path)
    before = path.read_bytes()
    code = cli.main(["add", "--date", "2026-02-30", "--kind", "expense", "--category", "food",
                     "--amount", "5", "--currency", "EUR", "--data", str(path)])
    assert code == 1
    assert "date '2026-02-30' is not a real calendar date" in capsys.readouterr().out
    assert path.read_bytes() == before


# ---------- CLI messages for bad input files ----------

def test_cli_missing_file_and_empty_dataset(tmp_path, capsys):
    assert cli.main(["analyse", str(tmp_path / "nope.csv")]) == 1
    assert "File not found" in capsys.readouterr().err
    assert cli.main(["analyse", str(DATA / "empty_transactions.csv")]) == 1
    assert "contains no transactions" in capsys.readouterr().out


def test_cli_filter_prints_matching_rows(capsys):
    assert cli.main(["filter", str(DATA / "sample_transactions.csv"),
                     "--month", "2026-10", "--category", "food"]) == 0
    out = capsys.readouterr().out
    assert "Transactions (3)" in out
    assert "T010" in out and "T013" in out and "T023" in out
