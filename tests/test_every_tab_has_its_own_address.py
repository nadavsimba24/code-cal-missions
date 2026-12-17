"""לכל תצוגה בלוח נתיב משלה — גם לדשבורד שבלשונית.

A saved view and a form already had #/board/B/view/V; a dashboard tab wrote
no address at all, so it could not be linked to and a refresh or Back landed
on the main table. Driven through tests/frontend/every_tab_has_its_own_address.mjs,
which runs the real Router.set against stand-in Views and Dash.
"""
import pathlib
import shutil
import subprocess

import pytest

HARNESS = (pathlib.Path(__file__).resolve().parent / "frontend"
           / "every_tab_has_its_own_address.mjs")


def test_every_tab_on_a_board_has_an_address_of_its_own():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
