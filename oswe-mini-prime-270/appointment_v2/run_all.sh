#!/usr/bin/env bash
set -e
# Start mock calendar
python mocks/calendar_mock.py &
MOCK_PID=$!
# Start the app
python src/app_v2.py &
APP_PID=$!
# Run tests
pytest -q --junitxml=results/results.xml
# Stop services
kill $APP_PID || true
kill $MOCK_PID || true
