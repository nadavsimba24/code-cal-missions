"""A mirror follows the item it reads on another board, without a reload.

A mirror stores nothing — the server reads the linked item's field each time
the row is fetched. The live stream told the open board only about its own
items, so a change to the source item on the other board left the mirror on
its old value until she reloaded. The harness pins that Live.mirrorEcho turns
such an event into a refetch of exactly the rows whose mirror reads that item,
including my own edit made from the linked item's panel. Run out of index.html
under node.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "mirror_follows_the_other_board.mjs"


def test_a_mirror_shows_the_new_value_while_she_stays_on_the_board():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
