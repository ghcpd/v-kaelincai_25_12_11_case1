# Greenfield Appointment Booking System

## Overview

This is a greenfield replacement for the legacy appointment booking system that suffered from Safari date picker compatibility issues. The new system uses modern web technologies and implements robust patterns for reliability.

## Architecture

- **Frontend**: HTML5, CSS3, JavaScript with Flatpickr date picker
- **Backend**: Python Flask with Redis for state management
- **Patterns**: Idempotency keys, retry with backoff, circuit breaker, Saga compensation

## Setup

1. Run `setup.sh` to install dependencies and start services
2. Run `run_tests.sh` to execute integration tests
3. Start the application with `python src/app.py`

## Key Improvements

- Cross-browser compatible date selection
- Idempotent booking operations
- Automatic retry on failures
- Circuit breaker for fault tolerance
- Transactional outbox for reliable messaging
- Comprehensive audit logging

## Testing

Run all tests: `./run_tests.sh`

Key test scenarios:
- Healthy path booking
- Idempotency verification
- Concurrent booking conflicts
- Timeout and retry handling
- Circuit breaker activation
- Compensation saga execution
- Audit reconciliation

## Rollout Strategy

1. Deploy new system alongside legacy
2. Use feature flags for gradual migration
3. Monitor success rates and error metrics
4. Roll back if SLA targets not met
5. Complete cutover after 95% success rate achieved

## Limits and Assumptions

- Assumes Redis availability for state management
- Circuit breaker thresholds tuned for typical load
- Saga compensation handles booking failures
- Audit logs retained for 30 days