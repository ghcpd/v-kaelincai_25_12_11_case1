Compare Report Template

This document should be generated after running pre/post change workloads.

Metrics to collect:
- success rate
- retry counts
- idempotency violations
- mean/p50/p95 latency for happy path and retries

Rollout guidance:
- Start with shadow traffic (dual-write) and sampling
- Verify reconciliation (outbox drain and audit) for 24h
- Switch read path gradually from legacy to v2 using feature flags

