#!/usr/bin/env bash
set -e
python -m pip install -r requirements.txt
# Ensure tests DB is cleaned
rm -f tests/appt_test.db || true
pytest -q --junitxml=results/results.xml || true
# Summarize results
python - <<'PY'
import xml.etree.ElementTree as ET, json
root = ET.parse('results/results.xml').getroot()
metrics = {'tests': int(root.attrib.get('tests',0)), 'errors': int(root.attrib.get('errors',0)), 'failures': int(root.attrib.get('failures',0))}
with open('results/results_post.json','w') as f:
    json.dump(metrics, f)
print(metrics)
PY
