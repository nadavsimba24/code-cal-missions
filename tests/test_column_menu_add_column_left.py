"""«הוסף עמודה משמאל» — a column's ⋯ menu adds a new column right beside it.

Until now a new column could only be born at the far end of the table, from
the header "+", and then dragged back. The column menu now offers a flyout of
the common types and a way into the full picker, and the column created is
placed directly after the one whose menu was open (to its left, in a table
that reads right to left).

There is no new route: the column is created through the board PATCH as
before, and placed through the same col_order a header drag saves. The menu,
who is offered it, and where the column lands are pinned by
tests/frontend/column_menu_add_column_left.mjs.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "column_menu_add_column_left.mjs"


def test_a_column_added_from_a_column_menu_lands_beside_it():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
