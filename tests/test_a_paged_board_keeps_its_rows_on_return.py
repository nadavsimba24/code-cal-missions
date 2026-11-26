"""Going back to a paged board brings its rows back from memory.

Past the client threshold a board arrives with no rows and the browser fetches
them a page at a time. Switching boards threw those rows away, so the board
cache returned the board instantly and empty, and every return to a heavy board
asked for its rows again. After the threshold moved down to 300 that is the
path board 244 took, and its faster first open was paid back on every return.

The behaviour — rows restored without a request, only the unfiltered answer,
checked once in the background, redrawn only on a difference, dropped when
overtaken or refused — is exercised in
tests/frontend/a_paged_board_keeps_its_rows_on_return.mjs. The source checks
below pin the two places it is wired in, which the harness cannot see.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "a_paged_board_keeps_its_rows_on_return.mjs"
SRC = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")


def test_a_paged_board_keeps_its_rows_on_return():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr


def test_the_rows_are_kept_before_they_are_thrown_away():
    """stashPaged has to run BEFORE Paged.reset() on a switch — after it there
    is nothing left to keep."""
    i = SRC.index("async function openBoard(")
    body = SRC[i:SRC.index("\nfunction ", i + 10)]
    assert "stashPaged(st.board.id); Paged.reset();" in body


def test_a_board_on_screen_brings_its_rows_and_checks_them():
    """In paintBoard, the one place both the cached and the fetched path put a
    board on screen — before the render, which would otherwise ask for them."""
    i = SRC.index("function paintBoard(")
    body = SRC[i:SRC.index("\nfunction ", i + 10)]
    assert body.index("restorePaged(id)") < body.index("renderView()"), \
        "the rows must be in place before the board is drawn, or the render asks for them"
    assert "revalidatePaged(id)" in body


def test_the_rows_are_kept_in_memory_only():
    """Nothing of a board reaches disk: the cache dies with the tab and with a
    logout. A row cache in localStorage or IndexedDB would put a board's data
    on the machine — a decision for information security, not a side effect."""
    i = SRC.index("const _pagedCache=new Map();")
    block = SRC[i:SRC.index("async function revalidatePaged(", i)]
    for store in ("localStorage", "sessionStorage", "indexedDB"):
        assert store not in block, store
