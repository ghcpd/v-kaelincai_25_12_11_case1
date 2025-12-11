OSWE Mini Uiberry — Greenfield Replacement Analysis & Design
=============================================================

This document summarizes: collected assumptions/data gaps, reconstructed legacy context, current-state scan and root-cause analysis, a greenfield replacement design focused on appointment lifecycle, migration strategy, and a testing & acceptance plan with executable integration tests included in this repository.

1) Clarifications & Missing Data
--------------------------------

1.1 Required clarifications / missing inputs (explicit):
- Production traffic profile: requests/sec, burstiness, geo-distribution.
- Current persistence: DB engine (RDBMS? NoSQL?), schema, size, indexes, retention.
- Authentication/authorization model (OAuth, SSO, API keys?).
- External integrations: notification providers, payment gateways, legacy queues.
- SLA targets: availability, latency (p50/p95), error budgets.
- Failure recordings/logs from production (stack traces, timeouts, DB slow queries).
- Number of concurrent writers and any long-running background workers.
- Compliance/regulatory constraints (PII storage, retention, encryption-at-rest).

1.2 Assumptions made for this greenfield design:
- The legacy service is a lightweight monolith (Flask) serving appointment/order filtering and a date-picker UI.
- There is no enforced authentication in the visible code; we'll assume an API key / OAuth layer will be added at the edge.
- Persistent storage is available (RDS/Postgres preferred) though our demo uses in-memory stores.
- External side-effects (notifications) are non-transactional and must be made reliable via outbox or Saga patterns.
- Migration must support shadow traffic / dual-write and backfill.

1.3 Data collection checklist (collect before migration):
- Code: full repo, dependency tree, build pipeline, feature flags.
- Tests: existing unit/integration tests and test data.
- Logs: 30–90 days of structured logs (requests, errors, stack traces, GC, locks).
- Metrics: p50/p95 latency, error rates, throughput, resource utilization.
- Traces: distributed traces for slow/failed flows (sampled spans).
- DB snapshots: schema + consistent data snapshot for backfill testing.
- Traffic: real traffic replay capture (or representative load generator).
- External endpoints: latency/error characteristics (3rd-party SLAs).

2) Background Reconstruction — Legacy Business Context
----------------------------------------------------

From the visible assets (issue_project):
- A small Flask app provides an orders list filtered by date and a UI with a date-picker.
- Tests focus on API filters and a Safari CSS bug around the date-picker.

Inferred legacy domain (likely): a scheduling/booking or order-management UI relying on date selection. Core flows include:
- Browse/list orders or appointments with date-range filters.
- Create/confirm an appointment (not in visible code but relevant for replacement design).
- Notify external systems (email/SMS) when appointments are created or changed.

Boundaries & dependencies (inferred):
- Public HTTP frontend that serves static UI and a JSON API.
- No visible auth -> boundary for adding API gateway / IAM.
- External notification providers (not in code) — our replacement must make these reliable.

Uncertainties (highlighted):
- Does the real system perform payments or use 3rd-party bookings?
- Where is the canonical data persisted (DB)?
- Is there any scheduled background processing (cron, workers)?

3) Current-State Scan & Root-Cause Analysis
-------------------------------------------

Summary: The legacy code is small and functional for demo purposes, but it reveals multiple risk categories: missing auth, fragile client-side CSS causing browser-specific breakage, and no resilience for external side-effects. Below is a categorized table.

Table: Category | Symptom | Likely Root Cause | Evidence / Needed Evidence
--------------------------------------------------------------------------
Functionality | Date picker unusable in Safari | CSS uses `position: absolute` and `display: none` on ::-webkit-calendar-picker-indicator in Safari-specific rules | Evidence: tests/test_css_safari_bug.py asserts 'position: absolute' and 'display: none' present; need browser repro and screenshots
Reliability | No durable outbox; external notification attempts can fail silently | Monolith performs side-effects inline (no transactional outbox or retry worker) | Evidence: app.py lacks outbox/queue and performs inline actions; need production logs of failed notifications
Performance | Potential scalability limits (single-process Flask app) | Synchronous blocking calls, static sample data, no worker pool | Evidence: app.run(debug=True) and no WSGI/gunicorn config; need load profile
Security | No authentication or authorization | Public endpoints with no auth checks | Evidence: app.py has no auth; need infra to confirm edge protections
Maintainability | Monolithic code + inlined logic; limited tests for edge cases | Business logic mixed into controllers; CSS bug tests indicate brittle frontend | Evidence: single app.py with logic; need code ownership, CI info
Cost | Unknown cost profile for external providers and scale | No telemetry or cost metrics | Evidence: absent in code; need cloud billing or monitoring data

