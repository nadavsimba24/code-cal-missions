"""The advanced filter on a list column: its values sorted, and searchable.

Asked for on 2026-12-20: the values of a "רשימה" column in alphabetical order
(numbers in their running order), and a search box over them that matches any
part of a value. A status column keeps its own order — it is a sequence the
board draws, not a list to look things up in.

The harness runs the real advChoices and Adv.pick / Adv.findIn under node.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "filter_list_values_sorted_and_searchable.mjs"


def test_a_list_columns_filter_values_are_sorted_and_searchable():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
