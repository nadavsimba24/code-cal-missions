"""A narrowed parent says how many of its sub-items the filter left: "2/7".

Reported 2026-12-03 with monday's own board beside it: a view filtered by
אחראי shows an item that nobody is assigned to, because two of its seven
sub-items are that person's — and monday prints "2/7" beside its name, so the
five that are not shown are not mistaken for five that do not exist.

The server half, pinned here:

  · every row of a paged answer carries `sub_total` — how many sub-items the
    item has that this reader may see — beside the `subtasks` the cut left;
  · the small-board answer (`ids_only`), where the browser already holds every
    sub-item, says per parent WHICH of them it shows (`sub_ids`) — an empty
    list for a parent that matched while none of its children did, and no
    entry at all for a parent with no sub-items.

The browser half — the badge, and the narrowing on a board the browser filters
itself — is tests/frontend/sub_badge_counts_the_cut.mjs, run below.
"""
import pathlib
import shutil
import subprocess

import pytest

from test_view_hierarchy import _query, _on, _row, tree  # noqa: F401  (tree is a fixture)

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "sub_badge_counts_the_cut.mjs"


def test_a_paged_row_carries_how_many_sub_items_it_has(client, tree, admin_id):
    r = _query(client, tree["bid"], admin_id, filter=_on("סימן"))
    row = _row(r, "הורה רגיל ג")              # context: one of its two matched
    assert [s["title"] for s in row["subtasks"]] == ["ילד סימן ג"]
    assert row["sub_total"] == 2, row.get("sub_total")
    row = _row(r, "הורה סימן ב")              # matched itself, no child did
    assert row["subtasks"] == [] and row["sub_total"] == 1, row


def test_the_small_board_answer_says_which_sub_items_each_parent_shows(client, tree, admin_id):
    r = _query(client, tree["bid"], admin_id, filter=_on("סימן"), ids_only=True)
    subs = r.get("sub_ids")
    assert isinstance(subs, dict), r
    assert subs.get(str(tree["both"])) == [tree["both_hit"]], subs
    assert subs.get(str(tree["ctx"])) == [tree["ctx_hit"]], subs
    # matched, and none of its children did: an empty list, not "all of them"
    assert subs.get(str(tree["parent"])) == [], subs
    # not in the answer at all, so not in the map either
    assert str(tree["none"]) not in subs, subs


def test_with_nothing_cutting_every_sub_item_is_shown(client, tree, admin_id):
    r = _query(client, tree["bid"], admin_id, ids_only=True)
    subs = r.get("sub_ids") or {}
    assert sorted(subs.get(str(tree["ctx"])) or []) == sorted([tree["ctx_hit"], tree["ctx_miss"]]), subs


def test_the_browser_draws_the_cut_and_counts_it():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
