"""קבוצה שיש לה פריטים בסל המחזור נמחקת, ואינה מחזירה «שגיאה במחיקה».

Board 294 in production, 2026-11-29: deleting «בטיפול» answered 500 and the
screen said «שגיאה במחיקה». The route moves the group's items to "ללא
קבוצה" before deleting it — but it found them with an ORM select, and
_hide_deleted_tasks takes the recycle bin out of every select. A trashed item
kept its group_id, and Postgres refused the DELETE on tasks_group_id_fkey.

SQLite, which the suite runs on, does not enforce that key, so the 500 itself
cannot be reproduced here. What is pinned is its cause: after the delete,
nothing — the bin included — still points at the group. A form whose
submissions land in the group holds the same key and is pinned with it.
"""
from sqlalchemy.orm import Session

import main as cityos_main
from models import FormView, Group, Task

AS = lambda uid: {"X-CityOS-User": str(uid)}


def _board(client, admin_id, name):
    return client.post("/api/boards",
                       json={"name": name, "user_id": admin_id}).json()["id"]


def _group(client, bid, admin_id, name):
    return client.post("/api/groups",
                       json={"board_id": bid, "name": name,
                             "actor_id": admin_id}).json()["id"]


def _add(client, bid, admin_id, title, gid):
    r = client.post("/api/tasks", json={"board_id": bid, "title": title,
                                        "user_id": admin_id, "group_id": gid})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_an_item_in_the_bin_lets_go_of_the_group_that_is_deleted(client, admin_id):
    bid = _board(client, admin_id, "לוח מחיקת קבוצה עם סל")
    gid = _group(client, bid, admin_id, "בטיפול")
    live = _add(client, bid, admin_id, "חי", gid)
    binned = _add(client, bid, admin_id, "בסל", gid)
    assert client.delete(f"/api/tasks/{binned}",
                         headers=AS(admin_id)).status_code == 200

    r = client.delete(f"/api/groups/{gid}", headers=AS(admin_id))
    assert r.status_code == 200, r.text

    with Session(cityos_main.engine) as db:
        assert db.query(Group).filter(Group.id == gid).first() is None
        rows = {t.id: t for t in db.query(Task).execution_options(include_deleted=True)
                .filter(Task.id.in_([live, binned])).all()}
        assert rows[live].group_id is None
        assert rows[binned].group_id is None, (
            "the trashed item still points at the deleted group — on Postgres "
            "that is the foreign-key refusal behind «שגיאה במחיקה»")
        assert rows[binned].deleted_at is not None, "and it is still in the bin"


def test_a_form_that_lands_in_the_group_moves_to_the_first_group_left(
        client, admin_id):
    bid = _board(client, admin_id, "לוח מחיקת קבוצה עם טופס")
    gid = _group(client, bid, admin_id, "יעד הטופס")
    r = client.post(f"/api/boards/{bid}/forms", json={"name": "טופס"},
                    headers=AS(admin_id))
    assert r.status_code == 200, r.text
    fid = r.json()["id"]
    assert client.patch(f"/api/forms/{fid}", json={"target_group_id": gid},
                        headers=AS(admin_id)).status_code == 200
    with Session(cityos_main.engine) as db:
        assert db.query(FormView).filter(FormView.id == fid).first() \
                 .target_group_id == gid
        left = (db.query(Group).filter(Group.board_id == bid, Group.id != gid)
                  .order_by(Group.position, Group.id).first())
        left_id = left.id if left else None

    assert client.delete(f"/api/groups/{gid}",
                         headers=AS(admin_id)).status_code == 200
    with Session(cityos_main.engine) as db:
        f = db.query(FormView).filter(FormView.id == fid).first()
        assert f.target_group_id == left_id, (
            "the form still lands in a group that no longer exists")
