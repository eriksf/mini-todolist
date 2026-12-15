"""Shared fixtures."""

from pathlib import Path

import pytest


@pytest.fixture
def csv_path(tmp_path: Path) -> Path:
    """A CSV location inside tmp_path; the file does not exist yet."""
    return tmp_path / "todos.csv"
