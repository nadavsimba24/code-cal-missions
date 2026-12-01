"""One edit over many selected items — the page decides when an edit is a batch.

The server half is pinned in test_bulk_edit_selected_items.py. This is the
browser half: BulkEdit (which edits fan out, which columns may, holding the
write while a picker is open, one request in flight, the undo going to the
batch's own board) and the board log's folded batch line (the undo key in a
data- attribute rather than an inline onclick, no "ועוד N" promise of lines
that will never come). Each rule, broken, turns one action into something the
person did not ask for — see the harness header for the history.

The behaviour is exercised by tests/frontend/bulk_edit_selection.mjs, which
lifts the real objects out of index.html and runs them with stubs. What a
harness cannot reach — that the grid's two write doors actually ask BulkEdit
first — is asserted against the source here.
"""
import pathlib
import re
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "bulk_edit_selection.mjs"
INDEX = ROOT / "frontend" / "index.html"


def test_bulk_edit_and_the_folded_log_line_behave():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr


def _function(src, header):
    i = src.index(header)
    return src[i:src.index("\n}", i)]


def test_a_cell_edit_asks_bulk_edit_before_writing_one_item():
    src = INDEX.read_text(encoding="utf-8")
    body = _function(src, "async function setCell(")
    assert "BulkEdit.cellApplies(" in body and "BulkEdit.run(" in body


def test_a_status_priority_or_date_edit_asks_bulk_edit_before_writing_one_item():
    src = INDEX.read_text(encoding="utf-8")
    body = _function(src, "async function setField(")
    assert "BulkEdit.targets(" in body and "BulkEdit.run(" in body


def test_the_page_and_the_server_refuse_the_same_column_types():
    """Drift between the two lists is exactly the bug the client-side check
    exists to prevent: a type the page sends and the server refuses is a 400
    that loses the one cell the person did change."""
    src = INDEX.read_text(encoding="utf-8")
    m = re.search(r"const BULK_UNWRITABLE_TYPES=\[([^\]]*)\]", src)
    assert m, "BULK_UNWRITABLE_TYPES not found"
    page = {s.strip().strip("'\"") for s in m.group(1).split(",") if s.strip()}
    import main as cityos_main
    assert page == set(cityos_main.BULK_UNWRITABLE_COLUMNS)
