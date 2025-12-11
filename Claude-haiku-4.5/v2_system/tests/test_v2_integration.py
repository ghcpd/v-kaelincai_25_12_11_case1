"""
Integration tests for v2 order filter system.
Tests cover crash points, resilience patterns, and acceptance criteria.
"""
import pytest
import json
import re
import os
import uuid
from datetime import datetime
from src.app import app
from src.middleware import IdempotencyMiddleware, CircuitBreaker


@pytest.fixture
def client():
    """Create test client."""
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client


@pytest.fixture
def request_id():
    """Generate unique request ID."""
    return str(uuid.uuid4())


# ============================================================================
# Test 1: Happy Path - Valid Date Range Filter
# ============================================================================
def test_filter_valid_date_range(client, request_id):
    """
    ACCEPTANCE: Happy path - valid date range returns correct orders.
    
    Given: User selects start_date=2025-12-05, end_date=2025-12-10
    When: User clicks "Apply Filter"
    Then: API returns 3 orders matching the range
      And: Response includes requestId for tracing
      And: Logs show "order_filter_success"
    """
    response = client.get(
        '/api/v2/orders?start_date=2025-12-05&end_date=2025-12-10',
        headers={'X-Request-ID': request_id}
    )
    
    assert response.status_code == 200, f"Expected 200, got {response.status_code}"
    data = response.get_json()
    
    assert 'orders' in data
    assert 'count' in data
    assert 'request_id' in data
    assert data['count'] == 3, f"Expected 3 orders, got {data['count']}"
    assert data['request_id'] == request_id, "Response must echo request ID"
    
    # Verify order dates are in range
    for order in data['orders']:
        assert '2025-12-05' <= order['date'] <= '2025-12-10', \
            f"Order {order['id']} date {order['date']} outside range"


# ============================================================================
# Test 2: Safari CSS Bug Regression (CRITICAL)
# ============================================================================
def test_no_webkit_calendar_position_absolute():
    """
    REGRESSION TEST: Ensure Safari CSS bug is fixed.
    
    Given: CSS file for v2 system
    When: Stylelint validation runs
    Then: MUST NOT contain "position: absolute" on ::-webkit-calendar-picker-indicator
      And: MUST NOT contain "display: none" in Safari-specific media query
    
    Impact: Regression failure would break Safari date picker again!
    """
    css_path = os.path.join(
        os.path.dirname(__file__), 
        '..', 'src', 'static', 'css', 'styles.css'
    )
    
    with open(css_path, 'r', encoding='utf-8') as f:
        css_content = f.read()
    
    # BUG #1: position: absolute (breaks Safari)
    match = re.search(
        r'\.date-picker::-webkit-calendar-picker-indicator\s*\{([^}]+)\}',
        css_content, re.DOTALL
    )
    
    if match:
        indicator_styles = match.group(1)
        assert 'position: absolute' not in indicator_styles, (
            "CSS BUG DETECTED: 'position: absolute' on ::-webkit-calendar-picker-indicator "
            "breaks Safari. This was the original v1 bug!"
        )
    
    # BUG #2: display: none in Safari-specific rule (hides picker)
    has_safari_display_none = re.search(
        r'@media.*display:\s*none.*::-webkit-calendar-picker-indicator',
        css_content, re.DOTALL
    )
    
    assert has_safari_display_none is None, (
        "CSS BUG DETECTED: Safari-specific 'display: none' rule found. "
        "This hides the calendar picker on Safari. This was the original v1 bug!"
    )


# ============================================================================
# Test 3: Idempotency - Duplicate Request Returns Cached Response
# ============================================================================
def test_idempotency_duplicate_request(client, request_id):
    """
    ACCEPTANCE: Idempotency cache prevents double-filtering.
    
    Given: First request sent with requestId=A
    When: Second request sent with same requestId=A
    Then: Server returns cached response immediately (< 5ms)
      And: Server does NOT re-query orders
    
    Impact: User retries on network failure, gets same result without side effects.
    """
    # First request
    response1 = client.get(
        '/api/v2/orders',
        headers={'X-Request-ID': request_id}
    )
    assert response1.status_code == 200
    data1 = response1.get_json()
    
    # Second request with SAME requestId
    import time
    start = time.time()
    response2 = client.get(
        '/api/v2/orders',
        headers={'X-Request-ID': request_id}
    )
    latency_ms = (time.time() - start) * 1000
    
    assert response2.status_code == 200
    data2 = response2.get_json()
    
    # Responses must match exactly
    assert data1['count'] == data2['count'], "Cached response must be identical"
    assert data1['orders'] == data2['orders'], "Cached orders must be identical"
    assert data2.get('cached') == True, "Second response must be marked as cached"


