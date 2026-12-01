from datetime import date

import pytest

from tracker.importers.csv_importer import (
    ColumnMapping,
    ImportFormatError,
    ParsedRow,
)

HEADER = "date,description,amount\n"


def test_parses_rows(parse):
    rows = parse(HEADER + "2026-01-15,Coffee,-4.50\n2026-01-16,Salary,1000.00\n")
    assert rows == [
        ParsedRow(date(2026, 1, 15), "Coffee", -450, line=2),
        ParsedRow(date(2026, 1, 16), "Salary", 100000, line=3),
    ]


def test_header_only_gives_no_rows(parse):
    assert parse(HEADER) == []


def test_column_names_ignore_case_and_padding(parse):
    rows = parse(" Date , DESCRIPTION ,Amount \n2026-01-15,Coffee,-4.50\n")
    assert [r.description for r in rows] == ["Coffee"]


def test_custom_column_names(parse):
    mapping = ColumnMapping(date="Posted", description="Details", amount="Value")
    rows = parse("Posted,Details,Value\n2026-01-15,Coffee,-4.50\n", mapping)
    assert rows[0].amount_cents == -450


def test_extra_columns_are_ignored(parse):
    rows = parse("date,description,balance,amount\n2026-01-15,Coffee,99.00,-4.50\n")
    assert rows[0].amount_cents == -450


def test_quoted_description_with_comma(parse):
    rows = parse(HEADER + '2026-01-15,"Coffee, large",-4.50\n')
    assert rows[0].description == "Coffee, large"


def test_description_is_trimmed(parse):
    rows = parse(HEADER + "2026-01-15,  Coffee  ,-4.50\n")
    assert rows[0].description == "Coffee"


def test_byte_order_mark_on_the_header_is_ignored(parse):
    rows = parse("﻿" + HEADER + "2026-01-15,Coffee,-4.50\n")
    assert len(rows) == 1


def test_blank_lines_are_skipped_but_line_numbers_stay_true(parse):
    rows = parse(
        HEADER + "\n2026-01-15,Coffee,-4.50\n\n2026-01-16,Tea,-2.00\n"
    )
    assert [r.line for r in rows] == [3, 5]


def test_custom_date_format(parse):
    rows = parse(HEADER + "15/01/2026,Coffee,-4.50\n", date_format="%d/%m/%Y")
    assert rows[0].posted_on == date(2026, 1, 15)


def test_formatted_amounts(parse):
    rows = parse(HEADER + '2026-01-15,Salary,"$1,200.00"\n')
    assert rows[0].amount_cents == 120000


# -- file-level problems ---------------------------------------------------


def test_empty_file_is_rejected(parse):
    with pytest.raises(ImportFormatError, match="empty"):
        parse("")


def test_missing_column_error_names_it_and_lists_what_was_found(parse):
    with pytest.raises(ImportFormatError) as excinfo:
        parse("date,details,amount\n2026-01-15,Coffee,-4.50\n")
    message = str(excinfo.value)
    assert "description" in message
    assert "found: date, details, amount" in message


# -- row-level problems ----------------------------------------------------


def test_bad_amount_reports_its_line(first_error):
    error = first_error(HEADER + "2026-01-15,Coffee,-4.50\n2026-01-16,Tea,oops\n")
    assert error.line == 3
    assert "oops" in error.message
    assert str(error).startswith("line 3:")


def test_bad_date_reports_its_line(first_error):
    error = first_error(HEADER + "not-a-date,Coffee,-4.50\n")
    assert error.line == 2
    assert "not-a-date" in error.message


def test_short_row_names_the_missing_column(first_error):
    error = first_error(HEADER + "2026-01-15,Coffee\n")
    assert "amount" in error.message
