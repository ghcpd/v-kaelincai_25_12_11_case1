"""
Small Flask-based Appointment microservice (v2) for greenfield replacement.
Supports idempotent create, outbox for external calendar scheduling, retry/backoff, circuit-breaker simulation, and a small in-memory sqlite DB for tests.
"""
from flask import Flask, request, jsonify, g
from dataclasses import dataclass, asdict
from typing import Optional
import sqlite3
import uuid
import time
import threading
import requests
import logging
import os

CALENDAR_API = os.environ.get('CALENDAR_API', 'http://localhost:6001/mock/calendar')

def _get_db_path():
    return os.environ.get('APPT_DB', ':memory:')

app = Flask(__name__)

# Structured logger
handler = logging.StreamHandler()
formatter = logging.Formatter('{"ts": "%(asctime)s", "level":"%(levelname)s","msg":"%(message)s"}')
handler.setFormatter(formatter)
app.logger.handlers = [handler]
app.logger.setLevel(logging.INFO)


def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(_get_db_path(), check_same_thread=False, timeout=30)
        db.row_factory = sqlite3.Row
    return db


@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    # Enable WAL mode to improve concurrency
    try:
        db.execute('PRAGMA journal_mode=WAL;')
    except Exception:
        pass
    schema_path = os.path.join(os.path.dirname(__file__), 'schema.sql')
    with open(schema_path, 'rb') as f:
        db.executescript(f.read().decode('utf8'))
    db.commit()


@dataclass
class Appointment:
    id: str
    customer: str
    datetime: str
    status: str
    external_reference: Optional[str] = None
    idempotency_key: Optional[str] = None


def create_appointment_in_db(appt: Appointment):
    db = get_db()
    cur = db.cursor()
    if appt.idempotency_key:
        cur.execute("SELECT COUNT(1) as cnt FROM appointments WHERE idempotency_key = ?", (appt.idempotency_key,))
        r = cur.fetchone()
        if r['cnt'] > 0:
            app.logger.info(f"idempotent create request detected: {appt.idempotency_key}")
            cur.execute("SELECT * FROM appointments WHERE idempotency_key = ?", (appt.idempotency_key,))
            row = cur.fetchone()
            return dict(row)

    cur.execute(
        "INSERT INTO appointments(id, customer, datetime, status, external_reference, idempotency_key) VALUES (?,?,?,?,?,?)",
        (appt.id, appt.customer, appt.datetime, appt.status, appt.external_reference, appt.idempotency_key)
    )
    db.commit()
    # add to outbox
    cur.execute("INSERT INTO outbox(id, appointment_id, type, payload, attempts, last_error) VALUES (?,?,?,?,?,?)", 
                (str(uuid.uuid4()), appt.id, 'schedule', appt.id, 0, None))
    db.commit()
    return asdict(appt)


@app.route('/api/appointments', methods=['POST'])
def create_appointment():
    req_id = request.headers.get('X-Request-ID') or str(uuid.uuid4())
    idempotency_key = request.headers.get('Idempotency-Key') or request.json.get('idempotency_key')
    payload = request.json or {}
    customer = payload.get('customer')
    datetime_s = payload.get('datetime')

    if not customer or not datetime_s:
        return jsonify({'error': 'customer and datetime are required'}), 400

    appt = Appointment(id=str(uuid.uuid4()), customer=customer, datetime=datetime_s, status='pending', idempotency_key=idempotency_key)

    res = create_appointment_in_db(appt)
    return jsonify({'appointment': res}), 201


@app.route('/api/appointments/<appt_id>', methods=['GET'])
def get_appointment(appt_id):
    db = get_db()
    cur = db.cursor()
    cur.execute('SELECT * FROM appointments WHERE id = ?', (appt_id,))
    row = cur.fetchone()
    if not row:
        return jsonify({'error': 'not found'}), 404
    return jsonify(dict(row))


# Background outbox worker

