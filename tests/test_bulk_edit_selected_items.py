"""One edit over many selected items — and taking the whole of it back at once.

"סימון כמה פריטים ואז עושים שינוי באחד מהם — והשינוי חל על כולם." The server
half is POST /api/boards/{id}/bulk-update, which writes one value into one
field of every selected item, and POST .../bulk-update/{batch}/undo, which puts
every item of that edit back.

The rules pinned here, and why each one matters:

- Every item is still written through the single-item path (update_task). A
  second write path would quietly skip whatever the first one enforces — the
  automations below are the visible proof that it did not.
- A selection is routinely a mixture. An item the caller may not edit, cannot
  see, or that lives on another board is SKIPPED with a Hebrew reason, and the
  rest are written. An item on another board is never touched — the board id in
  the URL is not a formality.
- What is wrong for every item alike (no field, unknown board, no access, an
  unknown column, a column that cannot be written in bulk, a status the board
  does not have, a timeline that ends before it starts) is ONE refusal of the
  whole request, not forty identical "skipped" lines — and never a 500.
- An item already holding the value is `unchanged`: nothing was logged for it,
  so there is nothing to undo.
- Who acts is the authenticated caller; a user_id/actor_id in the body names
  nobody (invariant 2, see test_authz.py).
- Undo is offered to the board admin and to the person who made the batch,
  nobody else; it is refused the second time (409); and an item somebody has
  changed by hand since is skipped, never overwritten — undo takes back MY
  change, not theirs.
- The board log folds the batch into one line: every row carries the same
  `batch` and `batch_size`, `can_undo_batch` says who the server would let
  through, and the undo rows carry `batch_undo`.

Every test builds its own board and deletes it in a `finally` (via fixture),
so the suite can be run again and again against the same seeded database.
"""
import pytest
from sqlalchemy.orm import Session

import main as cityos_main
from conftest import join_primary_env
from models import AuditLog, Task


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


def _new_board(client, admin_id, name):
    r = client.post("/api/boards", headers=AS(admin_id),
                    json={"name": name, "workspace_id": 1})
    assert r.status_code == 200, r.text
    return r.json()["id"]


@pytest.fixture
def board(client, admin_id):
    bid = _new_board(client, admin_id, "עריכה מרובה")
    try:
        yield bid
    finally:
        client.delete(f"/api/boards/{bid}", headers=AS(admin_id))


@pytest.fixture
def other_board(client, admin_id):
    bid = _new_board(client, admin_id, "עריכה מרובה — לוח אחר")
    try:
        yield bid
    finally:
        client.delete(f"/api/boards/{bid}", headers=AS(admin_id))


@pytest.fixture
def people(client, admin_id, guinea_id, member_id, board):
    """guinea and member are both editors of the board; the stranger is in the
    workspace but was never invited to it."""
    stranger = _user(client, admin_id, "זר ללוח", "bulk.edit.stranger@cityos.test")
    for uid in (guinea_id, member_id):
        r = client.post(f"/api/boards/{board}/members", headers=AS(admin_id),
                        json={"user_id": uid, "role": "editor"})
        assert r.status_code == 200, r.text
    return {"editor": guinea_id, "other_editor": member_id, "stranger": stranger}


def _items(client, admin_id, bid, n, prefix="פריט"):
    out = []
    for k in range(n):
        r = client.post("/api/tasks", headers=AS(admin_id),
                        json={"board_id": bid, "title": f"{prefix} {k + 1}"})
        assert r.status_code == 200, r.text
        out.append(r.json()["id"])
    return out


def _col(client, admin_id, bid, **spec):
    """Add one column to the board the way the column menu does."""
    cols = client.get(f"/api/boards/{bid}", headers=AS(admin_id)).json()["columns"]
    col = {"id": f"col_{spec['type'][:6]}{len(cols)}", **spec}
    r = client.patch(f"/api/boards/{bid}", headers=AS(admin_id),
                     json={"columns": cols + [col]})
    assert r.status_code == 200, r.text
    return col


def _task(tid):
    with Session(cityos_main.engine) as db:
        t = db.query(Task).filter(Task.id == tid).first()
        return {"status": t.status.value if hasattr(t.status, "value") else t.status,
                "due_date": t.due_date, "cf": dict(t.custom_fields or {}),
                "board_id": t.board_id}


def _bulk(client, bid, uid, ids, field, value, **extra):
    return client.post(f"/api/boards/{bid}/bulk-update", headers=AS(uid),
                       json={"task_ids": ids, "field": field, "value": value, **extra})


def _undo(client, bid, uid, batch):
    return client.post(f"/api/boards/{bid}/bulk-update/{batch}/undo", headers=AS(uid))


