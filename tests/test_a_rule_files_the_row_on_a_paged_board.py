"""A row a rule files into another group moves there on a paged board too.

Board 245 (B3): "כאשר «סטטוס ההליך» משתנה ל«הכל חתום», ורק אם «ערבות ביצוע»
היא «לא נדרש» או «התקבלה ערבות», העבר את הפריט לקבוצה «הכל חתום»" ran on the
server every time, and the item stayed in its old group on screen until F5.
The board is past the client threshold, so its rows live in Paged, and the
live stream's automation.ran refreshed the board by reading /api/boards/:id —
which carries no rows. That hit everybody watching, and the person who made
the change whenever the stream's event arrived together with their own answer
(see tests/test_a_rule_that_ran_is_said_in_the_answer.py for the half that
covers the answer). This is the screen, run out of index.html under node.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "a_rule_files_the_row_on_a_paged_board.mjs"


def test_a_row_a_rule_filed_into_another_group_moves_there_on_a_paged_board():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
