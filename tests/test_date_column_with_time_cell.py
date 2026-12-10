"""A date cell with a time shows the time and takes it; one without is unchanged.

A with_time date column stores "YYYY-MM-DDTHH:MM" and its rules fire at that
moment (pinned on the server in tests/test_date_column_with_time.py). The cell
has to offer the time beside the day and read it back as DD/MM/YYYY HH:MM —
and a day-only column, which is every date column that existed before, must
draw byte-for-byte the cell it drew before. Runs the real fdateVal,
fdateTimeVal, colWithTime and dateCellHTML out of index.html under node; the
harness names the failing case.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "date_with_time.mjs"


def test_a_date_cell_with_a_time_shows_it_and_one_without_is_unchanged():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
