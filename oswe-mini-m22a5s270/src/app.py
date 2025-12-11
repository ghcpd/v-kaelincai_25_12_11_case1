from flask import Flask, request, jsonify
import uuid
import time
import requests
import logging
import threading
from pathlib import Path

app = Flask(__name__)

# In-memory stores (for prototype/testing)
APPOINTMENTS = {}  # id -> appointment dict
IDEMPOTENCY = {}   # idempotency_key -> appointment_id
OUTBOX = []        # list of events
METRICS = {
    'calendar_call_retries': 0,
    'calendar_call_failures': 0,
}

# Simple structured logger
logger = logging.getLogger('appointment_service')
log_path = Path(__file__).resolve().parents[1] / 'logs' / 'log_post.txt'
log_path.parent.mkdir(parents=True, exist_ok=True)
handler = logging.StreamHandler(open(str(log_path),'a'))
formatter = logging.Formatter('%(message)s')
handler.setFormatter(formatter)
logger.addHandler(handler)
logger.setLevel(logging.INFO)

# Helper to log structured event
def log_event(level, request_id, message, **kwargs):
    payload = {
        'ts': int(time.time()*1000),
        'level': level,
        'request_id': request_id,
        'message': message,
    }
    payload.update(kwargs)
    # Mask any sensitive fields
    if 'payment' in payload:
        payload['payment'] = '***masked***'
    logger.info(jsonify(payload).get_data(as_text=True))

import json

# Circuit breaker state (very simple)
CIRCUIT = {'open': False, 'fail_count': 0, 'threshold': 3, 'reset_time': 0}

def call_calendar_service(appointment, request_id, timeout=1.0):
    # Respects circuit breaker
    if CIRCUIT['open'] and time.time() < CIRCUIT['reset_time']:
        METRICS['calendar_call_failures'] += 1
        raise RuntimeError('circuit-open')

    url = 'http://localhost:5001/calendar/create'
    max_attempts = 3
    backoff = 0.05
    for attempt in range(1, max_attempts+1):
        try:
            resp = requests.post(url, json=appointment, timeout=timeout)
            if resp.status_code == 200:
                # reset circuit on success
                CIRCUIT['fail_count'] = 0
                return resp.json()
            else:
                METRICS['calendar_call_retries'] += 1
                time.sleep(backoff * attempt)
        except Exception as e:
            METRICS['calendar_call_retries'] += 1
            time.sleep(backoff * attempt)
    # if we get here, mark circuit
    CIRCUIT['fail_count'] += 1
    METRICS['calendar_call_failures'] += 1
    if CIRCUIT['fail_count'] >= CIRCUIT['threshold']:
        CIRCUIT['open'] = True
        CIRCUIT['reset_time'] = time.time() + 5
    raise RuntimeError('calendar-failed')

@app.route('/v2/appointments', methods=['POST'])
def create_appointment():
    request_id = request.headers.get('X-Request-ID', str(uuid.uuid4()))
    idempotency_key = request.headers.get('Idempotency-Key')
    payload = request.get_json() or {}

    # Basic validation
    if 'start' not in payload or 'end' not in payload or 'user' not in payload:
        return jsonify({'error':'missing fields'}), 400

    # Idempotency handling
    if idempotency_key and idempotency_key in IDEMPOTENCY:
        appt_id = IDEMPOTENCY[idempotency_key]
        appt = APPOINTMENTS.get(appt_id)
        log_event('info', request_id, 'idempotent-replay', appointment_id=appt_id)
        return jsonify(appt), 200

    appt_id = str(uuid.uuid4())
    appt = {
        'id': appt_id,
        'start': payload['start'],
        'end': payload['end'],
        'user': payload['user'],
        'status': 'pending'
    }
    APPOINTMENTS[appt_id] = appt
    if idempotency_key:
        IDEMPOTENCY[idempotency_key] = appt_id

    # Append to outbox
    OUTBOX.append({'event':'appointment_created','id':appt_id,'payload':appt})

    # Try to provision with external calendar synchronously (for demo)
    try:
        cal_resp = call_calendar_service(appt, request_id)
        appt['status'] = 'confirmed'
        OUTBOX.append({'event':'appointment_confirmed','id':appt_id,'payload':cal_resp})
        log_event('info', request_id, 'appointment_confirmed', appointment_id=appt_id)
    except Exception as e:
        # Schedule compensation: mark cancelled
        appt['status'] = 'cancelled'
        OUTBOX.append({'event':'appointment_cancelled','id':appt_id,'reason':str(e)})
        log_event('error', request_id, 'calendar_failed', appointment_id=appt_id, error=str(e))

    return jsonify(appt), 201

@app.route('/v2/appointments/<id>', methods=['GET'])
def get_appointment(id):
    appt = APPOINTMENTS.get(id)
    if not appt:
        return jsonify({'error':'not-found'}), 404
    return jsonify(appt)

@app.route('/v2/outbox', methods=['GET'])
def get_outbox():
    return jsonify(OUTBOX)

@app.route('/v2/metrics', methods=['GET'])
def get_metrics():
    return jsonify(METRICS)

# Simple reconciliation endpoint to process outbox
@app.route('/v2/reconcile', methods=['POST'])
def reconcile():
    processed = []
    for ev in list(OUTBOX):
        processed.append(ev)
        OUTBOX.remove(ev)
    return jsonify({'processed':processed})

if __name__ == '__main__':
    app.run(port=5000)
