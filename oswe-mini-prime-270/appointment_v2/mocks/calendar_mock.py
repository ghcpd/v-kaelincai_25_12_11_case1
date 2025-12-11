from flask import Flask, request, jsonify
import time
import uuid

mock_app = Flask('calendar_mock')

@mock_app.route('/mock/calendar', methods=['POST'])
def schedule():
    data = request.json or {}
    behavior = data.get('behavior') or request.headers.get('Mock-Behavior') or 'success'
    # Simulate behavior
    if behavior == 'success':
        return jsonify({'external_id': f'cal-{uuid.uuid4()}'}), 200
    elif behavior == 'delay':
        time.sleep(3)  # longer than v2 timeout of 2s
        return jsonify({'external_id': f'cal-{uuid.uuid4()}'}), 200
    elif behavior == 'fail':
        return jsonify({'error': 'calendar down'}), 500
    elif behavior == 'pending':
        # Reply but request delayed in future; simulate async pending
        return jsonify({'external_id': None, 'status': 'pending'}), 202
    else:
        return jsonify({'error': 'unknown behavior'}), 400

if __name__ == '__main__':
    mock_app.run(port=6001)
