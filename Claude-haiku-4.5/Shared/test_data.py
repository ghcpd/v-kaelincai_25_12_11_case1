"""
Shared test data for v1 and v2 comparison.
Contains 5 canonical orders + edge cases.
"""
import json

TEST_DATA = {
    "canonical_orders": [
        {
            "id": "ORD-001",
            "date": "2025-12-01",
            "customer": "John Doe",
            "amount": 150.00,
            "status": "completed"
        },
        {
            "id": "ORD-002",
            "date": "2025-12-05",
            "customer": "Jane Smith",
            "amount": 299.99,
            "status": "pending"
        },
        {
            "id": "ORD-003",
            "date": "2025-12-08",
            "customer": "Bob Johnson",
            "amount": 75.50,
            "status": "completed"
        },
        {
            "id": "ORD-004",
            "date": "2025-12-10",
            "customer": "Alice Brown",
            "amount": 425.00,
            "status": "shipped"
        },
        {
            "id": "ORD-005",
            "date": "2025-12-11",
            "customer": "Charlie Wilson",
            "amount": 189.99,
            "status": "completed"
        }
    ],
    "test_scenarios": [
        {
            "name": "filter_valid_range_5_to_10",
            "start_date": "2025-12-05",
            "end_date": "2025-12-10",
            "expected_count": 3,
            "expected_ids": ["ORD-002", "ORD-003", "ORD-004"]
        },
        {
            "name": "filter_start_date_only",
            "start_date": "2025-12-08",
            "end_date": None,
            "expected_count": 3,
            "expected_ids": ["ORD-003", "ORD-004", "ORD-005"]
        },
        {
            "name": "filter_end_date_only",
            "start_date": None,
            "end_date": "2025-12-05",
            "expected_count": 2,
            "expected_ids": ["ORD-001", "ORD-002"]
        },
        {
            "name": "filter_single_day",
            "start_date": "2025-12-05",
            "end_date": "2025-12-05",
            "expected_count": 1,
            "expected_ids": ["ORD-002"]
        },
        {
            "name": "filter_no_results",
            "start_date": "2025-12-20",
            "end_date": "2025-12-25",
            "expected_count": 0,
            "expected_ids": []
        },
        {
            "name": "filter_all_orders",
            "start_date": None,
            "end_date": None,
            "expected_count": 5,
            "expected_ids": ["ORD-001", "ORD-002", "ORD-003", "ORD-004", "ORD-005"]
        }
    ]
}

if __name__ == "__main__":
    print(json.dumps(TEST_DATA, indent=2))
