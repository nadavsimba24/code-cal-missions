"""The status editors offer each colour once, and stay on the row just added.

Two statuses in one colour read as one status on the board — the pill is
recognised by its colour long before its word is read — so the colour grid of
the column-status, board-status and priority editors disables every colour
another row already wears, and a new row is given a colour nobody wears.

"הוסף סטטוס" used to redraw the modal and throw the list back to its top,
leaving the row just added out of sight at the bottom of a long column. The
redraw now keeps the scroll and lands the cursor in the new row's name.

Both are client behaviour, pinned by tests/frontend/status_editor_colours_and_scroll.mjs.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "status_editor_colours_and_scroll.mjs"


def test_a_colour_in_use_is_not_offered_and_adding_keeps_the_place():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
