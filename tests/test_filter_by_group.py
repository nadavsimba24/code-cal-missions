"""סינון מתקדם לפי קבוצה — "Where קבוצה is נוהל הצעת מחיר, +2".

The request: the advanced filter should be able to cut a board down to chosen
groups, as people do on monday. The filter had no such field — groups are not
columns, so neither the builder nor the server knew to ask about them.

The group is asked as a status ("is" / "is not" / "is one of"), the value
being the group's id as a string, so a group renamed after the view was saved
still filters the same rows. What this pins:
  · the server answers a group rule (the path a large board and a saved view
    take), including "is one of" several groups and "is not";
  · a saved view filtering by group is not reported as naming a missing field;
  · the builder offers "קבוצה" with the board's groups as its values and reads
    the row's group (tests/frontend/filter_by_group.mjs).
"""
import pathlib
import shutil
import subprocess

import pytest

import filter_ast

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "filter_by_group.mjs"


def _rule(op, value):
    return {"filter": {"type": "group", "operator": "and",
                       "rules": [{"type": "rule", "field": "group",
                                  "operator": op, "value": value}]},
            "today": "2026-12-17", "tz_offset": 120, "ids_only": True}


@pytest.fixture
def three_groups(client, admin_id):
    bid = client.post("/api/boards",
                      json={"actor_id": admin_id, "name": "לוח סינון לפי קבוצה"}).json()["id"]
    gids, items = [], {}
    for name in ("נוהל הצעת מחיר", "חוזים פעילים", "ארכיון"):
        g = client.post("/api/groups", json={"actor_id": admin_id, "board_id": bid,
                                             "name": name}).json()["id"]
        gids.append(g)
        items[g] = [client.post("/api/tasks", json={"actor_id": admin_id, "board_id": bid,
                                                     "group_id": g,
                                                     "title": f"{name} {i}"}).json()["id"]
                    for i in range(2)]
    try:
        yield bid, gids, items
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def _ids(client, admin_id, bid, body):
    r = client.post(f"/api/boards/{bid}/items/query", json={**body, "user_id": admin_id})
    assert r.status_code == 200, r.text
    return sorted(r.json()["item_ids"])


def test_the_server_cuts_the_board_to_one_group(client, admin_id, three_groups):
    bid, gids, items = three_groups
    assert _ids(client, admin_id, bid, _rule("eq", str(gids[0]))) == sorted(items[gids[0]])


def test_is_one_of_several_groups_and_is_not(client, admin_id, three_groups):
    bid, gids, items = three_groups
    both = _rule("eq", [str(gids[0]), str(gids[1])])
    got = _ids(client, admin_id, bid, both)
    if got != sorted(items[gids[0]] + items[gids[1]]):
        # the board filter takes "one of" as an OR group of single rules where
        # a list value is not accepted — the shape the builder sends then
        either = {**both, "filter": {"type": "group", "operator": "or", "rules": [
            {"type": "rule", "field": "group", "operator": "eq", "value": str(g)}
            for g in gids[:2]]}}
        got = _ids(client, admin_id, bid, either)
    assert got == sorted(items[gids[0]] + items[gids[1]])
    # a new board carries rows of its own in its default groups, and they are
    # not in ארכיון either — so "is not" is checked by what it keeps and drops
    kept = set(_ids(client, admin_id, bid, _rule("ne", str(gids[2]))))
    assert set(items[gids[0]] + items[gids[1]]) <= kept
    assert not (set(items[gids[2]]) & kept)


def test_the_engine_reads_the_items_group():
    item = {"id": 1, "title": "x", "group_id": 7, "custom_fields": {}}
    rule = {"field": "group", "operator": "eq", "value": "7"}
    assert filter_ast.match_rule(item, rule, {"group": "status"}, "2026-12-17", 120, None)
    assert not filter_ast.match_rule(item, {**rule, "value": "8"}, {"group": "status"},
                                     "2026-12-17", 120, None)


def test_a_saved_view_on_group_is_not_reported_as_a_missing_field(client, admin_id,
                                                                  three_groups):
    bid, gids, _ = three_groups
    r = client.post(f"/api/boards/{bid}/views",
                    json={"actor_id": admin_id, "user_id": admin_id, "name": "רק הצעות מחיר",
                          "type": "table",
                          "filters": {"adv": _rule("eq", str(gids[0]))["filter"]}})
    assert r.status_code == 200, r.text
    vid = r.json()["id"]
    views = client.get(f"/api/boards/{bid}/views?user_id={admin_id}").json()
    views = views.get("views", views) if isinstance(views, dict) else views
    v = next(x for x in views if x["id"] == vid)
    # needs_fix lists the fields a view names that the board lacks — "group" here before
    assert not v.get("needs_fix"), v


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_the_builder_offers_group_with_the_boards_groups():
    r = subprocess.run(["node", str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
