"""The fixed moment of an `at_datetime` rule is picked as a day and a time, and
reads 15/12/2026 14:00.

The rule's `t_at` is a wall clock in the board's zone (pinned on the server in
tests/test_automation_at_datetime.py). Its blank in the builder must be a
datetime-local box that refuses a moment already gone and says that the
board's zone decides; once picked, the chip and the rule's sentence must show
the moment the way every other one on the board is shown, not as the raw
YYYY-MM-DDTHH:MM the server stores. Runs the real fdateTimeVal and the
Automations picker methods out of index.html under node; the harness names the
failing case.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "automation_at_datetime.mjs"


def test_a_fixed_moment_is_picked_as_a_day_and_a_time_and_reads_the_board_s_way():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
