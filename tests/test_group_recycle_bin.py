"""מחיקת קבוצה מעבירה אותה, עם הפריטים שבה, לסל המחזור של הלוח — ושחזור מחזיר את שתיהן למקומן.

Until 2026-12-01 deleting a group destroyed the row and dropped its items into
"ללא קבוצה": one click reshuffled the whole board and nothing could take it
back. The user chose the monday behaviour instead — the group goes to the
board's recycle bin WITH its live items (and their sub-items), a restore puts
the shelf back at its position, name and colour holding exactly the items that
went with it, and only a board admin may destroy it for good.

What is pinned here, and why each piece matters:

  * the contract of DELETE /api/groups/{id}, GET …/trash, POST …/restore and
    DELETE …/trash/groups/{id} — the screen reads these shapes verbatim;
  * a binned group is gone from everywhere a group can be chosen (the board,
    the board list, a move, a bulk move, a form target, an automation) — a
    group that is "deleted" but still offered is a place items vanish into;
  * an item deleted on its own BEFORE the group keeps its own deletion — a
    group restore that also resurrected it would undo a decision nobody undid;
  * who may do what, with the actor taken from the transport only (invariant 2)
    — a viewer may neither delete nor restore, an editor may restore but not
    purge, and an actor_id parameter naming the admin buys nothing;
  * the Postgres-only foreign-key trap: a purge that leaves any task pointing
    at the destroyed group is a tasks_group_id_fkey refusal in production, and
    SQLite only sees it with PRAGMA foreign_keys=ON (see
    test_automation_delete_under_foreign_keys.py) — so the purge runs with it on;
  * retention: a group past RECYCLE_BIN_DAYS is purged with its items when the
    bin is read, like an item;
  * invariant 1: the three new columns reach a database that already exists.
"""
import os
import re
import sqlite3
import tempfile
from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session

import main as cityos_main
from models import Automation, FormView, Group, Task

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN_PY = os.path.join(ROOT, "backend", "main.py")


def AS(uid):
    return {"X-CityOS-User": str(uid)}


# ── helpers ────────────────────────────────────────────────────────────────

def _board(client, admin_id, name):
    r = client.post("/api/boards", json={"name": name, "user_id": admin_id})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _drop_board(client, bid, admin_id):
    client.delete(f"/api/boards/{bid}", headers=AS(admin_id))


def _board_json(client, bid, uid):
    r = client.get(f"/api/boards/{bid}", headers=AS(uid))
    assert r.status_code == 200, r.text
    return r.json()


def _groups(client, bid, uid):
    return _board_json(client, bid, uid)["groups"]


def _group_named(client, bid, uid, name):
    return next(g for g in _groups(client, bid, uid) if g["name"] == name)


def _item(client, bid, admin_id, title, gid):
    r = client.post("/api/tasks", json={"board_id": bid, "title": title,
                                        "group_id": gid}, headers=AS(admin_id))
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _sub(client, parent, admin_id, title):
    r = client.post("/api/tasks", json={"parent_id": parent, "title": title},
                    headers=AS(admin_id))
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _invite(client, bid, admin_id, uid, role):
    r = client.post(f"/api/boards/{bid}/members",
                    json={"user_id": uid, "role": role}, headers=AS(admin_id))
    assert r.status_code == 200, r.text


def _trash(client, bid, uid):
    r = client.get(f"/api/boards/{bid}/trash", headers=AS(uid))
    assert r.status_code == 200, r.text
    return r.json()


def _raw_task(tid):
    with Session(cityos_main.engine) as db:
        return (db.query(Task).execution_options(include_deleted=True)
                  .filter(Task.id == tid).first())


def _raw_group(gid):
    with Session(cityos_main.engine) as db:
        return (db.query(Group).execution_options(include_deleted=True)
                  .filter(Group.id == gid).first())


def _delete_group(client, gid, uid):
    return client.delete(f"/api/groups/{gid}", headers=AS(uid))


def _restore_group(client, gid, uid):
    return client.post(f"/api/groups/{gid}/restore", json={}, headers=AS(uid))


