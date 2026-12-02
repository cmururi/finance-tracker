"""Categorize the bundled fake statements with the bundled example rules."""

from collections import defaultdict
from pathlib import Path

import pytest

from tracker.cli import main
from tracker.rules import load_rules
from tracker.storage import Storage

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "tests" / "sample_statements"
EXAMPLE_RULES = ROOT / "rules.example.toml"

SPLIT_COLUMN_OPTIONS = [
    "--date-column",
    "Posted",
    "--description-column",
    "Details",
    "--debit-column",
    "Withdrawals",
    "--credit-column",
    "Deposits",
    "--date-format",
    "%d/%m/%Y",
]


@pytest.fixture
def db(tmp_path, capsys):
    """A database holding both sample statements (10 transactions)."""
    path = tmp_path / "tracker.db"
    common = ["--account", "Sample", "--currency", "USD", "--db", str(path)]
    assert main(["import", str(SAMPLES / "generic.csv"), *common]) == 0
    split = ["import", str(SAMPLES / "split_columns.csv"), *common, *SPLIT_COLUMN_OPTIONS]
    assert main(split) == 0
    capsys.readouterr()
    return path


def categorize(db, *extra):
    return main(["categorize", "--rules", str(EXAMPLE_RULES), "--db", str(db), *extra])


def categories_by_description(db):
    with Storage(db) as storage:
        names = storage.category_names()
        return {t.description: names.get(t.category_id) for t in storage.list_transactions()}


def test_the_example_rules_file_is_valid():
    rules = load_rules(EXAMPLE_RULES)
    assert [r.category for r in rules] == [
        "Income",
        "Housing",
        "Groceries",
        "Eating out",
        "Transport",
        "Utilities",
        "Shopping",
    ]


def test_the_sample_statements_are_categorized(db, capsys):
    assert categorize(db) == 0
    out = capsys.readouterr().out
    assert "Categorized 9 transaction(s). 1 left without a category." in out
    assert "pharmacy" in out  # the one description no example rule covers
    assert categories_by_description(db) == {
        "Salary": "Income",
        "Grocery Mart": "Groceries",
        "Coffee Corner": "Eating out",
        "Electric Co": "Utilities",
        "Book Shop, Downtown": "Shopping",
        "Bus Pass": "Transport",
        "Rent": "Housing",
        "Freelance payment": "Income",
        "Pharmacy": None,
    }


def test_spending_by_category_adds_up(db):
    categorize(db)
    totals = defaultdict(int)
    with Storage(db) as storage:
        names = storage.category_names()
        for t in storage.list_transactions():
            totals[names.get(t.category_id)] += t.amount_cents
    assert dict(totals) == {
        "Income": 250000 + 45000,
        "Groceries": -5420,
        "Eating out": -900,  # two coffees on the same day
        "Utilities": -8000,
        "Shopping": -2399,
        "Transport": -3500,
        "Housing": -120000,
        None: -3550,  # the pharmacy purchase
    }


def test_a_second_run_has_nothing_left_to_do(db, capsys):
    categorize(db)
    capsys.readouterr()
    assert categorize(db) == 0
    assert "Categorized 0 transaction(s). 1 left without a category." in (
        capsys.readouterr().out
    )


def test_a_dry_run_leaves_the_samples_untouched(db):
    assert categorize(db, "--dry-run") == 0
    assert set(categories_by_description(db).values()) == {None}
