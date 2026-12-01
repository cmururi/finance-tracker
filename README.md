# Finance Tracker

A command-line personal finance tracker. Import bank or mobile-money statements
from CSV, categorize transactions with rules you define, and see where your
money goes by month and category.

> Status: early development.

## Features (planned)

- [ ] Import transactions from CSV statements
- [ ] Duplicate detection, so re-importing a statement is safe
- [ ] Rule-based categorization (keyword and regex rules in a config file)
- [ ] Monthly and per-category reports
- [ ] Budgets and alerts
- [ ] REST API and web dashboard

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
tracker --help
pytest
```

## Privacy

Your financial data stays on your machine. The database and any `*.csv`
statements are git-ignored. Only use fabricated sample data in `tests/`.

## Project layout

```
src/tracker/     application code
tests/           tests and fake sample statements
```
