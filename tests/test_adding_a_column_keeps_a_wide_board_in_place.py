"""הוספת עמודה בלוח רחב לא מחזירה לתחילת הטבלה ולא מהבהבת.

"לוחות כבדים עם הרבה עמודות — הוספת עמודה חדשה — חוזרים לתחילת הטבלה ויש
רפרש מציק (הבהוב)".

Adding a column redraws the board, and renderView puts the sideways offset
back while holding the board at its old width (#view.restoring-x). On a board
of many columns that was not enough: every redrawn group starts SKIPPED by
content-visibility, and a skipped group's box is only as wide as the
container, at the start edge. Scrolled to the far end of the board, no group's
box was anywhere near the viewport, so none was ever drawn, none reached its
real width, and when the restore loop gave up the offset clamped to 0 — the
board flashed empty and came back at its start.

What is pinned: while the offset is restored, a skipped group claims the width
the board had, so it lies under the viewport wherever the viewport is. The
part of this that matters cannot be measured without a browser's layout, so
the rule is read from the stylesheet the way the browser would get it.
"""
import pathlib
import re

INDEX = pathlib.Path(__file__).resolve().parent.parent / "frontend" / "index.html"


def test_a_skipped_group_keeps_the_boards_width_while_the_offset_is_restored():
    css = INDEX.read_text(encoding="utf-8")
    rule = re.search(r"#view\.restoring-x>\.group\{([^}]*)\}", css)
    assert rule, "the restoring-x rule for groups is gone"
    assert "contain-intrinsic-width" in rule.group(1)
    assert "--restore-x" in rule.group(1), rule.group(1)


def test_the_holder_it_works_with_is_still_set_from_the_old_width():
    src = INDEX.read_text(encoding="utf-8")
    assert "el.style.setProperty('--restore-x',wide+'px'); el.classList.add('restoring-x');" in src
