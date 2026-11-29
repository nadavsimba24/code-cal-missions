"""A sorted board the server is paging follows an edit, without a row twice.

Once the server orders a heavy board by a column, pages are cut by offset out
of an order a cell edit can change — so an edit can make the next page repeat
one row and skip another. The browser answers with three things, all driven
in tests/frontend/a_sorted_paged_board_follows_an_edit.mjs:

  · pagedSortStale (from advWrote, after a write to /api/tasks) re-asks the
    rows held, debounced 400ms, only on a paged board that is sorted
  · Paged.load / Paged.loadAll / revalidatePaged never hold a row twice, and
    revalidatePaged must not lose one either
  · applyFilters re-sorts locally only until the server has answered the
    current question; after that, the server's order stands
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "a_sorted_paged_board_follows_an_edit.mjs"
SRC = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")


def test_a_sorted_paged_board_follows_an_edit_and_never_doubles_a_row():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr


def test_every_item_write_reaches_the_sorted_board_check():
    """advWrote is the one place every item write passes through (api()
    calls it); pagedSortStale has to be in it, not at each caller."""
    i = SRC.index("function advWrote(path,opt){")
    assert "pagedSortStale()" in SRC[i:SRC.index("\n}", i)]
