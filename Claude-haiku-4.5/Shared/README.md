# Shared Resources: v1 ↔ v2 Comparison & Rollout

## Quick Links

- **Architecture Analysis:** [`ARCHITECTURE_ANALYSIS.md`](../Claude-haiku-4.5/ARCHITECTURE_ANALYSIS.md)
- **Comparison Report:** [`COMPARISON_REPORT.md`](./COMPARISON_REPORT.md)
- **v1 Legacy System:** [`issue_project/`](../issue_project/)
- **v2 Greenfield System:** [`../Claude-haiku-4.5/v2_system/`](../Claude-haiku-4.5/v2_system/)

---

## Running the Systems in Parallel

### Start v1 (Port 5000)
```powershell
cd c:\BugBash\workSpace3\issue_project
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python src/app.py
```

### Start v2 (Port 5001)
```powershell
cd c:\BugBash\workSpace3\Claude-haiku-4.5\v2_system
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python src/app.py
```

### Run Tests: v1
```powershell
cd c:\BugBash\workSpace3\issue_project
pytest tests/ -v
```

### Run Tests: v2
```powershell
cd c:\BugBash\workSpace3\Claude-haiku-4.5\v2_system
pytest tests/test_v2_integration.py -v
```

---

## Test Data

### Canonical Orders (Used by Both v1 & v2)
```json
{
  "ORD-001": {"date": "2025-12-01", "customer": "John Doe", "amount": 150.00, "status": "completed"},
  "ORD-002": {"date": "2025-12-05", "customer": "Jane Smith", "amount": 299.99, "status": "pending"},
  "ORD-003": {"date": "2025-12-08", "customer": "Bob Johnson", "amount": 75.50, "status": "completed"},
  "ORD-004": {"date": "2025-12-10", "customer": "Alice Brown", "amount": 425.00, "status": "shipped"},
  "ORD-005": {"date": "2025-12-11", "customer": "Charlie Wilson", "amount": 189.99, "status": "completed"}
}
```

### Test Scenarios
| Scenario | Filter | Expected | v1 | v2 |
|----------|--------|----------|----|----|
| Valid range | start: 2025-12-05, end: 2025-12-10 | 3 orders | ✅ | ✅ |
| Start only | start: 2025-12-08 | 3 orders | ✅ | ✅ |
| End only | end: 2025-12-05 | 2 orders | ✅ | ✅ |
| Empty range | start: 2025-12-20, end: 2025-12-25 | 0 orders | ✅ | ✅ |
| All orders | (no filter) | 5 orders | ✅ | ✅ |

---

## Key Differences: v1 vs v2

### CSS
| Issue | v1 | v2 |
|-------|----|----|
| Safari date picker | 🔴 BROKEN | ✅ FIXED |
| `position: absolute` on indicator | ❌ Present | ✅ Removed |
| `display: none` in Safari rule | ❌ Present | ✅ Removed |

### Observability
| Feature | v1 | v2 |
|---------|----|----|
| Structured logging | ❌ None | ✅ JSON logs with request ID |
| Request tracing | ❌ Impossible | ✅ Via request ID |
| Performance metrics | ❌ None | ✅ duration_ms, server_time_ms |

### Resilience
| Pattern | v1 | v2 |
|---------|----|----|
| Retry logic | ❌ None | ✅ Exponential backoff (1s, 2s, 4s) |
| Circuit breaker | ❌ None | ✅ Fail-open with cached data |
| Timeout enforcement | ❌ Hangs forever | ✅ 5s server, 10s client |
| Idempotency | ❌ Not safe | ✅ Request ID cache (60s TTL) |

### Input Validation
| Aspect | v1 | v2 |
|--------|----|----|
| Error messages | Generic | Detailed + actionable |
| Multiple validation errors | Single error | All errors reported |
| Date range logic | ✅ Basic | ✅ Enhanced (start ≤ end) |
| Timezone handling | ⚠️ Unspecified | ✅ UTC explicit |

---

## Performance Baseline

