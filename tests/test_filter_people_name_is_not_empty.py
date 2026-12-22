"""A people cell holding a NAME is not empty.

The monday import keeps a person with no account here as their name — a
string beside the real ids — so the board still says who was on the item. On
"ניהול פרויקטים 2026" 34 items hold ["Deleted member"] in "מנהל פרויקט", and
the board draws that name. The filter read a people cell as ints only and
dropped the rest, so "מנהל פרויקט ריק" answered with rows that plainly show a
project manager.

Pinned on both engines, since the browser filters first and the server
answers for a big board — they have to agree: a name is a value, and "מוקצה
ל" still compares ids, so a name never matches a person by accident.
"""
import datetime
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
import filter_ast  # noqa: E402

TODAY = datetime.date(2026, 12, 22)
FIELDS = {"c_pm": "people"}


def _match(cell, op, value=None):
    cf = {} if cell is ... else {"c_pm": cell}
    rule = {"type": "rule", "field": "c_pm", "operator": op,
            "value": value, "value2": None}
    return filter_ast.match_rule({"title": "x", "custom_fields": cf},
                                 rule, FIELDS, TODAY, 0, None)


def test_a_kept_name_is_not_empty():
    assert _match(["Deleted member"], "empty") is False
    assert _match(["Deleted member"], "filled") is True


def test_a_name_beside_an_id_is_still_filled():
    assert _match(["Deleted member", 278], "empty") is False


def test_cells_that_really_hold_no_one_are_still_empty():
    for cell in (..., None, "", [], ["  "]):
        assert _match(cell, "empty") is True, cell


def test_assigned_to_still_compares_ids_and_never_matches_a_name():
    assert _match(["Deleted member", 278], "has", 278) is True
    assert _match(["Deleted member"], "has", 278) is False
    assert _match(["Deleted member"], "nhas", 278) is True


def test_the_browser_answers_the_same_way():
    """Driven harness: tests/frontend/filter_people_name_is_not_empty.mjs."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    h = ROOT / "tests" / "frontend" / "filter_people_name_is_not_empty.mjs"
    r = subprocess.run([node, str(h)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
