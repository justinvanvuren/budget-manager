# Personal Budget Manager (Release 2: pandas)

Owner: Justin Van Vuren

Reviewed commit: 1880465

A command-line budget manager. Release 1 added, listed, reported and undid transactions.
Release 2 fixes the Release 1 feedback and adds a pandas analysis of a transaction CSV file:
data-quality checks, an overview, a monthly summary, an expense ranking with category
percentages, a filtered view and CSV exports. Every total is calculated **separately per currency**.

## Setup

Install [uv](https://docs.astral.sh/uv/), then in the project folder run:

```bash
uv sync
```

This installs Python 3.12, pandas and pytest. Run all commands from the project folder.

## Commands

| What | Command |
|---|---|
| Analyse a file | `uv run budget-manager analyse data/sample_transactions.csv` |
| Filter by month and/or category | `uv run budget-manager filter data/sample_transactions.csv --month 2026-10 --category food` |
| Export the reports | `uv run budget-manager export data/sample_transactions.csv --out-dir exports` |
| Add a transaction | `uv run budget-manager add --date 2026-12-01 --kind expense --category food --amount 12.50 --currency EUR` |
| List / report / undo | `uv run budget-manager list`, `uv run budget-manager report`, `uv run budget-manager undo` |
| Interactive menu | `uv run budget-manager` |

`analyse`, `filter` and `export` work on any transaction CSV and **never modify it**. `export`
also accepts `--month` and `--category`. The other commands use the app's data file
`data/transactions.csv` (change it with `--data PATH`), which is copied from the sample file on
the first run. Run `uv run budget-manager --help` for all options.

## Examples

### Analyse (excerpt)

```
$ uv run budget-manager analyse data/sample_transactions.csv
Read 25 rows from 'data/sample_transactions.csv': 25 valid, 0 invalid.

== Overview ==
currency  transactions  income expenses balance
     EUR            20 7620.00  3594.34 4025.66
     GBP             1  200.00     0.00  200.00
     USD             4  400.00   217.60  182.40

== Expense ranking and share of total expenses (denominator = total_expenses of the same currency) ==
currency rank      category total_spent total_expenses share_of_expenses_pct
     EUR    1       housing     2850.00        3594.34                 79.29
     EUR    2          food      339.35        3594.34                  9.44
     ...
     GBP      (no expenses)        0.00           0.00                   N/A
     USD    1       leisure      150.00         217.60                 68.93
     ...
```

The full output also includes the monthly summary (income, expenses and balance per currency and month).

### Invalid data (excerpt)

```
$ uv run budget-manager analyse data/invalid_transactions.csv
Read 17 rows from 'data/invalid_transactions.csv': 3 valid, 14 invalid.
Invalid rows are left out of the analysis. The file itself is NOT changed:
  Row 4: duplicate id 'T003' (rows 4, 5).
  Row 5: duplicate id 'T003' (rows 4, 5).
  Row 6: date '2026-02-30' is not a real calendar date.
  Row 8: amount must be > 0 (got -12.00).
  Row 12: unknown category 'crypto' (allowed: food, transport, housing, leisure, salary, other).
  ...
```

A missing file, a header-only file or missing columns stop with a clear `Error: ...` message and exit code 1.

### Filter

```
$ uv run budget-manager filter data/sample_transactions.csv --month 2026-10 --category food
...
== Transactions (3) ==
  id       date    kind category amount currency
T010 2026-10-05 expense     food  72.40      EUR
T013 2026-10-21 expense     food  55.10      EUR
T023 2026-10-14 expense     food  42.60      USD
```

### Export

```
$ uv run budget-manager export data/sample_transactions.csv --out-dir exports
Exported exports/monthly_summary.csv
Exported exports/category_ranking.csv
```

The example exports are in [exports/](exports/). The column names are
`currency, month, income, expenses, balance` and
`currency, rank, category, total_spent, total_expenses, share_of_expenses_pct`.
Export refuses to write if an output path is the input file.

## Validation rules

| Field | Rule |
|---|---|
| id | `T` followed by digits (e.g. `T001`), unique in the file |
| date | `YYYY-MM-DD` and a real calendar date |
| kind | `expense` or `income` |
| category | `food, transport, housing, leisure, salary, other` |
| amount | Finite number > 0, at most 2 decimals |
| currency | `EUR, USD, GBP` |

Only spaces and letter case are cleaned. Anything ambiguous (`09/06/2026`, `1,200.00`) is
rejected, and all rows that share an id are rejected. In the app's data file, rows that fail to
load are kept unchanged when the file is saved. [DESIGN.md](DESIGN.md) explains why.

Sample files: `data/sample_transactions.csv` (25 valid rows, Sept to Nov 2026, 3 currencies),
`data/invalid_transactions.csv` (14 invalid cases) and `data/empty_transactions.csv` (header only).

## Tests

```bash
uv run pytest -v
```

The 40 tests in `tests/` have hand-calculated expected values. They cover:

- **Normal summary:** overview, monthly summary and ranking of the sample file
- **Filter:** month and category filters, and invalid filter values
- **Boundary:** zero expenses gives `N/A`, amount `0` vs `0.01`, leap days, empty dataset
- **Invalid data:** the expected message for every bad row, duplicates, file and column errors
- **Export/read-back:** the exports are read back and compared; the input file is unchanged

## Interpretation (sample data)

1. **Housing dominates spending.** In EUR, housing is 2850.00 of 3594.34 total expenses, or **79.29%**. Food is second at 9.44%.
2. **Every EUR month was positive.** Over the three months, 4025.66 of 7620.00 EUR income was kept (**52.8%**). October had the lowest balance (1182.51).
3. **Limitation:** the data is a small, made-up three-month sample, and currencies cannot be combined without exchange rates. The USD and GBP figures (4 rows and 1 row) are too small to support conclusions.

## Known limitations

- Only EUR, USD and GBP, and no currency conversion.
- Categories are a fixed list; adding one means changing `models.py`.
- Percentages are rounded to 2 decimals, so a currency's shares may add up to 99.99 or 100.01.
- When the app saves its data file, rejected rows move after the valid rows, and extra columns are dropped.
- Undo removes the last valid row in the file.
- Paths are relative, so run the commands from the project folder.