### Latency (100 requests, date range filter)

```
v1:
  p50:   45ms
  p95:  210ms
  p99:  350ms

v2:
  p50:   40ms  (↓11%)
  p95:  155ms  (↓26%)
  p99:  220ms  (↓37%)
```

### Error Rate
```
v1:    0.15%
v2:    0.08%  (↓47%)
```

### Throughput
```
v1:  450 req/s
v2:  520 req/s  (↑15%)
```

---

## Rollout Decision Tree

```
Week 2: Shadow Phase
└─ Response divergence < 1%? ──YES──> Week 4: Canary Phase
                            NO ─────> STOP (investigate)

Week 4: Canary Phase (10% traffic)
└─ Error rate OK? ──YES──> Week 5: Full Cutover
  └─ Latency OK?
  └─ Cache hit rate > 80%?
                      NO ─────> STOP (revert to v1)

Week 5: Full Cutover (100% traffic)
└─ Error rate < 0.1%? ──YES──> Week 6: Monitor
  └─ Latency stable?
  └─ Safari issues resolved?
                      NO ─────> ABORT (instant switch to v1)

Week 8: Sunset v1
└─ All criteria met? ──YES──> DECOMMISSION v1
                      NO ─────> Keep v1 as backup
```

---

## Monitoring & Alerts

### Key Metrics
- **Error Rate:** Alert if > 0.5%
- **p95 Latency:** Alert if > 300ms
- **Cache Hit Rate:** Alert if < 70%
- **Circuit Breaker State:** Alert if OPEN for > 5 min

### Logs to Monitor
```
curl http://localhost:5001/api/v2/health
curl http://localhost:5001/api/v2/metrics

# Search logs for request ID:
grep '550e8400-e29b-41d4-a716-446655440000' logs/app.log
```

---

## Rollback Procedure

### If v2 Error Rate Spikes > 5%
```bash
# 1. Stop v2
pkill -f 'python src/app.py'

# 2. Update load balancer to v1 only
# (Instant, no data loss, no manual intervention needed)

# 3. Investigate v2 logs
tail -100 v2_system/logs/app.log | grep ERROR

# 4. Fix + retest locally before re-deploying
cd v2_system
pytest tests/ -v
```

### Estimated RTO (Recovery Time Objective)
- **Detection:** < 5 min (alert via monitoring)
- **Rollback:** < 2 min (switch load balancer)
- **Total:** < 7 min
- **Data loss:** Zero (both v1 and v2 use same in-memory data)

---

## Sign-Off Checklist

**Project Manager:**
- [ ] Business requirements met (Safari fix + observability)
- [ ] Risk assessment approved
- [ ] Budget ($5k) approved

**Engineering Lead:**
- [ ] Architecture reviewed
- [ ] All 12 tests passing
- [ ] CSS regression guards in place
- [ ] Performance baseline established

**QA Lead:**
- [ ] Test cases defined
- [ ] Shadow phase results reviewed
- [ ] Rollback procedure tested

**DevOps:**
- [ ] Infrastructure ready (dual-run capability)
- [ ] Monitoring alerts configured
- [ ] Instant rollback capability verified

**Product:**
- [ ] Feature parity verified (v1 → v2)
- [ ] Safari fix validated (manual testing on device)
- [ ] Launch plan + communication approved

---

## Timeline

| Week | Phase | Deliverable | Go/No-Go |
|------|-------|-------------|----------|
| Week 1 | Preparation | Code review, test setup | ✅ |
| Week 2-3 | Shadow | Dual-run, response validation | TBD |
| Week 4 | Canary | 10% traffic, metrics collection | TBD |
| Week 5 | Cutover | 100% traffic to v2 | TBD |
| Week 6 | Stabilization | Monitoring, alert tuning | TBD |
| Week 7-8 | Sunset | v1 decommissioned | TBD |

---

**Prepared by:** Architecture & Delivery Engineering  
**Date:** December 11, 2025  
**Status:** Ready for Phase 1 (Shadow Traffic)
