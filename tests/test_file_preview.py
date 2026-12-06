"""Clicking a file opens it in a preview, inside the app, instead of downloading it.

The preview is the global FilePreview in frontend/index.html. Three things
about it are rules rather than taste, and the harness pins each:

* What a file is decides how it is shown — kind() maps a name, a type and an
  address to image / svg / pdf / office-word / office-sheet / office-slides /
  csv / text / video / audio / archive / link. An external address is a link
  whatever it ends in: the preview fetches our own uploads, not the internet.
* The keyboard. There is one document keydown listener in the app
  (tests/test_automation_mobile_a11y.py pins that) and it hands the key to
  FilePreview.key. Open, Escape closes the preview and the arrows step through
  the files; closed, it takes nothing — an Escape it swallowed would be one
  the dialog underneath never hears.
* Safety. The bytes are shown from a blob URL, never by pointing an element
  at /api/files; an SVG goes through <img>, where its scripts cannot run; a
  spreadsheet is built cell by cell through esc(), never with sheet_to_html.

The harness runs the real FilePreview against a stand-in DOM; the source
checks for the wiring sit beside it in the harness so a failure names them.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "file_preview.mjs"
SRC = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")


def test_the_file_preview_knows_each_kind_keeps_the_keys_and_shows_only_blobs():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr


def test_the_page_still_has_a_single_keydown_listener_and_it_reaches_the_preview():
    assert SRC.count("document.addEventListener('keydown',e=>{") == 1
    assert "FilePreview.key(e)" in SRC


def test_no_spreadsheet_is_rendered_through_sheet_to_html():
    """sheet_to_html writes the cells' text out as markup — a cell that says
    <img onerror=…> would run in the reader's session."""
    assert "sheet_to_html" not in SRC
