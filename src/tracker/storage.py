"""SQLite storage layer: accounts, categories and transactions.

Design notes
------------
* Money is stored as an integer number of minor units (cents), never as a
  float, so sums are exact. Negative amounts are money out, positive is money in.
* Dates are stored as ISO-8601 text (YYYY-MM-DD), which sorts correctly.
* ``dedup_key`` lets importers make re-importing a statement idempotent: a
  transaction whose (account, dedup_key) pair already exists is skipped.
  Transactions without a key (NULL) are never treated as duplicates.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id       INTEGER PRIMARY KEY,
    name     TEXT NOT NULL UNIQUE,
    currency TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS categories (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS transactions (
    id           INTEGER PRIMARY KEY,
    account_id   INTEGER NOT NULL REFERENCES accounts(id),
    posted_on    TEXT NOT NULL,
    description  TEXT NOT NULL,
    amount_cents INTEGER NOT NULL CHECK (typeof(amount_cents) = 'integer'),
    category_id  INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    dedup_key    TEXT,
    UNIQUE (account_id, dedup_key)
);

CREATE INDEX IF NOT EXISTS idx_transactions_posted_on
    ON transactions (posted_on);
"""


@dataclass(frozen=True)
class Transaction:
    account_id: int
    posted_on: date
    description: str
    amount_cents: int
    category_id: int | None = None
    dedup_key: str | None = None
    id: int | None = None


_INSERT_TRANSACTION = (
    "INSERT INTO transactions "
    "(account_id, posted_on, description, amount_cents, category_id, dedup_key) "
    "VALUES (?, ?, ?, ?, ?, ?) "
    "ON CONFLICT(account_id, dedup_key) DO NOTHING"
)


def _insert_params(txn: Transaction) -> tuple[object, ...]:
    return (
        txn.account_id,
        txn.posted_on.isoformat(),
        txn.description,
        txn.amount_cents,
        txn.category_id,
        txn.dedup_key,
    )


class Storage:
    """Thin wrapper around a SQLite database holding the tracker's data."""

    def __init__(self, path: str | Path = ":memory:") -> None:
        self._conn = sqlite3.connect(str(path))
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(SCHEMA)

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> Storage:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # -- accounts ---------------------------------------------------------

    def get_or_create_account(self, name: str, currency: str) -> int:
        """Return the id of the named account, creating it if needed.

        Raises ValueError if the account exists with a different currency,
        since silently mixing currencies would corrupt totals.
        """
        row = self._conn.execute(
            "SELECT id, currency FROM accounts WHERE name = ?", (name,)
        ).fetchone()
        if row is not None:
            if row["currency"] != currency:
                raise ValueError(
                    f"account {name!r} already exists with currency "
                    f"{row['currency']}, not {currency}"
                )
            return int(row["id"])
        with self._conn:
            cur = self._conn.execute(
                "INSERT INTO accounts (name, currency) VALUES (?, ?)",
                (name, currency),
            )
        return int(cur.lastrowid)

    # -- categories -------------------------------------------------------

    def get_or_create_category(self, name: str) -> int:
        with self._conn:
            self._conn.execute(
                "INSERT INTO categories (name) VALUES (?) "
                "ON CONFLICT(name) DO NOTHING",
                (name,),
            )
        row = self._conn.execute(
            "SELECT id FROM categories WHERE name = ?", (name,)
        ).fetchone()
        return int(row["id"])

    def category_names(self) -> dict[int, str]:
        """Map every category id to its name."""
        rows = self._conn.execute("SELECT id, name FROM categories").fetchall()
        return {row["id"]: row["name"] for row in rows}

    def account_details(self) -> dict[int, tuple[str, str]]:
        """Map each account id to its (name, currency) pair."""
        rows = self._conn.execute(
            "SELECT id, name, currency FROM accounts ORDER BY name, id"
        ).fetchall()
        return {
            int(row["id"]): (str(row["name"]), str(row["currency"]))
            for row in rows
        }

    # -- transactions -----------------------------------------------------

    def add_transaction(self, txn: Transaction) -> int | None:
        """Insert a transaction and return its id.

        Returns None, without inserting, if a transaction with the same
        (account_id, dedup_key) already exists.
        """
        with self._conn:
            cur = self._conn.execute(_INSERT_TRANSACTION, _insert_params(txn))
        if cur.rowcount == 0:
            return None
        return int(cur.lastrowid)

    def add_many(self, txns: Iterable[Transaction]) -> tuple[int, int]:
        """Insert many transactions in one atomic step.

        Returns ``(inserted, skipped_duplicates)``. If any insert fails, for
        example because the account does not exist, nothing is saved.
        """
        inserted = skipped = 0
        with self._conn:
            for txn in txns:
                cur = self._conn.execute(_INSERT_TRANSACTION, _insert_params(txn))
                if cur.rowcount == 0:
                    skipped += 1
                else:
                    inserted += 1
        return inserted, skipped

    def list_transactions(
        self,
        account_id: int | None = None,
        start: date | None = None,
        end: date | None = None,
        uncategorized_only: bool = False,
    ) -> list[Transaction]:
        """List transactions oldest first.

        ``start`` is inclusive and ``end`` is exclusive, so consecutive
        months can be queried without overlap. ``uncategorized_only`` keeps
        just the transactions that have no category yet.
        """
        clauses: list[str] = []
        params: list[object] = []
        if account_id is not None:
            clauses.append("account_id = ?")
            params.append(account_id)
        if start is not None:
            clauses.append("posted_on >= ?")
            params.append(start.isoformat())
        if end is not None:
            clauses.append("posted_on < ?")
            params.append(end.isoformat())
        if uncategorized_only:
            clauses.append("category_id IS NULL")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._conn.execute(
            "SELECT id, account_id, posted_on, description, amount_cents, "
            f"category_id, dedup_key FROM transactions {where} "
            "ORDER BY posted_on, id",
            params,
        ).fetchall()
        return [
            Transaction(
                id=row["id"],
                account_id=row["account_id"],
                posted_on=date.fromisoformat(row["posted_on"]),
                description=row["description"],
                amount_cents=row["amount_cents"],
                category_id=row["category_id"],
                dedup_key=row["dedup_key"],
            )
            for row in rows
        ]

    def set_categories(self, assignments: Iterable[tuple[int, int | None]]) -> int:
        """Set the category of many transactions at once.

        ``assignments`` pairs a transaction id with a category id (``None``
        clears the category). All changes are saved together or not at all.
        Returns how many transactions were updated.
        """
        updated = 0
        with self._conn:
            for transaction_id, category_id in assignments:
                cur = self._conn.execute(
                    "UPDATE transactions SET category_id = ? WHERE id = ?",
                    (category_id, transaction_id),
                )
                updated += cur.rowcount
        return updated
