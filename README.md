# Finance Tracker

A command-line personal finance tracker. Import bank or mobile-money statements
from CSV, categorize transactions with rules you define, and see where your
money goes by month and category.

> Status: early development.

## Features (planned)

- [x] Import transactions from CSV statements
- [x] Duplicate detection, so re-importing a statement is safe
- [x] Rule-based categorization (keyword and regex rules in a config file)
- [x] Monthly and per-category reports
- [ ] Budgets and alerts
- [ ] REST API and web dashboard

## Quick start

Requires Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
tracker --help
pytest
```

## Importing a statement

```bash
tracker import statement.csv --account Checking --currency USD
```

The importer is generic: you tell it which columns to read.

| Option | Meaning | Default |
| --- | --- | --- |
| `--date-column` | column holding the date | `date` |
| `--description-column` | column holding the description | `description` |
| `--amount-column` | one signed amount column (negative = money out) | `amount` |
| `--debit-column`, `--credit-column` | separate columns for money out and money in | none |
| `--date-format` | `strptime` format of the dates, e.g. `%d/%m/%Y` | `%Y-%m-%d` |
| `--encoding` | file encoding, e.g. `cp1252` | `utf-8-sig` |
| `--skip-invalid` | import the valid rows and report the rest | off |
| `--db` | database file | `tracker.db` |

Example for a statement with separate columns and day-first dates:

```bash
tracker import jan.csv --account Checking --currency KES \
  --date-column Posted --description-column Details \
  --debit-column Withdrawals --credit-column Deposits \
  --date-format %d/%m/%Y
```

How it behaves:

- Column names ignore case and padding. Amounts use `.` for decimals and `,`
  for thousands; `(45.00)`, `45.00-` and currency symbols are understood.
  Anything ambiguous (such as `1.234,56`) is an error, never a guess.
- Money is stored as integer cents, so totals are exact.
- Importing the same file again is safe: transactions already stored are
  skipped. Two identical purchases on one day are both kept.
- If any row is invalid, nothing is imported and every bad row is listed with
  its line number. Use `--skip-invalid` to import the valid rows anyway.
- Dates have no default guess for formats like `03/04/2026`: choose the
  format explicitly so day and month are never swapped.

See `tests/sample_statements/` for fake example files.

## Categorizing transactions

Describe your categories as rules in a TOML file, then label everything:

```bash
cp rules.example.toml rules.toml    # Windows: copy rules.example.toml rules.toml
tracker categorize                  # reads rules.toml, labels uncategorized transactions
```

```toml
[[rule]]
category = "Groceries"
contains = ["grocery", "supermarket"]

[[rule]]
category = "Transport"
regex = '\b(bus|taxi|uber)\b'
direction = "out"
```

- Rules are tried top to bottom and the **first match wins**, so put specific
  rules before general ones.
- `contains` and `regex` ignore case and extra spaces. A rule matches if any of
  its texts or patterns match; `direction` (`"in"` or `"out"`) additionally
  restricts it to money in or money out.
- A rule with no `contains` or `regex` matches everything, so a final
  `category = "Other"` rule works as a catch-all.
- After each run, the most common descriptions that no rule matched are listed,
  so you know which rule to write next. Use `--dry-run` to preview without
  saving.
- By default only transactions without a category are touched. `--all` checks
  every transaction again; one that no rule matches keeps its current category.
- Mistakes in the rules file (misspelled keys, invalid regexes) are reported
  with the rule number, and nothing is changed. Your `rules.toml` is
  git-ignored; `rules.example.toml` is the tracked starting point.

## Reporting

Show income, expenses, and net cash flow for each account in a calendar month:

```bash
tracker report monthly --month 2026-01
```

Show monthly expenses grouped by category, including each category's share of
that account's spending. Uncategorized expenses are included explicitly:

```bash
tracker report categories --month 2026-01
```

Both report commands accept `--db PATH` to select a database. Reports keep
accounts and currencies separate; income is excluded from category spending.
The month must use `YYYY-MM` format.

## Privacy

Your financial data stays on your machine. The database and any `*.csv`
statements are git-ignored. Only use fabricated sample data in `tests/`.

## Project layout

```
src/tracker/     application code
tests/           tests and fake sample statements
```
