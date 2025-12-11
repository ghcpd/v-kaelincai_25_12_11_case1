"""
Greenfield Appointment Booking System
A robust replacement for the legacy date picker system.
"""
from flask import Flask, render_template, jsonify, request
from datetime import datetime, timedelta
import json
import uuid
import redis
import time
import logging
from functools import wraps

app = Flask(__name__)

# Redis for idempotency and state
redis_client = None
REDIS_AVAILABLE = False

def check_redis():
    global redis_client, REDIS_AVAILABLE
    if redis_client is None:
        try:
            redis_client = redis.Redis(host='localhost', port=6379, db=0)
            redis_client.ping()  # Test connection
            REDIS_AVAILABLE = True
            print("Redis connected successfully")
        except Exception as e:
            redis_client = None
            REDIS_AVAILABLE = False
            print(f"Redis not available, using in-memory storage: {e}")

# Check Redis on first use
check_redis()

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Sample appointment slots
APPOINTMENT_SLOTS = [
    {"id": "slot-001", "date": "2025-12-15", "time": "10:00", "available": True},
    {"id": "slot-002", "date": "2025-12-15", "time": "11:00", "available": True},
    {"id": "slot-003", "date": "2025-12-16", "time": "14:00", "available": True},
    {"id": "slot-004", "date": "2025-12-16", "time": "15:00", "available": True},
    {"id": "slot-005", "date": "2025-12-17", "time": "09:00", "available": True},
]

# In-memory fallback for Redis
memory_store = {}

def idempotency_key_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        idempotency_key = request.headers.get('Idempotency-Key')
        if not idempotency_key:
            return jsonify({"error": "Idempotency-Key header required"}), 400

        # Check if request already processed
        if REDIS_AVAILABLE:
            if redis_client.exists(f"processed:{idempotency_key}"):
                result = redis_client.get(f"result:{idempotency_key}")
                return jsonify(json.loads(result)), 200
        else:
            if f"processed:{idempotency_key}" in memory_store:
                result = memory_store[f"result:{idempotency_key}"]
                return jsonify(json.loads(result)), 200

        return f(idempotency_key, *args, **kwargs)
    return decorated_function

@app.route('/')
def index():
    """Render the appointment booking page."""
    return render_template('index.html')

@app.route('/api/slots', methods=['GET'])
def get_slots():
    """
    Get available appointment slots, optionally filtered by date.
    Query params: date (YYYY-MM-DD format)
    """
    date_filter = request.args.get('date')
    filtered_slots = APPOINTMENT_SLOTS.copy()

    if date_filter:
        filtered_slots = [slot for slot in filtered_slots if slot['date'] == date_filter]

    return jsonify({
        "slots": [slot for slot in filtered_slots if slot['available']],
        "count": len([slot for slot in filtered_slots if slot['available']])
    })

@app.route('/api/book', methods=['POST'])
@idempotency_key_required
def book_appointment(idempotency_key):
    """
    Book an appointment slot.
    Request body: {"slot_id": "slot-001", "customer_name": "John Doe"}
    """
    data = request.get_json()
    slot_id = data.get('slot_id')
    customer_name = data.get('customer_name')

    if not slot_id or not customer_name:
        return jsonify({"error": "slot_id and customer_name required"}), 400

    # Find slot
    slot = next((s for s in APPOINTMENT_SLOTS if s['id'] == slot_id), None)
    if not slot or not slot['available']:
        return jsonify({"error": "Slot not available"}), 409

    # Simulate processing delay and potential failure
    time.sleep(0.1)

    # Mark as booked
    slot['available'] = False
    slot['customer'] = customer_name
    slot['booking_time'] = datetime.now().isoformat()

    # Store result for idempotency
    result = {
        "appointment_id": str(uuid.uuid4()),
        "slot": slot,
        "status": "confirmed"
    }
    if REDIS_AVAILABLE:
        redis_client.setex(f"processed:{idempotency_key}", 3600, "1")
        redis_client.setex(f"result:{idempotency_key}", 3600, json.dumps(result))
    else:
        memory_store[f"processed:{idempotency_key}"] = "1"
        memory_store[f"result:{idempotency_key}"] = json.dumps(result)

    logger.info(f"Appointment booked: {result}")
    return jsonify(result), 201

@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint."""
    return jsonify({"status": "ok"})

if __name__ == '__main__':
    app.run(debug=True, port=5001)