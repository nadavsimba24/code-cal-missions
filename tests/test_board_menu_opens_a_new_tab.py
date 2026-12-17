"""The sidebar board menu's "פתח לוח" opens the board in a new tab.

It called openBoard(id), which replaced the board already on screen — the
one the person was working in — although the item's icon is the new-tab
arrow and the whole point of reaching for it, rather than clicking the row,
is to keep the current board open beside it. Pinned as a real link with
target=_blank (not window.open), so middle-click works and no popup blocker
interferes.
"""
import pathlib
import re

INDEX = pathlib.Path(__file__).resolve().parent.parent / "frontend" / "index.html"


def _menu_src():
    src = INDEX.read_text(encoding="utf-8")
    at = src.index("function boardRowMenu(")
    return src[at:src.index("openCellPop(", at)]


def test_open_board_in_the_row_menu_is_a_new_tab_link():
    menu = _menu_src()
    m = re.search(r'<a class="rm-item" href="/#/board/\$\{id\}"[^>]*>', menu)
    assert m, menu
    assert 'target="_blank"' in m.group(0) and "noopener" in m.group(0), m.group(0)


def test_it_no_longer_replaces_the_board_on_screen():
    assert "openBoard(${id})" not in _menu_src()
