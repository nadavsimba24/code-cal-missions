"""כניסה ללוח נפתחת בתצוגה שבה המשתמש עזב אותו — ועם הקבוצות שצמצם בה.

The folds in a saved view were kept, but every entry to the board landed on
the main table, which opens expanded, so they looked lost. Driven through
tests/frontend/a_board_reopens_on_the_view_it_was_left_on.mjs, which runs the
real Views.landOnLast and Views.rememberLast against stand-ins.
"""
import pathlib
import shutil
import subprocess

import pytest

HARNESS = (pathlib.Path(__file__).resolve().parent / "frontend"
           / "a_board_reopens_on_the_view_it_was_left_on.mjs")


def test_a_board_entered_from_outside_opens_on_the_view_it_was_left_on():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
