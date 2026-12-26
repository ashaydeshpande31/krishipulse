"""KrishiPulse platform logic (P4-P10). Pure Python/pandas so it is unit-testable."""
import sys
from pathlib import Path

_APP = Path(__file__).resolve().parent.parent
for _p in (_APP, _APP.parent / "src"):  # app/kp_core.py (deployed) or ../src/kp_core.py (repo)
    if str(_p) not in sys.path:
        sys.path.append(str(_p))
