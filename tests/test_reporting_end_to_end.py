"""Exercise monthly and category reports through the real CLI workflow."""

from pathlib import Path

import pytest

from tracker.cli import main

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "tests" / "sample_statements"
EXAMPLE_RULES = ROOT / "rules.example.toml"


@pytest.fixture
def imported_and_categorized_db(tmp_path, capsys):
    db = tmp_path / "tracker.db"
    assert main(
        [
            "import",
            str(SAMPLES / "generic.csv"),
            "--account",
            "Everyday",
            "--currency",
            "KES",
            "--db",
            str(db),
        ]
    ) == 0
    capsys.readouterr()

    assert main(
        ["categorize", "--rules", str(EXAMPLE_RULES), "--db", str(db)]
    ) == 0
    capsys.readouterr()
    return db


def test_imported_statement_flows_into_monthly_report(imported_and_categorized_db, capsys):
    assert main(
        [
            "report",
            "monthly",
            "--month",
            "2026-01",
            "--db",
            str(imported_and_categorized_db),
        ]
    ) == 0

    output = capsys.readouterr().out
    assert "Monthly financial summary — 2026-01" in output
    assert "Account: Everyday (KES)" in output
    assert "Income:        KES 2,500.00" in output
    assert "Expenses:      KES 202.19" in output
    assert "Net cash flow: KES 2,297.81" in output
    assert "Transactions:  7" in output


def test_categorized_statement_flows_into_category_report(imported_and_categorized_db, capsys):
    assert main(
        [
            "report",
            "categories",
            "--month",
            "2026-01",
            "--db",
            str(imported_and_categorized_db),
        ]
    ) == 0

    output = capsys.readouterr().out
    assert "Category spending — 2026-01" in output
    assert "Account: Everyday (KES)" in output
    assert "Groceries: KES 54.20" in output
    assert "Eating out: KES 9.00" in output
    assert "Utilities: KES 80.00" in output
    assert "Shopping: KES 23.99" in output
    assert "Transport: KES 35.00" in output