def _log(client, bid, uid):
    r = client.get(f"/api/boards/{bid}/activity", headers=AS(uid))
    assert r.status_code == 200, r.text
    return r.json()["activity"]


# ── the happy path ──────────────────────────────────────────────────────────

def test_setting_the_status_of_several_items_writes_all_of_them_as_one_batch(
        client, admin_id, board):
    ids = _items(client, admin_id, board, 3)
    r = _bulk(client, board, admin_id, ids, "status", "done")
    assert r.status_code == 200, r.text
    j = r.json()
    assert sorted(j["updated"]) == sorted(ids)
    assert j["unchanged"] == [] and j["skipped"] == []
    assert len(j["batch_id"]) == 32
    assert {i["id"] for i in j["items"]} == set(ids)
    assert all(i["status"] == "done" for i in j["items"]), j["items"]
    for tid in ids:
        assert _task(tid)["status"] == "done"
    # each item's own audit row is tagged with the one batch and its size
    with Session(cityos_main.engine) as db:
        rows = db.query(AuditLog).filter(
            AuditLog.entity_type == "task", AuditLog.entity_id.in_(ids),
            AuditLog.field_name == "status", AuditLog.action == "update").all()
    tagged = [r for r in rows if isinstance(r.origin, dict) and r.origin.get("batch") == j["batch_id"]]
    assert sorted(r.entity_id for r in tagged) == sorted(ids)
    assert all(r.origin.get("bulk") == 3 for r in tagged)
    assert all(r.changed_by == admin_id for r in tagged)


def test_an_item_already_holding_the_status_is_unchanged_not_updated(client, admin_id, board):
    ids = _items(client, admin_id, board, 3)
    assert client.patch(f"/api/tasks/{ids[0]}", headers=AS(admin_id),
                        json={"status": "done"}).status_code == 200
    j = _bulk(client, board, admin_id, ids, "status", "done").json()
    assert sorted(j["updated"]) == sorted(ids[1:])
    assert j["unchanged"] == [ids[0]]


def test_a_due_date_is_set_on_several_items_and_one_already_holding_it_is_unchanged(
        client, admin_id, board):
    ids = _items(client, admin_id, board, 3)
    when = "2027-01-05T00:00:00Z"
    first = _bulk(client, board, admin_id, ids[:1], "due_date", when).json()
    assert first["updated"] == ids[:1]
    r = _bulk(client, board, admin_id, ids, "due_date", when)
    assert r.status_code == 200, r.text
    j = r.json()
    assert sorted(j["updated"]) == sorted(ids[1:])
    assert j["unchanged"] == [ids[0]]
    for tid in ids:
        assert _task(tid)["due_date"].date().isoformat() == "2027-01-05"


def test_a_custom_date_column_is_set_on_several_items_and_a_held_value_is_unchanged(
        client, admin_id, board):
    ids = _items(client, admin_id, board, 3)
    col = _col(client, admin_id, board, type="date", title="תאריך יעד")
    field = "col:" + col["id"]
    assert _bulk(client, board, admin_id, ids[:1], field, "2027-03-01").json()["updated"] == ids[:1]
    j = _bulk(client, board, admin_id, ids, field, "2027-03-01").json()
    assert sorted(j["updated"]) == sorted(ids[1:])
    assert j["unchanged"] == [ids[0]]
    for tid in ids:
        assert _task(tid)["cf"].get(col["id"]) == "2027-03-01"


def test_a_text_column_and_a_number_column_are_written_on_several_items(client, admin_id, board):
    ids = _items(client, admin_id, board, 3)
    text = _col(client, admin_id, board, type="text", title="הערה")
    num = _col(client, admin_id, board, type="number", title="כמות")
    j = _bulk(client, board, admin_id, ids, "col:" + text["id"], "שלום").json()
    assert sorted(j["updated"]) == sorted(ids)
    assert all(i["custom_fields"].get(text["id"]) == "שלום" for i in j["items"])
    j = _bulk(client, board, admin_id, ids, "col:" + num["id"], 5).json()
    assert sorted(j["updated"]) == sorted(ids)
    for tid in ids:
        assert _task(tid)["cf"].get(text["id"]) == "שלום"
        assert str(_task(tid)["cf"].get(num["id"])) == "5"


def test_a_forwards_timeline_is_written_on_several_items(client, admin_id, board):
    ids = _items(client, admin_id, board, 2)
    tl = _col(client, admin_id, board, type="timeline", title="ציר זמן")
    span = {"from": "2027-01-01", "to": "2027-02-02"}
    j = _bulk(client, board, admin_id, ids, "col:" + tl["id"], span).json()
    assert sorted(j["updated"]) == sorted(ids)
    for tid in ids:
        got = _task(tid)["cf"].get(tl["id"])
        assert got and got.get("from") == "2027-01-01" and got.get("to") == "2027-02-02", got


