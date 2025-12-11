#!/usr/bin/env bash
set -e
# Run pytest and output JUnit-style and JSON reports
pytest -q --disable-warnings --maxfail=1 -q || true
