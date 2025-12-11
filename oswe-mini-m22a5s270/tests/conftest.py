import threading
import time
import requests
import pytest
import sys
import pathlib

# Ensure repo root is on sys.path for package imports
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import app as appointment_app
from mocks import calendar_mock

@pytest.fixture(scope='session', autouse=True)
def start_servers():
    # start calendar mock
    cal_app = calendar_mock.create_app()
    cal_thread = threading.Thread(target=lambda: cal_app.run(port=5001, debug=False), daemon=True)
    cal_thread.start()
    # start appointment app on non-conflicting port 5050
    appt_thread = threading.Thread(target=lambda: appointment_app.app.run(port=5050, debug=False), daemon=True)
    appt_thread.start()
    # Give servers time to start
    time.sleep(0.5)
    yield
    # no explicit teardown needed for daemon threads

@pytest.fixture(autouse=True)
def reset_state():
    # Reset calendar mock
    try:
        requests.post('http://localhost:5001/control', json={'fail_until':0,'calls':0,'delay':0,'always_timeout':False}, timeout=1)
    except Exception:
        pass
    # Clear appointment stores
    from src import app as ap
    ap.APPOINTMENTS.clear()
    ap.IDEMPOTENCY.clear()
    ap.OUTBOX.clear()
    # Reset circuit and metrics
    ap.CIRCUIT.update({'open':False,'fail_count':0,'reset_time':0})
    ap.METRICS.update({'calendar_call_retries':0,'calendar_call_failures':0})
    yield
