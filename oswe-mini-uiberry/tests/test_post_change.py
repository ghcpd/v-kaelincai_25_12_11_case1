"""Integration tests derived from crash points and risks.

Tests cover:
- basic happy path
- idempotency
- retry/backoff and outbox
- timeout and circuit-breaker
- compensation (Saga) on persistent failure

These tests exercise the v2 runtime and the notification mock to validate
behaviors that would be required in a replacement system.
"""
import requests
import time
import json


def post_appt(base, payload, idempotency_key=None):
    headers = {}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    r = requests.post(base + "/v2/appointments", json=payload, headers=headers, timeout=5.0)
    return r


def get_metrics(base):
    return requests.get(base + "/v2/metrics", timeout=2.0).json()


def get_outbox(base):
    return requests.get(base + "/v2/outbox", timeout=2.0).json()


def test_basic_create_and_list(servers):
    base = servers["service_url"]
    payload = {"when": "2025-12-20T10:00:00", "customer": "Alice Demo", "notify_behavior": "ok"}
    r = post_appt(base, payload)
    assert r.status_code == 201
    body = r.json()
    assert "appointment" in body

    # List should contain the created appointment
    listed = requests.get(base + "/v2/appointments").json()
    assert listed["count"] >= 1


def test_idempotency_replay(servers):
    base = servers["service_url"]
    payload = {"when": "2025-12-20T11:00:00", "customer": "Bob Replay", "notify_behavior": "ok"}
    key = "idem-key-123"
    r1 = post_appt(base, payload, idempotency_key=key)
    assert r1.status_code == 201
    r2 = post_appt(base, payload, idempotency_key=key)
    # Second call should be idempotent and return 200 with replayed:true
    assert r2.status_code == 200
    assert r2.json().get("replayed") in (True, 1)

    metrics = get_metrics(base)
    assert metrics.get("idempotent_replays", 0) >= 1


def test_notification_retry_and_outbox(servers):
    base = servers["service_url"]
    # Flaky behavior: mock fails twice then succeeds
    payload = {"when": "2025-12-20T12:00:00", "customer": "Charlie Retry", "notify_behavior": "flaky"}
    r = post_appt(base, payload)
    assert r.status_code == 201

    # Give the server a moment to complete retries
    time.sleep(1.0)

    metrics = get_metrics(base)
    # There should be retries recorded
    assert metrics.get("notification_retries", 0) >= 1

    out = get_outbox(base)
    # Outbox should contain notification attempts for the appointment
    assert out.get("len", 0) >= 1


def test_timeout_and_circuit_breaker(servers):
    base = servers["service_url"]
    # Create several appointments that cause delays to trip the circuit
    payload = {"when": "2025-12-20T13:00:00", "customer": "Dana Timeout", "notify_behavior": "delay"}
    # Fire multiple times to increase failure count
    for _ in range(4):
        r = post_appt(base, payload)
        assert r.status_code in (201, 200)
        time.sleep(0.2)

    # After a few attempts, the circuit should be open
    metrics = get_metrics(base)
    assert metrics.get("circuit_state") == "OPEN"


def test_compensation_on_persistent_failure(servers):
    base = servers["service_url"]
    payload = {"when": "2025-12-20T14:00:00", "customer": "Eve Compensate", "notify_behavior": "fail"}
    r = post_appt(base, payload)
    assert r.status_code == 201

    # Allow retries/compensation to run
    time.sleep(1.0)

    # Outbox should include a compensation entry
    out = get_outbox(base)
    found_comp = any((o.get("type") == "compensation" for o in out.get("outbox", [])))
    assert found_comp, "Compensation record not found in outbox"

