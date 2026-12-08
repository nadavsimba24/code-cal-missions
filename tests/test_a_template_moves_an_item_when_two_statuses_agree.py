"""A library template for "two statuses decide the group".

Asked for on B91 (2026-12-08): "כאשר סטטוס ההליך משתנה ל«הכל חתום» וערבות
ביצוע היא «נשלחה דרישה לספק», העבר לקבוצה «השלמת ערבויות»" — and asked for as
a TEMPLATE, for any board, not as one rule. Every piece of it existed: a status
trigger, a condition on one of the board's own columns, a move. What did not
was a way to find it in the library; the condition had to be added by hand
under the sentence by somebody who knew it was there.

Pinned here:
  · the library lists it by name and it arrives with its column condition;
  · a rule built from it moves the item only when BOTH hold — the status the
    trigger watches, and the other column's value.
"""
from sqlalchemy.orm import Session

import automations as recipes
import main as cityos_main
from models import Task

RID = "cond_status_column_move"


def _board(client, admin_id, name):
    return client.post("/api/boards", json={"name": name, "user_id": admin_id}).json()["id"]


def _add_cols(client, bid, admin_id, cols):
    have = client.get(f"/api/boards/{bid}").json()["columns"]
    r = client.patch(f"/api/boards/{bid}", json={"actor_id": admin_id, "columns": have + cols})
    assert r.status_code == 200, r.text
    return {c["id"]: c for c in r.json()["columns"]}


def _group_of(tid):
    with Session(cityos_main.engine) as db:
        return db.query(Task).filter(Task.id == tid).first().group_id


def test_the_library_lists_the_template_with_its_column_condition(client, admin_id):
    assert RID in dict(recipes.LIBRARY_TEMPLATES)
    bid = _board(client, admin_id, "לוח תבנית שני סטטוסים")
    r = client.get(f"/api/boards/{bid}/automations/templates?user_id={admin_id}")
    assert r.status_code == 200, r.text
    body = r.json()
    rows = body if isinstance(body, list) else (body.get("templates") or body.get("items") or [])
    found = [t for t in rows if t.get("id") == RID]
    assert found, "the template is not in the library"
    cat = next(r for r in recipes.catalog() if r["id"] == RID)
    assert [c["kind"] for c in cat["conditions"]] == ["column_is"]


def test_the_item_moves_only_when_the_other_status_also_holds(client, admin_id):
    bid = _board(client, admin_id, "B91 תבנית ערבויות")
    cols = _add_cols(client, bid, admin_id, [
        {"id": "col_proc_t1", "type": "status", "title": "סטטוס הליך",
         "options": [{"id": "o_open", "label": "בטיפול"},
                     {"id": "o_signed", "label": "הכל חתום"}]},
        {"id": "col_guar_t1", "type": "status", "title": "ערבות ביצוע",
         "options": [{"id": "o_req", "label": "נשלחה דרישה לספק"},
                     {"id": "o_got", "label": "התקבלה ערבות"}]}])
    assert "col_proc_t1" in cols and "col_guar_t1" in cols
    guarantees = client.post("/api/groups", json={"board_id": bid, "name": "השלמת ערבויות",
                                                  "user_id": admin_id}).json()["id"]
    cfg = {"t_status": "o_signed", "t_status_col": "col_proc_t1", "a_group": guarantees,
           "conditions": [{"kind": "column_is", "value": {
               "col": "col_guar_t1", "type": "status", "value": "נשלחה דרישה לספק"}}]}
    r = client.post(f"/api/boards/{bid}/automations?user_id={admin_id}",
                    json={"recipe_id": RID, "is_active": True, "config": cfg})
    assert r.status_code == 200, r.text
    rule_id = r.json()["id"]
    try:
        def fire(guarantee_label, guarantee_id):
            tid = client.post("/api/tasks", json={
                "board_id": bid, "title": "חוזה " + guarantee_label, "user_id": admin_id,
                "custom_fields": {"col_guar_t1": {"id": guarantee_id,
                                                  "label": guarantee_label}}}).json()["id"]
            before = _group_of(tid)
            r = client.patch(f"/api/tasks/{tid}", json={
                "user_id": admin_id,
                "custom_fields": {"col_proc_t1": {"id": "o_signed", "label": "הכל חתום"}}})
            assert r.status_code == 200, r.text
            return before, _group_of(tid)

        before, after = fire("נשלחה דרישה לספק", "o_req")
        assert before != guarantees and after == guarantees

        before, after = fire("התקבלה ערבות", "o_got")
        assert after == before, "moved although the guarantee was already received"
    finally:
        client.delete(f"/api/automations/{rule_id}?user_id={admin_id}")
