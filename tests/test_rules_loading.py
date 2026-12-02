import re

import pytest

from tracker.rules import RulesError, load_rules, parse_rules

FULL = r"""
[[rule]]
category = "Groceries"
contains = ["grocery", "supermarket"]

[[rule]]
category = "Transport"
regex = '\b(bus|taxi)\b'
direction = "out"

[[rule]]
category = "Income"
contains = "salary"
direction = "in"
"""


def write(tmp_path, text, name="rules.toml"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


# -- reading good files ----------------------------------------------------


def test_a_full_file_is_loaded_in_order(tmp_path):
    rules = load_rules(write(tmp_path, FULL))
    assert [r.category for r in rules] == ["Groceries", "Transport", "Income"]
    assert rules[0].contains == ("grocery", "supermarket")
    assert rules[1].direction == "out"
    assert rules[2].contains == ("salary",)  # a single string is accepted


def test_loaded_regexes_ignore_case(tmp_path):
    transport = load_rules(write(tmp_path, FULL))[1]
    assert transport.matches("NIGHT TAXI", -1200)


def test_loaded_rules_work_end_to_end(tmp_path):
    groceries, _transport, income = load_rules(write(tmp_path, FULL))
    assert groceries.matches("Fresh SUPERMARKET", -3000)
    assert income.matches("Monthly Salary", 250000)
    assert not income.matches("Monthly Salary", -1)


def test_category_names_are_trimmed():
    [rule] = parse_rules({"rule": [{"category": "  Food  ", "contains": "x"}]})
    assert rule.category == "Food"


def test_a_rule_with_only_a_category_is_a_catch_all():
    [rule] = parse_rules({"rule": [{"category": "Other"}]})
    assert rule.matches("anything", -1)


# -- rejecting bad content -------------------------------------------------

BAD = [
    pytest.param({}, "no rules found", id="empty-file"),
    pytest.param({"rule": []}, "no rules found", id="empty-list"),
    pytest.param(
        {"rule": {"category": "X"}}, re.escape("[[rule]]"), id="single-brackets"
    ),
    pytest.param(
        {"rules": [{"category": "X"}]}, "unknown top-level", id="misspelled-table"
    ),
    pytest.param({"rule": ["text"]}, "must be a table", id="not-a-table"),
    pytest.param({"rule": [{"contains": ["a"]}]}, "'category' is required", id="no-category"),
    pytest.param({"rule": [{"category": "  "}]}, "'category' is required", id="blank-category"),
    pytest.param(
        {"rule": [{"category": "X", "contain": ["a"]}]},
        "unknown key 'contain'",
        id="misspelled-key",
    ),
    pytest.param(
        {"rule": [{"category": "X", "contains": 5}]}, "'contains' must be", id="contains-type"
    ),
    pytest.param(
        {"rule": [{"category": "X", "contains": ["a", " "]}]},
        "empty text",
        id="empty-contains-text",
    ),
    pytest.param(
        {"rule": [{"category": "X", "regex": "("}]}, "invalid regex", id="bad-regex"
    ),
    pytest.param(
        {"rule": [{"category": "X", "regex": ""}]}, "empty text", id="empty-regex"
    ),
    pytest.param(
        {"rule": [{"category": "X", "direction": "sideways"}]},
        "'direction' must be",
        id="bad-direction",
    ),
]


@pytest.mark.parametrize("data, message", BAD)
def test_invalid_rules_are_rejected(data, message):
    with pytest.raises(RulesError, match=message):
        parse_rules(data)


def test_errors_name_the_rule_number_and_category():
    data = {
        "rule": [
            {"category": "Groceries", "contains": ["grocery"]},
            {"category": "Food", "regex": "["},
        ]
    }
    with pytest.raises(RulesError, match=re.escape("rule 2 (Food)")):
        parse_rules(data)


# -- reading files ---------------------------------------------------------


def test_invalid_toml_names_the_file(tmp_path):
    path = write(tmp_path, "[[rule]\ncategory = ", name="broken.toml")
    with pytest.raises(RulesError, match="broken.toml: not valid TOML"):
        load_rules(path)


def test_validation_errors_name_the_file(tmp_path):
    path = write(tmp_path, '[[rule]]\ncategory = "X"\ncontain = ["a"]\n')
    with pytest.raises(RulesError, match="rules.toml: rule 1 \\(X\\): unknown key"):
        load_rules(path)


def test_a_file_that_is_not_utf8_is_explained(tmp_path):
    path = tmp_path / "latin.toml"
    path.write_bytes('[[rule]]\ncategory = "Café"\n'.encode("cp1252"))
    with pytest.raises(RulesError, match="UTF-8"):
        load_rules(path)


def test_a_missing_file_raises_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_rules(tmp_path / "nope.toml")
