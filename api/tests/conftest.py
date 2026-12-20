import json
import os
import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

import pytest

from shared.db_scheme import init_db

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "test_data.json"
TABLES = ["users", "manga", "genres", "manga_genres", "entries"] # insertion order (foreign keys)


def build_test_db(db_path: Path) -> None:
    """ Create the database with the project schema and fill it with the small fixture dataset """
    init_db(db_path)
    data = json.loads(FIXTURE_PATH.read_text())
    conn = sqlite3.connect(db_path)
    with closing(conn):
        for table in TABLES:
            columns = list(data[table][0].keys())
            conn.executemany(
                f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})",
                [tuple(row[col] for col in columns) for row in data[table]]
            )
        conn.commit()


# api.database reads its settings (DB_PATH, DUMP_PATH) when it is imported: the test database has to exist
# and the environment has to point at it before the first import of the api package.
TMP_DIR = Path(tempfile.mkdtemp(prefix="tsugiwa_api_tests_"))
TEST_DB_PATH = TMP_DIR / "api_test.db"
TEST_DUMP_PATH = TMP_DIR / "dump.sql" # never read: the database isn't empty
build_test_db(TEST_DB_PATH)
TEST_DUMP_PATH.touch()

_saved_env = {key: os.environ.get(key) for key in ("DB_PATH", "DUMP_PATH")}
os.environ["DB_PATH"] = str(TEST_DB_PATH)
os.environ["DUMP_PATH"] = str(TEST_DUMP_PATH)
try:
    from api import database
    from api.main import app
finally:
    for key, value in _saved_env.items(): # Don't leak the test settings to other test packages
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(TMP_DIR, ignore_errors=True)


@pytest.fixture(scope="session")
def data() -> dict:
    """ Raw fixture dataset, used to compute the expected results """
    return json.loads(FIXTURE_PATH.read_text())

@pytest.fixture
def conn():
    """ Read-only connection opened through the API's own dependency """
    gen = database.get_db()
    connection = next(gen)
    yield connection
    gen.close()

@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    with TestClient(app) as test_client:
        yield test_client
