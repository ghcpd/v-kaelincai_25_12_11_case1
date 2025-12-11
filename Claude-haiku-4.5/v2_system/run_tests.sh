#!/bin/bash
# Run all tests and collect results

echo "====================================="
echo "v2 System - Integration Test Suite"
echo "====================================="
echo ""

# Activate virtual environment if needed
if [ ! -d "venv" ]; then
    echo "Virtual environment not found. Run setup.sh first."
    exit 1
fi

source venv/Scripts/activate

echo "Running pytest..."
pytest tests/test_v2_integration.py -v --tb=short 2>&1 | tee logs/test_run.log

echo ""
echo "====================================="
echo "Test run complete!"
echo "Results saved to: logs/test_run.log"
echo "====================================="
