@echo off
set VENV_ACT=venv\Scripts\activate.bat
if exist venv (
  call %VENV_ACT%
) else (
  python -m venv venv
  call %VENV_ACT%
  pip install -r requirements.txt
)

pytest -q oswe-mini-m22a5s270/tests -q --junitxml=results/junit.xml || set TEST_FAIL=1
python - <<"PY"
import json, os
res={'pass': not os.environ.get('TEST_FAIL'), 'timestamp':__import__('time').time()}
with open('results/results_post.json','w') as f:
    json.dump(res,f)
print('Tests complete. See results/results_post.json')
PY