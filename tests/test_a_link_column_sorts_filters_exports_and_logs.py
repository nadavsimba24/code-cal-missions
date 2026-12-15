"""A link column sorts, filters, exports and logs like any other column.

A link cell is {url, text}; every generic path reads an object by a .label it
does not have, so each reads a link through its own helper. Sort is by text
else address, case-insensitively, empties last; the filter asks about the
text AND the address (AC-13); Excel gets two columns, "{title} - כתובת" and
"{title} - טקסט לתצוגה" (AC-14); the log reads "טקסט (url)". The type is
named "קישור" in the picker and shares that name with no other type. The
monday import report lists refused link cells, escaped; a dashboard list may
show a link column; the form builder offers no link field. Runs the
real helpers, advRuleMatch, exportable/exportCell and Chat.transVal under node.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "a_link_column_sorts_filters_exports_and_logs.mjs"


def test_a_link_column_sorts_filters_exports_and_logs_by_what_it_holds():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
