"""תפריט עמודה — מסמן את העמודה שהוא פתוח עליה, ואינו צף מעל הלוח בגלילה.

Driven through tests/frontend/column_menu_marks_and_follows.mjs, which runs
the real followCellPop and closeCellPops against stand-in elements.
"""
import pathlib
import shutil
import subprocess

import pytest

HARNESS = (pathlib.Path(__file__).resolve().parent / "frontend"
           / "column_menu_marks_and_follows.mjs")


def test_the_column_menu_marks_its_column_and_follows_it():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