def _quiet_restore(client, gid, admin_id):
    """A finally's restore: the group may already be back, or purged."""
    try:
        _restore_group(client, gid, admin_id)
    except Exception:                                   # noqa: BLE001
        pass


def _ensure_outsider(client, admin_id):
    """Somebody in the workspace who was never invited to the test boards."""
    email = "group.bin.outsider@cityos.test"
    for u in client.get("/api/users", headers=AS(admin_id)).json():
        if u.get("email") == email:
            return u["id"]
    r = client.post("/api/users", json={"name": "זר לסל הקבוצות", "email": email,
                                        "role": "member"}, headers=AS(admin_id))
    assert r.status_code == 200, r.text
    return r.json()["id"]


@pytest.fixture
def furnished(client, admin_id, member_id, guinea_id):
    """A board with three groups; the middle one, «בביצוע», holds two items
    (one with a sub-item). member_id is a viewer, guinea_id an editor."""
    bid = _board(client, admin_id, "לוח סל קבוצות")
    try:
        _invite(client, bid, admin_id, member_id, "viewer")
        _invite(client, bid, admin_id, guinea_id, "editor")
        g = _group_named(client, bid, admin_id, "בביצוע")
        a = _item(client, bid, admin_id, "פריט א", g["id"])
        b = _item(client, bid, admin_id, "פריט ב", g["id"])
        s = _sub(client, a, admin_id, "תת של א")
        yield {"bid": bid, "group": g, "items": [a, b], "sub": s,
               "order": [x["name"] for x in _groups(client, bid, admin_id)]}
    finally:
        _drop_board(client, bid, admin_id)


# ── delete ─────────────────────────────────────────────────────────────────

def test_deleting_a_group_answers_what_went_to_the_bin(client, admin_id, furnished):
    gid = furnished["group"]["id"]
    try:
        r = _delete_group(client, gid, admin_id)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["status"] == "deleted"
        assert body["id"] == gid
        assert body["name"] == "בביצוע"
        assert body["items"] == 2, "the count is of top-level items, sub-items ride along"
        assert body["restorable_until_days"] == cityos_main.RECYCLE_BIN_DAYS == 60
        assert isinstance(body["automations_suspended"], int)
    finally:
        _quiet_restore(client, gid, admin_id)


def test_a_deleted_group_and_its_items_leave_the_board(client, admin_id, furnished):
    gid = furnished["group"]["id"]
    try:
        assert _delete_group(client, gid, admin_id).status_code == 200
        board = _board_json(client, furnished["bid"], admin_id)
        assert gid not in [g["id"] for g in board["groups"]]
        ids = {t["id"] for t in board["tasks"]}
        subs = {s["id"] for t in board["tasks"] for s in (t.get("subtasks") or [])}
        for tid in furnished["items"]:
            assert tid not in ids, "an item of the binned group is still on the board"
        assert furnished["sub"] not in subs | ids
        counts = board.get("group_counts") or {}
        assert str(gid) not in counts, counts
        assert not counts.get("null"), (
            "the items fell into «ללא קבוצה» — that is the old behaviour")
    finally:
        _quiet_restore(client, gid, admin_id)


def test_the_items_go_to_the_bin_not_out_of_existence(client, admin_id, furnished):
    gid = furnished["group"]["id"]
    try:
        assert _delete_group(client, gid, admin_id).status_code == 200
        for tid in furnished["items"] + [furnished["sub"]]:
            row = _raw_task(tid)
            assert row is not None, "an item was destroyed with its group"
            assert row.deleted_at is not None
            assert row.group_id == gid, "the item let go of the group it will come back with"
            assert row.deleted_with_group == gid
        g = _raw_group(gid)
        assert g is not None and g.deleted_at is not None and g.deleted_by == admin_id
    finally:
        _quiet_restore(client, gid, admin_id)


