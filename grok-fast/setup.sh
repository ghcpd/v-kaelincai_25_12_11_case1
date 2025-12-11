#!/bin/bash
# Setup script for Greenfield Appointment Booking System

echo "Setting up Python virtual environment..."
python -m venv venv
source venv/Scripts/activate

echo "Installing dependencies..."
pip install -r requirements.txt

echo "Starting Redis (assuming it's installed)..."
redis-server --daemonize yes

echo "Setup complete. Run 'python src/app.py' to start the application."