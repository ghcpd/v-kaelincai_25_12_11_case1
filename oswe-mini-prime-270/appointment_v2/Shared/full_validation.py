import os, subprocess, sys
base = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
print('Working dir', base)
os.chdir(base)

# cleanup
for f in ['tests/appt_test.db','results/results.xml','results/results_post.json','results/run_output.txt','results/post_collect.txt']:
    try:
        if os.path.exists(f): os.remove(f)
    except Exception as e:
        print('rm failed', f, e)

# Step 1: run integration tests
print('Running integration tests')
code1 = subprocess.call([sys.executable, '-m', 'pytest', '-q', 'tests/test_v2_integration.py', '--junitxml=results/results.xml'])
print('integration tests exit code', code1)

# Step 2: collect results -> results_post.json
print('Collect results')
subprocess.call([sys.executable, 'Shared/collect_results.py'])

# Step 3: run post-change acceptance test
print('Running post-change acceptance tests')
code3 = subprocess.call([sys.executable, '-m', 'pytest', '-q', 'tests/test_post_change.py'])
print('accep tests exit code', code3)

# Final exit
sys.exit(code1 or code3)
