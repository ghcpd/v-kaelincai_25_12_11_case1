OSWE Mini v2 - Appointment microservice (greenfield replacement)

Quickstart
1) Create environment and install deps (bash):
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
2) Initialize DB (optional):
   python -c "from src import app; app.init_db(); print('DB initialized')"
3) Run tests (one-click):
   ./run_all.sh  # runs pytest and collects artifacts

Files of interest:
- ARCHITECTURE.md : design and migration plan
- compare_report.md : comparison & rollout guidance

Design notes and migration guidance are in compare_report.md
