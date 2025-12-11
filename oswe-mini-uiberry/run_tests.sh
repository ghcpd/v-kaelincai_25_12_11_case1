#!/usr/bin/env bash
# Run all integration tests and collect artifacts into results/
set -euo pipefail
export PYTHONPATH="$PWD"
pytest -q tests
echo "Tests complete. Results written to results/results_post.json (if available)."
if [ -f results/results_post.json ]; then
	echo "\n=== Results summary ==="
	python - <<'PY'
import json
from pathlib import Path
f=Path('results/results_post.json')
if not f.exists():
		print('results_post.json not found')
		raise SystemExit(0)
o=json.loads(f.read_text())
m=o.get('metrics',{})
print('appointments:', m.get('appointments'))
print('created:', m.get('created'))
print('idempotent_replays:', m.get('idempotent_replays'))
print('notification_attempts:', m.get('notification_attempts'))
print('notification_retries:', m.get('notification_retries'))
print('notification_failures:', m.get('notification_failures'))
print('circuit_state:', m.get('circuit_state'))
print('outbox_len:', m.get('outbox_len'))
PY
fi
