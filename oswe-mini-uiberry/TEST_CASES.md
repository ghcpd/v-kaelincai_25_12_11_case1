Integration Test Cases — Structured
=================================

These test cases correspond to the executable pytest scenarios in tests/test_post_change.py. Each test case below is specified as: Target issue | Preconditions/Data | Steps | Expected outcome | Observability assertions.

1) Basic create & list
- Target issue: Basic create flow and persistence of appointment records.
- Preconditions/Data: Service and notification mock running; no pre-existing appointments.
- Steps:
  1. POST /v2/appointments with JSON {when, customer, notify_behavior: "ok"}.
  2. GET /v2/appointments.
- Expected outcome: POST returns 201 and GET shows the created appointment (count >= 1).
- Observability assertions: logs contain event: appointment_created; metrics.created increments by 1; results_post.json.metrics reflects created count.

2) Idempotency replay
- Target issue: Duplicate submissions should not create duplicates.
- Preconditions/Data: Service running; no appointment for idempotency key used.
- Steps:
  1. POST /v2/appointments with Idempotency-Key header = K.
  2. Repeat the same POST with same Idempotency-Key K.
- Expected outcome: First returns 201, second returns 200 with replayed:true; only one appointment exists for the logical request.
- Observability assertions: metrics.idempotent_replays >= 1; log event idempotent_replay emitted for second request.

3) Retry with backoff & outbox (flaky notification)
- Target issue: Transient provider failures should be retried and eventually succeed.
- Preconditions/Data: Notification mock running and configured to behave as "flaky" for the appointment payload.
- Steps:
  1. POST /v2/appointments with notify_behavior: "flaky".
  2. Wait briefly for retries to finish.
- Expected outcome: Appointment eventually reaches status confirmed; service retried delivery and succeeded.
- Observability assertions: metrics.notification_retries > 0; outbox contains multiple notification_attempt entries for the appointment; logs contain notification_attempt and notification_succeeded.

4) Timeout propagation & circuit-breaker
- Target issue: Slow providers should cause retries and eventually open circuit to protect downstream.
- Preconditions/Data: Notification mock configured to "delay" (long sleep) causing connection timeouts.
- Steps:
  1. POST several appointments with notify_behavior: "delay" to accumulate failures.
  2. Observe circuit state.
- Expected outcome: After threshold, circuit state reported as OPEN; subsequent notifications are short-circuited and fail fast.
- Observability assertions: metrics.circuit_state == "OPEN"; logs contain circuit_open and circuit_short_circuit events; outbox records notification_skipped entries.

5) Compensation (Saga) on persistent failure
- Target issue: Persistent notification failure triggers compensation and audit record.
- Preconditions/Data: Notification mock responds with permanent failures (behavior: "fail").
- Steps:
  1. POST /v2/appointments with notify_behavior: "fail".
  2. Allow retries to complete and compensation to run.
- Expected outcome: Final appointment.status == "cancelled" and a compensation entry exists in outbox.
- Observability assertions: outbox contains an entry with type: "compensation" and action: "cancel"; logs contain compensation_triggered event; results_post.json contains outbox entries.

Notes:
- The tests in this repository execute these cases automatically; run ./run_tests.sh (or python -m pytest tests) to run them. Artifacts are written to results/results_post.json and logs/log_post.txt.
