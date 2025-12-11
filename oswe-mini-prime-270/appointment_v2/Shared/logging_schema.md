# Structured Logging Schema

- `ts`: ISO 8601 timestamp
- `level`: log level (INFO, WARN, ERROR)
- `msg`: message
- `request_id`: optional unique request id
- `appointment_id`: optional appointment id
- `idempotency_key`: masked; show only first 6 chars followed by `***` if present
- `user`: masked user identifier

Example:

{
  "ts": "2025-12-11T10:00:00.123Z",
  "level": "INFO",
  "msg": "Appointment created",
  "request_id": "req-123",
  "appointment_id": "appt-abc",
  "idempotency_key": "idem-12***"
}

Ensure sensitive fields (PII) are redacted using a consistent masking strategy.
