"""A link cell is a real link, drawn safely, and only an editor changes it.

The cell is an <a> (opened in a new tab, rel="noopener noreferrer", unless
the column says otherwise), which makes it the one place a stored string
becomes something the browser executes: every value is escaped, an href is
drawn only for http(s), and a stored "javascript:" is plain text. It says its
text, else the column default, else the address (AC-04/05). A viewer can open
and copy but gets no pencil, no "add", and no edit/paste/clear (AC-10). Copy
takes the full address (AC-08), clear writes null (AC-09), and a refused save
leaves the old value on screen and toasts the server detail (AC-18). Runs the
real linkCellHTML and LinkCell under node.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "a_link_cell_opens_safely_and_only_editors_change_it.mjs"


def test_a_link_cell_is_a_safe_link_that_only_an_editor_can_change():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
