#!/usr/bin/env bash
set -e
# Simple run script: run tests (mock server is started by tests)
./run_tests.sh
# Collect artifacts (tests produce outputs in logs/ and results/ for now)