def test_the_bin_lists_the_group_and_not_its_items_separately(client, admin_id, furnished):
    gid = furnished["group"]["id"]
    try:
        assert _delete_group(client, gid, admin_id).status_code == 200
        trash = _trash(client, furnished["bid"], admin_id)
        groups = trash["groups"]
        assert [g["id"] for g in groups] == [gid]
        row = groups[0]
        assert row["name"] == "בביצוע"
        assert row["color"] == furnished["group"]["color"]
        assert row["deleted_at"]
        assert row["deleted_by_name"]
        assert row["item_count"] == 2
        listed = {i["id"] for i in trash["items"]}
        assert not listed & set(furnished["items"]), (
            "an item that went with its group is offered on its own as well")
    finally:
        _quiet_restore(client, gid, admin_id)


def test_an_unknown_group_cannot_be_deleted(client, admin_id):
    assert _delete_group(client, 987654321, admin_id).status_code == 404


# ── restore ────────────────────────────────────────────────────────────────

def test_restore_puts_the_group_back_where_it_stood_with_its_items(
        client, admin_id, furnished):
    bid, gid = furnished["bid"], furnished["group"]["id"]
    assert _delete_group(client, gid, admin_id).status_code == 200
    try:
        r = _restore_group(client, gid, admin_id)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["status"] == "restored"
        assert body["id"] == gid and body["name"] == "בביצוע"
        assert body["items"] == 2
        assert body["automations_still_paused"] == []

        board = _board_json(client, bid, admin_id)
        assert [g["name"] for g in board["groups"]] == furnished["order"], \
            "the group did not come back at its position"
        back = next(g for g in board["groups"] if g["id"] == gid)
        assert back["color"] == furnished["group"]["color"]
        tasks = {t["id"]: t for t in board["tasks"]}
        for tid in furnished["items"]:
            assert tid in tasks and tasks[tid]["group_id"] == gid
        subs = [s["id"] for s in (tasks[furnished["items"][0]].get("subtasks") or [])]
        assert subs == [furnished["sub"]], "the sub-item did not come back with its parent"
        assert (board.get("group_counts") or {}).get(str(gid)) == 2
        trash = _trash(client, bid, admin_id)
        assert trash["groups"] == [] and trash["items"] == []
        for tid in furnished["items"] + [furnished["sub"]]:
            assert _raw_task(tid).deleted_with_group is None
    finally:
        _quiet_restore(client, gid, admin_id)


def test_an_item_deleted_before_its_group_stays_in_the_bin_after_the_restore(
        client, admin_id, furnished):
    bid, gid = furnished["bid"], furnished["group"]["id"]
    alone = _item(client, bid, admin_id, "נמחק לבד קודם", gid)
    assert client.delete(f"/api/tasks/{alone}", headers=AS(admin_id)).status_code == 200
    stamped = _raw_task(alone).deleted_at
    try:
        r = _delete_group(client, gid, admin_id)
        assert r.status_code == 200, r.text
        assert r.json()["items"] == 2, "an already-binned item was counted as moved"
        assert _raw_task(alone).deleted_at == stamped, \
            "the group's deletion overwrote the item's own"
        assert _raw_task(alone).deleted_with_group is None
        assert alone in {i["id"] for i in _trash(client, bid, admin_id)["items"]}, \
            "an item deleted on its own is no longer offered on its own"

        assert _restore_group(client, gid, admin_id).status_code == 200
        on_board = {t["id"] for t in _board_json(client, bid, admin_id)["tasks"]}
        assert alone not in on_board, "the group's restore undid a separate deletion"
        assert _raw_task(alone).deleted_at == stamped
        assert alone in {i["id"] for i in _trash(client, bid, admin_id)["items"]}
    finally:
        _quiet_restore(client, gid, admin_id)
        client.post(f"/api/tasks/{alone}/restore", json={}, headers=AS(admin_id))


def test_restoring_a_group_that_is_not_in_the_bin_says_so(client, admin_id, furnished):
    gid = furnished["group"]["id"]
    r = _restore_group(client, gid, admin_id)
    assert r.status_code == 404
    assert r.json()["detail"] == "הקבוצה אינה בסל המחזור"
    r = _restore_group(client, 987654321, admin_id)
    assert r.status_code == 404
    assert r.json()["detail"] == "הקבוצה אינה בסל המחזור"


