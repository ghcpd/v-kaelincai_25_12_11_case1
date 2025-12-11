/*
 * v2 Frontend JavaScript with resilience improvements:
 *   - Request ID generation (UUID)
 *   - Exponential backoff retry (1s, 2s, 4s)
 *   - Timeout handling (10s absolute)
 *   - Structured logging
 */

// UUID v4 generator
function generateUUID() {
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function(c) {
        const r = Math.random() * 16 | 0;
        const v = c === 'x' ? r : (r & 0x3 | 0x8);
        return v.toString(16);
    });
}

// Structured logging utility
class StructuredLogger {
    constructor(requestId) {
        this.requestId = requestId;
    }

    log(eventType, severity, data = {}) {
        const logEntry = {
            timestamp: new Date().toISOString(),
            request_id: this.requestId,
            event_type: eventType,
            severity: severity,
            data: data
        };
        console.log(JSON.stringify(logEntry));
    }

    info(eventType, data) { this.log(eventType, 'INFO', data); }
    warn(eventType, data) { this.log(eventType, 'WARN', data); }
    error(eventType, data) { this.log(eventType, 'ERROR', data); }
}

// Sleep utility
function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

// Fetch with timeout
function fetchWithTimeout(url, options = {}, timeoutMs = 10000) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), timeoutMs);

    return fetch(url, {
        ...options,
        signal: controller.signal
    })
    .finally(() => clearTimeout(timeout));
}

// Main page initialization
document.addEventListener('DOMContentLoaded', function() {
    const startDateInput = document.getElementById('start-date');
    const endDateInput = document.getElementById('end-date');
    const filterBtn = document.getElementById('filter-btn');
    const clearBtn = document.getElementById('clear-btn');
    const ordersContainer = document.getElementById('orders-container');
    const orderCountSpan = document.getElementById('order-count');
    const statusMessage = document.getElementById('filter-status');

    // Load all orders on page load
    loadOrders();

    // Event listeners
    filterBtn.addEventListener('click', applyFilter);
    clearBtn.addEventListener('click', clearFilters);

    function generateRequestId() {
        return generateUUID();
    }

    function fetchOrdersWithRetry(startDate = null, endDate = null, maxRetries = 3) {
        const requestId = generateRequestId();
        const logger = new StructuredLogger(requestId);

        logger.info('fetch_orders_start', {
            start_date: startDate,
            end_date: endDate,
            max_retries: maxRetries
        });

        return retryWithBackoff(
            () => fetchOrdersAPI(startDate, endDate, requestId),
            maxRetries,
            requestId,
            logger
        );
    }

    function retryWithBackoff(fetchFunc, maxRetries, requestId, logger) {
        return new Promise((resolve, reject) => {
            let attempt = 0;

            function attempt_fetch() {
                attempt++;
                logger.info('fetch_attempt', { attempt, max_retries: maxRetries });

                fetchFunc()
                    .then(response => {
                        logger.info('fetch_success', {
                            status_code: response.status,
                            attempt: attempt
                        });
                        resolve(response);
                    })
                    .catch(error => {
                        if (attempt < maxRetries) {
                            const delay = Math.pow(2, attempt - 1) * 1000;  // 1s, 2s, 4s
                            logger.warn('fetch_retry', {
                                attempt: attempt,
                                delay_ms: delay,
                                error: error.message
                            });
                            setTimeout(attempt_fetch, delay);
                        } else {
                            logger.error('fetch_failed_all_retries', {
                                attempts: maxRetries,
                                error: error.message
                            });
                            reject(error);
                        }
                    });
            }

            attempt_fetch();
        });
    }

    function fetchOrdersAPI(startDate, endDate, requestId) {
        let url = '/api/v2/orders';
        const params = new URLSearchParams();

        if (startDate) params.append('start_date', startDate);
        if (endDate) params.append('end_date', endDate);

        if (params.toString()) {
            url += '?' + params.toString();
        }

        return fetchWithTimeout(url, {
            method: 'GET',
            headers: {
                'X-Request-ID': requestId,
                'Content-Type': 'application/json'
            }
        }, 10000);  // 10s timeout
    }

    function loadOrders(startDate = null, endDate = null) {
        statusMessage.classList.remove('show', 'success', 'error');
        ordersContainer.innerHTML = '<p class="loading">Loading orders...</p>';

        fetchOrdersWithRetry(startDate, endDate)
            .then(response => {
                if (!response.ok) {
                    throw new Error(`HTTP ${response.status}`);
                }
                return response.json();
            })
            .then(data => {
                if (data.error) {
                    showStatus('Error: ' + data.error, 'error');
                    ordersContainer.innerHTML = '';
                    return;
                }

                displayOrders(data.orders);
                orderCountSpan.textContent = data.count;

                if (startDate || endDate) {
                    showStatus(`Found ${data.count} order(s) matching your criteria`, 'success');
                }

                if (data.cached) {
                    showStatus(`(cached result)`, 'info');
                }
            })
            .catch(error => {
                console.error('Error loading orders:', error);
                let errorMsg = 'Failed to load orders';
                if (error.name === 'AbortError') {
                    errorMsg = 'Request timeout - server is not responding';
                }
                showStatus(errorMsg, 'error');
                ordersContainer.innerHTML = '';
            });
    }

    function displayOrders(orders) {
        if (orders.length === 0) {
            ordersContainer.innerHTML = '<p class="loading">No orders found</p>';
            return;
        }

        ordersContainer.innerHTML = orders.map(order => `
            <div class="order-card">
                <div class="order-id">${escapeHtml(order.id)}</div>
                <div class="order-detail">
                    <label>Date:</label>
                    <span>${escapeHtml(order.date)}</span>
                </div>
                <div class="order-detail">
                    <label>Customer:</label>
                    <span>${escapeHtml(order.customer)}</span>
                </div>
                <div class="order-detail">
                    <label>Amount:</label>
                    <span>$${parseFloat(order.amount).toFixed(2)}</span>
                </div>
                <span class="order-status ${order.status}">${escapeHtml(order.status)}</span>
            </div>
        `).join('');
    }

    function showStatus(message, type) {
        statusMessage.textContent = message;
        statusMessage.classList.add('show', type);
        setTimeout(() => {
            statusMessage.classList.remove('show', type);
        }, 5000);
    }

    function applyFilter() {
        const startDate = startDateInput.value;
        const endDate = endDateInput.value;

        if (!startDate && !endDate) {
            showStatus('Please select at least one date', 'error');
            return;
        }

        if (startDate && endDate && startDate > endDate) {
            showStatus('Start date must be before end date', 'error');
            return;
        }

        loadOrders(startDate || null, endDate || null);
    }

    function clearFilters() {
        startDateInput.value = '';
        endDateInput.value = '';
        loadOrders();
    }
});

// HTML escaping utility
function escapeHtml(text) {
    const map = {
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#039;'
    };
    return text.replace(/[&<>"']/g, m => map[m]);
}
