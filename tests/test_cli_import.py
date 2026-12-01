from datetime import date

import pytest

from tracker.cli import main
from tracker.storage import Storage

GOOD = "date,description,amount\n2026-01-15,Coffee,-4.50\n2026-01-16,Salary,100.00\n"


@pytest.fixture
def statement(tmp_path):
    path = tmp_path / "statement.csv"
    path.write_text(GOOD, encoding="utf-8")
    return path


@pytest.fixture
def db(tmp_path):
    return tmp_path / "tracker.db"


def write(tmp_path, text, name="other.csv"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def run_import(statement, db, *extra, account="Checking", currency="USD"):
    return main(
        [
            "import",
            str(statement),
            "--account",
            account,
            "--currency",
            currency,
            "--db",
            str(db),
            *extra,
        ]
    )


def stored(db):
    with Storage(db) as storage:
        return storage.list_transactions()


def test_import_saves_transactions_and_reports(statement, db, capsys):
    assert run_import(statement, db) == 0
    assert "Imported 2 new transaction(s)" in capsys.readouterr().out
    assert len(stored(db)) == 2


def test_importing_again_reports_duplicates(statement, db, capsys):
    run_import(statement, db)
    capsys.readouterr()
    assert run_import(statement, db) == 0
    out = capsys.readouterr().out
    assert "Imported 0 new transaction(s); skipped 2 already imported" in out
    assert len(stored(db)) == 2


def test_invalid_rows_stop_the_import(tmp_path, db, capsys):
    bad = write(tmp_path, GOOD + "2026-01-17,Lunch,oops\n")
    assert run_import(bad, db) == 1
    err = capsys.readouterr().err
    assert "line 4" in err
    assert "nothing was imported" in err
    assert stored(db) == []


def test_skip_invalid_imports_the_good_rows(tmp_path, db, capsys):
    bad = write(tmp_path, GOOD + "2026-01-17,Lunch,oops\n")
    assert run_import(bad, db, "--skip-invalid") == 0
    captured = capsys.readouterr()
    assert "Imported 2 new transaction(s)" in captured.out
    assert "Skipped 1 invalid row(s)" in captured.out
    assert "line 4" in captured.err
    assert len(stored(db)) == 2


def test_long_error_lists_are_truncated(tmp_path, db, capsys):
    bad = write(tmp_path, "date,description,amount\n" + "2026-01-15,X,oops\n" * 25)
    assert run_import(bad, db) == 1
    err = capsys.readouterr().err
    assert err.count("  line ") == 20
    assert "... and 5 more" in err


def test_missing_file_is_a_clean_error(tmp_path, db, capsys):
    assert run_import(tmp_path / "nope.csv", db) == 1
    assert capsys.readouterr().err.startswith("error:")


def test_missing_column_is_reported(tmp_path, db, capsys):
    bad = write(tmp_path, "date,description\n2026-01-15,Coffee\n")
    assert run_import(bad, db) == 1
    assert "amount" in capsys.readouterr().err


def test_custom_columns_and_date_format(tmp_path, db):
    path = write(tmp_path, "Posted,Details,Value\n15/01/2026,Coffee,-4.50\n")
    code = run_import(
        path,
        db,
        "--date-column",
        "Posted",
        "--description-column",
        "Details",
        "--amount-column",
        "Value",
        "--date-format",
        "%d/%m/%Y",
    )
    assert code == 0
    [saved] = stored(db)
    assert (saved.posted_on, saved.description, saved.amount_cents) == (
        date(2026, 1, 15),
        "Coffee",
        -450,
    )


def test_debit_and_credit_columns(tmp_path, db):
    path = write(
        tmp_path,
        "date,description,Debit,Credit\n"
        "2026-01-15,Rent,1200.00,\n"
        "2026-01-16,Pay,,450.00\n",
    )
    code = run_import(
        path, db, "--debit-column", "Debit", "--credit-column", "Credit"
    )
    assert code == 0
    assert [t.amount_cents for t in stored(db)] == [-120000, 45000]


def test_other_encodings(tmp_path, db):
    path = tmp_path / "latin.csv"
    path.write_bytes(
        "date,description,amount\n2026-01-15,Café,-3.50\n".encode("cp1252")
    )
    assert run_import(path, db, "--encoding", "cp1252") == 0
    assert stored(db)[0].description == "Café"


def test_conflicting_column_options_are_a_usage_error(statement, db, capsys):
    with pytest.raises(SystemExit) as exc:
        run_import(
            statement, db, "--amount-column", "amount", "--debit-column", "Debit"
        )
    assert exc.value.code == 2
    assert "not both" in capsys.readouterr().err


def test_account_and_currency_are_required(statement):
    with pytest.raises(SystemExit) as exc:
        main(["import", str(statement)])
    assert exc.value.code == 2


def test_currency_mismatch_is_reported(statement, db, capsys):
    run_import(statement, db)
    capsys.readouterr()
    assert run_import(statement, db, currency="EUR") == 1
    assert "currency" in capsys.readouterr().err


def test_default_database_is_tracker_db_in_the_current_folder(
    statement, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    assert main(["import", str(statement), "--account", "A", "--currency", "USD"]) == 0
    assert (tmp_path / "tracker.db").exists()


def test_import_help_renders(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["import", "--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "--debit-column" in out
    assert "%d/%m/%Y" in out