def test_an_item_restored_alone_while_its_group_is_binned_lands_in_a_live_group(
        client, admin_id, furnished):
    bid, gid = furnished["bid"], furnished["group"]["id"]
    alone = _item(client, bid, admin_id, "חוזר לבד", gid)
    assert client.delete(f"/api/tasks/{alone}", headers=AS(admin_id)).status_code == 200
    try:
        assert _delete_group(client, gid, admin_id).status_code == 200
        r = client.post(f"/api/tasks/{alone}/restore", json={}, headers=AS(admin_id))
        assert r.status_code == 200, r.text
        body = r.json()
        live = {g["id"] for g in _groups(client, bid, admin_id)}
        assert body["group_id"] in live, "restored into a group nobody can see"
        assert body["group_id"] != gid
        assert body["moved_to_group"], body
        row = {t["id"]: t for t in _board_json(client, bid, admin_id)["tasks"]}[alone]
        assert row["group_id"] == body["group_id"]
    finally:
        _quiet_restore(client, gid, admin_id)


# ── automations ────────────────────────────────────────────────────────────

def test_a_rule_on_the_group_is_paused_and_stays_paused_after_the_restore(
        client, admin_id, furnished):
    bid, gid = furnished["bid"], furnished["group"]["id"]
    r = client.post(f"/api/boards/{bid}/automations",
                    json={"recipe_id": "status_move_group",
                          "config": {"t_status": "done", "a_group": gid}},
                    headers=AS(admin_id))
    assert r.status_code == 200, r.text
    rule = r.json()
    try:
        d = _delete_group(client, gid, admin_id)
        assert d.status_code == 200, d.text
        assert d.json()["automations_suspended"] >= 1
        with Session(cityos_main.engine) as db:
            assert db.query(Automation).get(rule["id"]).status == "paused_error"

        r = _restore_group(client, gid, admin_id)
        assert r.status_code == 200, r.text
        paused = r.json()["automations_still_paused"]
        assert rule["id"] in [p["id"] for p in paused], paused
        assert all("name" in p for p in paused)
        with Session(cityos_main.engine) as db:
            assert db.query(Automation).get(rule["id"]).status == "paused_error", \
                "the restore switched a paused rule back on by itself"
    finally:
        _quiet_restore(client, gid, admin_id)


def test_a_binned_group_is_not_a_target_an_automation_can_rely_on(
        client, admin_id, furnished):
    bid, gid = furnished["bid"], furnished["group"]["id"]
    cfg = {"recipe_id": "status_move_group",
           "config": {"t_status": "done", "a_group": gid}}
    ok = client.post(f"/api/boards/{bid}/automations/validate", json=cfg,
                     headers=AS(admin_id))
    assert ok.status_code == 200, ok.text
    assert ok.json().get("blockers") == [], ok.json()
    try:
        assert _delete_group(client, gid, admin_id).status_code == 200
        r = client.post(f"/api/boards/{bid}/automations/validate", json=cfg,
                        headers=AS(admin_id))
        assert r.status_code == 200, r.text
        j = r.json()
        problems = (j.get("errors") or []) + (j.get("blockers") or [])
        assert problems, "a rule into a binned group validates as healthy"
        # and the board list the cross-board pickers read does not offer it
        boards = client.get("/api/boards", headers=AS(admin_id)).json()
        mine = next(b for b in boards if b["id"] == bid)
        assert gid not in [g["id"] for g in mine.get("groups") or []]
    finally:
        _quiet_restore(client, gid, admin_id)


# ── nowhere to choose it ───────────────────────────────────────────────────

