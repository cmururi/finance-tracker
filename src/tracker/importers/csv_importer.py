"""Generic CSV statement importer driven by a column mapping."""

from __future__ import annotations

import csv
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from tracker.dates import DEFAULT_DATE_FORMAT, parse_date
from tracker.money import parse_amount_to_cents


class ImportFormatError(ValueError):
    """The file as a whole cannot be imported (empty, or columns missing)."""


@dataclass(frozen=True)
class RowError:
    """A single row that could not be parsed, and why."""

    line: int
    message: str

    def __str__(self) -> str:
        return f"line {self.line}: {self.message}"


@dataclass(frozen=True)
class ColumnMapping:
    """Names of the CSV columns to read. Matching ignores case and padding.

    Describe amounts in one of two ways:

    * ``amount``: a single signed column (negative means money out); or
    * ``debit`` and/or ``credit``: separate columns for money out and money
      in. Either cell may be blank, and the sign written in the file is
      ignored (a debit is always money out, a credit always money in).

    With no amount columns given, a single column named ``amount`` is used.
    """

    date: str = "date"
    description: str = "description"
    amount: str | None = None
    debit: str | None = None
    credit: str | None = None

    def __post_init__(self) -> None:
        split = self.debit is not None or self.credit is not None
        if self.amount is not None and split:
            raise ValueError(
                "use either an amount column or debit/credit columns, not both"
            )
        if self.amount is None and not split:
            object.__setattr__(self, "amount", "amount")

    def amount_columns(self) -> list[str]:
        """The mapped columns that carry the amount."""
        names = (self.amount, self.debit, self.credit)
        return [name for name in names if name is not None]


@dataclass(frozen=True)
class ParsedRow:
    posted_on: date
    description: str
    amount_cents: int
    line: int  # line number in the source file, for error messages


@dataclass
class ParseResult:
    """Everything parsed from one file: good rows and the rows that failed."""

    rows: list[ParsedRow]
    errors: list[RowError]

    @property
    def ok(self) -> bool:
        return not self.errors


def _clean(name: str) -> str:
    return name.lstrip("﻿").strip()


def _normalize(name: str) -> str:
    return _clean(name).casefold()


def _cell(record: list[str], position: int, column: str) -> str:
    if position >= len(record):
        raise ValueError(f"missing value for column {column!r}")
    return record[position]


def _optional_amount(
    record: list[str], index: dict[str, int], column: str | None
) -> int | None:
    """Read a column that may be blank; None if unmapped or blank."""
    if column is None:
        return None
    position = index[_normalize(column)]
    text = record[position].strip() if position < len(record) else ""
    return parse_amount_to_cents(text) if text else None


def _read_amount(
    record: list[str], mapping: ColumnMapping, index: dict[str, int]
) -> int:
    if mapping.amount is not None:
        column = mapping.amount
        return parse_amount_to_cents(_cell(record, index[_normalize(column)], column))

    debit = _optional_amount(record, index, mapping.debit)
    credit = _optional_amount(record, index, mapping.credit)
    if debit and credit:  # both non-zero (None and 0 are falsy)
        raise ValueError("both the debit and credit columns have a value")
    if debit:
        return -abs(debit)
    if credit:
        return abs(credit)
    if debit is None and credit is None:
        raise ValueError("no amount: the debit and credit columns are both empty")
    return 0  # a zero placeholder such as 0.00


def parse_csv(
    lines: Iterable[str],
    mapping: ColumnMapping,
    date_format: str = DEFAULT_DATE_FORMAT,
) -> ParseResult:
    """Parse CSV text into rows, collecting every bad row instead of stopping.

    ``lines`` is any iterable of text lines, such as an open file (opened
    with ``newline=""``). Blank lines are skipped. Raises ImportFormatError
    if the file is empty or lacks a mapped column; problems in individual
    rows are reported in ``ParseResult.errors`` with their line numbers.
    """
    reader = csv.reader(lines)
    try:
        header = next(reader)
    except StopIteration:
        raise ImportFormatError("the file is empty") from None

    index = {_normalize(name): position for position, name in enumerate(header)}
    required = [mapping.date, mapping.description, *mapping.amount_columns()]
    missing = [name for name in required if _normalize(name) not in index]
    if missing:
        found = ", ".join(_clean(name) for name in header)
        raise ImportFormatError(
            f"missing column(s): {', '.join(missing)} (found: {found})"
        )

    date_at = index[_normalize(mapping.date)]
    description_at = index[_normalize(mapping.description)]

    rows: list[ParsedRow] = []
    errors: list[RowError] = []
    for record in reader:
        if not any(cell.strip() for cell in record):
            continue  # blank line
        line = reader.line_num
        try:
            rows.append(
                ParsedRow(
                    posted_on=parse_date(
                        _cell(record, date_at, mapping.date), date_format
                    ),
                    description=_cell(
                        record, description_at, mapping.description
                    ).strip(),
                    amount_cents=_read_amount(record, mapping, index),
                    line=line,
                )
            )
        except ValueError as exc:
            errors.append(RowError(line, str(exc)))
    return ParseResult(rows, errors)
