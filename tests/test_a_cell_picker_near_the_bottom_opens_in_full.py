"""בחירת אנשים בשורה בתחתית המסך — חלון הבחירה נפתח במלואו ואינו נחתך.

The people, list and files cells opened their popover empty and filled it
afterwards, so its placement was measured on an empty box and a full list on
a bottom row hung off the screen. Driven through
tests/frontend/a_cell_picker_near_the_bottom_opens_in_full.mjs, which runs the
real placeCellPop against a stand-in popover.
"""
import pathlib
import shutil
import subprocess

import pytest

HARNESS = (pathlib.Path(__file__).resolve().parent / "frontend"
           / "a_cell_picker_near_the_bottom_opens_in_full.mjs")


def test_a_picker_on_a_bottom_row_opens_where_all_of_it_is_seen():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
