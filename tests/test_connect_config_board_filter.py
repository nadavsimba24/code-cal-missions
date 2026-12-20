"""A new connect column can filter its board list by name.

"המרה לעמודת קישור ללוח" — turning an existing column into a link — has long
had a "סנן לוחות לפי שם…" box over its board list. The dialog that ADDS a
connect column ("עמודת קישור בין לוחות") did not, so on a workspace of dozens
of boards the board had to be found by scrolling a short box. It now has the
same box, on the same terms: shown past six boards, filtering by hiding rows
so the caret and the ticks already made survive typing.

The harness runs the real openConnectConfig and ccFilterBoards under node.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "connect_config_board_filter.mjs"


def test_the_connect_column_dialog_filters_its_boards_by_name():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
