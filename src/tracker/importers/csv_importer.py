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


class RowError(ValueError):
    """A single row could not be parsed."""

    def __init__(self, line: int, message: str) -> None:
        super().__init__(f"line {line}: {message}")
        self.line = line
        self.message = message


@dataclass(frozen=True)
class ColumnMapping:
    """Names of the CSV columns to read. Matching ignores case and padding."""

    date: str = "date"
    description: str = "description"
    amount: str = "amount"


@dataclass(frozen=True)
class ParsedRow:
    posted_on: date
    description: str
    amount_cents: int
    line: int  # line number in the source file, for error messages


def _clean(name: str) -> str:
    return name.lstrip("﻿").strip()


def _normalize(name: str) -> str:
    return _clean(name).casefold()


def _cell(record: list[str], position: int, column: str) -> str:
    if position >= len(record):
        raise ValueError(f"missing value for column {column!r}")
    return record[position]


def _read_amount(
    record: list[str], mapping: ColumnMapping, index: dict[str, int]
) -> int:
    column = mapping.amount
    return parse_amount_to_cents(_cell(record, index[_normalize(column)], column))


def parse_csv(
    lines: Iterable[str],
    mapping: ColumnMapping,
    date_format: str = DEFAULT_DATE_FORMAT,
) -> list[ParsedRow]:
    """Parse CSV text into rows, stopping at the first bad row.

    ``lines`` is any iterable of text lines, such as an open file (opened
    with ``newline=""``). Blank lines are skipped. Raises ImportFormatError
    if the file is empty or lacks a mapped column, and RowError for the first
    row that cannot be parsed.
    """
    reader = csv.reader(lines)
    try:
        header = next(reader)
    except StopIteration:
        raise ImportFormatError("the file is empty") from None

    index = {_normalize(name): position for position, name in enumerate(header)}
    required = [mapping.date, mapping.description, mapping.amount]
    missing = [name for name in required if _normalize(name) not in index]
    if missing:
        found = ", ".join(_clean(name) for name in header)
        raise ImportFormatError(
            f"missing column(s): {', '.join(missing)} (found: {found})"
        )

    date_at = index[_normalize(mapping.date)]
    description_at = index[_normalize(mapping.description)]

    rows: list[ParsedRow] = []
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
            raise RowError(line, str(exc)) from exc
    return rows
