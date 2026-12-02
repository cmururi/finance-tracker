"""Rule-based categorization: pick a category from a transaction's description."""

from __future__ import annotations

import re
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from tracker.dedup import normalize_description

Direction = Literal["in", "out"]


@dataclass(frozen=True)
class Rule:
    """One categorization rule.

    A rule matches when both of these hold:

    * the description test passes: any ``contains`` text is found in the
      description (ignoring case and extra spaces), or any ``patterns`` regex
      finds a match. A rule with neither matches every description, which is
      handy as a final "Other" rule;
    * the direction test passes: ``"in"`` means money in (a positive amount),
      ``"out"`` means money out (a negative amount), and ``None`` means either.
      A zero amount is neither in nor out.
    """

    category: str
    contains: tuple[str, ...] = ()
    patterns: tuple[re.Pattern[str], ...] = ()
    direction: Direction | None = None

    def matches(self, description: str, amount_cents: int) -> bool:
        if self.direction == "in" and amount_cents <= 0:
            return False
        if self.direction == "out" and amount_cents >= 0:
            return False
        if not self.contains and not self.patterns:
            return True

        collapsed = " ".join(description.split())
        lowered = collapsed.casefold()
        words = (normalize_description(word) for word in self.contains)
        if any(word and word in lowered for word in words):
            return True
        return any(pattern.search(collapsed) for pattern in self.patterns)


def categorize(
    rules: Sequence[Rule], description: str, amount_cents: int
) -> str | None:
    """Return the category of the first rule that matches, or None.

    Order matters: put specific rules before general ones.
    """
    for rule in rules:
        if rule.matches(description, amount_cents):
            return rule.category
    return None


class RulesError(ValueError):
    """The rules file is invalid."""


_ALLOWED_KEYS = ("category", "contains", "regex", "direction")


def _texts(value: Any, key: str, label: str) -> list[str]:
    """Accept one string or a list of strings; reject anything else."""
    items = [value] if isinstance(value, str) else value
    if not isinstance(items, list) or not all(isinstance(i, str) for i in items):
        raise RulesError(f"{label}: {key!r} must be a string or a list of strings")
    if any(not item.strip() for item in items):
        raise RulesError(f"{label}: {key!r} must not contain empty text")
    return items


def parse_rules(data: dict[str, Any]) -> list[Rule]:
    """Build rules from parsed TOML, checking every field.

    Each rule is a ``[[rule]]`` table, written in priority order::

        [[rule]]
        category = "Groceries"
        contains = ["grocery", "supermarket"]   # text or a list of texts
        regex = '^shop\\b'                        # optional, case-insensitive
        direction = "out"                       # optional: "in" or "out"
    """
    unknown = sorted(set(data) - {"rule"})
    if unknown:
        names = ", ".join(repr(name) for name in unknown)
        raise RulesError(
            f"unknown top-level key(s) {names}: write each rule as a [[rule]] table"
        )
    entries = data.get("rule")
    if entries is not None and not isinstance(entries, list):
        raise RulesError("write each rule as its own [[rule]] table (double brackets)")
    if not entries:
        raise RulesError("no rules found: add at least one [[rule]] table")

    rules: list[Rule] = []
    for number, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            raise RulesError(f"rule {number}: must be a table")
        category = entry.get("category")
        label = f"rule {number}"
        if isinstance(category, str) and category.strip():
            label += f" ({category.strip()})"

        for key in entry:
            if key not in _ALLOWED_KEYS:
                allowed = ", ".join(_ALLOWED_KEYS)
                raise RulesError(f"{label}: unknown key {key!r} (allowed: {allowed})")
        if not isinstance(category, str) or not category.strip():
            raise RulesError(f"{label}: 'category' is required and must not be empty")

        contains = tuple(_texts(entry["contains"], "contains", label)) if "contains" in entry else ()
        patterns: list[re.Pattern[str]] = []
        for text in _texts(entry["regex"], "regex", label) if "regex" in entry else []:
            try:
                patterns.append(re.compile(text, re.IGNORECASE))
            except re.error as exc:
                raise RulesError(f"{label}: invalid regex {text!r}: {exc}") from exc
        direction = entry.get("direction")
        if direction is not None and direction not in ("in", "out"):
            raise RulesError(
                f"{label}: 'direction' must be \"in\" or \"out\", not {direction!r}"
            )
        rules.append(Rule(category.strip(), contains, tuple(patterns), direction))
    return rules


def load_rules(path: str | Path) -> list[Rule]:
    """Read and validate a TOML rules file.

    Raises RulesError for invalid content and OSError if it cannot be read.
    """
    try:
        with open(path, "rb") as handle:
            data = tomllib.load(handle)
    except tomllib.TOMLDecodeError as exc:
        raise RulesError(f"{path}: not valid TOML: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise RulesError(f"{path}: the file must be saved as UTF-8") from exc
    try:
        return parse_rules(data)
    except RulesError as exc:
        raise RulesError(f"{path}: {exc}") from exc
