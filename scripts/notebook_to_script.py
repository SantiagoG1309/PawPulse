"""Export the executed notebook to a plain Python twin (notebooks/*.py)."""

from __future__ import annotations

import sys
from pathlib import Path

import nbformat

nb_path = Path(sys.argv[1])
nb = nbformat.read(nb_path, as_version=4)
lines: list[str] = [
    '"""Auto-generated twin of 01_modeling_and_validation.ipynb.',
    "",
    "Run from the repository root:  python notebooks/01_modeling_and_validation.py",
    "The .ipynb is the canonical Kaggle notebook (with saved outputs and charts).",
    '"""',
    "",
    "import matplotlib",
    "",
    'matplotlib.use("Agg")',
    "",
]
for i, cell in enumerate(nb.cells):
    src = cell.source.rstrip()
    if cell.cell_type == "markdown":
        for ln in src.splitlines():
            lines.append(f"# {ln}" if ln.strip() else "#")
    elif cell.cell_type == "code":
        lines.append(f"# %% [cell {i}]")
        lines.append(src)
    lines.append("")
out = nb_path.with_suffix(".py")
out.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("wrote", out)
