# Design rationale

## Cleaning decision: normalise only what is unambiguous, reject everything else

When a file is loaded, surrounding spaces are stripped, `kind` and `category` are lower-cased and
`currency` is upper-cased. These changes cannot alter the meaning of a value: ` Income ` and
`income` are clearly the same thing. Everything else is rejected rather than "fixed". A date such
as `09/06/2026` could be 9 June or 6 September, and `1,200.00` could be one thousand two hundred
or a European decimal comma. Guessing would put wrong numbers into the totals without anyone
noticing. Duplicate ids are handled the same way: all rows sharing the id are excluded, because
the program cannot know which row is the real one. Invalid rows are reported with their line
number and reason, and the input file is never modified, so the user can fix the source and
re-run. In the interactive app, rows that fail to load are written back unchanged when the app
saves, which fixes the Release 1 bug where saving silently deleted them.

## Architectural choice: one set of rules, separate layers

All field rules live in `validation.py` as small functions (`date_problem`, `amount_problem`, ...)
that return a message or `None`. The same functions are used for one typed transaction
(`validate`) and for a whole pandas DataFrame (`check_frame`, which applies them to each column
with `Series.map` and adds the duplicate check). The CLI, the interactive menu and the file
analysis therefore cannot disagree about what is valid. Around that, each module has one job:
`storage.py` does file I/O, `analysis.py` does pandas calculations on already-valid data (no
printing, no files), `services.py` handles the app's add/undo logic, and `cli.py` is the only
module that reads input or prints. Because the calculations do not touch files or the terminal,
the tests can call them directly with small DataFrames and check exact numbers.
