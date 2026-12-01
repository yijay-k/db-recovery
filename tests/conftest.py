from pathlib import Path

import pytest

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "olist"


@pytest.fixture(scope="session")
def fixture_dir() -> Path:
    return FIXTURE_DIR


@pytest.fixture(scope="session")
def fixture_tables(fixture_dir):
    from dbrecovery.data.olist import load_olist

    return load_olist(fixture_dir)
