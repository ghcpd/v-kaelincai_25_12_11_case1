import os
import sys
import subprocess

base = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
os.chdir(base)

# cleanup
db = os.path.join('tests', 'appt_test.db')
for f in [db, 'results/results.xml', 'results/results_post.json', 'results/run_output.txt', 'results/post_collect.txt']:
    if os.path.exists(f):
        try:
            os.remove(f)
        except Exception:
            pass

print('Running pytest...')
ret = subprocess.call([sys.executable, '-m', 'pytest', '-q', '--junitxml=results/results.xml'])
print('Pytest exited with', ret)

print('Collecting results...')
subprocess.call([sys.executable, 'Shared/collect_results.py'])
if os.path.exists('results/results_post.json'):
    with open('results/results_post.json') as f:
        print('Results post JSON:', f.read())

sys.exit(ret)
