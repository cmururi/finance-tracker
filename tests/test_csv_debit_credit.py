import pytest

from tracker.importers.csv_importer import ColumnMapping, ImportFormatError

SPLIT = ColumnMapping(debit="Debit", credit="Credit")
HEADER = "date,description,Debit,Credit\n"


def test_default_mapping_uses_a_single_amount_column():
    assert ColumnMapping().amount == "amount"
    assert ColumnMapping().amount_columns() == ["amount"]


def test_split_mapping_has_no_single_amount_column():
    mapping = ColumnMapping(debit="Out", credit="In")
    assert mapping.amount is None
    assert mapping.amount_columns() == ["Out", "In"]


def test_amount_and_debit_credit_cannot_be_combined():
    with pytest.raises(ValueError, match="not both"):
        ColumnMapping(amount="Amount", debit="Debit")


def test_debits_are_money_out_and_credits_money_in(parse):
    rows = parse(
        HEADER + "2026-01-15,Rent,1200.00,\n2026-01-16,Freelance,,450.00\n",
        SPLIT,
    )
    assert [r.amount_cents for r in rows] == [-120000, 45000]


def test_the_sign_written_in_the_file_is_ignored(parse):
    rows = parse(
        HEADER + "2026-01-15,Rent,-12.00,\n2026-01-16,Refund,,-3.00\n", SPLIT
    )
    assert [r.amount_cents for r in rows] == [-1200, 300]


def test_thousands_separators_and_symbols(parse):
    rows = parse(HEADER + '2026-01-15,Rent,"$1,200.00",\n', SPLIT)
    assert rows[0].amount_cents == -120000


def test_zero_in_the_unused_column_is_a_placeholder(parse):
    rows = parse(
        HEADER + "2026-01-15,Rent,12.00,0.00\n2026-01-16,Pay,0.00,50.00\n",
        SPLIT,
    )
    assert [r.amount_cents for r in rows] == [-1200, 5000]


def test_only_a_debit_column_is_enough(parse):
    mapping = ColumnMapping(debit="Debit")
    rows = parse("date,description,Debit\n2026-01-15,Rent,12.00\n", mapping)
    assert rows[0].amount_cents == -1200


def test_a_short_row_counts_the_missing_cell_as_blank(parse):
    rows = parse(HEADER + "2026-01-15,Rent,12.00\n", SPLIT)
    assert rows[0].amount_cents == -1200


def test_both_columns_filled_is_an_error(first_error):
    error = first_error(HEADER + "2026-01-15,Odd,5.00,5.00\n", SPLIT)
    assert error.line == 2
    assert "both" in error.message


def test_both_columns_empty_is_an_error(first_error):
    error = first_error(HEADER + "2026-01-15,Odd,,\n", SPLIT)
    assert "empty" in error.message


def test_missing_debit_column_is_a_format_error(parse):
    with pytest.raises(ImportFormatError, match="Debit"):
        parse("date,description,Credit\n2026-01-15,Pay,5.00\n", SPLIT)
