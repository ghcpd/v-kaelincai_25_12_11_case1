OSWE Mini - Architecture & Greenfield Replacement Plan

1. Executive Summary
1.1 Role & Scope
- Role: Senior architecture and delivery engineer
- Mission: Replace legacy appointment/order UI backend with a robust, idempotent, observable microservice (greenfield)

2. Clarifications & Assumptions (Missing data)
- Missing telemetry: production logs, tracing, SLOs, historical traffic profiles
- Missing schema: legacy DB schemas, downstream calendar API contract (assumed JSON POST with appointment_id)
- Unclear failure modes: retries/backoff policy, SLAs with downstream services
- Assumptions: appointments are single-resource bookings (no complex seat allocation), downstream calendar supports CRUD and is reachable over HTTP

3. Data Collection Checklist
- Code: all services, endpoints, feature flags
- Logs: production logs, structured logs, error traces (stack and request ID)
- Traffic: request rates (RPS), p50/p95/p99 latencies, payload sizes
- DB snapshots: full DB and schema, sample rows for active/in-flight appointments
- Monitoring: metrics for queue depth, outbox size, retries, error budget
- Runbooks/playbooks: existing operational runbooks

4. Background Reconstruction
- From existing assets (issue_project): UI offers date-based filters; critical bug: Safari CSS hides date picker
- Business context (inferred): scheduling or e-commerce orders with calendar booking, users must select dates; appointment flows include booking external calendar
- Core flows: create appointment -> persist pending -> call external calendar -> on success set confirmed, on failure retry or mark failed
- Dependencies: external calendar API, front-end date picker widget, potential DB
- Uncertainties: transactional guarantees across write + external booking, expected latency and retry windows

5. Current-State Scan & Root Cause Analysis
Table: Category | Symptom | Likely Root Cause | Evidence / Needed Evidence

- Functionality | Safari date picker unusable | CSS uses position:absolute and display:none in Safari rules | unit tests show 'position: absolute' and 'display: none' in CSS (test_css_safari_bug)
- Reliability | No outbox/retry in legacy code (stateless sample app) | Missing outbox/invocation retry semantics; external calendar calls not present | No external booking code in legacy app; no persistence for pending booking
- Maintainability | Monolith UI handling concerns | mix of UI and data logic; CSS bug hosts in app | Codebase single Flask app; tests detect UI bug
- Observability | Limited structured logging, no request ID | Logs not present; no request IDs used | Tests uncovered missing fields; we added structured logging and request_id
- Security | Potential sensitive fields logged | customer emails appear in responses and may be logged | No masking present in legacy app

Hypothesis chains for high-priority issues
- Issue: Safari date picker broken -> Root cause: calendar indicator CSS using absolute + display:none in Safari-specific media query -> Fix: remove position absolute and display none; validate via browser acceptance test
- Issue: Appointment loss on downstream failure -> Hypothesis: immediate failure without persistence/outbox leads to lost bookings; Validation: run scenario with downstream outages, observe loss; Fix path: implement DB + outbox + retry + compensation

6. Greenfield Replacement (High level)
6.1 Target Capabilities & Boundaries
- REST API for appointment lifecycle (create, get, list)
- Idempotent create (Idempotency-Key)
- Durable persistence (SQLite -> RDBMS for production)
- Reliable external booking via Outbox pattern with retry/backoff
- Circuit breaker / timeout policy when downstream failing
- Compensation model: mark 'failed' and produce reconciliation/audit events
- Observability: structured logs (request_id), metrics (retry_count, success_rate)

6.2 Service Decomposition
- appointments-api (this repo/service) -> handles client-facing APIs and persistence
- outbox-processor (in-process/worker) -> processes booking events and handles retries
- mock-calendar (test double) -> simulates downstream calendar
- audit/reconciliation component -> periodic scan to reconcile outbox and appointments

6.3 State Machine (simplified)
- INIT -> PENDING (db insert + outbox) -> CONFIRMED (external success) OR RETRY (transient failure) OR FAILED (permanent failure)
- Compensation: FAILED -> reconciliation event -> operator/auto action

6.4 Idempotency, Retry, Timeout, Circuit Breaker, Compensation
- Idempotency-Key header on create -> unique constraint on idempotency_key column
- Retry/backoff: exponential backoff with cap (2**attempts seconds, cap 60s); max attempts 5 -> then mark failed
- Timeout: request timeout to external calendar (configurable, default 1s); timeouts counted as retryable
- Circuit-breaker: (simplified) outbox event attempts track failures; after threshold reached, mark event failed and appointment failed; add metrics and alerts
- Outbox/Compensation: events persisted, processed asynchronously; permanent failures create 'failed' status and audit events for manual/automated reconciliation

6.5 Architecture Diagram (ASCII)

Client -> appointments-api -> [DB (appointments + outbox)]
                                  | 
                                  v
                           outbox-processor -> external-calendar

