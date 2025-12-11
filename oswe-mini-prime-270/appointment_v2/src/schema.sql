-- Appointments table
CREATE TABLE IF NOT EXISTS appointments (
    id TEXT PRIMARY KEY,
    customer TEXT NOT NULL,
    datetime TEXT NOT NULL,
    status TEXT NOT NULL,
    external_reference TEXT,
    idempotency_key TEXT
);

-- Outbox table for reliable delivery to external systems
CREATE TABLE IF NOT EXISTS outbox (
    id TEXT PRIMARY KEY,
    appointment_id TEXT NOT NULL,
    type TEXT NOT NULL,
    payload TEXT,
    attempts INTEGER DEFAULT 0,
    last_error TEXT
);
