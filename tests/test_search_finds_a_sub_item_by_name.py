"""The search box finds a sub-item by its name, on a board of any size.

Below the threshold the browser searches the rows it holds
(tests/frontend/search_item_id.mjs pins that half); past it the question goes
to /items/query. Both have to give the same answer, or the box finds a
sub-item on a board of 299 items and loses it on a board of 301 — which is
exactly what happened before the local engine learned to read sub-item names.

What the server answers is the hierarchy rule written beside the query: a
parent that does not match by itself but holds a sub-item that does comes back
as context, with the matching sub-item under it — and a sub-item that does
not match does not ride along.
"""
import pytest


def AS(uid):
    return {"X-CityOS-User": str(uid)}


@pytest.fixture
def board(client, admin_id):
    r = client.post("/api/boards", json={"actor_id": admin_id, "name": "חיפוש תת-פריט"},
                    headers=AS(admin_id))
    assert r.status_code == 200, r.text
    bid = r.json()["id"]
    try:
        yield bid
    finally:
        client.delete(f"/api/boards/{bid}", headers=AS(admin_id))


def _task(client, admin_id, bid, title, parent_id=None):
    body = {"actor_id": admin_id, "board_id": bid, "title": title}
    if parent_id is not None:
        body["parent_id"] = parent_id
    r = client.post("/api/tasks", json=body, headers=AS(admin_id))
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _search(client, admin_id, bid, q):
    r = client.post(f"/api/boards/{bid}/items/query", json={"q": q}, headers=AS(admin_id))
    assert r.status_code == 200, r.text
    return r.json()


def test_a_sub_items_name_brings_back_the_item_that_holds_it(client, admin_id, board):
    parent = _task(client, admin_id, board, "שיפוץ מגרש")
    sub = _task(client, admin_id, board, "הזמנת חומרים", parent_id=parent)
    other = _task(client, admin_id, board, "ניקוי חצר", parent_id=parent)
    _task(client, admin_id, board, "פריט אחר")

    out = _search(client, admin_id, board, "חומרים")
    by_id = {t["id"]: t for t in out["items"]}
    assert list(by_id) == [parent], out["items"]
    subs = [s["id"] for s in by_id[parent].get("subtasks") or []]
    assert sub in subs, "the sub-item that answered is not under its parent"
    assert other not in subs, "a sub-item that did not match rode along with one that did"


def test_part_of_the_name_is_enough(client, admin_id, board):
    parent = _task(client, admin_id, board, "שיפוץ מגרש")
    _task(client, admin_id, board, "הזמנת חומרים", parent_id=parent)
    out = _search(client, admin_id, board, "הזמנ")
    assert [t["id"] for t in out["items"]] == [parent]


def test_a_name_no_sub_item_has_finds_nothing(client, admin_id, board):
    parent = _task(client, admin_id, board, "שיפוץ מגרש")
    _task(client, admin_id, board, "הזמנת חומרים", parent_id=parent)
    assert _search(client, admin_id, board, "חשמל")["items"] == []
