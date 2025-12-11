# Compare Report - Appointment v2

This report summarizes correctness differences and performance metrics between legacy (v1) and new (v2) systems.

- Test coverage: Integration tests for idempotency, retries, timeouts, circuit breaker, saga compensation, and health check
- Metrics: p50/p95 latencies, success rate, number of retries, idempotency assertions

Deployment guidance:
- Start v2 in shadow mode (dual-write) for 1 week under 10% traffic
- Validate audit log and reconciliation vs legacy for 24h before cutover
- Run backfill to migrate pending appointments to v2 outbox
- Cutover: switch read to v2 after full reconciliation and monitored SLOs reach 99.9% success rate

Rollback:
- Run dual-write in reverse to capture v2 failures; keep legacy reads enabled
- If v2 shows >2% errors or critical regressions for >30 mins, pause, backfill/rollback

Tools used: pytest, simple outbox reconciler, calendar mock
