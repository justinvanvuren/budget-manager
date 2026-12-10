# AI disclosure

## 1. Tool used and what it generated or modified

- **Tool:** Claude (Anthropic)
- **Release 1:** used to correct code and troubleshoot errors, and to generate README.md.
- **Release 2:** Claude generated or modified code and any error/issues encountered during this assignment.

## 2. Why I used it and what I personally designed, wrote or changed

I used Claude to fix the problems in my Release 1 grade feedback from Blackboard (no real-date check, no
duplicate-id check, invalid rows lost on save, no command-line subcommands) and in
Release 2 I used Claude to review and assist me with any issues and correct mistakes in my code.

- **Policies I approved:** before any code was edited, Claude listed the open decisions with
  options and a recommendation, and I approved these: rows that fail to load are kept and
  written back unchanged instead of being deleted; when an id appears more than once, *all*
  rows with that id are rejected (not just the second one), because I cannot know which row
  is correct; the supported currencies are EUR, USD and GBP; the six Release 1 categories stay
  the same.
- **Review:** I went through the changes file by file before accepting them and asked for an
  assessment against the grading rubric.
- **Changes I asked for after review:** I had the README cut from about 250 to 150 lines,
  and I had the percentage column fixed so that it always shows 2 decimals and the
  "no expenses" row shows a blank rank instead of `<NA>` (example 2 below).

## 3. Two concrete examples of AI output I checked

### Example 1: EUR expense total and housing share

- **Input:** `uv run budget-manager analyse data/sample_transactions.csv`
- **Expected:** I added the EUR expense rows in `data/sample_transactions.csv` by hand:
  housing 3 x 950.00 = 2850.00; food 18.50 + 64.30 + 72.40 + 55.10 + 81.25 + 47.80 = 339.35;
  leisure 45 + 120 + 60 = 225.00; transport 3 x 30 = 90.00; other 89.99.
  Total = **3594.34**. Housing share = 2850.00 / 3594.34 x 100 = **79.29%**.
  The GBP row only has income, so its share should be **N/A**, not a division by zero.
- **Actual:** the overview shows EUR expenses 3594.34, and the ranking shows housing 2850.00,
  `total_expenses` 3594.34 and share 79.29. GBP shows `N/A`.
- **Correction:** none needed. These values are also checked by
  `test_overview_of_sample_file_is_correct_per_currency` and `test_expense_ranking_and_percentages`.

### Example 2: percentage formatting in the export

- **Input:** `uv run budget-manager export data/sample_transactions.csv --out-dir exports`,
  then I opened `exports/category_ranking.csv`.
- **Expected:** every percentage with 2 decimals, like the money columns (transport and other
  are 90.00 / 3594.34 = 2.50% and 89.99 / 3594.34 = 2.50%), and an empty rank for the GBP
  "no expenses" row.
- **Actual:** the first version wrote `2.5` instead of `2.50`, and the printed table showed
  `<NA>` as the GBP rank. The cause was that the share column mixed numbers and the text
  `N/A`, so pandas' 2-decimal formatting was not applied to it.
- **Correction:** `category_percentages` now formats every share as text with 2 decimals
  (`"2.50"`), and `print_table` shows missing values as blank. I updated the tests to expect
  `"2.50"` and a blank rank (`test_export_then_read_back`), and they pass.

## 4. In my own words

**Monthly grouping.** After validation, `prepare` turns the date text into a real date with
`pd.to_datetime` and adds a new column `month` (for example `2026-10`) using
`dt.to_period("M")`. `monthly_summary` then groups the valid rows by currency, month and kind
and sums the amounts. `unstack` turns the two kinds into two columns (income and expenses).
If a month has no income or no expenses, `reindex` fills that column with 0 so the month still
appears. Balance is income minus expenses. Because currency is part of the grouping, EUR and
USD amounts are never added together.

**Category percentage.** `expense_ranking` takes only the expense rows, groups them by
currency and category, sums them and sorts them from highest to lowest within each currency.
`category_percentages` then calculates the denominator: the total of all expenses in the
same currency (`groupby("currency").transform("sum")`), shown in the `total_expenses` column.
Each share is category total / total_expenses x 100, rounded to 2 decimals. If a currency has
transactions but no expenses (GBP in the sample), there is nothing to divide by, so it gets one
row with share `N/A` instead.

**Invalid-row handling.** The CSV is read with every value as text, so pandas does not change
anything while loading, and blank cells are read as missing values. `check_frame` fills
missing values with an empty string, removes spaces and fixes letter case, then runs one check
function per column (for example, the date must be `YYYY-MM-DD` and a real calendar date, and
the amount must be a finite number above 0). It also uses `duplicated(keep=False)` to mark
every row whose id appears more than once. All messages for a row are joined into a
`problems` column, and the line number from the file is added. `split_checked` separates rows
with no problems (used for the analysis) from rows with problems (printed with their row
number and reasons). The input file is never changed. In the interactive app, `load` keeps the
invalid rows exactly as they were in the file, and `save` writes them back after the valid
rows, so they are not lost.
