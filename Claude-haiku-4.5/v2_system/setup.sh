#!/bin/bash
# Setup script for v2 system

echo "====================================="
echo "v2 System Setup"
echo "====================================="

# Create virtual environment
echo "Creating virtual environment..."
python -m venv venv

# Activate virtual environment
echo "Activating virtual environment..."
source venv/Scripts/activate

# Install dependencies
echo "Installing dependencies..."
pip install -r requirements.txt

# Create necessary directories
echo "Creating directories..."
mkdir -p logs
mkdir -p results

echo ""
echo "====================================="
echo "Setup Complete!"
echo "====================================="
echo ""
echo "To run the application:"
echo "  source venv/Scripts/activate"
echo "  python src/app.py"
echo ""
echo "To run tests:"
echo "  source venv/Scripts/activate"
echo "  pytest tests/ -v"
echo ""
