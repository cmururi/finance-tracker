"""Shared test helpers."""

import io

import pytest

from tracker.importers.csv_importer import ColumnMapping, RowError, parse_csv


@pytest.fixture
def parse():
    """Parse CSV text (default column mapping unless one is given)."""

    def _parse(text, mapping=None, **kwargs):
        return parse_csv(io.StringIO(text), mapping or ColumnMapping(), **kwargs)

    return _parse


@pytest.fixture
def first_error():
    """Parse CSV text that is expected to contain a bad row; return the error."""

    def _first_error(text, mapping=None, **kwargs):
        with pytest.raises(RowError) as excinfo:
            parse_csv(io.StringIO(text), mapping or ColumnMapping(), **kwargs)
        return excinfo.value

    return _first_error