# ── a selection that is a mixture ────────────────────────────────────────────

def test_an_editor_is_skipped_on_the_item_they_may_only_view_and_the_rest_are_written(
        client, admin_id, board, people):
    ed = people["editor"]
    ids = _items(client, admin_id, board, 3)
    r = client.post(f"/api/tasks/{ids[1]}/permissions", headers=AS(admin_id),
                    json={"user_id": ed, "perm": "view"})
    assert r.status_code == 200, r.text
    r = _bulk(client, board, ed, ids, "status", "done")
    assert r.status_code == 200, r.text
    j = r.json()
    assert sorted(j["updated"]) == sorted([ids[0], ids[2]])
    assert [s["id"] for s in j["skipped"]] == [ids[1]]
    assert j["skipped"][0]["reason"] == "אין לך הרשאת עריכה לפריט זה"
    assert _task(ids[1])["status"] != "done"
    assert _task(ids[0])["status"] == "done" and _task(ids[2])["status"] == "done"


def test_an_item_hidden_from_the_editor_is_answered_as_not_on_the_board(
        client, admin_id, board, people):
    """'you may not edit item N' would confirm that N exists."""
    ed = people["editor"]
    ids = _items(client, admin_id, board, 2)
    client.post(f"/api/tasks/{ids[0]}/permissions", headers=AS(admin_id),
                json={"user_id": ed, "perm": "none"})
    j = _bulk(client, board, ed, ids, "status", "done").json()
    assert j["updated"] == [ids[1]]
    assert j["skipped"] == [{"id": ids[0], "reason": "הפריט לא נמצא בלוח זה"}]
    assert _task(ids[0])["status"] != "done"


def test_a_column_the_editor_may_only_view_skips_every_item_with_that_reason(
        client, admin_id, board, people):
    ed = people["editor"]
    ids = _items(client, admin_id, board, 2)
    col = _col(client, admin_id, board, type="text", title="נעולה")
    r = client.post(f"/api/boards/{board}/columns/{col['id']}/permissions",
                    headers=AS(admin_id), json={"user_id": ed, "perm": "view"})
    assert r.status_code == 200, r.text
    j = _bulk(client, board, ed, ids, "col:" + col["id"], "לא אמור להיכתב").json()
    assert j["updated"] == []
    assert {s["id"] for s in j["skipped"]} == set(ids)
    assert all(s["reason"] == "אין לך הרשאת עריכה לעמודה זו" for s in j["skipped"])
    for tid in ids:
        assert col["id"] not in _task(tid)["cf"]


def test_an_item_from_another_board_in_the_list_is_skipped_and_never_written(
        client, admin_id, board, other_board):
    mine = _items(client, admin_id, board, 2)
    foreign = _items(client, admin_id, other_board, 1, prefix="זר")[0]
    before = _task(foreign)["status"]
    j = _bulk(client, board, admin_id, mine + [foreign, 987654321], "status", "done").json()
    assert sorted(j["updated"]) == sorted(mine)
    skipped = {s["id"]: s["reason"] for s in j["skipped"]}
    assert skipped == {foreign: "הפריט לא נמצא בלוח זה",
                       987654321: "הפריט לא נמצא בלוח זה"}
    after = _task(foreign)
    assert after["status"] == before and after["board_id"] == other_board


# ── refusals of the whole request ───────────────────────────────────────────

def test_a_request_without_a_field_or_without_a_value_is_422(client, admin_id, board):
    ids = _items(client, admin_id, board, 1)
    url = f"/api/boards/{board}/bulk-update"
    assert client.post(url, headers=AS(admin_id), json={"task_ids": ids, "value": "done"}).status_code == 422
    assert client.post(url, headers=AS(admin_id), json={"task_ids": ids, "field": "status"}).status_code == 422
    assert client.post(url, headers=AS(admin_id), json={}).status_code == 422


def test_a_null_value_is_allowed_and_clears_the_field(client, admin_id, board):
    ids = _items(client, admin_id, board, 2)
    col = _col(client, admin_id, board, type="text", title="לניקוי")
    _bulk(client, board, admin_id, ids, "col:" + col["id"], "משהו")
    r = _bulk(client, board, admin_id, ids, "col:" + col["id"], None)
    assert r.status_code == 200, r.text
    assert sorted(r.json()["updated"]) == sorted(ids)
    for tid in ids:
        assert not _task(tid)["cf"].get(col["id"])


def test_an_unknown_board_is_404(client, admin_id):
    r = _bulk(client, 987654321, admin_id, [1], "status", "done")
    assert r.status_code == 404, r.text