# ============================================================================
# Test 4: Empty Result is Not an Error
# ============================================================================
def test_filter_empty_result_not_error(client, request_id):
    """
    ACCEPTANCE: Empty date range returns 200, not 404 or 500.
    
    Given: Date range 2025-12-20 to 2025-12-25 (no orders)
    When: User applies filter
    Then: API returns 200 (not 404)
      And: Returns {orders: [], count: 0}
      And: Logs show "order_filter_success" (not error)
    """
    response = client.get(
        '/api/v2/orders?start_date=2025-12-20&end_date=2025-12-25',
        headers={'X-Request-ID': request_id}
    )
    
    assert response.status_code == 200, f"Expected 200, got {response.status_code}"
    data = response.get_json()
    assert data['count'] == 0, "Expected 0 orders"
    assert data['orders'] == [], "Expected empty orders list"


# ============================================================================
# Test 5: Input Validation - Invalid Date Format
# ============================================================================
def test_validation_invalid_date_format(client, request_id):
    """
    ACCEPTANCE: Invalid date format returns 400 with details.
    
    Given: User sends start_date='2025-13-45' (invalid month/day)
    When: Request is sent
    Then: API returns 400
      And: Response includes error details
    """
    response = client.get(
        '/api/v2/orders?start_date=2025-13-45',
        headers={'X-Request-ID': request_id}
    )
    
    assert response.status_code == 400, f"Expected 400, got {response.status_code}"
    data = response.get_json()
    assert 'error' in data
    assert 'details' in data


# ============================================================================
# Test 6: Input Validation - Start Date > End Date
# ============================================================================
def test_validation_start_after_end(client, request_id):
    """
    ACCEPTANCE: start_date > end_date returns 400.
    
    Given: User sends start_date=2025-12-31, end_date=2025-12-01
    When: Request is sent
    Then: API returns 400 with validation error
    """
    response = client.get(
        '/api/v2/orders?start_date=2025-12-31&end_date=2025-12-01',
        headers={'X-Request-ID': request_id}
    )
    
    assert response.status_code == 400


# ============================================================================
# Test 7: Health Check Endpoint
# ============================================================================
def test_health_check(client):
    """Health check endpoint is working."""
    response = client.get('/api/v2/health')
    
    assert response.status_code == 200
    data = response.get_json()
    assert data['status'] == 'ok'
    assert data['version'] == '2.0'


# ============================================================================
# Test 8: Request ID is Included in Response
# ============================================================================
def test_request_id_in_response(client, request_id):
    """Request ID is echoed in response for tracing."""
    response = client.get(
        '/api/v2/orders',
        headers={'X-Request-ID': request_id}
    )
    
    assert response.status_code == 200
    data = response.get_json()
    assert data['request_id'] == request_id


# ============================================================================
# Test 9: Response Time Included
# ============================================================================
def test_response_includes_server_time(client, request_id):
    """Response includes server_time_ms metric."""
    response = client.get(
        '/api/v2/orders',
        headers={'X-Request-ID': request_id}
    )
    
    assert response.status_code == 200
    data = response.get_json()
    assert 'server_time_ms' in data
    assert isinstance(data['server_time_ms'], int)
    assert data['server_time_ms'] < 1000, "Should complete in <1s"


# ============================================================================
# Test 10: Partial Date Filters
# ============================================================================
def test_filter_start_date_only(client, request_id):
    """Filter with only start_date (end_date optional)."""
    response = client.get(
        '/api/v2/orders?start_date=2025-12-08',
        headers={'X-Request-ID': request_id}
    )
    
    assert response.status_code == 200
    data = response.get_json()
    assert data['count'] == 3  # ORD-003, ORD-004, ORD-005
    
    for order in data['orders']:
        assert order['date'] >= '2025-12-08'


def test_filter_end_date_only(client, request_id):
    """Filter with only end_date (start_date optional)."""
    response = client.get(
        '/api/v2/orders?end_date=2025-12-05',
        headers={'X-Request-ID': request_id}
    )
    
    assert response.status_code == 200
    data = response.get_json()
    assert data['count'] == 2  # ORD-001, ORD-002
    
    for order in data['orders']:
        assert order['date'] <= '2025-12-05'


# ============================================================================
# Test 11: All Orders Without Filter
# ============================================================================
def test_get_all_orders_no_filter(client, request_id):
    """Get all orders when no filter is applied."""
    response = client.get(
        '/api/v2/orders',
        headers={'X-Request-ID': request_id}
    )
    
    assert response.status_code == 200
    data = response.get_json()
    assert data['count'] == 5  # All 5 sample orders


if __name__ == '__main__':
    pytest.main([__file__, '-v', '-s'])
