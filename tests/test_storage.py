import sqlite3
from datetime import date

import pytest

from tracker.storage import Storage, Transaction


@pytest.fixture
def store():
    with Storage(":memory:") as s:
        yield s


@pytest.fixture
def account(store):
    return store.get_or_create_account("Checking", "USD")


def txn(account_id, **overrides):
    fields = dict(
        account_id=account_id,
        posted_on=date(2026, 1, 15),
        description="Coffee shop",
        amount_cents=-450,
    )
    fields.update(overrides)
    return Transaction(**fields)


# -- schema and accounts ---------------------------------------------------


def test_reopening_a_database_file_keeps_data(tmp_path):
    path = tmp_path / "tracker.db"
    with Storage(path) as s:
        account_id = s.get_or_create_account("Checking", "USD")
        s.add_transaction(txn(account_id))
    with Storage(path) as s:
        assert len(s.list_transactions()) == 1


def test_get_or_create_account_is_idempotent(store):
    first = store.get_or_create_account("Checking", "USD")
    second = store.get_or_create_account("Checking", "USD")
    assert first == second


def test_account_currency_mismatch_is_rejected(store):
    store.get_or_create_account("Checking", "USD")
    with pytest.raises(ValueError, match="currency"):
        store.get_or_create_account("Checking", "EUR")


# -- categories ------------------------------------------------------------


def test_get_or_create_category_is_idempotent(store):
    assert store.get_or_create_category("Food") == store.get_or_create_category(
        "Food"
    )
    assert store.get_or_create_category("Food") != store.get_or_create_category(
        "Rent"
    )


# -- transactions ----------------------------------------------------------


def test_transaction_round_trip(store, account):
    category = store.get_or_create_category("Food")
    new_id = store.add_transaction(
        txn(account, category_id=category, dedup_key="k1")
    )
    [saved] = store.list_transactions()
    assert saved == Transaction(
        id=new_id,
        account_id=account,
        posted_on=date(2026, 1, 15),
        description="Coffee shop",
        amount_cents=-450,
        category_id=category,
        dedup_key="k1",
    )


def test_transactions_are_listed_oldest_first(store, account):
    store.add_transaction(txn(account, posted_on=date(2026, 3, 1)))
    store.add_transaction(txn(account, posted_on=date(2026, 1, 1)))
    store.add_transaction(txn(account, posted_on=date(2026, 2, 1)))
    dates = [t.posted_on for t in store.list_transactions()]
    assert dates == sorted(dates)


def test_date_range_start_inclusive_end_exclusive(store, account):
    for day in (date(2026, 1, 31), date(2026, 2, 1), date(2026, 2, 28), date(2026, 3, 1)):
        store.add_transaction(txn(account, posted_on=day))
    feb = store.list_transactions(start=date(2026, 2, 1), end=date(2026, 3, 1))
    assert [t.posted_on for t in feb] == [date(2026, 2, 1), date(2026, 2, 28)]


def test_filter_by_account(store, account):
    other = store.get_or_create_account("Savings", "USD")
    store.add_transaction(txn(account))
    store.add_transaction(txn(other))
    assert len(store.list_transactions(account_id=other)) == 1


# -- duplicates ------------------------------------------------------------


def test_same_dedup_key_in_same_account_is_skipped(store, account):
    assert store.add_transaction(txn(account, dedup_key="abc")) is not None
    assert store.add_transaction(txn(account, dedup_key="abc")) is None
    assert len(store.list_transactions()) == 1


def test_same_dedup_key_in_different_accounts_is_allowed(store, account):
    other = store.get_or_create_account("Savings", "USD")
    assert store.add_transaction(txn(account, dedup_key="abc")) is not None
    assert store.add_transaction(txn(other, dedup_key="abc")) is not None


def test_transactions_without_a_key_are_never_duplicates(store, account):
    assert store.add_transaction(txn(account)) is not None
    assert store.add_transaction(txn(account)) is not None
    assert len(store.list_transactions()) == 2


# -- integrity -------------------------------------------------------------


def test_unknown_account_is_rejected(store):
    with pytest.raises(sqlite3.IntegrityError):
        store.add_transaction(txn(account_id=999))


def test_fractional_amounts_are_rejected(store, account):
    with pytest.raises(sqlite3.IntegrityError):
        store.add_transaction(txn(account, amount_cents=12.5))


# -- bulk insert -----------------------------------------------------------


def test_add_many_inserts_everything(store, account):
    batch = [txn(account, dedup_key=f"k{i}") for i in range(3)]
    assert store.add_many(batch) == (3, 0)
    assert len(store.list_transactions()) == 3


def test_add_many_counts_duplicates_across_and_within_batches(store, account):
    store.add_transaction(txn(account, dedup_key="old"))
    batch = [
        txn(account, dedup_key="old"),
        txn(account, dedup_key="new"),
        txn(account, dedup_key="new"),
    ]
    assert store.add_many(batch) == (1, 2)
    assert len(store.list_transactions()) == 2


def test_add_many_with_nothing_is_a_no_op(store):
    assert store.add_many([]) == (0, 0)


def test_add_many_accepts_a_generator(store, account):
    batch = (txn(account, dedup_key=str(i)) for i in range(2))
    assert store.add_many(batch) == (2, 0)


def test_add_many_is_atomic(store, account):
    batch = [txn(account, dedup_key="good"), txn(account_id=999, dedup_key="bad")]
    with pytest.raises(sqlite3.IntegrityError):
        store.add_many(batch)
    assert store.list_transactions() == []


# -- categories on transactions -------------------------------------------


def test_uncategorized_only_filters_the_listing(store, account):
    food = store.get_or_create_category("Food")
    store.add_transaction(txn(account, description="A", category_id=food))
    store.add_transaction(txn(account, description="B"))
    listed = store.list_transactions(uncategorized_only=True)
    assert [t.description for t in listed] == ["B"]


def test_category_names_maps_ids_to_names(store):
    food = store.get_or_create_category("Food")
    rent = store.get_or_create_category("Rent")
    assert store.category_names() == {food: "Food", rent: "Rent"}


def test_category_names_is_empty_without_categories(store):
    assert store.category_names() == {}


def test_set_categories_updates_and_counts(store, account):
    food = store.get_or_create_category("Food")
    first = store.add_transaction(txn(account))
    second = store.add_transaction(txn(account))
    assert store.set_categories([(first, food), (second, food)]) == 2
    assert {t.category_id for t in store.list_transactions()} == {food}


def test_set_categories_can_clear_a_category(store, account):
    food = store.get_or_create_category("Food")
    only = store.add_transaction(txn(account, category_id=food))
    store.set_categories([(only, None)])
    assert store.list_transactions()[0].category_id is None


def test_set_categories_ignores_unknown_transactions(store):
    food = store.get_or_create_category("Food")
    assert store.set_categories([(12345, food)]) == 0


def test_set_categories_is_atomic(store, account):
    food = store.get_or_create_category("Food")
    first = store.add_transaction(txn(account))
    second = store.add_transaction(txn(account))
    with pytest.raises(sqlite3.IntegrityError):
        store.set_categories([(first, food), (second, 999)])  # 999: no such category
    assert [t.category_id for t in store.list_transactions()] == [None, None]
