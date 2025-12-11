import subprocess, sys, os, time, signal
base = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
py = sys.executable

# Ensure DB path
env = os.environ.copy()
env['APPT_DB'] = os.path.join(base, 'tests', 'appt_test.db')
env['CALENDAR_API'] = 'http://localhost:6001/mock/calendar'

# Start mock
print('Starting calendar mock')
mock_proc = subprocess.Popen([py, os.path.join(base, 'mocks', 'calendar_mock.py')], env=env)
print('mock pid', mock_proc.pid)
# Start app
print('Starting app_v2')
app_proc = subprocess.Popen([py, os.path.join(base, 'src', 'app_v2.py')], env=env)
print('app pid', app_proc.pid)
# Wait briefly
time.sleep(3)
print('Services started. Press Ctrl+C or wait to exit')
try:
    while True:
        time.sleep(60)
except KeyboardInterrupt:
    print('Shutting down')
    mock_proc.terminate()
    app_proc.terminate()
    mock_proc.wait()
    app_proc.wait()
    print('Shutdown complete')
