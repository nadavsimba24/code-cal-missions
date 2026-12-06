"""Ctrl+A selects every item on the board, and Ctrl+G folds or unfolds its groups.

Both are taken from the browser only on the board's table view, outside any
field and with no dialog open — anywhere else Ctrl+A has to keep selecting
text, or every input in the product loses it. The harness runs the real
BoardKeys from index.html against a stand-in DOM.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "board_shortcuts_select_and_fold.mjs"


def test_ctrl_a_selects_the_board_and_ctrl_g_folds_its_groups():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
