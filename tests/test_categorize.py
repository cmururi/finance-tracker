from tracker.rules import Rule, categorize

RULES = [
    Rule("Income", contains=("salary",), direction="in"),
    Rule("Refunds", contains=("refund",), direction="in"),
    Rule("Eating out", contains=("coffee", "restaurant")),
    Rule("Shopping", contains=("shop",)),
    Rule("Other"),  # catch-all, last
]


def test_the_first_matching_rule_wins():
    # Matches both "Eating out" and "Shopping"; the earlier rule is used.
    assert categorize(RULES, "Coffee Shop", -450) == "Eating out"


def test_later_rules_are_reached_when_earlier_ones_do_not_match():
    assert categorize(RULES, "Book Shop", -2399) == "Shopping"


def test_direction_chooses_between_otherwise_similar_rules():
    assert categorize(RULES, "Shop refund", 500) == "Refunds"
    assert categorize(RULES, "Shop refund", -500) == "Shopping"
    assert categorize(RULES, "March salary", 250000) == "Income"
    # Money out with the word "salary" skips the Income rule.
    assert categorize(RULES, "Salary advance repaid", -500) == "Other"


def test_a_catch_all_rule_catches_the_rest():
    assert categorize(RULES, "Mystery", -100) == "Other"


def test_no_match_returns_none():
    assert categorize(RULES[:-1], "Mystery", -100) is None


def test_no_rules_returns_none():
    assert categorize([], "Anything", -1) is None
