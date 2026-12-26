"""Copy api/ into app/api/ so the Databricks App (which only deploys the app/ folder) can import it.

app/api/ is a generated copy: edit api/, then run this script and commit both. A test checks they match.
Usage:  python scripts/sync_api_to_app.py
"""
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC, DST = ROOT / "api", ROOT / "app" / "api"
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST, ignore=IGNORE)
print(f"copied {SRC} -> {DST}")
