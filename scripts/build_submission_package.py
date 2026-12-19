"""Assemble the copy-ready Kaggle submission package under kaggle_submission/."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "kaggle_submission"

FILES = {
    "WRITEUP.md": "writeup.md",
    "DEMO_SCRIPT.md": "demo_script.md",
    "notebooks/01_modeling_and_validation.ipynb": "notebooks/01_modeling_and_validation.ipynb",
    "README.md": "repo_README.md",
}
MEDIA = [
    "cover.png",
    "kaggle_card_560x280.png",
    "01-discover.png",
    "01c-mission-modal.png",
    "02-studio-analysis.png",
    "03-studio-redflag.png",
    "04-community.png",
    "05-furkeep.png",
    "06-ops-top.png",
    "06b-ops-economics.png",
    "demo-pawpulse.mp4",
]


def main() -> int:
    PKG.mkdir(exist_ok=True)
    (PKG / "media").mkdir(exist_ok=True)
    for src, dst in FILES.items():
        target = PKG / dst
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / src, target)
    for name in MEDIA:
        src = ROOT / "media" / name
        if src.exists():
            shutil.copy2(src, PKG / "media" / name)
        else:
            print("missing media:", name)
    print("package ready ->", PKG)
    for p in sorted(PKG.rglob("*")):
        if p.is_file():
            print(f"  {p.relative_to(PKG)}  ({p.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
