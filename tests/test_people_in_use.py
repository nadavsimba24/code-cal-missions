"""A people column's filter offers only the people the column actually holds.

"בסינון עמודת אנשים — רגיל + מתקדם — שיופיעו כאפשרות רק הערכים שנעשה בהם
שימוש כרגע בעמודה בפועל." Both filters listed every member of the board under
every people column, so a column filled in for three people offered forty
names, most of which emptied the board.

A board the browser holds whole answers this from its own rows. A paged board
cannot — the browser holds one page — so GET /api/boards/{id}/people-in-use
answers it over the whole board. What is pinned here is that it answers the
SAME question the filter does, under the same rules:

* who is on the column's items, and nobody who is only a member;
* top-level items only — a sub-item is shown under the parent that matched,
  so a name only on sub-items would be a choice that returns nothing;
* not archived or deleted items;
* a column this reader may not see is left out entirely, not listed empty;
* an item this reader may not see contributes nobody — the list of who is on
  a board's items is itself an answer about those items;
* the board's own gate: 404 for no board, 403 for an outsider.
"""
import pytest
from sqlalchemy.orm import Session

import main as cityos_main
from conftest import join_primary_env
from models import Task


def AS(uid):
    return {"X-CityOS-User": str(uid)}


def _user(client, admin_id, name, email):
    for u in client.get("/api/users", headers=AS(admin_id)).json():
        if u.get("email") == email:
            uid = u["id"]
            break
    else:
        r = client.post("/api/users", headers=AS(admin_id),
                        json={"name": name, "email": email, "role": "member"})
        assert r.status_code == 200, r.text
        uid = r.json()["id"]
    join_primary_env(client, uid)
    return uid


def _item(client, admin_id, bid, title, **extra):
    r = client.post("/api/tasks", headers=AS(admin_id),
                    json={"board_id": bid, "title": title, **extra})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _cells(client, admin_id, tid, cells):
    r = client.patch(f"/api/tasks/{tid}", headers=AS(admin_id), json={"custom_fields": cells})
    assert r.status_code == 200, r.text


def _assign(client, admin_id, tid, uid):
    r = client.post(f"/api/tasks/{tid}/assignees", headers=AS(admin_id),
                    json={"user_id": uid, "action": "add"})
    assert r.status_code == 200, r.text


def _in_use(client, bid, uid):
    r = client.get(f"/api/boards/{bid}/people-in-use", headers=AS(uid))
    assert r.status_code == 200, r.text
    return r.json()["columns"]


@pytest.fixture
def people(client, admin_id):
    return {k: _user(client, admin_id, n, e) for k, n, e in (
        ("viewer", "צופה באנשים", "test.piu.viewer@cityos.test"),
        ("ao", "משויך באנשים", "test.piu.ao@cityos.test"),
        ("idle", "חבר ללא פריטים", "test.piu.idle@cityos.test"),
        ("sub", "רק בתת-פריט", "test.piu.sub@cityos.test"),
        ("arch", "רק בפריט בארכיון", "test.piu.arch@cityos.test"),
        ("out", "מחוץ ללוח", "test.piu.out@cityos.test"))}


@pytest.fixture
def board(client, admin_id, people):
    """c_ppl holds the admin (as an id) and the assigned-only member (as an
    {id} object); c_secret holds the admin and is closed to the viewer. The
    idle member is on nothing; `sub` only on a sub-item; `arch` only on an
    archived item. Deleting the board at the end takes everything with it."""
    r = client.post("/api/boards", headers=AS(admin_id), json={"name": "לוח אנשים בשימוש"})
    assert r.status_code == 200, r.text
    bid = r.json()["id"]
    try:
        for k, role in (("viewer", "viewer"), ("ao", "assigned_only"), ("idle", "editor"),
                        ("sub", "editor"), ("arch", "editor")):
            r = client.post(f"/api/boards/{bid}/members", headers=AS(admin_id),
                            json={"user_id": people[k], "role": role})
            assert r.status_code == 200, r.text
        r = client.patch(f"/api/boards/{bid}", json={"user_id": admin_id, "columns": [
            {"id": "c_ppl", "type": "people", "title": "בודק"},
            {"id": "c_secret", "type": "people", "title": "מאשר",
             "perms": {str(people["viewer"]): "none"}}]})
        assert r.status_code == 200, r.text

        mine = _item(client, admin_id, bid, "של המנהל")
        _cells(client, admin_id, mine, {"c_ppl": [admin_id], "c_secret": [admin_id]})
        _assign(client, admin_id, mine, admin_id)

        aos = _item(client, admin_id, bid, "של המשויך")
        _cells(client, admin_id, aos, {"c_ppl": [{"id": people["ao"]}]})
        _assign(client, admin_id, aos, people["ao"])

        kid = _item(client, admin_id, bid, "תת-פריט", parent_id=mine)
        _cells(client, admin_id, kid, {"c_ppl": [people["sub"]]})

        old = _item(client, admin_id, bid, "בארכיון")
        _cells(client, admin_id, old, {"c_ppl": [people["arch"]]})
        # no route archives an item; the test database is set directly, as
        # the other archive tests do
        with Session(cityos_main.engine) as db:
            db.get(Task, old).is_archived = True
            db.commit()
        yield bid
    finally:
        client.delete(f"/api/boards/{bid}", headers=AS(admin_id))


def test_a_people_column_lists_who_is_on_its_items_and_nobody_who_is_only_a_member(
        client, admin_id, people, board):
    cols = _in_use(client, board, admin_id)
    assert cols["c_ppl"] == sorted([admin_id, people["ao"]]), cols
    assert people["idle"] not in cols["c_ppl"]
    assert cols["assignees"] == sorted([admin_id, people["ao"]]), cols


def test_a_name_only_on_a_sub_item_or_an_archived_item_is_not_offered(
        client, admin_id, people, board):
    cols = _in_use(client, board, admin_id)
    assert people["sub"] not in cols["c_ppl"], cols
    assert people["arch"] not in cols["c_ppl"], cols


def test_a_column_the_reader_may_not_see_is_left_out_not_listed_empty(
        client, admin_id, people, board):
    cols = _in_use(client, board, people["viewer"])
    assert "c_secret" not in cols, cols
    assert cols["c_ppl"] == sorted([admin_id, people["ao"]]), cols


def test_an_item_the_reader_may_not_see_contributes_nobody(client, admin_id, people, board):
    """assigned_only sees only their own item — the admin, on the other one,
    is not somebody this reader can learn is on the board's items."""
    cols = _in_use(client, board, people["ao"])
    assert cols["c_ppl"] == [people["ao"]], cols
    assert cols["assignees"] == [people["ao"]], cols


def test_the_board_gate_answers_first(client, admin_id, people, board):
    r = client.get(f"/api/boards/{board}/people-in-use", headers=AS(people["out"]))
    assert r.status_code == 403, r.text
    r = client.get("/api/boards/987654321/people-in-use", headers=AS(admin_id))
    assert r.status_code == 404, r.text


def test_the_browser_asks_only_for_a_paged_board_and_redraws_with_the_answer():
    """Driven harness: tests/frontend/people_in_use.mjs."""
    import pathlib
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    h = pathlib.Path(__file__).resolve().parent / "frontend" / "people_in_use.mjs"
    r = subprocess.run([node, str(h)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
