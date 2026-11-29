"""A column header's sort travels with a large board's question.

Past FILTER_CLIENT_MAX the rows on screen are the server's answer, fifty at a
time, and the order has to be the server's too — sorting the page in hand is
not sorting the board. Paged.query() therefore carries the toolbar's `sort`
and the header's `col_sort` ({key, dir}, dir normalised to asc|desc, null with
no key), and a header click changes JSON.stringify(Paged.query()) — which is
the only thing that makes refreshToolbar re-ask the server. If either half
regresses, a heavy board goes back to ordering fifty rows and calling it sorted.

The behaviour is driven in tests/frontend/col_sort_travels_in_the_paged_question.mjs;
the server side is pinned in test_a_column_sort_orders_the_whole_board_not_the_page.py.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "col_sort_travels_in_the_paged_question.mjs"
SRC = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")


def test_the_paged_question_carries_the_column_sort_and_re_asks_when_it_changes():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr


def test_the_re_ask_compares_the_whole_question():
    """The harness lifts the re-ask block; this pins that it still compares
    Paged.query() as a whole, so anything added to the question — the sort
    included — is something that re-asks."""
    i = SRC.index("  if(st.board && filterMode()==='server'){")
    body = SRC[i:i + 4000]
    assert "JSON.stringify(Paged.query())" in body and "Paged.question" in body
