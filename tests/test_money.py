import pytest

from tracker.money import parse_amount_to_cents


@pytest.mark.parametrize(
    "text, cents",
    [
        ("12.34", 1234),
        ("0", 0),
        ("0.00", 0),
        (".5", 50),
        ("7", 700),
        ("  7.1  ", 710),
        ("1,234.56", 123456),
        ("1,234,567.89", 123456789),
        ("-45", -4500),
        ("-0.01", -1),
        ("+5", 500),
        ("(45.00)", -4500),
        ("45.00-", -4500),
        ("$12.50", 1250),
        ("-$12.50", -1250),
        ("$-12.50", -1250),
        ("KES 1,200", 120000),
        ("1200 KES", 120000),
        ("USD-5.25", -525),
    ],
)
def test_valid_amounts(text, cents):
    assert parse_amount_to_cents(text) == cents


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "abc",
        "12abc34",
        "1e5",
        "12.345",
        "1.234,56",
        "1,23",
        "12,34,567",
        "--5",
        "(-5)",
        "5-5",
        "1 200",
        "$",
        "-",
        ".",
    ],
)
def test_invalid_amounts_are_rejected(text):
    with pytest.raises(ValueError):
        parse_amount_to_cents(text)


def test_result_is_an_int():
    assert isinstance(parse_amount_to_cents("12.30"), int)


def test_error_message_names_the_input():
    with pytest.raises(ValueError, match="12abc34"):
        parse_amount_to_cents("12abc34")
