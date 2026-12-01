import pytest

from tracker.importers.csv_importer import ColumnMapping, ImportFormatError
from tracker.service import import_csv
from tracker.storage import Storage

HEADER = "date,description,amount\n"
TWO_ROWS = HEADER + "2026-01-15,Coffee,-4.50\n2026-01-16,Salary,100.00\n"


@pytest.fixture
def store():
    with Storage(":memory:") as s:
        yield s


def write(tmp_path, text, name="statement.csv", encoding="utf-8"):
    path = tmp_path / name
    path.write_text(text, encoding=encoding, newline="")
    return path


def run(store, path, **overrides):
    options = dict(account="Checking", currency="USD")
    options.update(overrides)
    return import_csv(store, path, **options)


def test_imports_new_transactions(store, tmp_path):
    summary = run(store, write(tmp_path, TWO_ROWS))
    assert (summary.inserted, summary.duplicates, summary.errors) == (2, 0, [])
    saved = store.list_transactions()
    assert [(t.description, t.amount_cents) for t in saved] == [
        ("Coffee", -450),
        ("Salary", 10000),
    ]


def test_importing_the_same_file_twice_is_safe(store, tmp_path):
    path = write(tmp_path, TWO_ROWS)
    run(store, path)
    second = run(store, path)
    assert (second.inserted, second.duplicates) == (0, 2)
    assert len(store.list_transactions()) == 2


def test_identical_same_day_purchases_are_both_kept(store, tmp_path):
    path = write(
        tmp_path, HEADER + "2026-01-15,Coffee,-4.50\n2026-01-15,Coffee,-4.50\n"
    )
    assert run(store, path).inserted == 2
    again = run(store, path)
    assert (again.inserted, again.duplicates) == (0, 2)
    assert len(store.list_transactions()) == 2


def test_an_overlapping_statement_adds_only_the_new_rows(store, tmp_path):
    run(store, write(tmp_path, TWO_ROWS, "january.csv"))
    overlap = write(
        tmp_path,
        HEADER + "2026-01-16,Salary,100.00\n2026-01-17,Bus,-2.00\n",
        "later.csv",
    )
    summary = run(store, overlap)
    assert (summary.inserted, summary.duplicates) == (1, 1)


def test_the_same_file_can_go_into_two_accounts(store, tmp_path):
    path = write(tmp_path, TWO_ROWS)
    assert run(store, path, account="Checking").inserted == 2
    assert run(store, path, account="Savings").inserted == 2
    assert len(store.list_transactions()) == 4


def test_invalid_rows_block_the_whole_import_by_default(store, tmp_path):
    path = write(tmp_path, TWO_ROWS + "2026-01-17,Lunch,oops\n")
    summary = run(store, path)
    assert summary.inserted == 0
    assert [e.line for e in summary.errors] == [4]
    assert store.list_transactions() == []


def test_skip_invalid_saves_the_good_rows_and_reports_the_bad(store, tmp_path):
    path = write(tmp_path, TWO_ROWS + "2026-01-17,Lunch,oops\n")
    summary = run(store, path, skip_invalid=True)
    assert summary.inserted == 2
    assert [e.line for e in summary.errors] == [4]


def test_format_errors_are_raised(store, tmp_path):
    with pytest.raises(ImportFormatError, match="empty"):
        run(store, write(tmp_path, ""))
    with pytest.raises(ImportFormatError, match="amount"):
        run(store, write(tmp_path, "date,description\n2026-01-15,Coffee\n"))


def test_a_missing_file_raises(store, tmp_path):
    with pytest.raises(FileNotFoundError):
        run(store, tmp_path / "nope.csv")


def test_account_currency_mismatch_is_rejected(store, tmp_path):
    path = write(tmp_path, TWO_ROWS)
    run(store, path, currency="USD")
    with pytest.raises(ValueError, match="currency"):
        run(store, path, currency="EUR")


def test_a_byte_order_mark_is_handled(store, tmp_path):
    path = write(tmp_path, "﻿" + TWO_ROWS)
    assert run(store, path).inserted == 2


def test_other_encodings_can_be_chosen(store, tmp_path):
    path = write(
        tmp_path, HEADER + "2026-01-15,Café,-3.50\n", encoding="cp1252"
    )
    with pytest.raises(UnicodeDecodeError):
        run(store, path)
    run(store, path, encoding="cp1252")
    assert store.list_transactions()[0].description == "Café"


def test_debit_and_credit_columns_and_a_date_format(store, tmp_path):
    path = write(
        tmp_path,
        "Posted,Details,Out,In\n"
        "15/01/2026,Rent,\"1,200.00\",\n"
        "16/01/2026,Freelance,,450.00\n",
    )
    mapping = ColumnMapping(
        date="Posted", description="Details", debit="Out", credit="In"
    )
    summary = run(store, path, mapping=mapping, date_format="%d/%m/%Y")
    assert summary.inserted == 2
    assert [t.amount_cents for t in store.list_transactions()] == [-120000, 45000]
