# Appointment v2 - Greenfield Replacement Architecture

This document contains the analysis, design, migration, and test strategy for replacing a legacy appointment/ordering web application with a robust, modern microservice (v2). It follows the requested sections: Data Collection, Background Reconstruction, Current-State Scan, New System Design, and Testing & Acceptance.

**Key assumptions**:
- Legacy system is demonstration `issue_project` (orders/date picker) and we adapt to an appointment scheduling scenario
- External calendar provider exists and is available via HTTP REST API (we provide a mock for tests)
- Single coordinated system (no multi-region distributed DB) — we use SQLite in demo; production would use RDBMS or cloud store

---

**3.1 Clarification & Missing Data / Assumptions**

Missing Data / Assumptions:
- Full production load profile (RPS, burstiness, expected concurrency)
- DB schema and retention policy for appointments
- Idempotency strategy: client-provided vs server-generated keys
- SLAs for external calendar operations (timeouts, retries)
- Existing audit logs and monitoring instrumentation
- Authentication/authorization and PII handling requirements
- Requirements for compensation/cancel flows and business invariants

Checklist to collect missing data:
- Code: repository structure, endpoints, DB migrations, tests
- Logs: service logs, stack traces, audit events, request ids
- Traffic: production RPS, peak concurrency, 95/99th percentiles
- DB snapshots: appointment history, pending events/outbox data
- External systems: calendar API SLA, rate limits, error codes

---

**3.2 Background Reconstruction**

Legacy system behavior (inferred):
- Small Flask web app provided order filter page with date inputs
- CSS had Safari-specific styling behavior leading to date-picker accessibility issues
- Application offered REST endpoints to list orders and health check

Appointment scenario mapping:
- Users schedule appointments (start, customer, optional metadata)
- System needs to persist appointments and notify external calendar provider
- Requirements: idempotency, partial failures handling, and visible state transitions (pending, confirmed, failed)

Uncertainties:
- Whether to support additional actions (reschedule/cancel)
- The idempotency key format and life span
- Whether external calendar provider supports idempotent or transactional APIs

---

**3.3 Current-State Scan & Root-Cause Analysis**

Category | Symptom | Likely Root Cause | Evidence / Needed Evidence
---|---|---|---
Functionality | Safari date-picker hidden/unusable | Over-aggressive CSS targeting pseudo-element `::-webkit-calendar-picker-indicator` with `position: absolute` and `display: none` | `KNOWN_ISSUE.md` & `tests/test_css_safari_bug.py` show this and recommend removal
Performance | External API calls blocking request path | Legacy app may not use outbox or async retries - direct HTTP calls within request | Legacy architecture: Flask direct handlers; no outbox or background queue present
Reliability | Missing idempotency; duplicated records on retries | No idempotency handling for create endpoints | Tests show sample orders; new v2 adds idempotency key handling
Security | PII logged without masking | Logging schema lacks masked fields | `src/app.py` logging not structured; v2 adds structured logging guidelines
Maintainability | CSS customizations cause cross-browser issues | Using browser-specific hacks without feature detection | `KNOWN_ISSUE.md` explains the CSS bug and fix options
Cost | No batching or outbox; unrecoverable failure paths | No controlled retry/backoff or circuit-breaker to prevent cascading costs | Integration tests and simulation show outbox/backoff improves resilience

For high-priority issues (Safari date picker):
- Hypothesis: CSS `display: none` and absolute positioning cause Safari issues
- Validation: Running tests shows failing CSS tests; reproduction in Safari confirms failure
- Fix: Remove `display: none` or avoid absolute positioning—apply wrapper or relative positioning

For reliability (external calendar calls):
- Hypothesis: Direct in-request external calls cause timeouts and request failure
- Validation: Simulated slow/faulty calendar in mocks cause request slowdowns/fails in tests
- Fix path: Use persistent outbox + background worker + idempotency; add retry/backoff and circuit breaker; add a reconciliation job to re-send pending events

---

**3.4 New System Design (Greenfield Replacement)**

Goal: Provide a robust Appointment microservice capable of reliably delivering scheduling events to external calendar providers while surviving retries, outages, and partial failures.

Key principles:
- Stateless REST service for API; persistent events for durable delivery (outbox pattern)
- Idempotency keys supported for create requests to prevent duplicates
- Asynchronous delivery to external providers with retry + backoff + circuit-breaker
- Saga / compensating actions for failed deliveries (mark as `failed` / `cancelled` as per business rules)
- Structured logging and request IDs for tracing and reconciliation

Service decomposition:
- `Appointment API` (HTTP REST): Create/read/cancel appointments; enforces idempotency and validation
- `Outbox Worker` (background processor): Reads outbox table, sends events to external calendar API, applies retry/backoff, and deletes successful entries
- `Outbox`: Simple durable queue implemented via DB (or real queue in production)
- `Calendar Gateway`: HTTP client with per-call timeout, per-host circuit-breaker
- `Reconciler`: Periodic job to backfill and ensure eventual consistency

Unified state machine:
- `pending` -> `confirmed` (external success) OR `failed` (external failing beyond retries)
- Compensating transitions: `confirmed` -> `cancelled` (if external requires cancellation)
- Idempotency: `create` operation returns the existing appointment when idempotency key matches

Timeout, retry, circuit breaker strategy:
- Outbound call timeout: 2s by default
- Retry policy: up to 5 attempts, exponential backoff (eg, 0.5s, 1s, 2s, 4s, 8s) (demo uses incremental attempts)
- Circuit breaker: open after 3 consecutive failures, half-open after 10s
- Compensation: mark as `failed`, generate compensation events if necessary

