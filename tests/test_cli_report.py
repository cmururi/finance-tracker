from datetime import date

import pytest

from tracker.cli import main
from tracker.storage import Storage, Transaction


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "tracker.db"
    with Storage(path) as storage:
        checking = storage.get_or_create_account("Everyday", "KES")
        savings = storage.get_or_create_account("USD Savings", "USD")
        groceries = storage.get_or_create_category("Groceries")
        transport = storage.get_or_create_category("Transport")
        storage.add_transaction(
            Transaction(checking, date(2026, 1, 2), "Salary", 250_000)
        )
        storage.add_transaction(
            Transaction(checking, date(2026, 1, 3), "Market", -60_000, groceries)
        )
        storage.add_transaction(
            Transaction(checking, date(2026, 1, 4), "Bus", -40_000, transport)
        )
        storage.add_transaction(
            Transaction(checking, date(2026, 1, 5), "Unknown shop", -10_000)
        )
        storage.add_transaction(
            Transaction(savings, date(2026, 1, 6), "Interest", 1_250)
        )
        storage.add_transaction(
            Transaction(checking, date(2026, 2, 1), "February rent", -5_000)
        )
    return path


def test_monthly_report_shows_income_expenses_and_net_per_account(db, capsys):
    assert main(["report", "monthly", "--month", "2026-01", "--db", str(db)]) == 0
    out = capsys.readouterr().out
    assert "Monthly financial summary — 2026-01" in out
    assert "Account: Everyday (KES)" in out
    assert "Income:        KES 2,500.00" in out
    assert "Expenses:      KES 1,100.00" in out
    assert "Net cash flow: KES 1,400.00" in out
    assert "Account: USD Savings (USD)" in out
    assert "Income:        USD 12.50" in out


def test_monthly_report_does_not_include_other_months(db, capsys):
    main(["report", "monthly", "--month", "2026-01", "--db", str(db)])
    out = capsys.readouterr().out
    assert "February rent" not in out
    assert "KES 1,100.00" in out


def test_monthly_report_handles_a_month_without_transactions(tmp_path, capsys):
    db = tmp_path / "empty.db"
    assert main(["report", "monthly", "--month", "2026-01", "--db", str(db)]) == 0
    assert "No transactions found for 2026-01." in capsys.readouterr().out


def test_category_report_shows_categories_percentages_and_uncategorized(db, capsys):
    assert main(["report", "categories", "--month", "2026-01", "--db", str(db)]) == 0
    out = capsys.readouterr().out
    assert "Category spending — 2026-01" in out
    assert "Groceries: KES 600.00 (54.55%; 1 transaction(s))" in out
    assert "Transport: KES 400.00 (36.36%; 1 transaction(s))" in out
    assert "Uncategorized: KES 100.00 (9.09%; 1 transaction(s))" in out


def test_category_report_keeps_accounts_separate(db, capsys):
    main(["report", "categories", "--month", "2026-01", "--db", str(db)])
    out = capsys.readouterr().out
    assert out.count("Account: Everyday (KES)") == 1
    assert "Account: USD Savings (USD)" not in out


def test_category_report_handles_month_without_expenses(tmp_path, capsys):
    db = tmp_path / "empty.db"
    assert main(["report", "categories", "--month", "2026-01", "--db", str(db)]) == 0
    assert "No expenses found for 2026-01." in capsys.readouterr().out


def test_report_month_is_required(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["report", "monthly"])
    assert exc.value.code == 2
    assert "--month" in capsys.readouterr().err


@pytest.mark.parametrize("month", ["2026-00", "2026-13", "26-01", "2026-1", "2026/01", "abcd-ef"])
def test_invalid_month_is_a_usage_error(month, capsys):
    with pytest.raises(SystemExit) as exc:
        main(["report", "monthly", "--month", month])
    assert exc.value.code == 2
    assert "YYYY-MM" in capsys.readouterr().err


def test_report_help_shows_both_report_types(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["report", "--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "monthly" in out
    assert "categories" in out

