import os
import time
import json
import sqlite3
import requests
import threading
from werkzeug.serving import make_server
import pytest

from src import app as appointments_app
from mocks import mock_calendar

DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'appointments.db')


class MockServerThread(threading.Thread):
    def __init__(self, app, host='127.0.0.1', port=5001):
        threading.Thread.__init__(self)
        self.srv = make_server(host, port, app)
        self.ctx = app.app_context()
        self.ctx.push()

    def run(self):
        self.srv.serve_forever()

    def shutdown(self):
        self.srv.shutdown()


@pytest.fixture(scope='session', autouse=True)
def mock_calendar_server():
    srv = MockServerThread(mock_calendar.app)
    srv.start()
    # ensure running
    r = requests.get('http://127.0.0.1:5001/health')
    assert r.status_code == 200
    yield
    srv.shutdown()


# clear_db is handled in tests/conftest.py


@pytest.fixture
def client():
    appointments_app.app.config['TESTING'] = True
    with appointments_app.app.test_client() as c:
        yield c


def test_health_check(client):
    r = client.get('/api/v2/health')
    assert r.status_code == 200
    data = r.get_json()
    assert data['status'] == 'ok'


def test_happy_path_confirm_booking(client):
    # mock calendar success
    requests.post('http://127.0.0.1:5001/set_mode', json={'mode': 'success'})

    r = client.post('/api/v2/appointments', json={'customer': 'alice@example.com', 'start_time': '2026-01-10T10:00:00'})
    assert r.status_code == 202
    data = r.get_json()
    appointment_id = data['appointment']['id']

    # process outbox - should confirm
    r2 = client.post('/api/v2/process_outbox')
    assert r2.status_code == 200
    processed = r2.get_json()['processed']
    assert any(p['status'] == 'done' for p in processed)

    # fetch appointment - should be confirmed
    g = client.get(f'/api/v2/appointments/{appointment_id}')
    assert g.status_code == 200
    ap = g.get_json()['appointment']
    assert ap['status'] == 'confirmed'


def test_idempotency_key_prevents_duplicates(client):
    requests.post('http://127.0.0.1:5001/set_mode', json={'mode': 'success'})
    headers = {'Idempotency-Key': 'key-123'}
    r1 = client.post('/api/v2/appointments', json={'customer': 'bob@example.com', 'start_time': '2026-01-11T09:00:00'}, headers=headers)
    assert r1.status_code == 202
    payload1 = r1.get_json()['appointment']

    r2 = client.post('/api/v2/appointments', json={'customer': 'bob@example.com', 'start_time': '2026-01-11T09:00:00'}, headers=headers)
    assert r2.status_code == 200
    payload2 = r2.get_json()['appointment']

    assert payload1['id'] == payload2['id']


def test_retry_and_backoff_then_success(client):
    # flaky: fail once then succeed
    requests.post('http://127.0.0.1:5001/set_mode', json={'mode': 'flaky', 'failures_left': 1})
    r = client.post('/api/v2/appointments', json={'customer': 'carol@example.com', 'start_time': '2026-01-12T11:00:00'})
    assert r.status_code == 202

    # first processing: should get retry
    r1 = client.post('/api/v2/process_outbox')
    processed = r1.get_json()['processed']
    assert any(p['status'] == 'retry' for p in processed)

    # second processing: should succeed
    r2 = client.post('/api/v2/process_outbox')
    processed2 = r2.get_json()['processed']
    assert any(p['status'] == 'done' for p in processed2)


def test_timeout_and_permanent_failure_marks_appointment_failed(client):
    # slow will timeout (request timeout is 1s in app)
    requests.post('http://127.0.0.1:5001/set_mode', json={'mode': 'slow'})
    r = client.post('/api/v2/appointments', json={'customer': 'dave@example.com', 'start_time': '2026-01-13T14:00:00'})
    assert r.status_code == 202

    # process outbox multiple times to exhaust retries
    for _ in range(6):
        client.post('/api/v2/process_outbox')
    # check outbox final status
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT status, attempts FROM outbox ORDER BY id DESC LIMIT 1")
    row = cur.fetchone()
    assert row[0] == 'failed'
    assert row[1] >= 5

    # appointment should be marked failed
    cur.execute('SELECT status FROM appointments ORDER BY created_at DESC LIMIT 1')
    ap_row = cur.fetchone()
    assert ap_row[0] == 'failed'
    conn.close()
