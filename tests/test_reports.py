from datetime import date
from decimal import Decimal

import pytest

from tracker.reports import monthly_summary
from tracker.storage import Storage, Transaction


@pytest.fixture
def store():
    with Storage(":memory:") as storage:
        yield storage


def add_txn(storage, account_id, day, amount, description="Test transaction"):
    return storage.add_transaction(
        Transaction(
            account_id=account_id,
            posted_on=date.fromisoformat(day),
            description=description,
            amount_cents=amount,
        )
    )


def test_monthly_summary_calculates_income_expenses_and_net(store):
    account = store.get_or_create_account("Everyday", "KES")
    add_txn(store, account, "2026-01-02", 250_000)
    add_txn(store, account, "2026-01-10", -75_050)
    add_txn(store, account, "2026-01-20", -24_950)

    [summary] = monthly_summary(store, 2026, 1)

    assert summary.account_name == "Everyday"
    assert summary.currency == "KES"
    assert summary.income_cents == 250_000
    assert summary.expenses_cents == 100_000
    assert summary.net_cents == 150_000
    assert summary.transaction_count == 3


def test_monthly_summary_keeps_accounts_and_currencies_separate(store):
    kes_account = store.get_or_create_account("Kenya account", "KES")
    usd_account = store.get_or_create_account("Dollar account", "USD")
    add_txn(store, kes_account, "2026-01-05", 100_000)
    add_txn(store, usd_account, "2026-01-05", 5_000)

    summaries = monthly_summary(store, 2026, 1)

    assert [(item.account_name, item.currency, item.income_cents) for item in summaries] == [
        ("Dollar account", "USD", 5_000),
        ("Kenya account", "KES", 100_000),
    ]


def test_monthly_summary_excludes_transactions_outside_month(store):
    account = store.get_or_create_account("Everyday", "KES")
    add_txn(store, account, "2025-12-31", 10_000)
    add_txn(store, account, "2026-01-01", 20_000)
    add_txn(store, account, "2026-01-31", -5_000)
    add_txn(store, account, "2026-02-01", -15_000)

    [summary] = monthly_summary(store, 2026, 1)

    assert summary.income_cents == 20_000
    assert summary.expenses_cents == 5_000
    assert summary.transaction_count == 2


def test_monthly_summary_handles_zero_value_transactions(store):
    account = store.get_or_create_account("Everyday", "KES")
    add_txn(store, account, "2026-01-12", 0)

    [summary] = monthly_summary(store, 2026, 1)

    assert summary.income_cents == 0
    assert summary.expenses_cents == 0
    assert summary.net_cents == 0
    assert summary.transaction_count == 1


def test_monthly_summary_returns_empty_list_when_month_has_no_transactions(store):
    assert monthly_summary(store, 2026, 1) == []


@pytest.mark.parametrize("year, month", [(2026, 0), (2026, 13), (0, 1)])
def test_monthly_summary_rejects_invalid_year_or_month(store, year, month):
    with pytest.raises(ValueError):
        monthly_summary(store, year, month)


def test_category_spending_groups_expenses_and_calculates_percentages(store):
    from tracker.reports import category_spending

    account = store.get_or_create_account("Everyday", "KES")
    groceries = store.get_or_create_category("Groceries")
    transport = store.get_or_create_category("Transport")
    store.add_transaction(Transaction(account, date(2026, 1, 2), "Market", -6_000, groceries))
    store.add_transaction(Transaction(account, date(2026, 1, 3), "Shop", -4_000, groceries))
    store.add_transaction(Transaction(account, date(2026, 1, 4), "Bus", -5_000, transport))
    store.add_transaction(Transaction(account, date(2026, 1, 5), "Salary", 100_000, None))

    results = category_spending(store, 2026, 1)

    assert [(item.category_name, item.expenses_cents, item.transaction_count, item.percentage)
            for item in results] == [
        ("Groceries", 10_000, 2, Decimal("66.67")),
        ("Transport", 5_000, 1, Decimal("33.33")),
    ]


def test_category_spending_includes_uncategorized_expenses(store):
    from tracker.reports import category_spending

    account = store.get_or_create_account("Everyday", "KES")
    store.add_transaction(Transaction(account, date(2026, 1, 2), "Unknown shop", -2_500))

    [result] = category_spending(store, 2026, 1)

    assert result.category_id is None
    assert result.category_name == "Uncategorized"
    assert result.expenses_cents == 2_500
    assert result.percentage == Decimal("100.00")


def test_category_spending_keeps_accounts_and_currencies_separate(store):
    from tracker.reports import category_spending

    kes = store.get_or_create_account("Kenya", "KES")
    usd = store.get_or_create_account("Dollar", "USD")
    food = store.get_or_create_category("Food")
    store.add_transaction(Transaction(kes, date(2026, 1, 2), "Food KES", -10_000, food))
    store.add_transaction(Transaction(usd, date(2026, 1, 2), "Food USD", -500, food))

    results = category_spending(store, 2026, 1)

    assert [(item.account_name, item.currency, item.expenses_cents, item.percentage)
            for item in results] == [
        ("Dollar", "USD", 500, Decimal("100.00")),
        ("Kenya", "KES", 10_000, Decimal("100.00")),
    ]


def test_category_spending_excludes_zero_income_and_out_of_month(store):
    from tracker.reports import category_spending

    account = store.get_or_create_account("Everyday", "KES")
    food = store.get_or_create_category("Food")
    store.add_transaction(Transaction(account, date(2025, 12, 31), "Last month", -900, food))
    store.add_transaction(Transaction(account, date(2026, 1, 1), "Food", -1_000, food))
    store.add_transaction(Transaction(account, date(2026, 1, 2), "Income", 5_000, food))
    store.add_transaction(Transaction(account, date(2026, 1, 3), "Zero", 0, food))
    store.add_transaction(Transaction(account, date(2026, 2, 1), "Next month", -700, food))

    [result] = category_spending(store, 2026, 1)

    assert result.expenses_cents == 1_000
    assert result.transaction_count == 1


def test_category_spending_returns_empty_list_without_expenses(store):
    from tracker.reports import category_spending

    account = store.get_or_create_account("Everyday", "KES")
    store.add_transaction(Transaction(account, date(2026, 1, 2), "Salary", 10_000))

    assert category_spending(store, 2026, 1) == []


@pytest.mark.parametrize("year, month", [(2026, 0), (2026, 13), (0, 1)])
def test_category_spending_rejects_invalid_year_or_month(store, year, month):
    from tracker.reports import category_spending

    with pytest.raises(ValueError):
        category_spending(store, year, month)