def test_a_binned_group_is_not_a_move_target(client, admin_id, furnished):
    bid, gid = furnished["bid"], furnished["group"]["id"]
    other = _group_named(client, bid, admin_id, "בתכנון")["id"]
    mover = _item(client, bid, admin_id, "מועבר", other)
    try:
        assert _delete_group(client, gid, admin_id).status_code == 200
        r = client.post(f"/api/tasks/{mover}/move", json={"group_id": gid},
                        headers=AS(admin_id))
        assert r.status_code == 404, r.text
        r = client.post(f"/api/boards/{bid}/items/move",
                        json={"ids": [mover], "group_id": gid}, headers=AS(admin_id))
        assert r.status_code == 404, r.text
        assert _raw_task(mover).group_id == other
        r = client.post("/api/tasks", json={"board_id": bid, "title": "לקבוצה שבסל",
                                            "group_id": gid}, headers=AS(admin_id))
        if r.status_code == 200:
            made = r.json()["id"]
            assert _raw_task(made).group_id != gid, \
                "a new item was filed into a group that is in the bin"
        else:
            assert 400 <= r.status_code < 500, r.text
    finally:
        _quiet_restore(client, gid, admin_id)


def test_a_form_does_not_land_in_a_binned_group(client, admin_id, furnished):
    bid, gid = furnished["bid"], furnished["group"]["id"]
    r = client.post(f"/api/boards/{bid}/forms", json={"name": "טופס סל"},
                    headers=AS(admin_id))
    assert r.status_code == 200, r.text
    fid = r.json()["id"]
    assert client.patch(f"/api/forms/{fid}", json={"target_group_id": gid},
                        headers=AS(admin_id)).status_code == 200
    try:
        assert _delete_group(client, gid, admin_id).status_code == 200
        with Session(cityos_main.engine) as db:
            f = db.query(FormView).filter(FormView.id == fid).first()
            assert f.target_group_id != gid, "the form still lands in the binned group"
        r = client.patch(f"/api/forms/{fid}", json={"target_group_id": gid},
                         headers=AS(admin_id))
        assert r.status_code in (400, 404), r.text
    finally:
        _quiet_restore(client, gid, admin_id)


# ── who may ────────────────────────────────────────────────────────────────

def test_a_viewer_can_neither_delete_nor_restore_a_group(
        client, admin_id, member_id, furnished):
    gid = furnished["group"]["id"]
    assert _delete_group(client, gid, member_id).status_code == 403
    assert _raw_group(gid).deleted_at is None
    assert _delete_group(client, gid, admin_id).status_code == 200
    try:
        assert _restore_group(client, gid, member_id).status_code == 403
        assert _raw_group(gid).deleted_at is not None
    finally:
        _quiet_restore(client, gid, admin_id)


def test_a_non_member_is_refused_every_group_bin_action(client, admin_id, furnished):
    outsider = _ensure_outsider(client, admin_id)
    bid, gid = furnished["bid"], furnished["group"]["id"]
    assert _delete_group(client, gid, outsider).status_code in (403, 404)
    assert _delete_group(client, gid, admin_id).status_code == 200
    try:
        assert _restore_group(client, gid, outsider).status_code in (403, 404)
        assert client.delete(f"/api/boards/{bid}/trash/groups/{gid}",
                             headers=AS(outsider)).status_code in (403, 404)
        assert client.get(f"/api/boards/{bid}/trash",
                          headers=AS(outsider)).status_code in (403, 404)
        assert _raw_group(gid) is not None
    finally:
        _quiet_restore(client, gid, admin_id)


def test_an_editor_can_delete_and_restore_but_not_purge(
        client, admin_id, guinea_id, furnished):
    bid, gid = furnished["bid"], furnished["group"]["id"]
    assert _delete_group(client, gid, guinea_id).status_code == 200
    try:
        r = client.delete(f"/api/boards/{bid}/trash/groups/{gid}", headers=AS(guinea_id))
        assert r.status_code == 403, r.text
        assert r.json()["detail"] == "רק מנהל הלוח יכול למחוק לצמיתות"
        assert _raw_group(gid) is not None, "an editor destroyed a group"
        r = _restore_group(client, gid, guinea_id)
        assert r.status_code == 200, r.text
    finally:
        _quiet_restore(client, gid, admin_id)


