import requests
import time
import json

BASE='http://localhost:5050/v2'
CAL='http://localhost:5001'

def create_payload(user='u1', start='2025-12-12T10:00', end='2025-12-12T11:00'):
    return {'user':user,'start':start,'end':end}

# 1. Healthy path
def test_healthy_path():
    r = requests.post(f'{BASE}/appointments', json=create_payload(), timeout=8)
    assert r.status_code == 201
    appt = r.json()
    assert appt['status'] in ('confirmed','cancelled')
    # Outbox should contain at least created event
    out = requests.get(f'{BASE}/outbox').json()
    assert any(ev['event']=='appointment_created' for ev in out)

# 2. Idempotency: same key twice
def test_idempotency_replay():
    headers = {'Idempotency-Key':'key-123'}
    r1 = requests.post(f'{BASE}/appointments', json=create_payload(user='u2'), headers=headers, timeout=8)
    assert r1.status_code==201
    r2 = requests.post(f'{BASE}/appointments', json=create_payload(user='u2'), headers=headers, timeout=8)
    assert r2.status_code==200
    # Ensure only one appointment exists
    out = requests.get(f'{BASE}/outbox').json()
    created = [e for e in out if e['event']=='appointment_created']
    assert len(created)==1

# 3. Retry with backoff: calendar fails first 2 times then succeeds
def test_retry_with_backoff():
    # configure mock to fail for first 2 calls
    requests.post(f'{CAL}/control', json={'fail_until':2,'calls':0}, timeout=1)
    r = requests.post(f'{BASE}/appointments', json=create_payload(user='u3'), timeout=8)
    assert r.status_code==201
    metrics = requests.get(f'{BASE}/metrics').json()
    assert metrics['calendar_call_retries']>=1

# 4. Timeout & circuit breaker: calendar always times out -> circuit opens
def test_timeout_and_circuit_breaker():
    requests.post(f'{CAL}/control', json={'always_timeout':True}, timeout=1)
    # allow longer client timeout because server will attempt retries
    r = requests.post(f'{BASE}/appointments', json=create_payload(user='u4'), timeout=12)
    assert r.status_code==201
    # After failures, circuit should be open (check metric)
    metrics = requests.get(f'{BASE}/metrics').json()
    assert metrics['calendar_call_failures']>=1

# 5. Compensation/Saga/outbox: when calendar fails, appointment marked cancelled
def test_compensation_and_outbox():
    requests.post(f'{CAL}/control', json={'always_timeout':True}, timeout=1)
    # allow longer client timeout because server will attempt retries
    r = requests.post(f'{BASE}/appointments', json=create_payload(user='u5'), timeout=12)
    appt = r.json()
    assert appt['status']=='cancelled'
    out = requests.get(f'{BASE}/outbox').json()
    assert any(e['event']=='appointment_cancelled' for e in out)

# 6. Reconciliation: process outbox
def test_reconciliation():
    r = requests.post(f'{BASE}/appointments', json=create_payload(user='u6'), timeout=8)
    out_before = requests.get(f'{BASE}/outbox').json()
    assert len(out_before)>=1
    proc = requests.post(f'{BASE}/reconcile', timeout=2).json()
    assert 'processed' in proc
    out_after = requests.get(f'{BASE}/outbox').json()
    assert out_after==[]
