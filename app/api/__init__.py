"""KrishiPulse API (FastAPI): WhatsApp webhook, admin endpoints and thin read-only data endpoints.

Run from the repository root:  uvicorn api.main:app --port 8000
The forecasting and analytics code is reused from src/kp_core.py and app/kplib/; nothing is copied.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _p in (ROOT / "app", ROOT / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
