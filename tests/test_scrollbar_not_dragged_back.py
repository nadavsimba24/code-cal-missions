"""פס הגלילה הרוחבי לא נתקע כשמישהו אחר עובד על הלוח.

"פס הגלילה הרוחבי נתקע בתדירות גבוהה ומקשה על העבודה בפרודקשין."

On a board others are working on, each item they create and each rule that
runs is a live event that redraws the whole board, and renderView then
re-applies the offset it took at the start of the redraw, on every frame for
up to twelve. Whoever was dragging the horizontal scrollbar right then had it
pulled back under the pointer: a scrollbar that keeps "getting stuck". A page
landing on a big board did the same.

Pinned here: the restore stops writing the offset once a hand is on the
scroll, without dropping the holder early; and a live redraw waits for the
board to be still. The harness runs the real restore loop out of index.html.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "scrollbar_not_dragged_back.mjs"
INDEX = ROOT / "frontend" / "index.html"


def test_a_scrollbar_being_dragged_is_not_pulled_back_by_a_redraw():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr


def test_a_click_in_a_cell_is_not_taken_for_a_hand_on_the_scrollbar():
    """Only a press on the scroller itself — its scrollbar — counts; a click
    in a cell would otherwise abandon the restore after every sort or edit."""
    src = INDEX.read_text(encoding="utf-8")
    i = src.index("function initPinShadow(){")
    body = src[i:src.index("\n}", i)]
    assert "if(e.target===v) hand()" in body, body