def test_someone_with_no_role_on_the_board_is_refused_and_nothing_is_written(
        client, admin_id, board, people):
    ids = _items(client, admin_id, board, 2)
    r = _bulk(client, board, people["stranger"], ids, "status", "done")
    assert r.status_code == 403, r.text
    assert all(_task(t)["status"] != "done" for t in ids)


@pytest.mark.parametrize("ids", [[], "1,2", [1, "2"], [1.5], [True]],
                         ids=["empty", "not-a-list", "a-string-id", "a-float-id", "a-bool-id"])
def test_a_selection_that_is_not_a_list_of_item_ids_is_400(client, admin_id, board, ids):
    r = _bulk(client, board, admin_id, ids, "status", "done")
    assert r.status_code == 400, r.text


def test_more_than_five_hundred_items_is_400(client, admin_id, board):
    r = _bulk(client, board, admin_id, list(range(1, 502)), "status", "done")
    assert r.status_code == 400, r.text


def test_a_field_that_cannot_be_bulk_written_is_400(client, admin_id, board):
    ids = _items(client, admin_id, board, 1)
    for field in ("title", "group_id", "col:", "assignees"):
        r = _bulk(client, board, admin_id, ids, field, "x")
        assert r.status_code == 400, (field, r.text)


def test_an_unknown_column_is_400(client, admin_id, board):
    ids = _items(client, admin_id, board, 1)
    r = _bulk(client, board, admin_id, ids, "col:no_such_column", "x")
    assert r.status_code == 400, r.text


@pytest.mark.parametrize("ctype,value", [
    ("mirror", "x"), ("connect", [1]), ("formula", "x"), ("files", []),
    ("created_at", "2027-01-01"), ("created_by", [1]), ("item_id", "x"),
])
def test_a_column_type_a_bulk_edit_will_not_write_is_400(client, admin_id, board, ctype, value):
    ids = _items(client, admin_id, board, 1)
    col = _col(client, admin_id, board, type=ctype, title=f"עמודת {ctype}")
    r = _bulk(client, board, admin_id, ids, "col:" + col["id"], value)
    assert r.status_code == 400, r.text


def test_a_status_or_priority_the_board_does_not_have_is_400(client, admin_id, board):
    ids = _items(client, admin_id, board, 1)
    assert _bulk(client, board, admin_id, ids, "status", "no_such_status").status_code == 400
    assert _bulk(client, board, admin_id, ids, "priority", "no_such_priority").status_code == 400


def test_a_date_that_is_not_a_date_is_400(client, admin_id, board):
    ids = _items(client, admin_id, board, 1)
    assert _bulk(client, board, admin_id, ids, "due_date", "not-a-date").status_code == 400


def test_a_timeline_that_ends_before_it_starts_is_400_and_nothing_is_written(
        client, admin_id, board):
    ids = _items(client, admin_id, board, 2)
    tl = _col(client, admin_id, board, type="timeline", title="ציר זמן")
    r = _bulk(client, board, admin_id, ids, "col:" + tl["id"],
              {"from": "2027-02-02", "to": "2027-01-01"})
    assert r.status_code == 400, r.text
    for tid in ids:
        assert not _task(tid)["cf"].get(tl["id"])


# ── identity comes from the transport ───────────────────────────────────────

def test_a_user_id_or_actor_id_in_the_body_does_not_change_who_is_acting(
        client, admin_id, board, people):
    ed = people["editor"]
    ids = _items(client, admin_id, board, 2)
    r = _bulk(client, board, ed, ids, "status", "done",
              user_id=admin_id, actor_id=admin_id)
    assert r.status_code == 200, r.text
    batch = r.json()["batch_id"]
    with Session(cityos_main.engine) as db:
        rows = db.query(AuditLog).filter(
            AuditLog.entity_type == "task", AuditLog.entity_id.in_(ids),
            AuditLog.field_name == "status", AuditLog.action == "update").all()
    mine = [r for r in rows if isinstance(r.origin, dict) and r.origin.get("batch") == batch]
    assert len(mine) == 2
    assert {r.changed_by for r in mine} == {ed}


def test_naming_the_admin_in_the_body_does_not_let_a_stranger_in(
        client, admin_id, board, people):
    ids = _items(client, admin_id, board, 1)
    r = _bulk(client, board, people["stranger"], ids, "status", "done",
              user_id=admin_id, actor_id=admin_id)
    assert r.status_code == 403, r.text
    assert _task(ids[0])["status"] != "done"


def test_an_anonymous_request_is_refused(client, admin_id, board):
    ids = _items(client, admin_id, board, 1)
    r = client.post(f"/api/boards/{board}/bulk-update", headers={"X-CityOS-User": ""},
                    json={"task_ids": ids, "field": "status", "value": "done"})
    assert r.status_code in (401, 403), r.text
    assert _task(ids[0])["status"] != "done"


