"""The item row's ⋯ menu offers «העתק קישור לפריט» and «שכפל פריט».

The sub-item menu had both; the item's own menu had only "העבר" and "מחק".
The duplicate goes through the same POST /api/tasks/{id}/duplicate, whose
placement and permissions are pinned by
tests/test_a_sub_item_menu_duplicates_moves_and_inserts_below.py. What is
pinned here — the menu, who is offered what, and the copy being drawn under
the original — lives in tests/frontend/item_menu_copy_link_and_duplicate.mjs.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "item_menu_copy_link_and_duplicate.mjs"


def test_the_item_menu_copies_a_link_and_duplicates_in_place():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
