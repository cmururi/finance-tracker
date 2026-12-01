import pytest

from tracker.importers.csv_importer import (
    ColumnMapping,
    ImportFormatError,
    RowError,
)

HEADER = "date,description,amount\n"

MIXED = (
    HEADER
    + "2026-01-15,Coffee,-4.50\n"
    + "not-a-date,Lunch,-9.00\n"
    + "2026-01-17,Rent,oops\n"
    + "2026-01-18,Bus,-2.00\n"
)


def test_good_rows_are_kept_when_others_fail(parse_result):
    result = parse_result(MIXED)
    assert [r.description for r in result.rows] == ["Coffee", "Bus"]


def test_every_bad_row_is_reported_with_its_line(parse_result):
    result = parse_result(MIXED)
    assert [e.line for e in result.errors] == [3, 4]
    assert "not-a-date" in result.errors[0].message
    assert "oops" in result.errors[1].message


def test_ok_reflects_whether_any_row_failed(parse_result):
    assert parse_result(HEADER + "2026-01-15,Coffee,-4.50\n").ok
    assert not parse_result(MIXED).ok


def test_row_error_formats_with_its_line_number():
    error = RowError(7, "something is wrong")
    assert str(error) == "line 7: something is wrong"


def test_file_level_problems_still_raise(parse_result):
    with pytest.raises(ImportFormatError):
        parse_result("")
    with pytest.raises(ImportFormatError, match="amount"):
        parse_result("date,description\n2026-01-15,Coffee\n")


def test_split_column_errors_are_collected_too(parse_result):
    mapping = ColumnMapping(debit="Debit", credit="Credit")
    result = parse_result(
        "date,description,Debit,Credit\n"
        "2026-01-15,Odd,5.00,5.00\n"
        "2026-01-16,Fine,5.00,\n",
        mapping,
    )
    assert len(result.rows) == 1
    assert [e.line for e in result.errors] == [2]
