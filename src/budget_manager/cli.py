"""Command-line interface: subcommands and the interactive menu.

This is the only module that uses input() and print(). It reads arguments, calls the
storage / validation / analysis / services functions and prints their results.
"""
import argparse
import sys

import pandas as pd

from budget_manager import analysis
from budget_manager.models import CATEGORIES, CURRENCIES, KINDS
from budget_manager.services import add_transaction, next_id, undo_last
from budget_manager.storage import (DataFileError, ensure_data_file, export_reports,
                                    export_targets, load, read_transactions_csv, save)
from budget_manager.validation import check_frame, split_checked, validate

DATA_FILE = "data/transactions.csv"
SAMPLE_FILE = "data/sample_transactions.csv"
EXPORT_DIR = "exports"


# ---------------------------------------------------------------- printing helpers

def print_table(title, table):
    print(f"\n== {title} ==")
    if table.empty:
        print("(nothing to show)")
    else:
        # Money with 2 decimals; a missing value (the rank of an "N/A" row) is shown as blank.
        shown = table.copy()
        for column in shown.columns:
            if shown[column].dtype == "float64":
                shown[column] = shown[column].map("{:.2f}".format)
            elif shown[column].isna().any():
                shown[column] = shown[column].map(lambda v: "" if pd.isna(v) else str(v))
        print(shown.to_string(index=False))


def print_transactions(df):
    shown = df.copy()
    shown["date"] = shown["date"].dt.strftime("%Y-%m-%d")
    print_table(f"Transactions ({len(df)})", shown[["id", "date", "kind", "category",
                                                    "amount", "currency"]])


# ---------------------------------------------------------------- analysis commands (pandas)

def load_for_analysis(path):
    """Read and check a file, print the data-quality report and return the valid rows typed.

    Returns None (after printing why) when there is nothing to analyse.
    """
    raw = read_transactions_csv(path)
    if raw.empty:
        print(f"'{path}' contains no transactions (only a header line). Nothing to analyse.")
        return None

    valid, invalid = split_checked(check_frame(raw))
    print(f"Read {len(raw)} rows from '{path}': {len(valid)} valid, {len(invalid)} invalid.")
    if not invalid.empty:
        print("Invalid rows are left out of the analysis. The file itself is NOT changed:")
        for r in invalid.itertuples():
            print(f"  Row {r.row}: {r.problems}.")
        if invalid["problems"].str.contains("duplicate id").any():
            print("  Note: when an id appears more than once, ALL rows with that id are left out,"
                  " because the program cannot tell which one is correct. Fix the file and re-run.")
    if valid.empty:
        print("There are no valid transactions to analyse.")
        return None
    return analysis.prepare(valid)


def print_analysis(df):
    print("\nAll amounts are calculated separately for each currency (never added together).")
    print_table("Overview", analysis.overview(df))
    print_table("Monthly summary", analysis.monthly_summary(df))
    print_table("Expense ranking and share of total expenses "
                "(denominator = total_expenses of the same currency)",
                analysis.category_percentages(df))


def cmd_analyse(args):
    df = load_for_analysis(args.file)
    if df is None:
        return 1
    print_analysis(df)
    return 0


def cmd_filter(args):
    if args.month is None and args.category is None:
        print("Error: give --month YYYY-MM and/or --category NAME.", file=sys.stderr)
        return 2
    month, category = analysis.check_filters(args.month, args.category)
    df = load_for_analysis(args.file)
    if df is None:
        return 1
    selected = analysis.filter_transactions(df, month, category)
    description = " and ".join(part for part in (
        f"month {month}" if month else "", f"category {category}" if category else "") if part)
    print(f"\nFilter: {description}")
    if selected.empty:
        print("No valid transactions match this filter.")
        return 0
    print_transactions(selected)
    print_table("Overview of the filtered transactions", analysis.overview(selected))
    return 0


def cmd_export(args):
    month, category = analysis.check_filters(args.month, args.category)
    export_targets(args.out_dir, args.file)     # fail early if it would overwrite the input
    df = load_for_analysis(args.file)
    if df is None:
        print("Nothing was exported.")
        return 1
    if month or category:
        df = analysis.filter_transactions(df, month, category)
        if df.empty:
            print("No valid transactions match this filter. Nothing was exported.")
            return 1
    reports = {
        "monthly_summary": analysis.monthly_summary(df),
        "category_ranking": analysis.category_percentages(df),
    }
    for path in export_reports(reports, args.out_dir, args.file):
        print(f"Exported {path}")
    return 0


# ---------------------------------------------------------------- app commands (data file)

def open_data_file(path):
    """Load the app's data file (created from the sample on first run) and report skipped rows."""
    if ensure_data_file(path, SAMPLE_FILE):
        print(f"First run: copied '{SAMPLE_FILE}' to '{path}'.")
    transactions, rejected, errors = load(path)
    for message in errors:
        print("Skipped (kept unchanged in the file):", message)
    return transactions, rejected