class OutboxWorker(threading.Thread):
    def __init__(self, interval=1):
        super().__init__(daemon=True)
        self.interval = interval
        self.running = True
        self.circuit_open = False
        self.failures = 0

    def run(self):
        while self.running:
            try:
                with app.app_context():
                    self.process_outbox_batch()
            except Exception as e:
                app.logger.error(f"Outbox processing error: {e}")
            time.sleep(self.interval)

    def process_outbox_batch(self):
        db = get_db()
        cur = db.cursor()
        # basic circuit-breaker: open if 3 consecutive failures
        if self.circuit_open:
            # try to half-open after 10s
            app.logger.info('Circuit is OPEN; skipping outbox processing')
            return 0

        cur.execute('SELECT * FROM outbox WHERE attempts < 5 LIMIT 5')
        rows = cur.fetchall()
        processed = 0
        for r in rows:
            outbox_id = r['id']
            appt_id = r['appointment_id']
            attempts = r['attempts']
            app.logger.info(f'Processing outbox item {outbox_id} for appointment {appt_id} attempts={attempts}')
            try:
                # parse payload; if payload has behavior it will be used by mock
                payload = None
                try:
                    import json as _json
                    payload = _json.loads(r['payload']) if r['payload'] else {'appointment_id': appt_id}
                except Exception:
                    payload = {'appointment_id': appt_id}

                # call external calendar API
                resp = requests.post(CALENDAR_API, json=payload, timeout=2)
                if resp.status_code == 200:
                    # success - mark appt confirmed
                    cur.execute('UPDATE appointments SET status = ?, external_reference = ? WHERE id = ?', ('confirmed', resp.json().get('external_id'), appt_id))
                    cur.execute('DELETE FROM outbox WHERE id = ?', (outbox_id,))
                    db.commit()
                    processed += 1
                    self.failures = 0
                    app.logger.info(f'Appointment {appt_id} confirmed by external system')
                else:
                    cur.execute('UPDATE outbox SET attempts = attempts + 1, last_error = ? WHERE id = ?', (f'status:{resp.status_code}', outbox_id))
                    db.commit()
                    self.failures += 1
                    processed += 1
                    if self.failures >= 3:
                        self.circuit_open = True
                        app.logger.warning('Circuit breaker OPEN due to repeated failures')
            except requests.exceptions.Timeout as te:
                app.logger.warning(f'External call timed out: {te}')
                cur.execute('UPDATE outbox SET attempts = attempts + 1, last_error = ? WHERE id = ?', (str(te), outbox_id))
                db.commit()
                self.failures += 1
                processed += 1
                if self.failures >= 3:
                    self.circuit_open = True
                    app.logger.warning('Circuit breaker OPEN due to repeated timeouts')
            except Exception as e:
                app.logger.error(f'Outbox item failed: {e}')
                cur.execute('UPDATE outbox SET attempts = attempts + 1, last_error = ? WHERE id = ?', (str(e), outbox_id))
                db.commit()
                self.failures += 1
                processed += 1
                if self.failures >= 3:
                    self.circuit_open = True
                    app.logger.warning('Circuit breaker OPEN due to repeated errors')
        return processed


worker = None


@app.route('/admin/outbox/flush', methods=['POST'])
def flush_outbox():
    # admin endpoint to force outbox processing (useful in tests)
    try:
        # Process until no items are left to handle in the batch. Bypass circuit breaker for admin flush.
        orig_circuit = worker.circuit_open if worker else False
        worker.circuit_open = False
        while True:
            processed = worker.process_outbox_batch()
            if not processed:
                break
        worker.circuit_open = orig_circuit
        return jsonify({'status': 'ok'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/admin/circuit', methods=['POST'])
def admin_circuit():
    action = request.json.get('action')
    if action == 'open':
        worker.circuit_open = True
    elif action == 'close':
        worker.circuit_open = False
        worker.failures = 0
    return jsonify({'circuit_open': worker.circuit_open})


if __name__ == '__main__':
    with app.app_context():
        init_db()
        worker = OutboxWorker(interval=1)
        worker.start()
    app.run(port=5002, debug=True)
