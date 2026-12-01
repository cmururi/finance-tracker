"""Run the bundled fake statements through the real command-line entry point."""

from pathlib import Path

import pytest

from tracker.cli import main
from tracker.storage import Storage

SAMPLES = Path(__file__).parent / "sample_statements"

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
def db(tmp_path):
    return tmp_path / "tracker.db"


def import_sample(name, db, *extra):
    return main(
        [
            "import",
            str(SAMPLES / name),
            "--account",
            "Sample",
            "--currency",
            "USD",
            "--db",
            str(db),
            *extra,
        ]
    )


def stored(db):
    with Storage(db) as storage:
        return storage.list_transactions()


def test_generic_statement_imports_and_adds_up(db):
    assert import_sample("generic.csv", db) == 0
    saved = stored(db)
    assert len(saved) == 7
    assert sum(t.amount_cents for t in saved) == 229781  # 2297.81
    assert [t.posted_on for t in saved] == sorted(t.posted_on for t in saved)


def test_quoted_commas_survive(db):
    import_sample("generic.csv", db)
    assert "Book Shop, Downtown" in {t.description for t in stored(db)}


def test_both_coffees_on_the_same_day_are_kept(db):
    import_sample("generic.csv", db)
    coffees = [t for t in stored(db) if t.description == "Coffee Corner"]
    assert len(coffees) == 2


def test_importing_the_statement_twice_changes_nothing(db, capsys):
    import_sample("generic.csv", db)
    capsys.readouterr()
    assert import_sample("generic.csv", db) == 0
    assert "Imported 0 new transaction(s); skipped 7 already imported" in (
        capsys.readouterr().out
    )
    assert len(stored(db)) == 7


def test_split_column_statement_with_day_first_dates(db):
    assert import_sample("split_columns.csv", db, *SPLIT_COLUMN_OPTIONS) == 0
    saved = stored(db)
    assert [t.amount_cents for t in saved] == [-120000, 45000, -3550]
    assert [t.posted_on.isoformat() for t in saved] == [
        "2026-01-15",
        "2026-01-16",
        "2026-01-17",
    ]
