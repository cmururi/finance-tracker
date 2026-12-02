"""Services that tie the pieces together.

* ``import_csv``: parse a CSV, give every row a dedup key, save atomically.
* ``categorize_transactions``: apply categorization rules to stored data.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from tracker.dates import DEFAULT_DATE_FORMAT
from tracker.dedup import assign_dedup_keys, normalize_description
from tracker.importers.csv_importer import ColumnMapping, RowError, parse_csv
from tracker.rules import Rule, categorize
from tracker.reports import (
    CategorySpending,
    MonthlyAccountSummary,
    category_spending,
    monthly_summary,
)
from tracker.storage import Storage, Transaction


@dataclass(frozen=True)
class ImportSummary:
    inserted: int  # new transactions saved
    duplicates: int  # rows skipped because they were imported before
    errors: list[RowError]  # rows that could not be parsed


def import_csv(
    storage: Storage,
    path: str | Path,
    *,
    account: str,
    currency: str,
    mapping: ColumnMapping | None = None,
    date_format: str = DEFAULT_DATE_FORMAT,
    encoding: str = "utf-8-sig",
    skip_invalid: bool = False,
) -> ImportSummary:
    """Import one CSV statement into ``account`` (created if it is new).

    If any row is invalid, nothing is imported and the errors are returned,
    unless ``skip_invalid`` is set, in which case the valid rows are saved and
    the invalid ones are still reported. Importing the same file twice is
    safe: rows that are already stored are counted as duplicates.

    Raises ImportFormatError (empty file, missing column), OSError,
    UnicodeDecodeError, or ValueError (account currency mismatch).
    """
    mapping = mapping or ColumnMapping()
    with open(path, newline="", encoding=encoding) as handle:
        result = parse_csv(handle, mapping, date_format)

    if result.errors and not skip_invalid:
        return ImportSummary(inserted=0, duplicates=0, errors=result.errors)

    account_id = storage.get_or_create_account(account, currency)
    transactions = [
        Transaction(
            account_id=account_id,
            posted_on=row.posted_on,
            description=row.description,
            amount_cents=row.amount_cents,
            dedup_key=key,
        )
        for row, key in assign_dedup_keys(result.rows)
    ]
    inserted, duplicates = storage.add_many(transactions)
    return ImportSummary(inserted, duplicates, result.errors)


@dataclass(frozen=True)
class CategorizeSummary:
    categorized: int  # transactions given a new category
    unmatched: int  # uncategorized transactions that no rule matched
    unmatched_descriptions: Counter[str]  # how often each such description occurs


def categorize_transactions(
    storage: Storage,
    rules: Sequence[Rule],
    *,
    recategorize: bool = False,
    dry_run: bool = False,
) -> CategorizeSummary:
    """Apply ``rules`` to the stored transactions.

    By default only transactions without a category are looked at. With
    ``recategorize`` every transaction is checked again; one that no rule
    matches keeps the category it already has. With ``dry_run`` nothing is
    saved, not even new category names, but the summary is the same.
    """
    names = storage.category_names()
    changes: list[tuple[int, str]] = []
    unmatched: Counter[str] = Counter()
    for txn in storage.list_transactions(uncategorized_only=not recategorize):
        name = categorize(rules, txn.description, txn.amount_cents)
        if name is None:
            if txn.category_id is None:
                unmatched[normalize_description(txn.description)] += 1
        elif names.get(txn.category_id) != name:
            changes.append((txn.id, name))

    if changes and not dry_run:
        ids = {name: storage.get_or_create_category(name) for _, name in changes}
        storage.set_categories((txn_id, ids[name]) for txn_id, name in changes)
    return CategorizeSummary(len(changes), sum(unmatched.values()), unmatched)



def get_monthly_summary(
    storage: Storage, year: int, month: int
) -> list[MonthlyAccountSummary]:
    """Return the monthly income and expense summary for each account.

    This service function is the application-facing entry point for monthly
    reporting. The calculations remain in ``tracker.reports``.
    """
    return monthly_summary(storage, year, month)


def get_category_spending(
    storage: Storage, year: int, month: int
) -> list[CategorySpending]:
    """Return monthly expense totals grouped by category and account.

    This service function delegates the reporting calculations to
    ``tracker.reports`` and preserves its account/currency separation.
    """
    return category_spending(storage, year, month)