Architecture ASCII diagram:

Client -> API (Create) -> DB (appointments + outbox) -> OutboxWorker -> External Calendar

( events )
DB: appointments + outbox
Worker: reads outbox -> sends HTTP -> on success: update appointment status = confirmed; delete outbox
on repeated failure: mark appointment failed and generate compensation or alert to reconcile

Key API Schema (HTTP JSON):
- POST /api/appointments
  - Request JSON: { "customer": "Name", "datetime": "2026-01-01T10:00:00", "idempotency_key": "idem-abc" }
  - Headers optional: `Idempotency-Key`, `X-Request-ID`
  - Response: 201 { "appointment": { id, customer, datetime, status, external_reference, idempotency_key }}

Field constraints: customer: non-empty string, datetime: ISO8601 string; idempotency_key: up to 64 chars; appointment id: UUID

Outbox payload example:
- { "appointment_id": "uuid", "behavior": "delay|fail|success" }

Migration and parallel run:
- Approach: Shadow mode (dual-write) + backfill
1. Deploy v2 in parallel (read: v1 for reading, write: dual-write both systems), collect events and compare results.
2. Run reconciliation/backfill to re-send pending events from v2's outbox into external systems.
3. Gradual traffic shift (5% -> 25% -> 100%) after verifying metrics and idempotency results.
4. Rollback: pause traffic routing, un-register v2, run backfill to reconcile or audit unsuccessful operations.

Partial cutover explanation:
- Read switch is last step after successful reconciliation: update clients or proxy to route reads to v2 by toggling feature flag.

---

**3.5 Testing & Acceptance**

Canonical Integration Tests (≥ 5):

1) Healthy Path - create appointment, confirm
- Preconditions: Calendar mock configured to return success
- Steps:
  - POST to /api/appointments with new idempotency key
  - Wait or call admin outbox flush
  - GET appointment
- Expected outcome: Status `confirmed`, external_reference non-null
- Observability: logs include request_id; outbox entry removed; metric for success increment

2) Idempotency - repeated create is no-op
- Preconditions: client uses `Idempotency-Key` header
- Steps:
  - POST twice with identical idempotency key
  - GET appointment
- Expected outcome: Appointment ID identical; count of appointments unchanged
- Observability: Logs show idempotency key detected

3) Retry with Backoff and Timeout - slow external API
- Preconditions: Calendar mock set to `delay` (longer than 2s), worker set to 2s timeout
- Steps:
  - POST appointment
  - Run outbox flush
  - Wait for a few retries
- Expected outcome: Outbox attempts increment; if eventually successful, status `confirmed`; if not, status `pending` or `failed`
- Observability: metrics `outbox_retries`, logs show timeouts and retry counts

4) Circuit-breaker - external failing repeatedly
- Preconditions: For outbox calls calendar mock returns 500s
- Steps:
  - POST appointment(s)
  - Run outbox flushes repeatedly
- Expected outcome: Circuit opens after 3 failures; outbox processing is paused until half-open threshold
- Observability: Circuit open metric; logs show `Circuit breaker OPEN`

5) Saga Compensation / Reconciliation - fail, then compensate
- Preconditions: Calendar mock returns 500 initially, later recovers and returns success
- Steps:
  - POST appointment
  - Run outbox flush until failure and circuit open
  - Manually trigger compensation or reconciliation (admin action)
  - Ensure final state is `confirmed` or `failed` according to business rules
- Expected outcome: Either compensation completed, or manual reconciliation marks `confirmed` after successful re-send
- Observability: audit entries show compensation actions, final status change, reconciliation metrics

Additional coverage:
- Missing or invalid date input returns 400 with an error message
- Health check endpoint returns 200

Acceptance criteria & SLOs
- Given v2 is deployed with shadow writes and outbox running, when the calendar mock returns success, then 99% of requests confirm within 5s (p95)
- Retry behavior: when a temporary external timeout occurs, 95% of cases succeed after retries (p95)
- Idempotency correctness: 100% of repeated submissions with same idempotency key do not create duplicates
- Circuit breaker: system rapidly fails-fast when external service is unhealthy (health/latency drop), to prevent cascading failures

---

**Structured Logging**
- Fields: `ts`, `level`, `request_id`, `appointment_id`, `idempotency_key` (masked), `message`, and `error`
- Masking: idempotency_key show first 6 chars only

---

**One-click test fixture**
- `run_tests.sh` : Installs requirements, runs tests, generates `results/results.xml` and `results/results_post.json` with counts
- `run_all.sh` : Starts mocks and app in background, runs tests and stops services

---

**Scripts & Files**
- `src/app_v2.py` : main API service and outbox worker
- `mocks/calendar_mock.py` : mock calendar service
- `tests/test_v2_integration.py` : integration tests
- `data/test_data.json` : canonical test inputs
- `data/expected_postchange.json` : expected post-change results
- `results/results_post.json` : actual run metrics

---

**Next steps / Recommendations**
- Switch to a managed queue (SQS / Pub/Sub) and RDBMS for production-grade durability
- Add tracing (OpenTelemetry) and metrics for key signals (success rate, retries, circuit-breaker state, idempotency hits)
- Harden the microservice with proper auth/rate limits and input validation
- Add a reconciliation dashboard + alerting for appointments pending > TTL
- Add feature flagging for read/write cutover and gradual rollout

-- End of Document