# ── undo ────────────────────────────────────────────────────────────────────

def test_the_author_undoes_their_own_batch_and_every_value_comes_back(
        client, admin_id, board, people):
    ed = people["editor"]
    ids = _items(client, admin_id, board, 3)
    before = {t: _task(t)["status"] for t in ids}
    batch = _bulk(client, board, ed, ids, "status", "done").json()["batch_id"]
    r = _undo(client, board, ed, batch)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["batch_id"] == batch
    assert sorted(j["reverted"]) == sorted(ids) and j["skipped"] == []
    assert {i["id"] for i in j["items"]} == set(ids)
    for tid in ids:
        assert _task(tid)["status"] == before[tid]
    with Session(cityos_main.engine) as db:
        undo_rows = db.query(AuditLog).filter(
            AuditLog.entity_type == "task", AuditLog.entity_id.in_(ids),
            AuditLog.action == "undo").all()
    mine = [u for u in undo_rows if isinstance(u.origin, dict) and u.origin.get("batch_undo") == batch]
    assert sorted(u.entity_id for u in mine) == sorted(ids)
    assert all(u.changed_by == ed and u.field_name == "status" for u in mine)


def test_a_custom_column_batch_is_undone_back_to_empty(client, admin_id, board):
    ids = _items(client, admin_id, board, 2)
    col = _col(client, admin_id, board, type="text", title="הערה")
    batch = _bulk(client, board, admin_id, ids, "col:" + col["id"], "בטעות").json()["batch_id"]
    r = _undo(client, board, admin_id, batch)
    assert r.status_code == 200, r.text
    assert sorted(r.json()["reverted"]) == sorted(ids)
    for tid in ids:
        assert not _task(tid)["cf"].get(col["id"])


def test_a_due_date_batch_is_undone(client, admin_id, board):
    ids = _items(client, admin_id, board, 2)
    batch = _bulk(client, board, admin_id, ids, "due_date",
                  "2027-01-05T00:00:00Z").json()["batch_id"]
    r = _undo(client, board, admin_id, batch)
    assert r.status_code == 200, r.text
    assert sorted(r.json()["reverted"]) == sorted(ids)
    for tid in ids:
        assert _task(tid)["due_date"] is None


def test_undoing_the_same_batch_twice_is_409(client, admin_id, board):
    ids = _items(client, admin_id, board, 2)
    batch = _bulk(client, board, admin_id, ids, "status", "done").json()["batch_id"]
    assert _undo(client, board, admin_id, batch).status_code == 200
    r = _undo(client, board, admin_id, batch)
    assert r.status_code == 409, r.text


def test_another_editor_may_not_undo_somebody_elses_batch(client, admin_id, board, people):
    ids = _items(client, admin_id, board, 2)
    batch = _bulk(client, board, people["editor"], ids, "status", "done").json()["batch_id"]
    r = _undo(client, board, people["other_editor"], batch)
    assert r.status_code == 403, r.text
    assert all(_task(t)["status"] == "done" for t in ids)


def test_someone_with_no_role_on_the_board_may_not_undo(client, admin_id, board, people):
    ids = _items(client, admin_id, board, 1)
    batch = _bulk(client, board, admin_id, ids, "status", "done").json()["batch_id"]
    r = _undo(client, board, people["stranger"], batch)
    assert r.status_code == 403, r.text
    assert _task(ids[0])["status"] == "done"


@pytest.mark.parametrize("batch", ["0" * 32, "not-a-batch", "%" * 32])
def test_an_unknown_batch_is_404(client, admin_id, board, batch):
    r = _undo(client, board, admin_id, batch)
    assert r.status_code == 404, r.text


def test_a_batch_cannot_be_undone_through_another_board(client, admin_id, board, other_board):
    ids = _items(client, admin_id, board, 2)
    batch = _bulk(client, board, admin_id, ids, "status", "done").json()["batch_id"]
    r = _undo(client, other_board, admin_id, batch)
    assert r.status_code == 404, r.text
    assert all(_task(t)["status"] == "done" for t in ids)


def test_an_item_changed_by_hand_after_the_batch_is_skipped_not_overwritten(
        client, admin_id, board):
    ids = _items(client, admin_id, board, 3)
    before = {t: _task(t)["status"] for t in ids}
    batch = _bulk(client, board, admin_id, ids, "status", "done").json()["batch_id"]
    r = client.patch(f"/api/tasks/{ids[0]}", headers=AS(admin_id), json={"status": "review"})
    assert r.status_code == 200, r.text
    j = _undo(client, board, admin_id, batch).json()
    assert sorted(j["reverted"]) == sorted(ids[1:])
    assert [s["id"] for s in j["skipped"]] == [ids[0]]
    assert "לא נדרס" in j["skipped"][0]["reason"]
    assert _task(ids[0])["status"] == "review"
    for tid in ids[1:]:
        assert _task(tid)["status"] == before[tid]


