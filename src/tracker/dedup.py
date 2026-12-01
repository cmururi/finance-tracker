"""Deterministic keys that make re-importing a statement safe.

A key is derived from a transaction's date, normalized description and
amount, plus an *occurrence number*. The occurrence number keeps two genuine
identical purchases (two coffees at the same price on the same day) as two
transactions, while still giving the same keys every time the same file is
imported again.

Known limit: occurrences are counted per file. If two statements overlap and
split one day's identical transactions between them, the counts can differ.
Statements that cover whole days do not have this problem.

Changing the key format would make existing databases re-import everything,
so ``test_dedup.py`` pins a known key.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Iterable
from datetime import date

from tracker.importers.csv_importer import ParsedRow


def normalize_description(text: str) -> str:
    """Lower-case and collapse whitespace so cosmetic differences don't matter."""
    return " ".join(text.split()).casefold()


def make_dedup_key(
    posted_on: date, description: str, amount_cents: int, occurrence: int = 1
) -> str:
    raw = "|".join(
        [
            posted_on.isoformat(),
            normalize_description(description),
            str(amount_cents),
            str(occurrence),
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def assign_dedup_keys(rows: Iterable[ParsedRow]) -> list[tuple[ParsedRow, str]]:
    """Pair each row with its key, numbering identical rows 1, 2, 3, ..."""
    seen: Counter[tuple[date, str, int]] = Counter()
    keyed: list[tuple[ParsedRow, str]] = []
    for row in rows:
        identity = (
            row.posted_on,
            normalize_description(row.description),
            row.amount_cents,
        )
        seen[identity] += 1
        key = make_dedup_key(
            row.posted_on, row.description, row.amount_cents, seen[identity]
        )
        keyed.append((row, key))
    return keyed
