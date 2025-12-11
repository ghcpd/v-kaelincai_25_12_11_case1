Structured Logging Schema

Each log must include:
- timestamp (ISO8601)
- level
- request_id (UUID)
- message
- event (optional)
- masked_fields (object with keys masked)

Example (JSON):
{"timestamp":"2025-12-11T12:00:00Z","level":"INFO","request_id":"...","message":"appointment created","event":"appointment.created","payload":{"appointment_id":"APT-...","customer":"a***@example.com"}}
