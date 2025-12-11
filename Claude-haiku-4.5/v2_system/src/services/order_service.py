"""
Order Service: Business logic for order filtering.
"""
from datetime import datetime
from typing import List, Dict, Any, Optional


class Order:
    """Order domain model."""
    
    def __init__(self, id: str, date: str, customer: str, amount: float, status: str):
        self.id = id
        self.date = date
        self.customer = customer
        self.amount = amount
        self.status = status
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "date": self.date,
            "customer": self.customer,
            "amount": self.amount,
            "status": self.status
        }


class OrderService:
    """Service for order operations."""
    
    def __init__(self):
        """Initialize with sample orders (same as v1)."""
        self.orders = [
            Order("ORD-001", "2025-12-01", "John Doe", 150.00, "completed"),
            Order("ORD-002", "2025-12-05", "Jane Smith", 299.99, "pending"),
            Order("ORD-003", "2025-12-08", "Bob Johnson", 75.50, "completed"),
            Order("ORD-004", "2025-12-10", "Alice Brown", 425.00, "shipped"),
            Order("ORD-005", "2025-12-11", "Charlie Wilson", 189.99, "completed"),
        ]
    
    def get_all(self) -> List[Dict[str, Any]]:
        """Get all orders."""
        return [o.to_dict() for o in self.orders]
    
    def filter(self, start_date: Optional[str], end_date: Optional[str]) -> List[Dict[str, Any]]:
        """
        Filter orders by date range.
        
        Args:
            start_date: YYYY-MM-DD (inclusive) or None
            end_date: YYYY-MM-DD (inclusive) or None
        
        Returns:
            List of filtered orders
        """
        filtered = self.orders.copy()
        
        if start_date:
            start = datetime.strptime(start_date, '%Y-%m-%d')
            filtered = [
                o for o in filtered
                if datetime.strptime(o.date, '%Y-%m-%d') >= start
            ]
        
        if end_date:
            end = datetime.strptime(end_date, '%Y-%m-%d')
            filtered = [
                o for o in filtered
                if datetime.strptime(o.date, '%Y-%m-%d') <= end
            ]
        
        return [o.to_dict() for o in filtered]
    
    def get_by_id(self, order_id: str) -> Optional[Dict[str, Any]]:
        """Get order by ID."""
        for order in self.orders:
            if order.id == order_id:
                return order.to_dict()
        return None