High-priority issues and hypotheses
----------------------------------
- Issue: Safari date-picker broken (high severity for UX)
  - Hypothesis chain: CSS rule uses absolute positioning -> Safari's pseudo-element layout fails -> date picker becomes invisible -> users cannot select dates -> booking conversion drops.
  - Validation: Reproduce in Safari, run CSS-only rendering test, fix CSS and run browser tests (Headless WebKit/Playwright Safari).
  - Fix path: Remove 'position: absolute' and 'display: none' from ::-webkit-calendar-picker-indicator; use relative positioning or rely on native UI.

- Issue: Notification side-effects are not resilient (high business risk)
  - Hypothesis chain: Inline notification calls without retries/outbox -> transient network errors cause lost notifications -> appointments left in inconsistent state -> no audit trail for retries.
  - Validation: Reproduce with mocked notification provider (introduce delays/errors) and inspect missing notifications and logs.
  - Fix path: Implement transactional outbox or Saga pattern. Use idempotent notification endpoints and a delivery worker with retry/backoff and circuit-breaker.

4) New System Design (Greenfield Replacement)
--------------------------------------------

Target-state goals and non-functional requirements (assumed):
- High availability (99.9%+), responsive (p50 < 150ms, p95 < 500ms for API), reliable side-effects (at-least-once delivery with idempotency), observable (structured logs, traces, metrics), secure (auth at gateway level), maintainable (small services, clear contracts).

4.1 Capability boundaries and service decomposition
- API Gateway / Edge: TLS termination, auth (JWT/OAuth2), rate-limiting, routing.
- Appointment Service (core): CRUD, validation, business rules, lifecycle state machine.
- Availability Service: computes free slots, holds soft-reservations.
- Notification Service (async): sends emails/SMS via providers; subscribes to outbox events.
- Outbox / Delivery Worker: durable queue (Kafka/Rabbit/SQS) or DB-backed transactional outbox with worker to push events reliably.
- Audit & Reconciliation Service: periodic reconciliation between appointment state and notification state.
- UI Service / CDN: static SPA and assets; ensure cross-browser CSS practices.

4.2 Unified State Machine (appointment lifecycle)
- States: init -> pending -> confirmed -> active -> completed | cancelled | failed
- Transitions:
  - init -> pending: upon create request (validation passed)
  - pending -> confirmed: after successful notification/payment/confirmation
  - pending -> cancelled: timed out or compensation triggered
  - confirmed -> active: event at start time
  - active -> completed: normal completion
  - * -> failed: unrecoverable error

Crash points to mark: uncaught exceptions in transition handlers, timeouts when calling external providers, missing idempotency leading to duplicate confirmations.

Idempotency/retry/timeouts/circuit-breaker strategies
- Idempotency: require Idempotency-Key for create/modify operations; persist idempotency-key -> operation-result mapping for at least TTL (24h).
- Retry + Backoff: JMS-style worker retries with exponential backoff for transient errors (e.g., 3 attempts with jitter: 200ms, 500ms, 1s).
- Timeout propagation: set conservative timeouts for external calls and fail fast; use per-call time budgets and propagate to caller with clear error codes.
- Circuit-breaker: wrap external provider calls; open after N consecutive failures and close after cool-down.
- Compensation / Saga: For multi-step ops (reservation + payment + notification), use Saga orchestrator or choreography with a transactional outbox to ensure eventual consistency.

4.3 Architecture and data flow (prose + ASCII diagram)

Prose:
1. Client -> API Gateway (auth, rate-limit).
2. Gateway -> Appointment Service (HTTP). Appointment Service validates request and writes canonical state to DB within a transaction.
3. Appointment Service writes an outbox record (transactional outbox pattern) describing the side-effect (e.g., notify customer).
4. Outbox worker reads the outbox record and attempts delivery to Notification Service / external provider with retry/backoff and circuit-breaker.
5. On success, worker marks outbox record as delivered; service updates appointment state to confirmed.
6. Audit service periodically reconciles DB state vs outbox/delivery logs and raises alerts for mismatch.

