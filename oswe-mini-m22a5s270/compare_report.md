# Greenfield Replacement: Appointment Service — Analysis & Design Report

## 1. Summary
This document analyses the legacy `issue_project` (Safari date-picker bug) and proposes a greenfield appointment service replacement focusing on robust lifecycle handling (init → in-progress → success/failure), idempotency, retries, timeouts, circuit-breaker behavior, Saga/outbox compensation, observability, and testable migration strategies.

---

## 2. Missing Data & Assumptions (3.1 Clarification)
Missing data / assumptions:
1. Real production traffic profiles (QPS, p50/p95 latency) — assume low QPS for prototype (<100/s).
2. Authentication & multi-tenant details — assume single-tenant test scope.
3. Persistence: no DB snapshots present — prototype uses in-memory store; production will use durable DB (Postgres) and message broker (Kafka/RabbitMQ)
4. SLA targets — assume 99.9% availability; 200ms p50 internal call target

Collection checklist (recommended):
- Code: source, tests, deployment manifests
- Logs: app logs, webserver logs, calendar service logs
- Traffic: captured traces (zipkin/jaeger), p50/p95 metrics
- DB snapshot: production DB dump (for migration/backfill)
- External integrations: API contracts, throttling policies
- Security: auth tokens, encryption-at-rest, secrets

---

## 3. Background Reconstruction (3.2)
From current assets we infer:
- Legacy project is an e-commerce order filter demo with a Safari CSS bug. Core flows: UI date filter communicates with backend `/api/orders` to filter orders by date.
- Business intent: users should select dates to filter orders/appointments.
- Boundaries & dependencies: frontend (browser variability) → backend API → datastore (hardcoded sample data) → browser-specific behaviors.

Uncertainties:
- Whether appointments require external calendar provisioning (we assume yes for the replacement)
- Real SLOs, auth, multi-region needs

---

## 4. Current-State Scan & Root-Cause Table (3.3)
Category | Symptom | Likely Root Cause | Evidence / Needed Evidence
---|---:|---|---
Functionality | Safari users cannot open date picker | CSS rules (`display:none`, `position:absolute`) applied to `::-webkit-calendar-picker-indicator` | KNOWN_ISSUE.md and failing tests
Performance | N/A in demo (no performance harness) | No perf metrics | Need traffic traces and p95 latency
Reliability | External integration not modeled; no retry/circuit | No external calendar, no retries or outbox | No code handling external failures; tests absent
Security | No auth, no masking | Demo app lacks auth headers or secrets handling | Code inspection
Maintainability | CSS over-customization; no cross-browser tests | Hardcoded styles, intentionally planted bug | KNOWN_ISSUE.md
Cost | N/A | No cloud infra; simple prototype | N/A

High-priority issue (Functionality): CSS hiding calendar in Safari
- Hypothesis chain: Safari-specific media query applied -> calendar indicator display:none -> native picker cannot be opened -> users can't select dates -> degraded UX.
- Validate: Run CSS test suite (already failing); manual Safari verification.
- Fix: Remove problematic CSS block (see KNOWN_ISSUE.md Approach 1)

---

## 5. New System Design (Greenfield Replacement) (3.4)
Target capabilities:
- Appointment lifecycle: init -> pending -> confirmed -> cancelled
- Idempotent create requests using `Idempotency-Key` header
- Durable events via an outbox pattern; eventual consistency
- External calendar provisioning with retries/backoff and circuit-breaker
- Compensation using Saga/outbox on failure
- Structured logs and request/appointment IDs

Service decomposition (minimal):
- api-service (Flask) — handles client requests, idempotency, validation
- calendar-adapter — interacts with external calendar (HTTP)
- worker/outbox-processor — reads outbox and dispatches events (can be synchronous in prototype)
- datastore — durable (Postgres) for production; in-memory for prototype

Architecture (ASCII):

Client --> api-service --> calendar-adapter --> External Calendar
                      |                |
                      |                \--(outbox events)--> message-bus/worker
                      \--(outbox)-> durable store

Interfaces / Schema (Appointment POST)
- Request JSON (fields):
  - user: string (non-empty)
  - start: ISO8601 datetime string
  - end: ISO8601 datetime string, must be >= start
