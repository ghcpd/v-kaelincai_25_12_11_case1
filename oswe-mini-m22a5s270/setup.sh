@echo off
python -m venv venv
call venv\Scripts\activate.bat
pip install -r requirements.txt

echo Setup complete. Run tests with run_tests.sh