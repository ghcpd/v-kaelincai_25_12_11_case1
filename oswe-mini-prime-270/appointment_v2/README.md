# Appointment v2 - Greenfield Replacement

This is a small greenfield replacement for an appointment scheduling microservice demonstrating idempotency, outbox, retries with backoff, circuit breaker, and saga-style compensation.

Quick start:

1. Setup environment

```bash
python -m venv .venv
. .venv/bin/activate  # or .\.venv\Scripts\activate on Windows
pip install -r requirements.txt
```

2. Run mock calendar service and the appointment service

```bash
python mocks/calendar_mock.py &
python src/app_v2.py
```

3. Run tests

```bash
pytest -q
```

The project includes:
- `src/app_v2.py` - Flask v2 service with outbox and circuit-breaker
- `mocks/calendar_mock.py` - external calendar API simulator
- `tests/test_v2_integration.py` - integration tests for healthy, idempotency, retry/timeout, circuit breaker, and saga flows
- `data/test_data.json` - canonical test cases
- Scripts for running tests and setup
