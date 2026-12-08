"""The mapping dialog's half of carrying a connect column across boards.

The server half is tests/test_a_mapping_carries_the_customer_link.py. This is
the screen: «הפריט שייווצר» offers a connect column only against a connect
column of the target board linking to the same board, so the pair a person can
pick is the pair the server will accept. Run out of index.html under node.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "map_fits_connect.mjs"


def test_the_dialog_pairs_connect_columns_only_through_a_shared_board():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
