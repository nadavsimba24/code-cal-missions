"""A connect question's list opens only when it is asked for.

"שתפתח רשימה לבחירת ערך רק אם לוחצים על השדה או מתחילים להזין ערך לטובת
חיפוש" — the linked board's items stood open under the question, a customer
board of hundreds of names in the middle of the form. The list is now drawn
shut and opens on a click, a focus, typing or ↓; it shuts on Esc, on leaving
the question and on a single choice, and what was chosen stays visible as a
chip with its ×. The page pointing at a blank required question still lands
on it: focusing the list opens it and hands the cursor to the search box.

Driven in tests/frontend/form_connect_opens_on_demand.mjs.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_a_connect_questions_list_opens_only_when_it_is_asked_for():
    """Verified to fail: drop the relatedTarget check from leaveConnect and
    'moving from the box to a row of its own list keeps it open' goes red."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    h = ROOT / "tests" / "frontend" / "form_connect_opens_on_demand.mjs"
    r = subprocess.run([node, str(h)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
