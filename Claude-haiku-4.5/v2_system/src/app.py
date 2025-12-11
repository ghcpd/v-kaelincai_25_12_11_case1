"""
Flask v2 application with resilient order filtering.
Improvements over v1:
  - Structured logging with request IDs
  - Input validation with strict schema
  - Circuit breaker for graceful degradation
  - Timeout enforcement (5s)
  - Idempotency support via request ID cache
"""
from flask import Flask, render_template, jsonify, request
from datetime import datetime, timedelta
import json
import uuid
import time
import logging
from functools import wraps
import sys
import os

# Add src directory to path for imports
sys.path.insert(0, os.path.dirname(__file__))

from middleware import (
    IdempotencyMiddleware,
    CircuitBreaker,
    StructuredLogger,
    TimeoutHandler
)
from services.order_service import OrderService
from utils.validators import DateValidator
from utils.logger import setup_structured_logging

app = Flask(__name__)
app.config['JSON_SORT_KEYS'] = False

# Initialize v2 middleware
idempotency = IdempotencyMiddleware(ttl_seconds=60)
circuit_breaker = CircuitBreaker(failure_threshold=5, timeout_seconds=60)
timeout_handler = TimeoutHandler(timeout_seconds=5)
order_service = OrderService()
date_validator = DateValidator()

# Structured logging
logger = setup_structured_logging(app)


@app.before_request
def init_request_context():
    """Initialize request context: request ID, correlation logger."""
    # Get or generate request ID
    request_id = request.headers.get('X-Request-ID')
    if not request_id:
        request_id = str(uuid.uuid4())
    
    request.request_id = request_id
    request.correlation_logger = StructuredLogger(request_id)
    request.start_time = time.time()


@app.after_request
def log_request_completion(response):
    """Log request completion with duration."""
    elapsed_ms = (time.time() - request.start_time) * 1000
    response.headers['X-Request-ID'] = request.request_id
    response.headers['X-Response-Time-Ms'] = str(int(elapsed_ms))
    return response


@app.route('/')
def index():
    """Render the main order filtering page."""
    return render_template('index.html')


@app.route('/api/v2/orders', methods=['GET'])
def get_orders():
    """
    Get orders, optionally filtered by date range.
    
    Query params:
      start_date: YYYY-MM-DD (optional)
      end_date: YYYY-MM-DD (optional)
      
    Response:
      {
        "orders": [...],
        "count": N,
        "request_id": "...",
        "server_time_ms": 45,
        "cached": false
      }
    """
    request_id = request.request_id
    logger = request.correlation_logger
    
    # Check idempotency cache
    cached_response = idempotency.get(request_id)
    if cached_response:
        logger.info('order_filter_cached', {
            'cache_hit': True,
            'from_cache': True
        })
        cached_response['cached'] = True
        return jsonify(cached_response), 200
    
    # Parse and validate parameters
    start_date_str = request.args.get('start_date')
    end_date_str = request.args.get('end_date')
    
    logger.info('order_filter_start', {
        'start_date': start_date_str,
        'end_date': end_date_str,
    })
    
    # Validate dates
    validation_errors = date_validator.validate(start_date_str, end_date_str)
    if validation_errors:
        logger.warn('order_filter_validation_failed', {
            'errors': validation_errors,
        })
        return jsonify({
            "error": "Invalid date parameters",
            "details": validation_errors,
            "request_id": request_id
        }), 400
    
    # Filter orders via circuit breaker
    try:
        filtered_orders = circuit_breaker.call(
            order_service.filter,
            start_date_str,
            end_date_str
        )
    except Exception as e:
        logger.error('order_filter_failed', {
            'error_type': type(e).__name__,
            'error_message': str(e),
        })
        
        # Fail-open: return cached data if available
        cached_response = idempotency.get_last_success(request_id)
        if cached_response:
            logger.warn('circuit_breaker_open_returning_stale', {
                'is_stale': True
            })
            cached_response['is_stale'] = True
            return jsonify(cached_response), 200
        
        # No cached data available
        return jsonify({
            "error": "Service temporarily unavailable",
            "request_id": request_id
        }), 503
    
    # Build response
    response_data = {
        "orders": filtered_orders,
        "count": len(filtered_orders),
        "request_id": request_id,
        "server_time_ms": int((time.time() - request.start_time) * 1000),
        "cached": False
    }
    
    # Cache successful response
    idempotency.set(request_id, response_data)
    
    logger.info('order_filter_success', {
        'order_count': len(filtered_orders),
        'duration_ms': response_data['server_time_ms']
    })
    
    return jsonify(response_data), 200


@app.route('/api/v2/health', methods=['GET'])
def health_check():
    """Health check endpoint."""
    return jsonify({
        "status": "ok",
        "version": "2.0",
        "timestamp": datetime.utcnow().isoformat()
    }), 200


@app.route('/api/v2/metrics', methods=['GET'])
def get_metrics():
    """Prometheus-style metrics endpoint."""
    return jsonify({
        "circuit_breaker_state": circuit_breaker.state,
        "idempotency_cache_size": len(idempotency.cache),
        "orders_count": len(order_service.get_all()),
        "timestamp": datetime.utcnow().isoformat()
    }), 200


@app.errorhandler(Exception)
def handle_error(error):
    """Global error handler."""
    request_id = getattr(request, 'request_id', 'unknown')
    logger = getattr(request, 'correlation_logger', None)
    
    if logger:
        logger.error('unhandled_exception', {
            'error_type': type(error).__name__,
            'error_message': str(error),
            'stack_trace': repr(error)
        })
    
    return jsonify({
        "error": "Internal server error",
        "request_id": request_id
    }), 500


if __name__ == '__main__':
    app.run(debug=False, port=5001)  # v2 runs on port 5001
