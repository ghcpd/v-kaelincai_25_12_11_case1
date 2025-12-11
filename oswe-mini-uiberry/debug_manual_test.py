"""Start the appointment service using make_server and perform a single POST
to /v2/appointments to reproduce routing behavior.
"""
import threading
import time
import requests
from werkzeug.serving import make_server
from src.service import create_app


def start_app():
    app = create_app()
    # print registered routes for debugging
    print("Registered routes:")
    for rule in sorted(app.url_map.iter_rules(), key=lambda r: r.rule):
        methods = ",".join(sorted(rule.methods))
        print(f"{rule.rule:30} -> {rule.endpoint:30} [{methods}]")

    server = make_server('127.0.0.1', 55001, app)
    thr = threading.Thread(target=server.serve_forever, daemon=True)
    thr.start()
    return server


if __name__ == '__main__':
    srv = start_app()
    time.sleep(0.2)
    payload = {"when": "2025-12-20T10:00:00", "customer": "Debug User", "notify_behavior": "ok"}
    try:
        opts = requests.options('http://127.0.0.1:55001/v2/appointments', timeout=2)
        print('OPTIONS status:', opts.status_code)
        print('OPTIONS allow:', opts.headers.get('Allow'))
        print('OPTIONS text:', opts.text[:200])
        getr = requests.get('http://127.0.0.1:55001/v2/appointments', timeout=2)
        print('GET /v2/appointments status:', getr.status_code)
        try:
            print('GET body:', getr.json())
        except Exception:
            print('GET body (raw):', getr.text[:200])
        health = requests.get('http://127.0.0.1:55001/v2/health', timeout=2)
        print('/v2/health status:', health.status_code, 'body:', health.text)
        r = requests.post('http://127.0.0.1:55001/v2/appointments', json=payload, timeout=5)
        print('STATUS', r.status_code)
        try:
            print('BODY', r.json())
        except Exception:
            print('BODY (raw)', r.text)
    except Exception as ex:
        print('ERROR', ex)
    finally:
        srv.shutdown()
