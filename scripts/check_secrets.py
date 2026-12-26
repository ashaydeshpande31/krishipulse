"""Scan the repo for accidentally committed secrets. Exit code 1 if anything suspicious is found.

Usage: python scripts/check_secrets.py [root]
"""
import re
import sys
from pathlib import Path

PATTERNS = {
    "Databricks token": re.compile(r"\bdapi[0-9a-f]{32}\b"),
    "AWS access key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "GitHub token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    "Private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    "Bearer token": re.compile(r"Bearer\s+[A-Za-z0-9\-_.=]{24,}"),
    "Hard-coded secret": re.compile(r"""(?i)\b(?:password|passwd|secret|api[_-]?key|access[_-]?token)\b\s*[:=]\s*['"][^'"\s]{8,}['"]"""),
}
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules", ".venv", ".krishipulse"}
SKIP_FILES = {"check_secrets.py", "test_security.py"}  # contain the patterns themselves
SKIP_SUFFIX = {".png", ".jpg", ".jpeg", ".gif", ".zip", ".pyc", ".parquet"}


def scan(root: Path):
    findings = []
    for p in root.rglob("*"):
        if not p.is_file() or p.name in SKIP_FILES or p.suffix.lower() in SKIP_SUFFIX:
            continue
        if any(part in SKIP_DIRS for part in p.relative_to(root).parts):
            continue
        if p.stat().st_size > 2_000_000:
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for name, rx in PATTERNS.items():
            for m in rx.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                findings.append((str(p.relative_to(root)), line, name))
    if (root / ".env").exists():
        findings.append((".env", 0, "A .env file exists in the repo folder: make sure it is in .gitignore"))
    return findings


if __name__ == "__main__":
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    found = scan(root)
    gi = root / ".gitignore"
    if gi.exists() and ".env" not in gi.read_text(encoding="utf-8"):
        found.append((".gitignore", 0, ".env is not listed in .gitignore"))
    for f, line, what in found:
        print(f"{f}:{line}: {what}")
    print(f"{len(found)} potential secret issue(s) found." if found else "No secrets found.")
    sys.exit(1 if found else 0)