ASCII diagram:

  [Client/UI]
       |
       v
  [API Gateway] -- auth/rate-limit --> [Appointment Service] -> [DB]
                                          |  ^
                                          |  | transactionally writes outbox
                                          v  |
                                     [Outbox Table]
                                          |
                                          v
                                    [Outbox Worker]
                                          |
                         retry/backoff | circuit-breaker
                                          v
                                 [Notification Service] -> [3rd-party providers]

4.4 Key interfaces / Schemas / Validation

Appointment create (POST /v1/appointments)
Request JSON:
{
  "when": "2025-12-20T10:00:00Z",   # ISO 8601 (required)
  "customer": {"id": "CUS-123", "name": "Alice"}, # required: id or contact
  "type": "consultation",          # enum: consultation|followup|order
  "metadata": {                      # optional, max 2KB, no PII keys stored raw
      "notes": "..."
  }
}

Headers:
- Authorization: Bearer <JWT>
- Idempotency-Key: <uuid/v4 or client-generated> (required for POST to make it idempotent)

Field constraints:
- when: ISO 8601 datetime; server rejects if in the past by > 1 minute.
- customer.id: string, max 64 chars; either id or contact must exist.
- metadata: JSON object sanitized; PII keys masked before persistence.

Response (201):
{
  "appointment": {
     "id": "apt_...",
     "when": "...",
     "customer": {"id":"...","name":"..."},
     "status": "pending",
  }
}

Validation rules:
- Enforce strict schema with JSON Schema or server-side validation library.
- Reject invalid dates with 400 and descriptive message.

4.5 Migration and parallel run

Strategy summary (minimal-risk):
1. Implement new services behind internal endpoints.
2. Shadow traffic: mirror production traffic to Appointment Service read-only or dual-write for non-destructive ops.
3. For writes, implement dual-write with outbox and a reconciliation plan: use feature flag to enable new service write and keep legacy writes for roll-back window.
4. Backfill: run a migration script to copy canonical DB state into the new schema; use dedup keys and idempotency for safe replays.
5. Cutover: run Canary with small % of traffic, validate metrics and reconciliation; increase traffic gradually.
6. Rollback: disable feature flag and stop writes to new service; outbox and reconciliation ensure no data lost.

Dual-write / backfill patterns:
- Use a write-forwarder that writes to both legacy DB and new service; ensure sequential consistency by using idempotency keys and write-ordering where needed.
- Use a backfill job to replay historical events into new system using idempotency keys to avoid duplicates.

Rollback paths:
- Maintain backward compatibility in new APIs or support read-fallback to legacy DB until cutover is proven.

5) Testing & Acceptance (Dynamically Generated)
-----------------------------------------------

5.1 Derived integration tests (included in tests/)

Canonical tests (these are implemented in tests/test_post_change.py):

- Test 1: Basic happy-path create & list
  - Target issue: basic availability and correct persistence of appointment
  - Preconditions: service + notification mock running
  - Steps: POST appointment (notify_behavior=ok) -> GET /v2/appointments
  - Expected: 201, appointment present in list
  - Observability assertions: logs contain appointment_created; metrics.created increments

- Test 2: Idempotency
  - Target issue: duplicate submissions cause duplication
  - Preconditions: service running
  - Steps: POST identical request twice with same Idempotency-Key
  - Expected: first is 201, second returns 200 with replayed:true; only one appointment in list
  - Observability: metrics.idempotent_replays increments; structured log idempotent_replay exists

- Test 3: Retry with backoff & outbox (flaky notification)
  - Target issue: transient provider failures
  - Preconditions: notification mock supports flaky behavior
  - Steps: POST with notify_behavior=flaky
  - Expected: service retries and eventually confirms the appointment
  - Observability: metrics.notification_retries > 0; outbox contains send attempts; log entries for notification_attempt

