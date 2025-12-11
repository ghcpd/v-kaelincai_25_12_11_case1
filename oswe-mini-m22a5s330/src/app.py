"""
Minimal appointment microservice (greenfield v2) with: 
- POST /api/v2/appointments (Idempotency-Key header supported)
- GET /api/v2/appointments/<id>
- GET /api/v2/health
- POST /api/v2/process_outbox (manual processing for tests)

Persistence: sqlite3 (file: data/appointments.db)
Outbox: table for pending events (events are JSON payloads)

This is intentionally small to make tests deterministic and easy to run in CI.
"""
from flask import Flask, request, jsonify, g
import sqlite3
import os
import uuid
import json
import logging
import time
import requests
from contextlib import closing
from functools import wraps

DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'appointments.db')
EXTERNAL_CALENDAR = os.environ.get('MOCK_CALENDAR_URL', 'http://localhost:5001')
REQUEST_TIMEOUT = float(os.environ.get('REQUEST_TIMEOUT', '1.0'))  # seconds

app = Flask(__name__)

# Basic structured logging
logger = logging.getLogger('appointments')
logger.setLevel(logging.DEBUG)
handler = logging.StreamHandler()
formatter = logging.Formatter('{level} {request_id} {message}', style='{')
handler.setFormatter(formatter)
logger.addHandler(handler)


def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        os.makedirs(os.path.join(os.path.dirname(__file__), '..', 'data'), exist_ok=True)
        db = g._database = sqlite3.connect(DB_PATH, check_same_thread=False)
        db.row_factory = sqlite3.Row
    return db


