# OSWE Mini Uiberry — Greenfield Replacement Design

This repository contains a greenfield replacement proposal, runtime mocks, tests, and tooling to validate migration strategies for the legacy `issue_project` found in the workspace root.

Structure:
- src/                # v2 integration/adaptation runtime code (small service + client)
- mocks/              # API v2 mock endpoints (immediate/pending/delayed behaviors)
- data/               # test_data.json, expected_postchange.json
- tests/              # integration test scenarios
- logs/               # sample log artifacts
- results/            # test run results and aggregated metrics
- requirements.txt
- setup.sh
- run_tests.sh
- run_all.sh
- compare_report.md

High-level intent:
- Provide a reproducible harness (one-click) that runs failure/recovery scenarios
- Demonstrate idempotency, retry/backoff, timeout and circuit-breaker behaviors
- Produce artifacts for pre/post comparison (latency, errors, retries)

See tests/ for concrete scenarios and scripts for how to run them locally.

Quick start (POSIX):
- ./setup.sh       # optional: create venv and install requirements
- ./run_tests.sh   # runs pytest and writes results/results_post.json

Quick start (Windows / PowerShell):
- python -m venv .venv
- .\.venv\Scripts\Activate.ps1
- pip install -r requirements.txt
- python -m pytest -q tests

Artifacts produced:
- logs/log_post.txt            # structured JSON-lines logs
- results/results_post.json    # JSON metrics and outbox produced by test teardown
- data/appointment_schema.json # sample API schema

Interpretation:
- After running tests, open results/results_post.json to inspect metrics (created, retries, failures, circuit state) and outbox events.

