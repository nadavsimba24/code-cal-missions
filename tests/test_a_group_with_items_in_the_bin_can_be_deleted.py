"""קבוצה שיש לה פריטים בסל המחזור נמחקת, ואינה מחזירה «שגיאה במחיקה».

Board 294 in production, 2026-11-29: deleting «בטיפול» answered 500 and the
screen said «שגיאה במחיקה». The route then destroyed the group after moving its
items to "ללא קבוצה" — but it found them with an ORM select, and
_hide_deleted_tasks takes the recycle bin out of every select. A trashed item
kept its group_id, and Postgres refused the DELETE on tasks_group_id_fkey.

Since 2026-12-01 deleting a group no longer destroys it: the group goes to the
board's recycle bin with its live items (test_group_recycle_bin.py). The row is
still there, so an item binned earlier keeps pointing at it — correctly, it is
the group that item would come back to. The foreign-key trap moved to the
PURGE: when the group is destroyed for good, nothing — the bin included — may
still point at it. SQLite, which the suite runs on, does not enforce that key,
so the 500 itself cannot be reproduced here; what is pinned is its cause. A
form whose submissions land in the group holds the same key and is pinned
with it: it must not keep landing in a group that is in the bin.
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


def test_an_item_binned_earlier_keeps_its_group_while_the_group_is_in_the_bin_and_lets_go_at_purge(
        client, admin_id):
    bid = _board(client, admin_id, "לוח מחיקת קבוצה עם סל")
    gid = _group(client, bid, admin_id, "בטיפול")
    live = _add(client, bid, admin_id, "חי", gid)
    binned = _add(client, bid, admin_id, "בסל", gid)
    assert client.delete(f"/api/tasks/{binned}",
                         headers=AS(admin_id)).status_code == 200

    r = client.delete(f"/api/groups/{gid}", headers=AS(admin_id))
    assert r.status_code == 200, r.text

    def rows():
        with Session(cityos_main.engine) as db:
            return {t.id: (t.group_id, t.deleted_at, t.deleted_with_group)
                    for t in db.query(Task).execution_options(include_deleted=True)
                    .filter(Task.id.in_([live, binned])).all()}

    with Session(cityos_main.engine) as db:
        g = (db.query(Group).execution_options(include_deleted=True)
               .filter(Group.id == gid).first())
        assert g is not None and g.deleted_at is not None, "the group was destroyed, not binned"
    now = rows()
    assert now[binned][0] == gid, "the item binned earlier let go of a group that still exists"
    assert now[binned][1] is not None and now[binned][2] is None, \
        "the item binned earlier was taken over by the group's deletion"
    assert now[live][0] == gid and now[live][2] == gid, "the live item did not go with its group"

    r = client.delete(f"/api/boards/{bid}/trash/groups/{gid}", headers=AS(admin_id))
    assert r.status_code == 200, r.text
    with Session(cityos_main.engine) as db:
        assert (db.query(Group).execution_options(include_deleted=True)
                  .filter(Group.id == gid).first()) is None
        pointing = (db.query(Task.id).execution_options(include_deleted=True)
                      .filter(Task.group_id == gid).all())
    assert pointing == [], (
        "a task still points at the purged group — on Postgres that is the "
        "foreign-key refusal behind «שגיאה במחיקה»")
    after = rows()
    assert live not in after, "the group's own item outlived its purge"
    assert after[binned][1] is not None, "the item binned on its own left the bin"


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
