"""V2 appointment service (in-memory) with idempotency, retry/backoff,
circuit-breaker, outbox and structured logging.

This is a lightweight runtime used for integration tests and migration
demonstrations. It is intentionally small and in-memory so tests run
deterministically.
"""
from flask import Flask, request, jsonify
from uuid import uuid4
import threading
import time
import requests
from datetime import datetime, timedelta
from .logging_utils import log_event


def create_app(notification_url: str = "http://127.0.0.1:5002/notify"):
    app = Flask(__name__)

    # In-memory stores (for demo/testing only)
    app.appointments = {}  # appointment_id -> record
    app.idempotency = {}  # idempotency_key -> appointment_id
    app.outbox = []  # list of event records (audit / send attempts / compensation)
    app.metrics = {
        "created": 0,
        "idempotent_replays": 0,
        "notification_attempts": 0,
        "notification_failures": 0,
        "notification_retries": 0,
        "circuit_state": "CLOSED",
        "circuit_failures": 0,
    }

    # Circuit-breaker config
    app.circuit = {
        "failures": 0,
        "threshold": 3,
        "open_until": None,
        "open_seconds": 5,
    }

    app.config["NOTIFICATION_URL"] = notification_url
    app.config["NOTIFICATION_TIMEOUT"] = 0.6  # seconds per attempt
    app.config["NOTIFICATION_MAX_RETRIES"] = 3


    def mask_record(rec: dict) -> dict:
        r = dict(rec)
        # mask any sensitive fields present
        for s in ("card_number", "cvv", "password"):
            if s in r.get("metadata", {}):
                r["metadata"][s] = "****"
        return r


    def send_notification_with_retry(appointment: dict):
        """Attempt to notify external system with retries, backoff and circuit-breaker.

        All attempts are recorded into the outbox for auditability.
        On persistent failure, we perform a compensation (cancel appointment).
        """
        url = app.config["NOTIFICATION_URL"]
        timeout = app.config["NOTIFICATION_TIMEOUT"]
        max_retries = app.config["NOTIFICATION_MAX_RETRIES"]

        # Circuit check
        now = datetime.utcnow()
        if app.circuit["open_until"] and now < app.circuit["open_until"]:
            app.metrics["circuit_state"] = "OPEN"
            log_event({
                "event": "circuit_short_circuit",
                "appointment_id": appointment["id"],
                "reason": "circuit_open",
            })
            # immediate failure path
            app.metrics["notification_failures"] += 1
            app.circuit["failures"] += 1
            app.outbox.append({
                "type": "notification_skipped",
                "appointment_id": appointment["id"],
                "when": datetime.utcnow().isoformat() + "Z",
            })
            return False

        attempt = 0
        success = False
        while attempt < max_retries:
            attempt += 1
            app.metrics["notification_attempts"] += 1
            if attempt > 1:
                app.metrics["notification_retries"] += 1
            # Prepare payload
            payload = {
                "appointment_id": appointment["id"],
                "when": appointment["when"],
                "customer": appointment["customer"],
                "behavior": appointment.get("notify_behavior", "ok"),
            }
            try:
                log_event({
                    "event": "notification_attempt",
                    "appointment_id": appointment["id"],
                    "attempt": attempt,
                    "payload": payload,
                })
                r = requests.post(url, json=payload, timeout=timeout)
                app.outbox.append({
                    "type": "notification_attempt",
                    "appointment_id": appointment["id"],
                    "attempt": attempt,
                    "status_code": r.status_code,
                    "when": datetime.utcnow().isoformat() + "Z",
                })
                if r.status_code == 200:
                    success = True
                    break
                else:
                    app.metrics["notification_failures"] += 1
                    log_event({
                        "event": "notification_failure",
                        "appointment_id": appointment["id"],
                        "status_code": r.status_code,
                    })
            except requests.exceptions.RequestException as ex:
                app.metrics["notification_failures"] += 1
                app.outbox.append({
                    "type": "notification_error",
                    "appointment_id": appointment["id"],
                    "attempt": attempt,
                    "error": str(ex),
                    "when": datetime.utcnow().isoformat() + "Z",
                })
                log_event({
                    "event": "notification_exception",
                    "appointment_id": appointment["id"],
                    "attempt": attempt,
                    "error": str(ex),
                })

            # Exponential backoff
            backoff = 0.2 * (2 ** (attempt - 1))
            time.sleep(backoff)

        # Update circuit breaker on failures
        if not success:
            app.circuit["failures"] += 1
            if app.circuit["failures"] >= app.circuit["threshold"]:
                app.circuit["open_until"] = datetime.utcnow() + timedelta(seconds=app.circuit["open_seconds"])
                app.metrics["circuit_state"] = "OPEN"
                log_event({
                    "event": "circuit_open",
                    "failures": app.circuit["failures"],
                    "open_until": app.circuit["open_until"].isoformat() + "Z",
                })

            # final failure — trigger compensation (cancel)
            appointment["status"] = "cancelled"
            app.outbox.append({
                "type": "compensation",
                "appointment_id": appointment["id"],
                "action": "cancel",
                "when": datetime.utcnow().isoformat() + "Z",
            })
            log_event({
                "event": "compensation_triggered",
                "appointment_id": appointment["id"],
            })
            return False

        # Success path
        appointment["status"] = "confirmed"
        # reset circuit failures on success
        app.circuit["failures"] = 0
        app.metrics["circuit_state"] = "CLOSED"
        app.outbox.append({
            "type": "notification_success",
            "appointment_id": appointment["id"],
            "when": datetime.utcnow().isoformat() + "Z",
        })
        log_event({
            "event": "notification_succeeded",
            "appointment_id": appointment["id"],
        })
        return True


    @app.route("/v2/health", methods=["GET"])
    def health():
        return jsonify({"status": "ok"})


    @app.route("/v2/appointments", methods=["POST"])
    def create_appointment():
        payload = request.get_json() or {}
        idempotency_key = request.headers.get("Idempotency-Key")

        # Basic validation
        if "when" not in payload or "customer" not in payload:
            return jsonify({"error": "missing required fields: when, customer"}), 400

        # Validate datetime format (ISO-ish)
        try:
            # Accept date or datetime; store as string
            _ = datetime.fromisoformat(payload["when"])
        except Exception:
            return jsonify({"error": "Invalid when datetime format; use ISO format"}), 400

        # Idempotency handling
        if idempotency_key and idempotency_key in app.idempotency:
            app.metrics["idempotent_replays"] += 1
            appt_id = app.idempotency[idempotency_key]
            appt = app.appointments[appt_id]
            log_event({
                "event": "idempotent_replay",
                "idempotency_key": idempotency_key,
                "appointment_id": appt_id,
            })
            return jsonify({"replayed": True, "appointment": mask_record(appt)}), 200

        # Create appointment
        appt_id = uuid4().hex
        appt = {
            "id": appt_id,
            "when": payload["when"],
            "customer": payload["customer"],
            "metadata": payload.get("metadata", {}),
            "status": "pending",
            "notify_behavior": payload.get("notify_behavior", "ok"),
            "created_at": datetime.utcnow().isoformat() + "Z",
        }

        app.appointments[appt_id] = appt
        if idempotency_key:
            app.idempotency[idempotency_key] = appt_id

        app.metrics["created"] += 1
        log_event({
            "event": "appointment_created",
            "appointment_id": appt_id,
            "customer": appt["customer"],
        })

        # Fire-and-forget notification (but synchronous in this demo to simplify tests)
        # In real system: put into queue/outbox and a worker would deliver.
        send_notification_with_retry(appt)

        return jsonify({"appointment": mask_record(appt)}), 201


    @app.route("/v2/appointments", methods=["GET"])
    def list_appointments():
        items = [mask_record(v) for v in app.appointments.values()]
        return jsonify({"appointments": items, "count": len(items)})


    @app.route("/v2/metrics", methods=["GET"])
    def metrics():
        # shallow copy
        m = dict(app.metrics)
        m.update({
            "appointments": len(app.appointments),
            "outbox_len": len(app.outbox),
            "circuit_failures": app.circuit["failures"],
            "circuit_open_until": app.circuit["open_until"].isoformat() + "Z" if app.circuit["open_until"] else None,
        })
        return jsonify(m)


    @app.route("/v2/outbox", methods=["GET"])
    def outbox():
        return jsonify({"outbox": app.outbox, "len": len(app.outbox)})


    return app


def run_server(host: str = "127.0.0.1", port: int = 5001, notification_url: str = None):
    if notification_url:
        app = create_app(notification_url=notification_url)
    else:
        app = create_app()
    app.run(host=host, port=port)


if __name__ == "__main__":
    run_server()
