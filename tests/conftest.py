"""Shared test helpers."""

import io

import pytest

from tracker.importers.csv_importer import ColumnMapping, parse_csv


@pytest.fixture
def parse_result():
    """Parse CSV text and return the full ParseResult."""

    def _parse_result(text, mapping=None, **kwargs):
        return parse_csv(io.StringIO(text), mapping or ColumnMapping(), **kwargs)

    return _parse_result


@pytest.fixture
def parse(parse_result):
    """Parse CSV text that should be fully valid; return just the rows."""

    def _parse(text, mapping=None, **kwargs):
        result = parse_result(text, mapping, **kwargs)
        assert not result.errors, result.errors
        return result.rows

    return _parse


@pytest.fixture
def first_error(parse_result):
    """Parse CSV text that should contain a bad row; return the first error."""

    def _first_error(text, mapping=None, **kwargs):
        result = parse_result(text, mapping, **kwargs)
        assert result.errors, "expected at least one row error"
        return result.errors[0]

    return _first_error
