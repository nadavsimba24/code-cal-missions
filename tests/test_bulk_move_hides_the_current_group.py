"""The selection bar's "העברה → קבוצה" does not offer the group the ticked
items are already in — unless some of them are elsewhere, in which case it is
still a destination for those. Pinned by
tests/frontend/bulk_move_hides_the_current_group.mjs.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "bulk_move_hides_the_current_group.mjs"


def test_the_move_menu_leaves_out_the_group_the_items_are_in():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
