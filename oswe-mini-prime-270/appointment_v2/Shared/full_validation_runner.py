import subprocess, os, sys, time
base = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
py = sys.executable

# Start services
p = subprocess.Popen([py, 'Shared/run_services.py'], cwd=base)
print('started run_services pid', p.pid)

# Allow more warmup time
time.sleep(4)
# Run post-change acceptance test
ret = subprocess.call([py, '-m', 'pytest', '-q', 'tests/test_post_change.py'], cwd=base)
print('post-change tests finished ret', ret)

# Stop services
p.terminate()
try:
    p.wait(timeout=5)
except Exception:
    p.kill()

sys.exit(ret)