def test_the_actor_comes_from_the_transport_not_from_a_parameter(
        client, admin_id, member_id, guinea_id, furnished):
    """Naming the board admin in actor_id/user_id buys a viewer or an editor
    nothing — the header says who is acting (invariant 2)."""
    bid, gid = furnished["bid"], furnished["group"]["id"]
    r = client.delete(f"/api/groups/{gid}?actor_id={admin_id}&user_id={admin_id}",
                      headers=AS(member_id))
    assert r.status_code == 403, "a viewer deleted a group by naming the admin"
    assert _raw_group(gid).deleted_at is None
    assert _delete_group(client, gid, admin_id).status_code == 200
    try:
        r = client.post(f"/api/groups/{gid}/restore?actor_id={admin_id}",
                        json={"actor_id": admin_id, "user_id": admin_id},
                        headers=AS(member_id))
        assert r.status_code == 403, "a viewer restored a group by naming the admin"
        r = client.delete(f"/api/boards/{bid}/trash/groups/{gid}?actor_id={admin_id}",
                          headers=AS(guinea_id))
        assert r.status_code == 403, "an editor purged a group by naming the admin"
        assert _raw_group(gid) is not None
        for call in (lambda: client.post(f"/api/groups/{gid}/restore", json={},
                                         headers={"X-CityOS-User": ""}),
                     lambda: client.delete(f"/api/boards/{bid}/trash/groups/{gid}",
                                           headers={"X-CityOS-User": ""})):
            assert call().status_code in (401, 403)
        assert _raw_group(gid).deleted_at is not None
    finally:
        _quiet_restore(client, gid, admin_id)


# ── purge ──────────────────────────────────────────────────────────────────

def _fk_on(dbapi_con, _rec):
    cur = dbapi_con.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


@pytest.fixture
def strict_fks():
    """SQLite with its foreign keys enforced, as the deployed Postgres is —
    the same fixture as test_automation_delete_under_foreign_keys.py, and for
    the same reason: the pool is emptied on the way in and out because the
    pragma is per connection."""
    event.listen(cityos_main.engine, "connect", _fk_on)
    cityos_main.engine.dispose()
    with Session(cityos_main.engine) as db:
        assert db.execute(text("PRAGMA foreign_keys")).scalar() == 1
    try:
        yield
    finally:
        event.remove(cityos_main.engine, "connect", _fk_on)
        cityos_main.engine.dispose()


def test_a_board_admin_purges_a_binned_group_and_nothing_points_at_it(
        client, admin_id, furnished, strict_fks):
    bid, gid = furnished["bid"], furnished["group"]["id"]
    alone = _item(client, bid, admin_id, "נמחק לבד ונשאר", gid)
    assert client.delete(f"/api/tasks/{alone}", headers=AS(admin_id)).status_code == 200
    r = client.post(f"/api/boards/{bid}/forms", json={"name": "טופס לפני השמדה"},
                    headers=AS(admin_id))
    assert r.status_code == 200, r.text
    assert client.patch(f"/api/forms/{r.json()['id']}", json={"target_group_id": gid},
                        headers=AS(admin_id)).status_code == 200
    assert _delete_group(client, gid, admin_id).status_code == 200

    r = client.delete(f"/api/boards/{bid}/trash/groups/{gid}", headers=AS(admin_id))
    assert r.status_code == 200, (
        r.text + " — on Postgres this is the tasks_group_id_fkey refusal")
    body = r.json()
    assert body == {"status": "purged", "id": gid, "items": 2}, body
    assert _raw_group(gid) is None
    for tid in furnished["items"] + [furnished["sub"]]:
        assert _raw_task(tid) is None, "an item outlived the group it was purged with"
    with Session(cityos_main.engine) as db:
        left = (db.query(Task.id).execution_options(include_deleted=True)
                  .filter(Task.group_id == gid).all())
        assert left == [], f"tasks still point at the purged group: {left}"
        assert db.query(FormView).filter(FormView.target_group_id == gid).count() == 0
    # the item deleted on its own is still the bin's, just no longer the group's
    still = _raw_task(alone)
    assert still is not None and still.deleted_at is not None
    trash = _trash(client, bid, admin_id)
    assert trash["groups"] == []
    assert _restore_group(client, gid, admin_id).status_code == 404


