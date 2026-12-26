"""Farmer profile (P8): minimal, validated, no account needed.

Stored only (a) in the user's session, (b) optionally in a local JSON file when KP_PROFILE_DIR is set,
(c) as a JSON file the user can download/upload. There is no public API for profiles.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
from pathlib import Path

LANGUAGES = ["English", "मराठी"]
DISTRICTS = ["Akola", "Amravati", "Bhandara", "Buldhana", "Chandrapur", "Gadchiroli", "Gondia",
             "Nagpur", "Wardha", "Washim", "Yavatmal"]
MAX_QTY = 100000


def _clean_text(s, maxlen):
    s = re.sub(r"[\x00-\x1f<>]", "", str(s or "")).strip()
    return s[:maxlen]


def default_profile() -> dict:
    return {"name": "", "district": "Amravati", "village": "", "language": "English",
            "crops": [], "mandis": [], "default_quantity": 10.0}


def validate_profile(data: dict, known_crops, known_mandis) -> tuple[dict, list]:
    """Return (clean_profile, errors). Unknown keys are dropped (data minimisation)."""
    errors, p = [], default_profile()
    p["name"] = _clean_text(data.get("name"), 60)
    p["village"] = _clean_text(data.get("village"), 60)
    d = data.get("district", p["district"])
    if d in DISTRICTS:
        p["district"] = d
    else:
        errors.append("district")
    lang = data.get("language", "English")
    if lang in LANGUAGES:
        p["language"] = lang
    else:
        errors.append("language")
    crops = data.get("crops", []) or []
    mandis = data.get("mandis", []) or []
    if not isinstance(crops, (list, tuple)) or any(c not in known_crops for c in crops):
        errors.append("crops")
    else:
        p["crops"] = list(dict.fromkeys(crops))
    if not isinstance(mandis, (list, tuple)) or any(m not in known_mandis for m in mandis):
        errors.append("mandis")
    else:
        p["mandis"] = list(dict.fromkeys(mandis))
    try:
        q = float(data.get("default_quantity", p["default_quantity"]))
        if not (0 < q <= MAX_QTY) or q != q:
            raise ValueError
        p["default_quantity"] = q
    except (TypeError, ValueError):
        errors.append("default_quantity")
    return p, errors


class ProfileStore:
    """Optional local persistence: one small JSON file per anonymous profile id (mode 600)."""

    def __init__(self, base_dir):
        self.dir = Path(base_dir)

    @staticmethod
    def new_id() -> str:
        return uuid.uuid4().hex

    def _path(self, pid: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{32}", pid or ""):
            raise ValueError("invalid profile id")
        return self.dir / f"{pid}.json"

    def save(self, pid: str, profile: dict):
        path = self._path(pid)
        self.dir.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.dir, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(profile, f, ensure_ascii=False)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)  # atomic

    def load(self, pid: str):
        path = self._path(pid)
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def delete(self, pid: str) -> bool:
        path = self._path(pid)
        if path.exists():
            path.unlink()
            return True
        return False


def import_profile(text: str, known_crops, known_mandis) -> tuple[dict | None, list]:
    try:
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError
    except ValueError:
        return None, ["file"]
    return validate_profile(data, known_crops, known_mandis)
