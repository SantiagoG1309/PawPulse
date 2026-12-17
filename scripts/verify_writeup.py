"""Verify WRITEUP.md fits the hackathon limit (<= 1,500 words) and our 1,350-1,490 target."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
text = (ROOT / "WRITEUP.md").read_text(encoding="utf-8")

raw_words = len(text.split())
# Second, stricter view: strip markdown punctuation-only tokens (bullets, pipes, hashes).
clean = re.sub(r"^[#>\-\*\s]+", "", text, flags=re.M)
clean = clean.replace("**", "").replace("`", "")
stripped_words = len([w for w in clean.split() if re.search(r"[A-Za-z0-9]", w)])

LO, HI, KAGGLE_MAX = 1350, 1490, 1500
print(f"WRITEUP.md raw whitespace tokens : {raw_words}")
print(f"WRITEUP.md content words         : {stripped_words}")
print(f"Target range {LO}-{HI}; Kaggle hard limit <= {KAGGLE_MAX}")
ok = LO <= raw_words <= HI and LO <= stripped_words <= HI and raw_words <= KAGGLE_MAX
print("RESULT:", "OK" if ok else "OUT OF RANGE")
sys.exit(0 if ok else 1)
