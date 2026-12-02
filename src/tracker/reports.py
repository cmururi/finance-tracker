"""Financial reporting calculations built on the storage layer."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from tracker.storage import Storage


@dataclass(frozen=True)
class MonthlyAccountSummary:
    """Income and spending totals for one account in one calendar month."""

    account_id: int
    account_name: str
    currency: str
    income_cents: int
    expenses_cents: int
    net_cents: int
    transaction_count: int


def monthly_summary(storage: Storage, year: int, month: int) -> list[MonthlyAccountSummary]:
    """Summarize transactions by account for a calendar month.

    Positive amounts are treated as money in; negative amounts are money out.
    Results remain separated by account and currency so unlike currencies are
    never added together. The first day is included and the first day of the
    following month is excluded.
    """
    start = date(year, month, 1)  # also validates the supplied year and month
    if month == 12:
        end = date(year + 1, 1, 1)
    else:
        end = date(year, month + 1, 1)

    accounts = storage.account_details()
    totals: dict[int, list[int]] = defaultdict(lambda: [0, 0, 0])
    for txn in storage.list_transactions(start=start, end=end):
        values = totals[txn.account_id]
        if txn.amount_cents > 0:
            values[0] += txn.amount_cents
        elif txn.amount_cents < 0:
            values[1] += abs(txn.amount_cents)
        values[2] += 1

    summaries = []
    for account_id, (income, expenses, count) in totals.items():
        account_name, currency = accounts[account_id]
        summaries.append(
            MonthlyAccountSummary(
                account_id=account_id,
                account_name=account_name,
                currency=currency,
                income_cents=income,
                expenses_cents=expenses,
                net_cents=income - expenses,
                transaction_count=count,
            )
        )
    return sorted(summaries, key=lambda item: (item.account_name.casefold(), item.account_id))


@dataclass(frozen=True)
class CategorySpending:
    """Expense totals for one category, account and currency in a month."""

    account_id: int
    account_name: str
    currency: str
    category_id: int | None
    category_name: str
    expenses_cents: int
    transaction_count: int
    percentage: Decimal


def category_spending(storage: Storage, year: int, month: int) -> list[CategorySpending]:
    """Summarize monthly expenses by category, keeping accounts/currencies separate.

    Only negative transactions count as expenses. Transactions without a
    category are reported as ``Uncategorized``. Percentages are calculated
    against the expense total for the same account, rounded to two decimals.
    """
    start = date(year, month, 1)  # validates year and month
    if month == 12:
        end = date(year + 1, 1, 1)
    else:
        end = date(year, month + 1, 1)

    accounts = storage.account_details()
    categories = storage.category_names()
    totals: dict[tuple[int, int | None], list[int]] = defaultdict(lambda: [0, 0])

    for txn in storage.list_transactions(start=start, end=end):
        if txn.amount_cents >= 0:
            continue
        values = totals[(txn.account_id, txn.category_id)]
        values[0] += abs(txn.amount_cents)
        values[1] += 1

    account_totals: dict[int, int] = defaultdict(int)
    for (account_id, _category_id), (amount, _count) in totals.items():
        account_totals[account_id] += amount

    summaries: list[CategorySpending] = []
    for (account_id, category_id), (amount, count) in totals.items():
        account_name, currency = accounts[account_id]
        category_name = categories.get(category_id, "Uncategorized")
        percentage = (Decimal(amount) * Decimal(100) / Decimal(account_totals[account_id])).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        summaries.append(
            CategorySpending(
                account_id=account_id,
                account_name=account_name,
                currency=currency,
                category_id=category_id,
                category_name=category_name,
                expenses_cents=amount,
                transaction_count=count,
                percentage=percentage,
            )
        )

    return sorted(
        summaries,
        key=lambda item: (
            item.account_name.casefold(),
            -item.expenses_cents,
            item.category_name.casefold(),
        ),
    )

