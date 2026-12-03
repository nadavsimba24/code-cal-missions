"""תפריט ה־⋯ של קבוצה — עריכה, שכפול (עם או בלי עדכונים) ומחיקה.

The ⋯ on a group header used to open the edit modal directly. It now opens
groupMenu, whose «שכפול קבוצה» flyout — offered to the board's admin only —
copies the group with or without its updates (POST /api/groups/{id}/duplicate,
pinned server-side in test_a_group_is_duplicated_whole.py).

Driven through tests/frontend/group_menu_duplicates_a_group.mjs, which runs the
real groupMenu and duplicateGroup against stubs: who is offered the copy, what
body each option sends, that a second click while one copy runs sends nothing,
and that a failure toasts the server's words without refreshing the board.
"""
import pathlib
import shutil
import subprocess

import pytest

HARNESS = (pathlib.Path(__file__).resolve().parent / "frontend"
           / "group_menu_duplicates_a_group.mjs")


def test_the_group_menu_offers_and_sends_a_duplicate():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
