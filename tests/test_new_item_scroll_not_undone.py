"""פריט חדש מהכפתור בראש הלוח מקבל פוקוס גם כשאת באמצע רשימה ארוכה.

"אם אני באמצע הלוח ברשימה ארוכה ומוסיפה פריט, אין פוקוס לשורה הראשונה
בקבוצה לפריט החדש שנוצר."

The item was created at the top of the first group and focusNewItemTitle did
scroll to it — but renderView's restore loop re-applies the offset it took
before the render for up to twelve frames, and it carried the board straight
back down to where she had been. The title was open for typing off the screen.

The pin: a scroll a caller claims (_viewScrollClaim) is not undone by the
restore, the horizontal offset still is restored, and focusNewItemTitle makes
that claim. The harness runs the real loop out of index.html.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "new_item_scroll_not_undone.mjs"


def test_the_scroll_to_a_new_item_is_not_undone_by_the_restore():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