def add_from_input(path, transactions, rejected, raw):
    """Validate raw text, add it and save. Returns True when the transaction was added."""
    raw["id"] = next_id([tx.id for tx in transactions] + [row["id"] for row in rejected])
    try:
        tx = validate(raw)
        add_transaction(transactions, tx, [row["id"] for row in rejected])
    except ValueError as error:
        print("Not added:", error)
        return False
    save(path, transactions, rejected)
    print(f"Added {tx.id}: {tx.date} {tx.kind} {tx.category} {tx.amount:.2f} {tx.currency}")
    return True


def list_transactions(transactions):
    if not transactions:
        print("No transactions.")
    for tx in transactions:
        print(tx.id, tx.date, tx.kind, tx.category, f"{tx.signed_amount():.2f}", tx.currency)


def report(transactions):
    if not transactions:
        print("No transactions to report.")
        return
    print_table("Overview (per currency)",
                analysis.overview(analysis.frame_from_transactions(transactions)))


def undo(path, transactions, rejected):
    removed = undo_last(transactions)
    if removed is None:
        print("Nothing to undo.")
    else:
        save(path, transactions, rejected)   # keep the file in sync
        print("Removed", removed.id)


def cmd_add(args):
    transactions, rejected = open_data_file(args.data)
    raw = {"date": args.date, "kind": args.kind, "category": args.category,
           "amount": args.amount, "currency": args.currency}
    return 0 if add_from_input(args.data, transactions, rejected, raw) else 1


def cmd_list(args):
    transactions, _ = open_data_file(args.data)
    list_transactions(transactions)
    return 0


def cmd_report(args):
    transactions, _ = open_data_file(args.data)
    report(transactions)
    return 0


def cmd_undo(args):
    transactions, rejected = open_data_file(args.data)
    undo(args.data, transactions, rejected)
    return 0


def cmd_menu(args):
    path = args.data
    transactions, rejected = open_data_file(path)
    print("Loaded", len(transactions), "transactions from", path)

    while True:
        choice = input("\n1) Add  2) List  3) Report  4) Undo  5) Analyse  q) Quit: ").strip()
        if choice == "1":
            raw = {
                "date": input("Date (YYYY-MM-DD): "),
                "kind": input(f"Kind ({'/'.join(KINDS)}): "),
                "category": input(f"Category ({', '.join(CATEGORIES)}): "),
                "amount": input("Amount (e.g. 18.50): "),
                "currency": input(f"Currency ({'/'.join(CURRENCIES)}): "),
            }
            add_from_input(path, transactions, rejected, raw)
        elif choice == "2":
            list_transactions(transactions)
        elif choice == "3":
            report(transactions)
        elif choice == "4":
            undo(path, transactions, rejected)
        elif choice == "5":
            if transactions:
                print_analysis(analysis.frame_from_transactions(transactions))
            else:
                print("No transactions to analyse.")
        elif choice == "q":
            print("Goodbye.")
            return 0
        else:
            print("Please choose 1, 2, 3, 4, 5 or q.")


# ---------------------------------------------------------------- argument parsing

def build_parser():
    parser = argparse.ArgumentParser(
        prog="budget-manager",
        description="Personal budget manager. Without a command, the interactive menu starts.")
    sub = parser.add_subparsers(dest="command")

    def data_option(p):
        p.add_argument("--data", default=DATA_FILE,
                       help=f"the app's data file (default: {DATA_FILE})")

    p = sub.add_parser("analyse", help="check a CSV file and print overview, monthly summary, "
                                       "expense ranking and category percentages")
    p.add_argument("file", help="transaction CSV file to analyse (it is never modified)")
    p.set_defaults(func=cmd_analyse)

    p = sub.add_parser("filter", help="show transactions of a year-month and/or category")
    p.add_argument("file", help="transaction CSV file")
    p.add_argument("--month", help="year-month, e.g. 2026-10")
    p.add_argument("--category", help=f"one of: {', '.join(CATEGORIES)}")
    p.set_defaults(func=cmd_filter)

    p = sub.add_parser("export", help="export the monthly summary and category ranking as CSV")
    p.add_argument("file", help="transaction CSV file")
    p.add_argument("--out-dir", default=EXPORT_DIR, help=f"output folder (default: {EXPORT_DIR})")
    p.add_argument("--month", help="only export this year-month, e.g. 2026-10")
    p.add_argument("--category", help="only export this category")
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("add", help="add one transaction to the data file")
    p.add_argument("--date", required=True, help="YYYY-MM-DD")
    p.add_argument("--kind", required=True, help="expense or income")
    p.add_argument("--category", required=True, help=f"one of: {', '.join(CATEGORIES)}")
    p.add_argument("--amount", required=True, help="positive number, e.g. 18.50")
    p.add_argument("--currency", required=True, help=f"one of: {', '.join(CURRENCIES)}")
    data_option(p)
    p.set_defaults(func=cmd_add)

    for name, func, text in [("list", cmd_list, "list the transactions in the data file"),
                             ("report", cmd_report, "income, expenses and balance per currency"),
                             ("undo", cmd_undo, "remove the most recently added transaction"),
                             ("menu", cmd_menu, "start the interactive menu")]:
        p = sub.add_parser(name, help=text)
        data_option(p)
        p.set_defaults(func=func)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.command is None:
        args = build_parser().parse_args(["menu"])
    try:
        return args.func(args)
    except (DataFileError, ValueError) as error:
        print("Error:", error, file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nGoodbye.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
