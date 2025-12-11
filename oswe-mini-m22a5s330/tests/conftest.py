import os
import sys
import sqlite3
import pytest

# Make project root importable
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src import app as appointments_app

DB_PATH = os.path.join(ROOT, 'data', 'appointments.db')


@pytest.fixture(autouse=True)
def clear_db():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    appointments_app.init_db()
    yield


@pytest.fixture
def client():
    appointments_app.app.config['TESTING'] = True
    with appointments_app.app.test_client() as c:
        yield c
