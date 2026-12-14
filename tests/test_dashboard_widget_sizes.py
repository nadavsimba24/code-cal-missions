"""כל ווידג׳ט בדשבורד בגודל משלו, ושינוי הגודל שלו לא נוגע באחרים.

"לאפשר שינוי גודל של ווידג׳ט ללא השפעה על אחרים" — monday's dashboard was the
picture. The grid stretched every card of a row to the tallest one's height
and a widget's only size was a quarter of the width; now it is twelve columns
and rows of 40px, each widget with its own width and height, dragged from its
corner or set with the arrows, saved onto that widget's entry in the layout.

The layout column is free JSON per widget id, so the server needs nothing
new; what is pinned is the screen's half, in
tests/frontend/dashboard_widget_sizes.mjs.
"""
import pathlib
import shutil
import subprocess

import pytest

HARNESS = pathlib.Path(__file__).resolve().parent / "frontend" / "dashboard_widget_sizes.mjs"


def test_each_widget_has_a_size_of_its_own():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
