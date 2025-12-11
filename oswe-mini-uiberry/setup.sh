#!/usr/bin/env bash
# Setup script: create venv and install requirements (optional)
set -euo pipefail
python -m venv .venv || true
. .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
echo "Setup complete. Activate with: source .venv/bin/activate"