def test_an_item_deleted_after_the_batch_is_not_written_by_the_undo(client, admin_id, board):
    ids = _items(client, admin_id, board, 2)
    batch = _bulk(client, board, admin_id, ids, "status", "done").json()["batch_id"]
    assert client.delete(f"/api/tasks/{ids[0]}", headers=AS(admin_id)).status_code == 200
    r = _undo(client, board, admin_id, batch)
    assert r.status_code == 200, r.text
    j = r.json()
    assert ids[0] not in j["reverted"]
    assert j["reverted"] == [ids[1]]
    # The deleted item has left the live table for the recycle bin; the undo
    # must not have resurrected it onto the board.
    with Session(cityos_main.engine) as db:
        gone = db.query(Task).filter(Task.id == ids[0]).first()
    assert gone is None or gone.board_id != board or gone.status.value == "done"


def test_a_column_deleted_after_the_batch_skips_every_item(client, admin_id, board):
    ids = _items(client, admin_id, board, 2)
    col = _col(client, admin_id, board, type="text", title="תימחק")
    batch = _bulk(client, board, admin_id, ids, "col:" + col["id"], "ערך").json()["batch_id"]
    cols = [c for c in client.get(f"/api/boards/{board}", headers=AS(admin_id)).json()["columns"]
            if c["id"] != col["id"]]
    assert client.patch(f"/api/boards/{board}", headers=AS(admin_id),
                        json={"columns": cols}).status_code == 200
    r = _undo(client, board, admin_id, batch)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["reverted"] == []
    assert {s["id"] for s in j["skipped"]} == set(ids)
    assert all(s["reason"] == "העמודה כבר אינה קיימת בלוח" for s in j["skipped"])


def test_the_board_admin_undoes_an_editors_batch(client, admin_id, board, people):
    ids = _items(client, admin_id, board, 2)
    before = {t: _task(t)["status"] for t in ids}
    batch = _bulk(client, board, people["editor"], ids, "status", "done").json()["batch_id"]
    r = _undo(client, board, admin_id, batch)
    assert r.status_code == 200, r.text
    assert sorted(r.json()["reverted"]) == sorted(ids)
    for tid in ids:
        assert _task(tid)["status"] == before[tid]


# ── the board log ───────────────────────────────────────────────────────────

def test_the_board_log_folds_a_batch_and_offers_its_undo_only_to_who_may_use_it(
        client, admin_id, board, people):
    ed, other = people["editor"], people["other_editor"]
    ids = _items(client, admin_id, board, 3)
    batch = _bulk(client, board, ed, ids, "status", "done").json()["batch_id"]

    rows = [a for a in _log(client, board, ed) if a.get("batch") == batch]
    assert sorted(a["task_id"] for a in rows) == sorted(ids)
    assert all(a["batch_size"] == 3 for a in rows)
    assert all(a["can_undo_batch"] is True for a in rows), "the author is offered the undo"

    rows = [a for a in _log(client, board, other) if a.get("batch") == batch]
    assert len(rows) == 3
    assert all(a["can_undo_batch"] is False for a in rows), "another editor is not"

    rows = [a for a in _log(client, board, admin_id) if a.get("batch") == batch]
    assert all(a["can_undo_batch"] is True for a in rows), "the board admin is"

    assert _undo(client, board, ed, batch).status_code == 200
    log = _log(client, board, ed)
    rows = [a for a in log if a.get("batch") == batch]
    assert rows and all(a["can_undo_batch"] is False for a in rows), "never after it is undone"
    undo_rows = [a for a in log if a.get("batch_undo") == batch]
    assert sorted(a["task_id"] for a in undo_rows) == sorted(ids)
    assert all(a["action"] == "undo" for a in undo_rows)


# ── automations still run per item ──────────────────────────────────────────

