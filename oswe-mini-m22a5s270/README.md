OSWE Mini: Appointment Service (Greenfield Replacement)

This repository contains a minimal prototype of a v2 appointment service demonstrating:
- Idempotent create with Idempotency-Key
- Retry with exponential backoff on external calendar API
- Timeout/circuit-breaker simulation
- Saga/compensation via an outbox pattern
- Structured logging with request/appointment IDs

Quickstart
1. Create virtual env and install: pip install -r requirements.txt
2. Run tests: pytest -q

Directories
- src/: v2 runtime
- mocks/: mock external services
- data/: canonical test data
- tests/: integration tests
- logs/: collected logs
- results/: test run outputs

See compare_report.md for analysis and run details.