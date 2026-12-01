"""Import a statement file into the database.

This is the one place that ties the pieces together: parse the CSV, give
every row a dedup key, and save the rows atomically.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from tracker.dates import DEFAULT_DATE_FORMAT
from tracker.dedup import assign_dedup_keys
from tracker.importers.csv_importer import ColumnMapping, RowError, parse_csv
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
