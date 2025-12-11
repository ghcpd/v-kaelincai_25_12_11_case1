#!/bin/bash
# Run all tests for the Greenfield Appointment Booking System

echo "Running integration tests..."
pytest tests/ -v --tb=short

echo "Generating test report..."
pytest tests/ --json-report --json-report-file=results/results_post.json

echo "Tests completed."