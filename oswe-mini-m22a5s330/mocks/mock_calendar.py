"""
Mock calendar booking service used in tests. Behavior driven by in-memory mode and counters.
Endpoints:
- POST /book : accept booking payload, behavior depends on global MODE
- POST /set_mode : set mode and optional fail_count
- GET /health

Modes:
- success: return 200 immediately
- slow: sleep longer than caller timeout then return 504
- fail: return 500
- flaky: fail N times then succeed
"""
from flask import Flask, request, jsonify
import time
import threading

app = Flask('mock_calendar')
state = {'mode': 'success', 'failures_left': 0}

@app.route('/health')
def health():
    return jsonify({'status': 'ok', 'mode': state['mode']})

@app.route('/set_mode', methods=['POST'])
def set_mode():
    data = request.get_json() or {}
    state['mode'] = data.get('mode', 'success')
    state['failures_left'] = int(data.get('failures_left', 0))
    return jsonify({'status': 'ok', 'mode': state['mode'], 'failures_left': state['failures_left']})

@app.route('/book', methods=['POST'])
def book():
    payload = request.get_json() or {}
    mode = state['mode']
    if mode == 'success':
        return jsonify({'booking_id': 'BK-' + payload.get('appointment_id', 'unknown')}), 200
    elif mode == 'slow':
        time.sleep(2.0)
        return jsonify({'error': 'timeout simulated'}), 504
    elif mode == 'fail':
        return jsonify({'error': 'server error'}), 500
    elif mode == 'flaky':
        if state['failures_left'] > 0:
            state['failures_left'] -= 1
            return jsonify({'error': 'temporary failure'}), 500
        else:
            return jsonify({'booking_id': 'BK-' + payload.get('appointment_id', 'unknown')}), 200
    else:
        return jsonify({'error': 'unknown mode'}), 400

if __name__ == '__main__':
    app.run(port=5001)
