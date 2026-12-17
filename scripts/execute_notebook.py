"""Execute a notebook in place, printing the failing cell source on error."""

from __future__ import annotations

import sys
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from nbclient.exceptions import CellExecutionError

path = Path(sys.argv[1])
nb = nbformat.read(path, as_version=4)
client = NotebookClient(nb, timeout=900, kernel_name="python3", allow_errors=False)
try:
    client.execute()
except CellExecutionError as exc:
    msg = str(exc)
    # the cell source is included in the exception text
    print("NOTEBOOK FAILED:\n", msg[-2500:].encode("ascii", "replace").decode("ascii"))
    raise SystemExit(1)
nbformat.write(nb, path)
print("executed OK:", path)
