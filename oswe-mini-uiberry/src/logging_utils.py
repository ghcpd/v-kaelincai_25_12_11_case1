"""Structured logging helpers for the mini replacement runtime.

Logs JSON-lines to both stdout and a rotating file (lightweight). Masks
sensitive fields when present.
"""
import json
import logging
import threading
from datetime import datetime
from pathlib import Path

LOG_PATH = Path(__file__).resolve().parents[1] / "logs" / "log_post.txt"
LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

_lock = threading.Lock()

logger = logging.getLogger("oswe_mini");
logger.setLevel(logging.INFO)
if not logger.handlers:
    h = logging.StreamHandler()
    h.setLevel(logging.INFO)
    logger.addHandler(h)


def _mask_sensitive(d: dict) -> dict:
    masked = {}
    sensitive_keys = {"ssn", "password", "card_number", "cvv"}
    for k, v in d.items():
        if k.lower() in sensitive_keys:
            masked[k] = "****"
        else:
            masked[k] = v
    return masked


def log_event(event: dict):
    """Write a structured JSON line to stdout and a log file.

    The function will ensure the event includes a timestamp.
    """
    ev = dict(event)
    if "timestamp" not in ev:
        ev["timestamp"] = datetime.utcnow().isoformat() + "Z"

    # Mask sensitive keys at top-level
    ev = _mask_sensitive(ev)

    line = json.dumps(ev, ensure_ascii=False)

    with _lock:
        # stdout
        logger.info(line)
        # append to file
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")

