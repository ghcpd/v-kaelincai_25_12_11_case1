import os, subprocess, sys, time, json, requests

base = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
py = sys.executable
os.chdir(base)

# Clean files
for f in ['tests/appt_test.db', 'results/results.xml', 'results/results_post.json', 'results/run_output.txt', 'results/mock.log', 'results/app.log']:
    try:
        if os.path.exists(f): os.remove(f)
    except Exception:
        pass

env = os.environ.copy()
env['APPT_DB'] = os.path.join(base, 'tests', 'appt_test.db')
env['CALENDAR_API'] = 'http://localhost:6001/mock/calendar'

# First run integration tests (they use their own in-process servers)
with open('results/run_output.txt', 'w') as run_file:
    code_int = subprocess.call([py, '-m', 'pytest', '-q', 'tests/test_v2_integration.py', '--junitxml=results/results.xml'], cwd=base, stdout=run_file, stderr=subprocess.STDOUT, env=env)

# Collect results for integration tests
subprocess.call([py, 'Shared/collect_results.py'], cwd=base)

# Read metrics
if os.path.exists('results/results_post.json'):
    with open('results/results_post.json') as f:
        metrics = json.load(f)
else:
    metrics = None

# Quit early if integration tests failed
if code_int != 0:
    print('Integration tests failed, aborting acceptance run')
    sys.exit(code_int)

# Start mock and app with logs redirected
mock_out = open('results/mock.log', 'w')
app_out = open('results/app.log', 'w')
mock_proc = subprocess.Popen([py, os.path.join(base, 'mocks', 'calendar_mock.py')], env=env, stdout=mock_out, stderr=subprocess.STDOUT)
app_proc = subprocess.Popen([py, os.path.join(base, 'src', 'app_v2.py')], env=env, stdout=app_out, stderr=subprocess.STDOUT)
print('Started mock pid', mock_proc.pid, 'app pid', app_proc.pid)

# Wait for services to start
start = time.time()
app_ready = False
mock_ready = False
while time.time() - start < 30:
    try:
        r = requests.get('http://localhost:5002/api/appointments/this-should-not-exist', timeout=1)
        if r.status_code in (200, 404, 500):
            app_ready = True
    except Exception:
        pass
    try:
        r2 = requests.get('http://localhost:6001/mock/calendar', timeout=1)
        if r2.status_code in (200, 405, 202):
            mock_ready = True
    except Exception:
        pass
    if app_ready and mock_ready:
        break
    time.sleep(0.5)

if not (app_ready and mock_ready):
    print('Services did not start in time', app_ready, mock_ready)
    mock_proc.terminate(); app_proc.terminate(); mock_proc.wait(); app_proc.wait()
    sys.exit(2)

print('Services are ready; running acceptance pytest')
# Run post-change acceptance tests, capture output to same run_output file
with open('results/run_output.txt', 'a') as run_file:
    code_acc = subprocess.call([py, '-m', 'pytest', '-q', 'tests/test_post_change.py'], cwd=base, stdout=run_file, stderr=subprocess.STDOUT, env=env)

# Combine metrics from acceptance run by adding tests count
subprocess.call([py, 'Shared/collect_results.py'], cwd=base)
if os.path.exists('results/results_post.json'):
    with open('results/results_post.json') as f:
        metrics = json.load(f)

# Stop services
mock_proc.terminate(); app_proc.terminate();
mock_proc.wait(); app_proc.wait()

print('Validation complete; metrics:', metrics)
print('Run output file: results/run_output.txt')
print('Service logs: results/mock.log, results/app.log')

# Succed only if integration tests and acceptance both passed
if code_int == 0 and code_acc == 0 and metrics and metrics.get('failures') == 0 and metrics.get('errors') == 0:
    sys.exit(0)
else:
    sys.exit(1)
