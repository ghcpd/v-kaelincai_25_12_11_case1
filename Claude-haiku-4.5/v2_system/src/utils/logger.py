"""
Structured logging utilities.
"""
from flask import Flask
import logging
import json
from datetime import datetime


def setup_structured_logging(app: Flask):
    """Configure structured logging for the application."""
    
    # Remove default Flask logger
    app.logger.handlers = []
    app.logger.setLevel(logging.INFO)
    
    return app