def test_a_column_changed_rule_fires_for_every_item_in_the_batch(client, admin_id, board):
    ids = _items(client, admin_id, board, 3)
    src = _col(client, admin_id, board, type="text", title="מקור")
    dst = _col(client, admin_id, board, type="text", title="יעד")
    r = client.post(f"/api/boards/{board}/automations", headers=AS(admin_id),
                    json={"recipe_id": "column_changed_set_column",
                          "config": {"t_column": src["id"], "a_column": dst["id"],
                                     "a_text": "הופעל"}})
    assert r.status_code == 200, r.text
    j = _bulk(client, board, admin_id, ids, "col:" + src["id"], "שונה").json()
    assert sorted(j["updated"]) == sorted(ids)
    for tid in ids:
        assert _task(tid)["cf"].get(dst["id"]) == "הופעל", _task(tid)["cf"]
    # The rule's own rows are the rule's, not the batch's: undoing the edit
    # does not un-run the rule, and folding them into the batch line would
    # make the log claim the user wrote them.
    with Session(cityos_main.engine) as db:
        rule_rows = db.query(AuditLog).filter(
            AuditLog.entity_type == "task", AuditLog.entity_id.in_(ids),
            AuditLog.field_name == "col:" + dst["id"]).all()
    assert rule_rows
    assert not any(isinstance(r.origin, dict) and r.origin.get("batch") for r in rule_rows)


def test_a_status_rule_fires_for_every_item_set_by_a_bulk_status_edit(client, admin_id, board):
    ids = _items(client, admin_id, board, 3)
    dst = _col(client, admin_id, board, type="text", title="נסגר")
    r = client.post(f"/api/boards/{board}/automations", headers=AS(admin_id),
                    json={"recipe_id": "status_set_column",
                          "config": {"t_status": "done", "a_column": dst["id"],
                                     "a_text": "כן"}})
    assert r.status_code == 200, r.text
    _bulk(client, board, admin_id, ids, "status", "done")
    for tid in ids:
        assert _task(tid)["cf"].get(dst["id"]) == "כן", _task(tid)["cf"]


# ── after review: concurrency, forged tags, privacy, failures, partial undo ──

def _batch_rows(ids, batch, action="update"):
    with Session(cityos_main.engine) as db:
        rows = db.query(AuditLog).filter(
            AuditLog.entity_type == "task", AuditLog.entity_id.in_(ids),
            AuditLog.action == action).all()
        return [(r.entity_id, r.field_name, r.new_value, dict(r.origin))
                for r in rows
                if isinstance(r.origin, dict) and r.origin.get("batch") == batch]


def test_two_batches_over_the_same_items_at_once_each_tag_only_their_own_rows(
        client, admin_id, board):
    """Tagging used to be done afterwards — "the first untagged row for this
    item since the batch began" — and two batches in flight over the same
    items took each other's rows: a review probe left 12 of 40 untagged and 9
    under the wrong batch, so undo took back the wrong edit."""
    import threading
    ids = _items(client, admin_id, board, 30)
    for rnd, values in enumerate((("done", "review"), ("on_hold", "done"))):
        with Session(cityos_main.engine) as db:
            from sqlalchemy import func
            mark = db.query(func.max(AuditLog.id)).scalar() or 0
        go = threading.Barrier(len(values))
        answers = {}

        def send(v):
            go.wait()
            answers[v] = _bulk(client, board, admin_id, ids, "status", v)

        threads = [threading.Thread(target=send, args=(v,)) for v in values]
        for t in threads:
            t.start()
        for t in threads:
            t.join(60)
        for v in values:
            r = answers[v]
            assert r.status_code == 200, (rnd, v, r.text)
            j = r.json()
            assert j["skipped"] == [], (rnd, v, j["skipped"])
            assert sorted(j["updated"] + j["unchanged"]) == sorted(ids), (rnd, v)
            mine = _batch_rows(ids, j["batch_id"])
            assert sorted(e for e, _, _, _ in mine) == sorted(j["updated"]), \
                (rnd, v, "the batch's tagged rows are not exactly its updated items")
            assert {nv for _, _, nv, _ in mine} <= {v}, (rnd, v, {nv for _, _, nv, _ in mine})
            assert all(f == "status" and og.get("bulk") == len(j["updated"])
                       for _, f, _, og in mine), (rnd, v)
        # every status row the two batches wrote belongs to one of them
        with Session(cityos_main.engine) as db:
            loose = db.query(AuditLog).filter(
                AuditLog.id > mark, AuditLog.entity_type == "task",
                AuditLog.entity_id.in_(ids), AuditLog.field_name == "status",
                AuditLog.action == "update").all()
        batches = {answers[v].json()["batch_id"] for v in values}
        untagged = [r.entity_id for r in loose
                    if not (isinstance(r.origin, dict) and r.origin.get("batch") in batches)]
        assert untagged == [], (rnd, "rows left out of every batch", untagged)


