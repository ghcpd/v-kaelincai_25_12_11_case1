"""Pytest fixtures to start the v2 service and the notification mock in-process.

Servers are started using werkzeug's make_server in background threads so tests
can call HTTP endpoints deterministically.
"""
import pytest
import time
import requests
import json
import threading
from pathlib import Path

from werkzeug.serving import make_server

import src.service as svc_module
import mocks.notification_mock as mock_module

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)


class ServerThread:
    def __init__(self, app, host, port):
        self.server = make_server(host, port, app)
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.daemon = True

    def start(self):
        self.thread.start()

    def stop(self):
        try:
            self.server.shutdown()
        except Exception:
            pass


@pytest.fixture(scope="session")
def servers():
    """Start notification mock and appointment service; yield base urls.

    At teardown we collect metrics and write results/results_post.json.
    """
    # Start mock first
    mock_app = mock_module.app
    # use high ports to avoid local collisions
    mock_srv = ServerThread(mock_app, "127.0.0.1", 55002)
    mock_srv.start()

    # Create service app configured to talk to mock
    service_app = svc_module.create_app(notification_url="http://127.0.0.1:55002/notify")
    svc_srv = ServerThread(service_app, "127.0.0.1", 55001)
    svc_srv.start()

    # Wait for both to be ready
    deadline = time.time() + 5.0
    while time.time() < deadline:
        try:
            r1 = requests.get("http://127.0.0.1:55002/state", timeout=0.5)
            r2 = requests.get("http://127.0.0.1:55001/v2/health", timeout=0.5)
            if r1.status_code == 200 and r2.status_code == 200:
                break
        except Exception:
            time.sleep(0.1)

    yield {
        "service_url": "http://127.0.0.1:55001",
        "mock_url": "http://127.0.0.1:55002",
    }

    # Collect metrics and write artifacts
    try:
        metrics = requests.get("http://127.0.0.1:55001/v2/metrics", timeout=2.0).json()
    except Exception as ex:
        metrics = {"error": f"failed to fetch metrics: {ex}"}

    # Outbox and state
    try:
        outbox = requests.get("http://127.0.0.1:55001/v2/outbox", timeout=2.0).json()
    except Exception as ex:
        outbox = {"error": f"failed to fetch outbox: {ex}"}

    results = {
        "metrics": metrics,
        "outbox": outbox,
    }

    (RESULTS_DIR / "results_post.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    # Stop servers
    svc_srv.stop()
    mock_srv.stop()

