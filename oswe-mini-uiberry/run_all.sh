#!/usr/bin/env bash
# Convenience: run setup then tests
set -euo pipefail
if [ -f .venv/bin/activate ]; then
  . .venv/bin/activate
fi
./run_tests.sh
