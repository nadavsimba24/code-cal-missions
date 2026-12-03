"""The built-in אחראים changes on every ticked item too.

Asked for on 2026-12-03 as "בכל סוג עמודה": with several items ticked, a
change in one of them applies to all of them. Every column already did that
(test_bulk_edit_selected_items) except the built-in אחראים, whose circles write
through POST /api/tasks/{id}/assignees one person at a time — so ticking forty
items and adding דנה to one of them added her to that one.

Pinned here, for field "assignees" of POST /api/boards/{id}/bulk-update:

- every ticked item ends with exactly the people the edited one has — the
  whole set, as a people column is written in bulk — as ONE batch;
- a person who may not be put on an item (not on the board) skips the item
  with the reason, and the rest of the batch is written;
- whoever is newly on an item is told, as the single route tells them;
- one undo puts every item's people back, and an item changed since is left;
- the log reads the row as names (Chat.transVal reads `name`);
- a value that is not a list of ids is one 400, never a 500.
"""
import json

from sqlalchemy.orm import Session

import main as cityos_main
from models import AuditLog, Notification, Task
from test_bulk_edit_selected_items import (AS, _bulk, _items, _undo, board, people)  # noqa: F401


def _people_of(tid):
    with Session(cityos_main.engine) as db:
        t = db.query(Task).filter(Task.id == tid).first()
        return sorted(u.id for u in t.assignees)


def test_every_ticked_item_gets_the_same_people_as_one_batch(client, admin_id, board, people):
    ids = _items(client, admin_id, board, 3)
    want = sorted([people["editor"], people["other_editor"]])
    r = _bulk(client, board, admin_id, ids, "assignees", want)
    assert r.status_code == 200, r.text
    j = r.json()
    assert sorted(j["updated"]) == sorted(ids) and j["skipped"] == [], j
    for tid in ids:
        assert _people_of(tid) == want
    with Session(cityos_main.engine) as db:
        rows = db.query(AuditLog).filter(AuditLog.entity_id.in_(ids),
                                         AuditLog.field_name == "assignees").all()
        assert len(rows) == 3
        assert {(r.origin or {}).get("batch") for r in rows} == {j["batch_id"]}
        # names in the row, so the log prints people and not numbers
        assert all(x.get("name") for x in json.loads(rows[0].new_value)), rows[0].new_value


def test_the_whole_set_is_written_so_an_empty_one_clears_them(client, admin_id, board, people):
    ids = _items(client, admin_id, board, 2)
    _bulk(client, board, admin_id, ids, "assignees", [people["editor"]])
    r = _bulk(client, board, admin_id, ids, "assignees", [])
    assert r.status_code == 200, r.text
    assert all(_people_of(t) == [] for t in ids)


def test_an_item_already_holding_the_people_is_unchanged(client, admin_id, board, people):
    ids = _items(client, admin_id, board, 2)
    _bulk(client, board, admin_id, ids[:1], "assignees", [people["editor"]])
    r = _bulk(client, board, admin_id, ids, "assignees", [people["editor"]]).json()
    assert r["unchanged"] == [ids[0]] and r["updated"] == [ids[1]], r


def test_a_person_not_on_the_board_skips_the_items_with_the_reason(client, admin_id, board, people):
    ids = _items(client, admin_id, board, 2)
    r = _bulk(client, board, admin_id, ids, "assignees", [people["stranger"]])
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["updated"] == [] and len(j["skipped"]) == 2, j
    assert all("חבר" in s["reason"] for s in j["skipped"]), j["skipped"]
    assert all(_people_of(t) == [] for t in ids)


def test_whoever_is_newly_on_an_item_is_told(client, admin_id, board, people):
    ids = _items(client, admin_id, board, 2)
    with Session(cityos_main.engine) as db:
        before = db.query(Notification).filter(Notification.user_id == people["editor"],
                                               Notification.task_id.in_(ids)).count()
    _bulk(client, board, admin_id, ids, "assignees", [people["editor"]])
    with Session(cityos_main.engine) as db:
        after = db.query(Notification).filter(Notification.user_id == people["editor"],
                                              Notification.task_id.in_(ids)).count()
    assert after - before == 2


def test_one_undo_puts_every_item_s_people_back(client, admin_id, board, people):
    ids = _items(client, admin_id, board, 3)
    _bulk(client, board, admin_id, ids, "assignees", [people["editor"]])
    batch = _bulk(client, board, admin_id, ids, "assignees", [people["other_editor"]]).json()["batch_id"]
    # one item changed by hand since: undo must not overwrite it
    client.post(f"/api/tasks/{ids[0]}/assignees", headers=AS(admin_id),
                json={"user_id": people["editor"], "action": "add"})
    r = _undo(client, board, admin_id, batch)
    assert r.status_code == 200, r.text
    j = r.json()
    assert sorted(j["reverted"]) == sorted(ids[1:]), j
    assert [s["id"] for s in j["skipped"]] == [ids[0]], j
    assert _people_of(ids[1]) == [people["editor"]] and _people_of(ids[2]) == [people["editor"]]
    assert _people_of(ids[0]) == sorted([people["editor"], people["other_editor"]])


