import re

from tracker.rules import Rule


def rule(**kwargs):
    return Rule(category="Test", **kwargs)


# -- contains --------------------------------------------------------------


def test_contains_ignores_case():
    assert rule(contains=("coffee",)).matches("COFFEE Corner", -450)


def test_contains_ignores_extra_spaces():
    assert rule(contains=("coffee corner",)).matches("Coffee    Corner", -450)


def test_contains_matches_inside_a_word():
    assert rule(contains=("grocer",)).matches("Grocery Mart", -5420)


def test_any_of_several_words_is_enough():
    r = rule(contains=("taxi", "bus"))
    assert r.matches("City Bus Pass", -3500)
    assert r.matches("Night TAXI", -1200)


def test_no_match_returns_false():
    assert not rule(contains=("coffee",)).matches("Electric Co", -8000)


def test_an_empty_contains_text_matches_nothing():
    assert not rule(contains=("",)).matches("Anything", -100)


# -- regex -----------------------------------------------------------------


def test_regex_searches_the_description():
    r = rule(patterns=(re.compile(r"^uber\b", re.IGNORECASE),))
    assert r.matches("Uber *Trip", -900)
    assert not r.matches("Superuber", -900)


def test_regex_and_contains_can_be_combined():
    r = rule(contains=("bolt",), patterns=(re.compile(r"\bbus\b", re.I),))
    assert r.matches("Bolt ride", -500)
    assert r.matches("Express bus", -500)
    assert not r.matches("Bust of Caesar", -500)


# -- direction -------------------------------------------------------------


def test_direction_in_needs_a_positive_amount():
    r = rule(contains=("refund",), direction="in")
    assert r.matches("Refund", 500)
    assert not r.matches("Refund", -500)


def test_direction_out_needs_a_negative_amount():
    r = rule(contains=("refund",), direction="out")
    assert r.matches("Refund", -500)
    assert not r.matches("Refund", 500)


def test_a_zero_amount_is_neither_in_nor_out():
    assert not rule(direction="in").matches("Anything", 0)
    assert not rule(direction="out").matches("Anything", 0)
    assert rule().matches("Anything", 0)


# -- rules with no description test ---------------------------------------


def test_a_rule_with_no_conditions_matches_everything():
    assert rule().matches("Whatever", -1)
    assert rule().matches("", 1)


def test_a_direction_only_rule_matches_any_description():
    r = rule(direction="in")
    assert r.matches("Whatever", 100)
    assert not r.matches("Whatever", -100)
