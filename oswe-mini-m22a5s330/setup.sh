#!/usr/bin/env bash
set -e
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -c "from src import app; app.init_db(); print('DB initialized')"
