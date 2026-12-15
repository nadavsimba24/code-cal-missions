"""A file dragged onto a files cell is uploaded into it.

The files column only took a file through its ➕ and the system file dialog,
so a document already on the desktop or in a mail had to be found a second
time in a folder picker. A drop on the cell now goes through the same upload
as the picker (uploadFilesToCell) — one cover, one write of the cell.

The behaviour is driven in tests/frontend/file_cell_drop.mjs: only drags that
carry files are taken, a cell the viewer may not edit refuses the drop, and a
file let go beside the cell on the board is swallowed rather than left to the
browser, which would navigate away from the board to the file.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_a_file_dropped_on_a_files_cell_is_uploaded_into_it():
    """Verified to fail: drop the canEditCol check from FileCellDrop.cell and
    the locked-cell cases go red."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    h = ROOT / "tests" / "frontend" / "file_cell_drop.mjs"
    r = subprocess.run([node, str(h)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
