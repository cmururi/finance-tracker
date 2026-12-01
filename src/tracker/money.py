"""Parse money amounts from statement text into integer cents.

Accepted forms include ``12.34``, ``-12.34``, ``+12.34``, ``(12.34)``,
``12.34-``, ``1,234.56``, ``$12.50``, ``-$12.50``, ``KES 1,200`` and
``1200 KES``. A ``.`` is always the decimal separator and ``,`` the
thousands separator. Anything else (for example ``1.234,56``) is rejected
rather than guessed at, because a wrong guess silently corrupts totals.
"""

from __future__ import annotations

import re
from decimal import Decimal

# A three-letter currency code (KES, USD) or a common currency symbol.
_CURRENCY_PREFIX = re.compile(r"^(?:[A-Za-z]{3}|[$€£¥₦₹])\s*")
_CURRENCY_SUFFIX = re.compile(r"\s*[A-Za-z]{3}$")
_NUMBER = re.compile(r"^(?:\d{1,3}(?:,\d{3})+|\d+)?(?:\.\d+)?$", re.ASCII)


def _split_sign(text: str) -> tuple[str, str | None]:
    if text[:1] in ("+", "-"):
        return text[1:].lstrip(), text[0]
    return text, None


def parse_amount_to_cents(text: str) -> int:
    """Convert statement text such as ``"1,234.56"`` to ``123456``.

    Money out is negative. Raises ValueError for anything unrecognised,
    including more than two decimal places and conflicting signs.
    """
    value = text.strip()
    signs: list[str] = []

    if len(value) >= 2 and value.startswith("(") and value.endswith(")"):
        signs.append("-")
        value = value[1:-1].strip()

    # A sign may sit before or after the currency marker: -$5 and $-5.
    value, sign = _split_sign(value)
    if sign:
        signs.append(sign)
    value = _CURRENCY_PREFIX.sub("", value)
    value, sign = _split_sign(value)
    if sign:
        signs.append(sign)
    value = _CURRENCY_SUFFIX.sub("", value)

    if value.endswith("-"):
        signs.append("-")
        value = value[:-1].rstrip()

    if len(signs) > 1 or not value or not _NUMBER.match(value):
        raise ValueError(f"not a valid amount: {text!r}")

    cents = Decimal(value.replace(",", "")) * 100
    if cents != cents.to_integral_value():
        raise ValueError(f"amount has more than two decimal places: {text!r}")
    return -int(cents) if signs == ["-"] else int(cents)