def test_a_batch_key_in_a_single_item_patch_does_not_file_it_under_that_batch(
        client, admin_id, board, people):
    """The tag comes only from the bulk route. A field in the PATCH body would
    let anybody put their own edit into somebody else's batch — and so into
    that batch's undo."""
    ids = _items(client, admin_id, board, 3)
    batch = _bulk(client, board, admin_id, ids[:2], "status", "done").json()["batch_id"]
    r = client.patch(f"/api/tasks/{ids[2]}", headers=AS(people["editor"]),
                     json={"status": "done", "batch": batch, "source": "bulk"})
    assert r.status_code == 200, r.text
    assert sorted(e for e, *_ in _batch_rows(ids, batch)) == sorted(ids[:2])
    rows = [a for a in _log(client, board, admin_id) if a.get("batch") == batch]
    assert sorted(a["task_id"] for a in rows) == sorted(ids[:2])
    j = _undo(client, board, admin_id, batch).json()
    assert sorted(j["reverted"]) == sorted(ids[:2])
    assert _task(ids[2])["status"] == "done", "the forged item was undone with the batch"


def test_an_assigned_only_member_is_told_the_size_of_the_batch_they_can_see(
        client, admin_id, board):
    """"5 פריטים" over the one line they can see discloses the other four, and
    promises lines no later page will ever bring."""
    ao = _user(client, admin_id, "רק משויך", "bulk.assigned.only@cityos.test")
    r = client.post(f"/api/boards/{board}/members", headers=AS(admin_id),
                    json={"user_id": ao, "role": "assigned_only"})
    assert r.status_code == 200, r.text
    ids = _items(client, admin_id, board, 4)
    r = client.post(f"/api/tasks/{ids[1]}/assignees", headers=AS(admin_id),
                    json={"user_id": ao, "action": "add"})
    assert r.status_code == 200, r.text
    batch = _bulk(client, board, admin_id, ids, "status", "done").json()["batch_id"]

    theirs = [a for a in _log(client, board, ao) if a.get("batch") == batch]
    assert [a["task_id"] for a in theirs] == [ids[1]]
    assert theirs[0]["batch_size"] == 1, theirs[0]

    admins = [a for a in _log(client, board, admin_id) if a.get("batch") == batch]
    assert len(admins) == 4 and all(a["batch_size"] == 4 for a in admins)


def test_an_item_that_fails_unexpectedly_is_skipped_and_the_rest_are_written(
        client, admin_id, board, monkeypatch):
    """One item failing in a way nobody planned for must not turn forty edits
    into a 500 after thirty were already committed."""
    ids = _items(client, admin_id, board, 3)
    bad = ids[1]
    before = _task(bad)["status"]
    real = cityos_main._audit

    def flaky(db, entity_id, *a, **kw):
        if entity_id == bad:
            raise RuntimeError("a constraint nobody planned for")
        return real(db, entity_id, *a, **kw)

    monkeypatch.setattr(cityos_main, "_audit", flaky)
    r = _bulk(client, board, admin_id, ids, "status", "done")
    monkeypatch.undo()
    assert r.status_code == 200, r.text
    j = r.json()
    assert sorted(j["updated"]) == sorted([ids[0], ids[2]])
    assert j["skipped"] == [{"id": bad, "reason": "שגיאה בעדכון הפריט — הוא לא שונה"}]
    assert _task(bad)["status"] == before
    assert _task(ids[0])["status"] == "done" and _task(ids[2])["status"] == "done"
    assert sorted(e for e, *_ in _batch_rows(ids, j["batch_id"])) == sorted([ids[0], ids[2]])


def test_a_partly_undone_batch_offers_no_undo_on_any_of_its_lines(
        client, admin_id, board, people):
    """An undo row anywhere on the board means the batch is done with — a
    second undo is a 409, and a button that can only be refused is worse than
    none. Asked of the whole board, not of the rows on the page: here the page
    holds only the one line whose item the undo skipped."""
    ed = people["editor"]
    ids = _items(client, admin_id, board, 3)
    batch = _bulk(client, board, ed, ids, "status", "done").json()["batch_id"]
    # by hand, and by somebody else, so the editor's filtered log leaves it out
    assert client.patch(f"/api/tasks/{ids[-1]}", headers=AS(admin_id),
                        json={"status": "review"}).status_code == 200
    j = _undo(client, board, admin_id, batch).json()
    assert sorted(j["reverted"]) == sorted(ids[:-1]) and [s["id"] for s in j["skipped"]] == [ids[-1]]

    for viewer in (ed, admin_id):
        rows = [a for a in _log(client, board, viewer) if a.get("batch") == batch]
        assert len(rows) == 3
        assert not any(a["can_undo_batch"] for a in rows), (viewer, rows)

    r = client.get(f"/api/boards/{board}/activity?user_id={ed}&limit=1", headers=AS(ed))
    assert r.status_code == 200, r.text
    page = r.json()["activity"]
    assert len(page) == 1 and page[0]["batch"] == batch and page[0]["task_id"] == ids[-1], page
    assert page[0]["can_undo_batch"] is False, page[0]
