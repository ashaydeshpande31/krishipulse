"""Insert or replace the KrishiPulse features block in README.md.

Safe to run many times. Only the text between the two marker lines is replaced;
everything else in README.md (yours or Bob's) is left alone.
Usage:  python scripts/update_readme.py
"""
from pathlib import Path
import sys

START = "<!-- KP-FEATURES:START -->"
END = "<!-- KP-FEATURES:END -->"
root = Path(__file__).resolve().parent.parent
readme = root / "README.md"
block_file = root / "docs" / "README_FEATURES.md"

if not block_file.exists():
    sys.exit("docs/README_FEATURES.md not found")
block = f"{START}\n{block_file.read_text(encoding='utf-8').strip()}\n{END}\n"
text = readme.read_text(encoding="utf-8") if readme.exists() else "# KrishiPulse\n\n"

if START in text and END in text:
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    new = head + block + tail.lstrip("\n")
else:
    new = text.rstrip() + "\n\n" + block
readme.write_text(new, encoding="utf-8")
print("README.md updated")
