"""
Input validators for v2 API.
Strict validation with detailed error messages.
"""
from typing import List, Dict, Optional
from datetime import datetime
import re


class DateValidator:
    """Validates date inputs with strict schema."""
    
    DATE_FORMAT = r'^\d{4}-\d{2}-\d{2}$'  # YYYY-MM-DD
    
    def validate(self, start_date: Optional[str], end_date: Optional[str]) -> List[str]:
        """
        Validate date parameters.
        
        Args:
            start_date: YYYY-MM-DD or None
            end_date: YYYY-MM-DD or None
        
        Returns:
            List of error messages (empty if valid)
        """
        errors = []
        
        # Validate start_date format and value
        if start_date:
            if not re.match(self.DATE_FORMAT, start_date):
                errors.append(f"start_date must be in YYYY-MM-DD format, got: {start_date}")
            else:
                try:
                    datetime.strptime(start_date, '%Y-%m-%d')
                except ValueError as e:
                    errors.append(f"Invalid start_date: {str(e)}")
        
        # Validate end_date format and value
        if end_date:
            if not re.match(self.DATE_FORMAT, end_date):
                errors.append(f"end_date must be in YYYY-MM-DD format, got: {end_date}")
            else:
                try:
                    datetime.strptime(end_date, '%Y-%m-%d')
                except ValueError as e:
                    errors.append(f"Invalid end_date: {str(e)}")
        
        # Validate range logic
        if start_date and end_date and not errors:
            try:
                start = datetime.strptime(start_date, '%Y-%m-%d')
                end = datetime.strptime(end_date, '%Y-%m-%d')
                if start > end:
                    errors.append(f"start_date must be <= end_date")
            except:
                pass
        
        return errors
