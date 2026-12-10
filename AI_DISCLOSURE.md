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

## 4. How it works

**Monthly grouping.** I convert each date with `pd.to_datetime` and make a `month` column
(e.g. `2026-10`) with `dt.to_period("M")`. `monthly_summary` groups the valid rows by currency,
month and kind and sums the amounts; `unstack` splits income and expenses into two columns,
and `reindex` fills a missing one with 0. Balance = income − expenses. Currency is a grouping
key, so EUR and USD are never added together.

**Category percentage.** Using only expenses, `expense_ranking` sums each category per currency
and sorts it from largest to smallest. The share is category total ÷ total expenses in the same
currency (`groupby("currency").transform("sum")`) × 100, rounded to 2 decimals. A currency with
no expenses (GBP in my sample) gets `N/A` instead of dividing by zero.

**Invalid-row handling.** I read the CSV as text so nothing changes on load. `check_frame`
cleans spaces and letter case, then checks each column (e.g. a real `YYYY-MM-DD` date, an amount
above 0) and flags repeated ids with `duplicated(keep=False)`. Each bad row's line number and
reasons go in a `problems` column. `split_checked` keeps clean rows for the analysis and prints
the bad ones. The original file is never changed, and `save` writes invalid rows back so nothing
is lost.
