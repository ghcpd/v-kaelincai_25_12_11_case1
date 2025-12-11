# Appointment V2 Deliverable

This deliverable is the greenfield design, artifacts, tests, and scripts for a robust appointment scheduling microservice (v2). The following summarizes the important outputs.

**Project layout**
- `src/` - v2 microservice code (app_v2.py, schema.sql)
- `mocks/` - test-only calendar mock (calendar_mock.py)
- `tests/` - integration tests and post-change test
- `data/` - test data and expected outputs
- `logs/` - sample logs
- `results/` - test results and metrics
- `Shared/` - reusable helpers and scripts
- `requirements.txt` - Python dependencies
- `setup.sh` / `run_tests.sh` / `run_all.sh` - scripts
- `ARCHITECTURE.md` - analysis & design

**Quick start**
1. (Optional) install Python venv and dependencies:
   
   On Windows (PowerShell):
   
   ```powershell
   python -m venv .venv
   . .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

2. Run mock calendar & app (Unix-style):

```bash
python mocks/calendar_mock.py &
python src/app_v2.py
```

3. Run tests (integration):

```powershell
# run the automated integration tests
C:/BugBash/workSpace2/.venv/Scripts/python.exe -m pytest -q
```

**Outputs & Usage**
- `results/results_post.json` contains test counts (tests, failures, errors)
- `logs/log_post.txt` example logs
- `compare_report.md` describes rollout and metrics guidance

**Contact**: Senior architecture engineer

---

End of deliverable