7. Interfaces and Schemas
7.1 POST /api/v2/appointments
Request headers: Idempotency-Key (optional, string <= 255)
Request JSON:
{
  "customer": "name or email",  // string, required, max 256 chars
  "start_time": "ISO8601 datetime", // required
  "duration_minutes": 30 // integer, optional, 1..1440
}
Responses:
- 202 Accepted -> created pending appointment
- 200 OK -> when idempotent repeat (returns existing resource)
- 400 Bad Request -> validation errors

7.2 GET /api/v2/appointments/{id}
Returns appointment object:
{
  "id": "APT-...",
  "customer": "m***@example.com",  // masked
  "start_time": "ISO...",
  "duration_minutes": 30,
  "status": "pending|confirmed|failed",
  "request_id": "uuid"
}

8. Migration & Parallel Run
- Run new service in shadow mode (duplicate requests, no control-plane switch)
- Dual-write: legacy writes to legacy DB, new service writes to outbox with tombstone flags
- Reconciliation: run daily audit to verify both systems agree on confirmed appointments
- Cutover: read-switch first (clients read from new API), then write-switch once confidence reached
- Rollback paths: disable new service via feature flag and process remaining outbox events to drain; Rollback DB changes by using reconciliation

9. Testing & Acceptance (Dynamically Generated)
List of 6 integration tests (repeatable):
- TC1: Healthy booking
  - Preconditions: mock calendar mode=success
  - Steps: POST /appointments; POST /process_outbox
  - Expected: appointment.status == confirmed
  - Observability: logs contain request_id; outbox processed count incremented

- TC2: Idempotency
  - Preconditions: same Idempotency-Key
  - Steps: repeat POST with same key
  - Expected: second call returns 200 with same appointment id; no duplicate rows
  - Observability: DB idempotency_key unique enforced; logs show idempotency lookup

- TC3: Retry/backoff then success
  - Preconditions: mock calendar mode=flaky (fail once)
  - Steps: POST; process_outbox (expects retry); process_outbox again (expects done)
  - Expected: final appointment confirmed; attempts == 2
  - Observability: metric retry_count == 1; logs show backoff schedule

- TC4: Timeout propagation & permanent failure
  - Preconditions: mock calendar mode=slow (causes timeouts)
  - Steps: POST; process_outbox 6x
  - Expected: outbox status == failed; appointment status == failed
  - Observability: alerting rule triggers for outbox failures; logs with request_id show failures

- TC5: Compensation/Audit
  - Preconditions: synthetic discrepancy (DB says confirmed, but external shows missing)
  - Steps: run reconciliation job
  - Expected: reconciliation flags mismatch events; produce audit report
  - Observability: reconciliation report contains missing booking ids

- TC6: Structured Logging & Masking
  - Preconditions: customer contains email
  - Steps: POST appointment; capture API response
  - Expected: response and logs show masked customer field
  - Observability: log entries contain request_id and masked fields

Acceptance criteria (sample SLOs):
- Booking success rate (when external service available) >= 99.9%
- Idempotency violation rate == 0
- Outbox processing failure count < 0.1% over 24h
- 95th percentile booking processing latency (excluding backoffs) < 250ms

10. Lifecycle mapping and crash points
- init -> create appointment (idempotency validation) -> persist pending -> enqueue outbox -> process_outbox -> external call (timeout/500) -> done/retry/failed
- Crash points: uncaught exceptions on DB write; outbox processor crash during processing; network timeouts; missing idempotency -> duplicate writes
- Evidence to collect: stack traces, request_id, DB snapshot, outbox row (payload and attempts)

11. Improvements & Engineering Work
- Patch: idempotency keys, transactional outbox, retry/backoff, timeout, failed-state reconciliation
- Observability: request_id propagation, structured logs, metrics for retries/failures
- Security: mask sensitive fields in logs and responses
- Tests: integration tests covering idempotency and retry cases

12. One-click test fixture
- run_all.sh will run tests and collect artifacts
- Test outputs: pytest results; logs in logs/, results in results/
- The project includes run_tests.sh and run_all.sh for convenience

13. Deliverable Structure (files created)
- src/: app.py, __init__.py
- mocks/: mock_calendar.py
- data/: test_data.json
- tests/: test_appointments.py, test_masking_and_logging.py, conftest.py
- logs/: log_post.txt
- results/: results_post.json
- requirements.txt, setup.sh, run_tests.sh, run_all.sh, README.md, ARCHITECTURE.md, compare_report.md

14. Next Steps & Open Questions
- Replace SQLite with production-grade RDBMS; implement migration scripts
- Add persistent outbox processor (separate worker service with metrics)
- Add rate limiting / circuit breaker library for downstream calls
- Gain production data: traffic, error rates, DB snapshots for final tuning

Appendix: sample request/response
POST /api/v2/appointments
Header: Idempotency-Key: client-123
Body:
{"customer":"alice@example.com","start_time":"2026-01-10T10:00:00","duration_minutes":30}

202 Accepted -> {"appointment": {"id":"APT-...","customer":"a***@example.com","status":"pending"}}


