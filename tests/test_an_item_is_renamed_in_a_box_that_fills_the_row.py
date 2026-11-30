"""שם של פריט נערך בתיבה שממלאת את השורה — ונשאר שורה אחת.

Clicking an item's name in the table opens it for editing in place. The editor
was a one-line `<input class="title-edit">` with a fixed 200px floor, so a name
the first column wraps over three lines was renamed through a box showing about
a third of it. It is a full-width `<textarea class="title-edit">` that grows to
its content.

A textarea brings a newline with it, and that is what this pins hardest: a
title is one line. Enter means "done" and must not leave a line break behind,
and a name pasted in out of a mail with a break in it is saved as one line —
the row, the exports, the panel header and every CSV reader downstream each
make something different of a title with a \\n in it.

The second rule here is older and costs an afternoon every time it is broken:
when nothing was typed, the ORIGINAL span node goes back and nothing is saved.
A re-render on blur lands between the mousedown and the mouseup of the click
that caused it, so the click is never dispatched — the symptom was
"+ הוסף פריט" doing nothing the first time it was pressed after creating an
item.

The behaviour itself is run in tests/frontend/item_title_edits_in_a_full_width_box.mjs,
where titleEdit can be executed against a textarea whose scrollHeight moves.
What is pinned HERE is the wiring: that both kinds of row open this one editor,
and that the inline JS still parses after all of it.
"""
import pathlib
import re
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
INDEX = ROOT / "frontend" / "index.html"
HARNESS = ROOT / "tests" / "frontend" / "item_title_edits_in_a_full_width_box.mjs"


def test_the_behaviour_in_the_browser():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr


def test_an_item_row_and_a_sub_item_row_open_the_same_editor():
    """One function serves both, so the rules about Enter, Escape and the
    newline cannot drift apart between an item and a sub-item."""
    src = INDEX.read_text(encoding="utf-8")
    calls = re.findall(r'onclick="titleEdit\(event,([^)]+)\)"', src)
    assert len(calls) >= 2, calls
    # the sub-item row is one of them — it renders with its own id variable
    assert any("sid" in c for c in calls), calls
    assert any("t.id" in c for c in calls), calls


def test_a_brand_new_item_opens_in_the_same_editor():
    """openNewItem creates the item and hands its name straight to titleEdit,
    which is the path the swallowed-click bug was reported on."""
    src = INDEX.read_text(encoding="utf-8")
    assert "titleEdit({currentTarget:span,stopPropagation(){}},id)" in src


def test_the_editor_is_a_textarea_that_the_stylesheet_lets_fill_the_cell():
    """A `<textarea>` with the old rule's 200px floor and no way to grow would
    be the same keyhole in a different element."""
    src = INDEX.read_text(encoding="utf-8")
    assert "document.createElement('textarea')" in src.split("function titleEdit")[1][:600]
    assert "textarea.title-edit{" in src


def test_the_inline_js_still_parses():
    """The same node --check test_assets.py runs, named here because this
    change adds a good deal of inline JS to a 19,600-line file."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    html = INDEX.read_text(encoding="utf-8")
    blocks = [
        m.group(2)
        for m in re.finditer(r"<script([^>]*)>(.*?)</script>", html, re.S)
        if "src=" not in m.group(1) and "importmap" not in m.group(1)
    ]
    app_js = max(blocks, key=len)
    tmp = ROOT / "tests" / "_title_edit_check.js"
    tmp.write_text(app_js, encoding="utf-8")
    try:
        res = subprocess.run([node, "--check", str(tmp)], capture_output=True, text=True)
        assert res.returncode == 0, res.stderr
    finally:
        tmp.unlink(missing_ok=True)