def init_db():
    with closing(sqlite3.connect(DB_PATH)) as db:
        c = db.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS appointments (
            id TEXT PRIMARY KEY,
            customer TEXT,
            start_time TEXT,
            duration_minutes INTEGER,
            status TEXT,
            idempotency_key TEXT UNIQUE,
            created_at REAL
        )''')
        c.execute('''CREATE TABLE IF NOT EXISTS outbox (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT,
            payload TEXT,
            status TEXT,
            attempts INTEGER DEFAULT 0,
            next_retry REAL
        )''')
        db.commit()


@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()


# small helper to return request id in logs and responses
def with_request_id(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        request_id = request.headers.get('X-Request-Id', str(uuid.uuid4()))
        g.request_id = request_id
        # attach to logger via extra dict
        logger.debug(f"start {request.method} {request.path}", extra={'request_id': request_id})
        resp = f(*args, **kwargs)
        return resp
    return wrapper


def mask_sensitive(payload):
    p = dict(payload)
    if 'customer' in p and isinstance(p['customer'], str) and '@' in p['customer']:
        local, _, domain = p['customer'].partition('@')
        p['customer'] = local[:1] + '***@' + domain
    return p


@app.route('/api/v2/health', methods=['GET'])
@with_request_id
def health():
    return jsonify({'status': 'ok', 'request_id': g.request_id})


@app.route('/api/v2/appointments', methods=['POST'])
@with_request_id
def create_appointment():
    db = get_db()
    data = request.get_json() or {}
    idempotency_key = request.headers.get('Idempotency-Key')

    if not data.get('customer') or not data.get('start_time'):
        return jsonify({'error': 'missing fields'}), 400

    # idempotency: if key exists, return existing resource
    if idempotency_key:
        cur = db.execute('SELECT * FROM appointments WHERE idempotency_key = ?', (idempotency_key,))
        row = cur.fetchone()
        if row:
            # deterministic response
            payload = dict(row)
            payload['id'] = payload['id']
            payload['request_id'] = g.request_id
            # mask
            payload = mask_sensitive(payload)
            return jsonify({'appointment': payload}), 200

    appointment_id = 'APT-' + str(uuid.uuid4())
    now = time.time()

    try:
        db.execute('INSERT INTO appointments (id, customer, start_time, duration_minutes, status, idempotency_key, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
                   (appointment_id, data['customer'], data['start_time'], data.get('duration_minutes', 30), 'pending', idempotency_key, now))
        db.commit()
    except sqlite3.IntegrityError as e:
        # idempotency race - find by key again
        cur = db.execute('SELECT * FROM appointments WHERE idempotency_key = ?', (idempotency_key,))
        row = cur.fetchone()
        if row:
            payload = dict(row)
            payload['request_id'] = g.request_id
            payload = mask_sensitive(payload)
            return jsonify({'appointment': payload}), 200
        raise

    # push outbox event to book external calendar
    event = {'appointment_id': appointment_id, 'customer': data['customer'], 'start_time': data['start_time'], 'duration_minutes': data.get('duration_minutes', 30)}
    db.execute('INSERT INTO outbox (event_type, payload, status, attempts, next_retry) VALUES (?, ?, ?, 0, ?)',
               ('book-calendar', json.dumps(event), 'pending', now))
    db.commit()

    # respond with pending appointment
    cur = db.execute('SELECT * FROM appointments WHERE id = ?', (appointment_id,))
    row = cur.fetchone()
    payload = dict(row)
    payload['request_id'] = g.request_id
    payload = mask_sensitive(payload)
    return jsonify({'appointment': payload}), 202


@app.route('/api/v2/appointments/<appointment_id>', methods=['GET'])
@with_request_id
def get_appointment(appointment_id):
    db = get_db()
    cur = db.execute('SELECT * FROM appointments WHERE id = ?', (appointment_id,))
    row = cur.fetchone()
    if not row:
        return jsonify({'error': 'not found'}), 404
    payload = dict(row)
    payload['request_id'] = g.request_id
    payload = mask_sensitive(payload)
    return jsonify({'appointment': payload}), 200


@app.route('/api/v2/process_outbox', methods=['POST'])
@with_request_id
def process_outbox():
    """Process pending outbox events (idempotent). For tests this is triggered manually."""
    db = get_db()
    now = time.time()
    cur = db.execute("SELECT * FROM outbox WHERE status = 'pending' OR status = 'retry'")
    rows = cur.fetchall()
    results = []
    for r in rows:
        payload = json.loads(r['payload'])
        attempts = r['attempts']
        try:
            # call external calendar
            resp = requests.post(EXTERNAL_CALENDAR + '/book', json=payload, timeout=REQUEST_TIMEOUT)
            if resp.status_code == 200:
                # mark appointment confirmed
                db.execute('UPDATE appointments SET status = ? WHERE id = ?', ('confirmed', payload['appointment_id']))
                db.execute('UPDATE outbox SET status = ? WHERE id = ?', ('done', r['id']))
                db.commit()
                results.append({'id': r['id'], 'status': 'done'})
            else:
                # treat as retryable for 5xx
                attempts += 1
                next_retry = now + min(2 ** attempts, 60)
                status = 'retry' if attempts < 5 else 'failed'
                db.execute('UPDATE outbox SET attempts = ?, next_retry = ?, status = ? WHERE id = ?', (attempts, next_retry, status, r['id']))
                # If permanently failed, mark appointment as failed so reconciliation can happen
                if status == 'failed':
                    db.execute('UPDATE appointments SET status = ? WHERE id = ?', ('failed', payload['appointment_id']))
                db.commit()
                results.append({'id': r['id'], 'status': status})
        except requests.exceptions.RequestException as e:
            # network or timeout - schedule retry
            attempts += 1
            next_retry = now + min(2 ** attempts, 60)
            status = 'retry' if attempts < 5 else 'failed'
            db.execute('UPDATE outbox SET attempts = ?, next_retry = ?, status = ? WHERE id = ?', (attempts, next_retry, status, r['id']))
            if status == 'failed':
                db.execute('UPDATE appointments SET status = ? WHERE id = ?', ('failed', payload['appointment_id']))
            db.commit()
            results.append({'id': r['id'], 'status': status})
    return jsonify({'processed': results}), 200


if __name__ == '__main__':
    init_db()
    app.run(port=5000, debug=True)
