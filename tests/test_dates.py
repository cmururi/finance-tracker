from datetime import date

import pytest

from tracker.dates import DEFAULT_DATE_FORMAT, parse_date


@pytest.mark.parametrize(
    "text, fmt, expected",
    [
        ("2026-01-15", "%Y-%m-%d", date(2026, 1, 15)),
        ("15/01/2026", "%d/%m/%Y", date(2026, 1, 15)),
        ("01/15/2026", "%m/%d/%Y", date(2026, 1, 15)),
        ("15-01-26", "%d-%m-%y", date(2026, 1, 15)),
        ("20260115", "%Y%m%d", date(2026, 1, 15)),
        ("  2026-01-15  ", "%Y-%m-%d", date(2026, 1, 15)),
        ("2026-01-15 10:30:00", "%Y-%m-%d %H:%M:%S", date(2026, 1, 15)),
    ],
)
def test_parses_with_the_given_format(text, fmt, expected):
    assert parse_date(text, fmt) == expected


def test_default_format_is_iso():
    assert DEFAULT_DATE_FORMAT == "%Y-%m-%d"
    assert parse_date("2026-01-15") == date(2026, 1, 15)


def test_the_format_decides_day_month_order():
    assert parse_date("03/04/2026", "%d/%m/%Y") == date(2026, 4, 3)
    assert parse_date("03/04/2026", "%m/%d/%Y") == date(2026, 3, 4)


@pytest.mark.parametrize("text", ["", "   "])
def test_empty_date_is_rejected(text):
    with pytest.raises(ValueError, match="empty"):
        parse_date(text)


def test_impossible_date_is_rejected():
    with pytest.raises(ValueError):
        parse_date("2026-02-30")


def test_wrong_format_error_names_text_and_format():
    with pytest.raises(ValueError, match=r"13/01/2026.*%m/%d/%Y"):
        parse_date("13/01/2026", "%m/%d/%Y")