- Test 4: Timeout propagation & circuit-breaker
  - Target issue: slow provider causing system to degrade
  - Preconditions: notification mock delays responses
  - Steps: POST multiple appointments that trigger delayed notifications
  - Expected: after threshold, circuit opens; subsequent sends are short-circuited
  - Observability: metrics.circuit_state == OPEN; log circuit_open event

- Test 5: Compensation / Saga / transactional outbox
  - Target issue: persistent failure requiring compensation
  - Preconditions: notification mock returns failures
  - Steps: POST with notify_behavior=fail
  - Expected: service performs retries, then triggers compensation (cancel appointment) and writes compensation event to outbox
  - Observability: outbox contains compensation record; appointment.status == cancelled

5.2 Acceptance criteria (Given-When-Then and SLOs)

Acceptance criteria (example):
- Given the service is deployed behind the gateway and tests run against a staging environment,
  When a client creates 100 appointments/second for 5 minutes using realistic payloads,
  Then p50 latency < 150ms, p95 latency < 500ms, error rate < 0.1% and 100% of side-effects are either delivered or recorded in outbox for later delivery.

Functional acceptance (smoke):
- Given a create request with valid Idempotency-Key,
  When the request is replayed,
  Then the second request returns a replayed response and no duplicate appointment is created.

Reliability acceptance (outbox & delivery):
- Given an intermittent external provider that fails 2/3 times,
  When we create an appointment,
  Then the system retries and eventually delivers the notification and metrics show retry_count > 0.

5.3 Observability & structured logging schema

All logs must include these fields (JSON lines):
- timestamp: ISO UTC
- request_id: uuid/v4 (generated at API gateway or by service if missing)
- appointment_id: when applicable
- event: short event name (appointment_created, notification_attempt...)
- level: INFO/WARN/ERROR
- actor: service component
- sensitive fields: mask or remove (card_number, cvv, ssn, password)

Example log line:
{
  "timestamp": "2025-12-20T10:00:00Z",
  "request_id": "4f8a...",
  "appointment_id": "apt_...",
  "event": "notification_attempt",
  "attempt": 2,
  "status_code": 500,
  "actor": "outbox.worker"
}

5.4 One-click test fixture

Scripts included in this repo:
- setup.sh : create virtualenv & install requirements (POSIX)
- run_tests.sh : run pytest and print location of results
- run_all.sh : run setup (if present) and tests

Test artifacts:
- logs/log_post.txt : structured logs
- results/results_post.json : results and metrics collected at test teardown

6) Deliverables in this repository
----------------------------------
Paths (created):
- src/ (service runtime + logging_utils)
- mocks/ (notification mock)
- data/test_data.json (canonical 5 cases)
- tests/ (integration tests)
- logs/log_post.txt (sample)
- results/results_pre.json, results/results_post.json, results/aggregated_metrics.json
- requirements.txt
- setup.sh
- run_tests.sh
- run_all.sh
- compare_report.md (this document)
- README.md (project summary)

7) Next steps & recommended checklist before production rollout
--------------------------------------------------------------
1. Collect missing data listed in section 1.
2. Expand schemas and validation to cover all fields and edge cases.
3. Replace in-memory stores with Postgres (appointments, idempotency, outbox) and a durable queue for workers.
4. Add authentication at API Gateway and integrate with identity provider.
5. Add distributed tracing (OpenTelemetry), metrics (Prometheus), and dashboards for p50/p95.
6. Perform load tests (k6, Gatling) using production-like traffic, measure p50/p95 and error budgets.
7. Harden worker resilience and run chaos tests for external provider failures and DB failovers.

Appendices
---------

A. Example API JSON (create appointment):
{
  "when": "2025-12-20T10:00:00Z",
  "customer": {"id": "CUS-123", "name": "Alice"},
  "metadata": {"notes": "30-minute consult"}
}

B. Field constraints (summary table):
- when: ISO-8601 datetime, server rejects if older than 1 minute (prevent late scheduling)
- customer.id: required string up to 64 chars
- metadata: JSON object, keys restricted; PII masked

C. Rollout guidance (high level):
- Canary (1-5% traffic) -> Monitor errors/reconciliation -> 10% -> 50% -> 100% over multiple hours.

Contact & ownership
-------------------
This repo provides an executable harness and a design starting point. For a full production migration we recommend pairing with SRE and security teams to finalize SLA and compliance requirements.
