"""The board log's "בטל" works once, in place — no reload, no jump — and no
value is printed raw ("review", "null"). Pinned by
tests/frontend/board_log_undo_once_in_place.mjs; the server's half (a second
undo refused, the line marked undone) by tests/test_a_change_is_undone_once.py.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "board_log_undo_once_in_place.mjs"


def test_the_board_log_undoes_once_in_place_and_prints_nothing_raw():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