- Response: 201 with appointment {id, user, start, end, status}
- Headers:
  - Idempotency-Key: optional string, up to 128 chars
  - X-Request-ID: optional unique request id; service generates if missing

Field constraints & validations:
- start/end must parse as ISO8601
- start < end
- user is non-empty

Idempotency model:
- Store mapping idempotency_key -> appointment_id
- Replay returns stored appointment (200)
- Idempotency key TTL in DB (not shown in prototype)

Retry/Backoff/Circuit-breaker:
- Synchronous attempts on create (configurable): max_attempts=3, exponential backoff (base 50ms)
- Circuit opens after N consecutive failures, short reset window
- If calendar fails after retries, mark appointment cancelled and emit compensating event

Saga / Outbox:
- Outbox event list appended during actions (appointment_created, appointment_confirmed, appointment_cancelled)
- Outbox processed by worker which publishes events and updates external systems

Migration and parallel run:
- Dual-write: new service writes to new DB and emits events to consumer; legacy system continues read-only for a period
- Backfill: read legacy data and write to new DB with idempotent scripts
- Cutover: toggle traffic via API gateway; monitor errors and roll back by switching gateway
- Rollback: if critical errors, rollback gateway route and revert integration scripts

---

## 6. Testing & Acceptance (3.5)
Derived integration tests (repeatable)
Each includes observability assertions (logs/metrics/outbox events)

1) Healthy path
- Preconditions: Calendar mock returns 200
- Steps: POST appointment
- Expected: status confirmed, outbox contains appointment_created + appointment_confirmed
- Observability: logs contain request_id and "appointment_confirmed"

2) Idempotency replay
- Preconditions: unique idempotency key
- Steps: POST twice with same Idempotency-Key
- Expected: first 201, second 200 and no duplicate created
- Observability: outbox only has one created event

3) Retry with backoff
- Preconditions: calendar mock fails first 2 attempts then succeeds
- Steps: POST appointment
- Expected: appointment confirmed; metrics.calendar_call_retries >=1
- Observability: metric shows retry count, logs show retry attempts

4) Timeout & circuit-breaker
- Preconditions: calendar service times out
- Steps: POST appointment repeatedly until circuit opens
- Expected: appointment cancelled, metrics.calendar_call_failures >=1, CIRCUIT open
- Observability: logs show 'calendar_failed'

5) Compensation / Saga / Outbox
- Preconditions: calendar permanently fails
- Steps: POST appointment
- Expected: appointment status cancelled and outbox contains appointment_cancelled
- Observability: reconcile clears outbox, worker would emit compensation

Acceptance criteria (GIVEN/WHEN/THEN)
- Given the calendar responds within latency target, when I create an appointment, then I receive 201 and appointment.status == 'confirmed' within 500ms (prototype target)
- Given the calendar transiently fails, when I retry, then the system succeeds within 3 retries and records retry metrics
- Given calendar permanently fails, when create runs, then appointment.status == 'cancelled' and compensating events exist in outbox

---

## 7. Observability & Logging
Structured logging schema (JSON fields):
- ts: epoch ms
- level: info/error
- request_id: uuid
- appointment_id: uuid (if applicable)
- event: short tag
- message: human readable
Sensitive data (payment details, tokens) MUST be masked

Test harness produces logs in logs/log_post.txt and results in results/results_post.json

---

## 8. One-Click Test Fixture
- run_tests.sh: installs venv if missing, runs pytest, writes results/results_post.json and junit.xml
- The test suite covers the 5+ integration cases and writes observability artifacts

---

## 9. Next Steps & Rollout Guidance
1. Replace in-memory stores with durable Postgres and add migrations
2. Implement outbox persistence and worker (e.g., Kafka/RabbitMQ)
3. Harden circuit-breaker and add monitoring/alerting
4. Add security (auth, tracing) and run cross-browser UI tests
5. Perform canary deployment and run reconciliation scripts

---

## Appendices
- Example Appointment JSON
{
  "user": "alice",
  "start": "2025-12-20T09:00:00Z",
  "end": "2025-12-20T09:30:00Z"
}


