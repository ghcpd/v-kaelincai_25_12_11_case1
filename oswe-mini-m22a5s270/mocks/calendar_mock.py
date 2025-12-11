from flask import Flask, request, jsonify
import time

app = Flask('calendar-mock')
# control state
STATE = {'fail_until':0, 'calls':0, 'delay':0, 'always_timeout':False}

@app.route('/control', methods=['POST'])
def control():
    body = request.get_json() or {}
    STATE.update(body)
    return jsonify({'state':STATE})

@app.route('/calendar/create', methods=['POST'])
def create_calendar():
    STATE['calls'] += 1
    if STATE.get('delay'):
        time.sleep(STATE['delay'])
    if STATE.get('always_timeout'):
        # Simulate timeout by not returning
        time.sleep(10)
    if STATE.get('fail_until',0) >= STATE['calls']:
        return jsonify({'error':'temporary-failure'}), 500
    return jsonify({'calendar_id':'cal_'+str(STATE['calls'])}), 200

def create_app():
    return app

if __name__ == '__main__':
    app.run(port=5001)
