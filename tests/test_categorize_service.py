from collections import Counter
from datetime import date

import pytest

from tracker.rules import Rule
from tracker.service import CategorizeSummary, categorize_transactions
from tracker.storage import Storage, Transaction

RULES = [
    Rule("Income", contains=("salary",), direction="in"),
    Rule("Eating out", contains=("coffee",)),
    Rule("Transport", contains=("bus",)),
]


@pytest.fixture
def store():
    with Storage(":memory:") as s:
        yield s


@pytest.fixture
def account(store):
    return store.get_or_create_account("Checking", "USD")


def add(store, account, description, cents=-500, category=None):
    category_id = store.get_or_create_category(category) if category else None
    return store.add_transaction(
        Transaction(
            account_id=account,
            posted_on=date(2026, 1, 15),
            description=description,
            amount_cents=cents,
            category_id=category_id,
        )
    )


def categories(store):
    names = store.category_names()
    return [(t.description, names.get(t.category_id)) for t in store.list_transactions()]


def test_uncategorized_transactions_get_categories(store, account):
    add(store, account, "March Salary", 250000)
    add(store, account, "Coffee Corner")
    add(store, account, "City bus")
    add(store, account, "Mystery")
    summary = categorize_transactions(store, RULES)
    assert (summary.categorized, summary.unmatched) == (3, 1)
    assert categories(store) == [
        ("March Salary", "Income"),
        ("Coffee Corner", "Eating out"),
        ("City bus", "Transport"),
        ("Mystery", None),
    ]


def test_direction_is_respected(store, account):
    add(store, account, "Salary advance repaid", -500)  # money out
    summary = categorize_transactions(store, RULES)
    assert (summary.categorized, summary.unmatched) == (0, 1)


def test_unmatched_descriptions_are_counted_in_normal_form(store, account):
    add(store, account, "Mystery Shop")
    add(store, account, "MYSTERY   shop")
    add(store, account, "Other")
    summary = categorize_transactions(store, RULES)
    assert summary.unmatched_descriptions == Counter({"mystery shop": 2, "other": 1})
    assert summary.unmatched == 3


def test_running_twice_changes_nothing_the_second_time(store, account):
    add(store, account, "Coffee Corner")
    add(store, account, "Mystery")
    categorize_transactions(store, RULES)
    again = categorize_transactions(store, RULES)
    assert (again.categorized, again.unmatched) == (0, 1)


def test_existing_categories_are_left_alone_by_default(store, account):
    add(store, account, "Coffee Corner", category="Manual")
    summary = categorize_transactions(store, RULES)
    assert summary.categorized == 0
    assert categories(store) == [("Coffee Corner", "Manual")]


def test_recategorize_overrides_existing_categories(store, account):
    add(store, account, "Coffee Corner", category="Manual")
    summary = categorize_transactions(store, RULES, recategorize=True)
    assert summary.categorized == 1
    assert categories(store) == [("Coffee Corner", "Eating out")]


def test_recategorize_keeps_a_category_when_no_rule_matches(store, account):
    add(store, account, "Rent", category="Housing")
    summary = categorize_transactions(store, RULES, recategorize=True)
    assert (summary.categorized, summary.unmatched) == (0, 0)
    assert categories(store) == [("Rent", "Housing")]


def test_recategorize_does_not_count_unchanged_categories(store, account):
    add(store, account, "Coffee Corner", category="Eating out")
    summary = categorize_transactions(store, RULES, recategorize=True)
    assert summary.categorized == 0


def test_dry_run_saves_nothing_and_creates_no_categories(store, account):
    add(store, account, "Coffee Corner")
    summary = categorize_transactions(store, RULES, dry_run=True)
    assert summary.categorized == 1
    assert categories(store) == [("Coffee Corner", None)]
    assert store.category_names() == {}


def test_an_empty_database_is_fine(store):
    assert categorize_transactions(store, RULES) == CategorizeSummary(0, 0, Counter())
