"""Rule-based categorization: pick a category from a transaction's description."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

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
