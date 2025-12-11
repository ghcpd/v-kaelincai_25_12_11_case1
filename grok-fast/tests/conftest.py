"""
Configuration for pytest.
"""
import sys
import os
import pytest

# Add the project root to the Python path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, project_root)

from src.app import app

@pytest.fixture
def client():
    """A test client for the app."""
    with app.test_client() as client:
        yield client