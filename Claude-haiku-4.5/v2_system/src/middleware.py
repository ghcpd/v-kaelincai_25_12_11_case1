"""
Middleware for Flask v2 application.
Implements:
  - IdempotencyCache: Deduplicate requests by request ID
  - CircuitBreaker: Fail-open pattern for resilience
  - StructuredLogger: JSON logging with correlation ID
  - TimeoutHandler: Request timeout enforcement
"""
import time
import json
from collections import OrderedDict
from datetime import datetime, timedelta
from typing import Dict, Any, Optional


class StructuredLogger:
    """Structured JSON logger with request ID correlation."""
    
    def __init__(self, request_id: str):
        self.request_id = request_id
    
    def _format_log(self, event_type: str, severity: str, data: Dict[str, Any]):
        """Format log entry as JSON."""
        return {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "request_id": self.request_id,
            "event_type": event_type,
            "severity": severity,
            "data": data
        }
    
    def info(self, event_type: str, data: Dict[str, Any] = None):
        """Log info level."""
        print(json.dumps(self._format_log(event_type, "INFO", data or {})))
    
    def warn(self, event_type: str, data: Dict[str, Any] = None):
        """Log warn level."""
        print(json.dumps(self._format_log(event_type, "WARN", data or {})))
    
    def error(self, event_type: str, data: Dict[str, Any] = None):
        """Log error level."""
        print(json.dumps(self._format_log(event_type, "ERROR", data or {})))


class IdempotencyMiddleware:
    """
    Idempotency cache: stores request ID → response for deduplication.
    Prevents double-filtering if user retries.
    """
    
    def __init__(self, ttl_seconds: int = 60):
        self.cache: Dict[str, tuple] = OrderedDict()  # request_id → (response, ttl)
        self.ttl_seconds = ttl_seconds
        self.last_success: Optional[Dict[str, Any]] = None
    
    def get(self, request_id: str) -> Optional[Dict[str, Any]]:
        """Check if request ID is cached."""
        if request_id in self.cache:
            response, ttl = self.cache[request_id]
            if time.time() < ttl:
                return response
            else:
                del self.cache[request_id]  # Expired
        return None
    
    def set(self, request_id: str, response: Dict[str, Any]):
        """Cache successful response."""
        ttl = time.time() + self.ttl_seconds
        self.cache[request_id] = (response, ttl)
        self.last_success = response
        
        # Limit cache size to prevent memory bloat
        if len(self.cache) > 1000:
            # Remove oldest entry
            self.cache.popitem(last=False)
    
    def get_last_success(self, request_id: str) -> Optional[Dict[str, Any]]:
        """Get last successful response (for fail-open pattern)."""
        return self.last_success


class CircuitBreaker:
    """
    Circuit breaker pattern for resilience.
    States: CLOSED → OPEN → HALF_OPEN → CLOSED
    """
    
    def __init__(self, failure_threshold: int = 5, timeout_seconds: int = 60):
        self.failure_threshold = failure_threshold
        self.timeout_seconds = timeout_seconds
        self.failure_count = 0
        self.state = "CLOSED"
        self.opened_at = None
    
    def call(self, func, *args, **kwargs):
        """Execute function, managing circuit state."""
        # Check if circuit is OPEN
        if self.state == "OPEN":
            elapsed = time.time() - self.opened_at
            if elapsed > self.timeout_seconds:
                # Try recovery
                self.state = "HALF_OPEN"
            else:
                # Still OPEN, fail immediately
                raise CircuitBreakerOpen(
                    f"Circuit open for {elapsed:.1f}s, fail-open with cached data"
                )
        
        # Try to execute
        try:
            result = func(*args, **kwargs)
            # Success: reset
            self.failure_count = 0
            if self.state == "HALF_OPEN":
                self.state = "CLOSED"
            return result
        except Exception as e:
            # Failure: increment counter
            self.failure_count += 1
            if self.failure_count >= self.failure_threshold:
                self.state = "OPEN"
                self.opened_at = time.time()
            raise


class CircuitBreakerOpen(Exception):
    """Circuit breaker is open."""
    pass


class TimeoutHandler:
    """Request timeout enforcement."""
    
    def __init__(self, timeout_seconds: int = 5):
        self.timeout_seconds = timeout_seconds
    
    def enforce(self, func, *args, **kwargs):
        """Execute with timeout (simplified; real impl uses signal/threading)."""
        start = time.time()
        result = func(*args, **kwargs)
        elapsed = time.time() - start
        if elapsed > self.timeout_seconds:
            raise TimeoutError(f"Request exceeded {self.timeout_seconds}s timeout")
        return result


def setup_structured_logging(app):
    """Initialize structured logging for Flask app."""
    # Note: Actual logger stored in request context via before_request
    return app