def test_a_value_that_is_not_a_list_of_people_is_one_refusal(client, admin_id, board):
    ids = _items(client, admin_id, board, 2)
    for bad in ("דנה", [True], ["5"], {"id": 1}):
        r = _bulk(client, board, admin_id, ids, "assignees", bad)
        assert r.status_code == 400, (bad, r.status_code, r.text)


# ── where the circles ARE the access ────────────────────────────────────────
import pytest  # noqa: E402

from test_a_board_role_can_reach_only_assigned_items import _assign, _item, _user  # noqa: E402


@pytest.fixture
def own_board(client, admin_id):
    """An assigned_editor with two items of their own, on a board whose
    circles are what lets them see an item at all."""
    ae = _user(client, admin_id, "בודק עורך משויכים", "test.assigned.editor@cityos.test")
    r = client.post("/api/boards", headers=AS(admin_id), json={"name": "עריכה מרובה — משויכים"})
    assert r.status_code == 200, r.text
    bid = r.json()["id"]
    try:
        r = client.post(f"/api/boards/{bid}/members", headers=AS(admin_id),
                        json={"user_id": ae, "role": "assigned_editor"})
        assert r.status_code == 200, r.text
        ids = [_item(client, admin_id, bid, f"של העורך {k}") for k in (1, 2)]
        for tid in ids:
            _assign(client, admin_id, tid, ae)
        yield {"id": bid, "ae": ae, "ids": ids}
    finally:
        client.delete(f"/api/boards/{bid}", headers=AS(admin_id))


def test_taking_yourself_out_of_sight_is_not_done_in_bulk(client, own_board):
    """Thirty items gone in one click, with an undo the actor can no longer
    run (it re-checks their access) — so the bulk edit refuses it, with the
    reason, and leaves the items as they were."""
    b = own_board
    r = _bulk(client, b["id"], b["ae"], b["ids"], "assignees", [])
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["updated"] == [] and len(j["skipped"]) == 2, j
    assert all("תסתיר" in s["reason"] for s in j["skipped"]), j["skipped"]
    assert all(_people_of(t) == [b["ae"]] for t in b["ids"])


def test_the_single_route_still_lets_you_step_off_one_item(client, own_board):
    b = own_board
    r = client.post(f"/api/tasks/{b['ids'][0]}/assignees", headers=AS(b["ae"]),
                    json={"user_id": b["ae"], "action": "remove"})
    assert r.status_code == 200, r.text
    assert _people_of(b["ids"][0]) == []


def test_the_log_s_own_undo_does_not_take_off_someone_added_since(client, admin_id, board, people):
    """The circles route writes no log line, so a person added after the row
    is invisible in the log; undoing the row would remove them without a word."""
    tid = _items(client, admin_id, board, 1)[0]
    _bulk(client, board, admin_id, [tid, _items(client, admin_id, board, 1)[0]],
          "assignees", [people["editor"]])
    with Session(cityos_main.engine) as db:
        row = (db.query(AuditLog).filter(AuditLog.entity_id == tid,
                                         AuditLog.field_name == "assignees")
                 .order_by(AuditLog.id.desc()).first())
        row_id = row.id
    client.post(f"/api/tasks/{tid}/assignees", headers=AS(admin_id),
                json={"user_id": people["other_editor"], "action": "add"})
    r = client.post(f"/api/activity/{row_id}/undo", headers=AS(admin_id), json={})
    assert r.status_code == 409, r.text
    assert _people_of(tid) == sorted([people["editor"], people["other_editor"]])


def test_the_log_s_own_undo_puts_the_people_back_when_nothing_moved(client, admin_id, board, people):
    tid = _items(client, admin_id, board, 1)[0]
    _bulk(client, board, admin_id, [tid, _items(client, admin_id, board, 1)[0]],
          "assignees", [people["editor"]])
    with Session(cityos_main.engine) as db:
        row_id = (db.query(AuditLog).filter(AuditLog.entity_id == tid,
                                            AuditLog.field_name == "assignees")
                    .order_by(AuditLog.id.desc()).first()).id
    r = client.post(f"/api/activity/{row_id}/undo", headers=AS(admin_id), json={})
    assert r.status_code == 200, r.text
    assert _people_of(tid) == []
