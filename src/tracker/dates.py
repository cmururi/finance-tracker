"""Parse statement dates using an explicit format.

Statements disagree about day/month order (``03/04/2026`` is 3 April in
Kenya and 4 March in the US), so the format is always chosen by the caller
and never guessed.
"""

from __future__ import annotations

from datetime import date, datetime

DEFAULT_DATE_FORMAT = "%Y-%m-%d"


def parse_date(text: str, fmt: str = DEFAULT_DATE_FORMAT) -> date:
    """Parse ``text`` with a ``strptime`` format and return the calendar date.

    Raises ValueError, naming the offending text and format, if it does not
    match. Any time-of-day part the format includes is discarded.
    """
    value = text.strip()
    if not value:
        raise ValueError("empty date")
    try:
        return datetime.strptime(value, fmt).date()
    except ValueError:
        raise ValueError(
            f"date {text!r} does not match format {fmt!r}"
        ) from None
