"""כותרת חלונית השיחה היא שם הפריט: שתי שורות לכל היותר, וניתנת לעריכה.

The conversation slideover's header shows the item's name. It was unclamped,
so a long name pushed the rest of the header down the panel line after line,
and it was read-only, so the only way to rename the item you had open in front
of you was to close the panel and find its row on the board behind it.

It stops at two lines now, with an ellipsis saying there is more, and clicking
it opens the WHOLE name for editing — the clamp is the stylesheet's, so the
text behind it is never cut down to what fitted. Saving goes through
setField(id,'title',v), the same path the row's rename takes, which is what
keeps the two in step while both are on screen.

Only somebody who may edit the item gets any of that. For everybody else it is
plain text, still clamped, not a tab stop and with nothing to click.

The behaviour is run in tests/frontend/chat_title_edits_in_the_panel.mjs, where
chatTitleEdit, Chat.open/renderTitle and the real setField can be executed
against a stand-in DOM. What is pinned HERE is what a harness cannot reach: the
header markup, the clamp in the stylesheet, and the fact that renaming from the
row tells the open panel about it.
"""
import pathlib
import re
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
INDEX = ROOT / "frontend" / "index.html"
HARNESS = ROOT / "tests" / "frontend" / "chat_title_edits_in_the_panel.mjs"


def test_the_behaviour_in_the_browser():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr


def test_the_header_keeps_the_node_everything_else_finds_by_id():
    """Chat.open, renderTitle and chatTitleEdit all reach the header through
    getElementById('chat-title'). Renaming must not take it out of the
    document, or they would be writing into nothing."""
    src = INDEX.read_text(encoding="utf-8")
    head = re.search(r'<div class="chat-head">.*?<div class="chat-tabs">', src, re.S).group(0)
    assert 'id="chat-title"' in head
    assert 'class="chat-title' in head


def test_the_name_is_clamped_to_two_lines_in_the_stylesheet():
    """Two lines, never a third: the panel's header is 460px wide and an
    imported item name can be a paragraph. The clamp is CSS so the text itself
    stays whole — what opens for editing is the full name."""
    src = INDEX.read_text(encoding="utf-8")
    rule = re.search(r"\n\.chat-title\{([^}]*)\}", src).group(1)
    assert "-webkit-line-clamp:2" in rule, rule
    assert "display:-webkit-box" in rule, rule
    assert "-webkit-box-orient:vertical" in rule, rule
    assert "overflow:hidden" in rule, rule


def test_renaming_from_the_row_tells_the_panel_that_is_open_on_it():
    """setField is the one path both renames take. refreshRow only knows about
    the board behind the panel, so the header is told separately — and only
    when the panel is open on THIS item."""
    src = INDEX.read_text(encoding="utf-8")
    body = src[src.index("async function setField(id,field,value){"):]
    body = body[: body.index("\nfunction fieldPicker")]
    assert "Chat.taskId===id" in body, body[-900:]
    assert "Chat.renderTitle()" in body, body[-900:]


def test_the_header_is_editable_only_where_the_permission_is_answered():
    """Both halves: the affordance is drawn only for somebody who may edit the
    item, and the handler asks again before it opens — a click can arrive from
    somewhere the affordance never was."""
    src = INDEX.read_text(encoding="utf-8")
    render = src[src.index("  renderTitle(){"):]
    render = render[: render.index("\n  },")]
    assert "canEditItem(t)" in render, render
    assert "classList.toggle('editable'" in render, render

    edit = src[src.index("function chatTitleEdit(e){"):]
    edit = edit[: edit.index("\n}\n")]
    assert "canEditItem(t)" in edit and "return" in edit, edit[:400]


def test_the_inline_js_still_parses():
    """test_assets.py runs this too; it is named here because this change adds
    a good deal of inline JS."""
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
    tmp = ROOT / "tests" / "_chat_title_check.js"
    tmp.write_text(app_js, encoding="utf-8")
    try:
        res = subprocess.run([node, "--check", str(tmp)], capture_output=True, text=True)
        assert res.returncode == 0, res.stderr
    finally:
        tmp.unlink(missing_ok=True)