def test_a_purge_of_a_group_that_is_not_in_the_bin_is_refused(client, admin_id, furnished):
    bid, gid = furnished["bid"], furnished["group"]["id"]
    r = client.delete(f"/api/boards/{bid}/trash/groups/{gid}", headers=AS(admin_id))
    assert r.status_code == 404, r.text
    assert _raw_group(gid).deleted_at is None
    r = client.delete(f"/api/boards/{bid}/trash/groups/987654321", headers=AS(admin_id))
    assert r.status_code == 404


def test_a_group_past_its_retention_is_purged_when_the_bin_is_read(
        client, admin_id, furnished):
    bid, gid = furnished["bid"], furnished["group"]["id"]
    assert _delete_group(client, gid, admin_id).status_code == 200
    try:
        old = datetime.utcnow() - timedelta(days=cityos_main.RECYCLE_BIN_DAYS + 1)
        with Session(cityos_main.engine) as db:
            db.query(Group).execution_options(include_deleted=True) \
              .filter(Group.id == gid).update({Group.deleted_at: old},
                                              synchronize_session=False)
            db.query(Task).execution_options(include_deleted=True) \
              .filter(Task.deleted_with_group == gid).update({Task.deleted_at: old},
                                                             synchronize_session=False)
            db.commit()
        trash = _trash(client, bid, admin_id)
        assert gid not in [g["id"] for g in trash["groups"]]
        assert _raw_group(gid) is None, "an expired group outlived its window"
        for tid in furnished["items"] + [furnished["sub"]]:
            assert _raw_task(tid) is None
        with Session(cityos_main.engine) as db:
            assert (db.query(Task.id).execution_options(include_deleted=True)
                      .filter(Task.group_id == gid).count()) == 0
    finally:
        _quiet_restore(client, gid, admin_id)


# ── invariant 1: the columns reach a database that already exists ──────────

_NEW_COLUMNS = {"groups": ("deleted_at", "deleted_by"),
                "tasks": ("deleted_with_group",)}


def test_the_new_columns_are_added_to_an_existing_sqlite_database(monkeypatch):
    """create_all does not add a column to a table that is already there. A
    copy of the suite's database is taken back to before this feature — the
    three columns removed by the create-copy-drop-rename SQLite needs — and
    the startup migration run against it."""
    tmp = tempfile.mkdtemp(prefix="group-bin-migrate-")
    path = os.path.join(tmp, "old.db")
    src = sqlite3.connect(cityos_main.engine.url.database)
    dst = sqlite3.connect(path)
    try:
        src.backup(dst)
        for table, gone in _NEW_COLUMNS.items():
            cols = [r[1] for r in dst.execute(f"PRAGMA table_info({table})")]
            keep = ", ".join(c for c in cols if c not in gone)
            dst.execute(f"CREATE TABLE {table}__old AS SELECT {keep} FROM {table}")
            dst.execute(f"DROP TABLE {table}")
            dst.execute(f"ALTER TABLE {table}__old RENAME TO {table}")
            left = {r[1] for r in dst.execute(f"PRAGMA table_info({table})")}
            assert not left & set(gone), "the old-schema copy still has the columns"
        dst.commit()
    finally:
        src.close()
        dst.close()

    old_engine = create_engine(f"sqlite:///{path}")
    monkeypatch.setattr(cityos_main, "engine", old_engine)
    try:
        cityos_main._migrate()
        with old_engine.connect() as conn:
            for table, wanted in _NEW_COLUMNS.items():
                have = {r[1] for r in conn.execute(text(f"PRAGMA table_info({table})"))}
                for col in wanted:
                    assert col in have, f"{table}.{col} is missing on an existing database"
    finally:
        old_engine.dispose()


def test_the_new_columns_are_in_the_postgres_migrations():
    """Postgres takes the same columns from its own list — the suite cannot
    run it, so the list itself is what is read."""
    src = open(MAIN_PY, encoding="utf-8").read()
    for table, cols in _NEW_COLUMNS.items():
        for col in cols:
            pat = rf"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col}\b"
            assert re.search(pat, src), f"no Postgres migration for {table}.{col}"
