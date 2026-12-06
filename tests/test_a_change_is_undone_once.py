"""A line in the log can be undone once.

"בטל" stayed live after it was pressed: every further click wrote the old value
again and added another undo line, and the server never knew the line had been
undone, so the button came back on every reopen. A board log on 6.12 held five
identical "סטטוס · review" rows from one change.

Pinned here:

- a second undo of the same line is refused with 409, and writes nothing;
- the log stops offering "בטל" on that line (can_undo False) and says it was
  undone (undone True) — in the board's log and in the item's log alike;
- the undo row names the line it undid (origin.undo_of);
- an undo written before undo_of existed still counts, matched by the values
  it swapped — and it is given to ONE line, so an earlier identical change
  that nobody undid keeps its button.
"""
from sqlalchemy.orm import Session

import main as cityos_main
from models import AuditLog


def AS(uid):
    return {"X-CityOS-User": str(uid)}


def _board(client, admin_id, name):
    r = client.post("/api/boards", headers=AS(admin_id), json={"name": name, "workspace_id": 1})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _item(client, admin_id, bid, title="לפני"):
    r = client.post("/api/tasks", headers=AS(admin_id), json={"board_id": bid, "title": title})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _rename(client, admin_id, tid, title):
    r = client.patch(f"/api/tasks/{tid}", headers=AS(admin_id), json={"title": title})
    assert r.status_code == 200, r.text


def _title_lines(client, admin_id, tid):
    log = client.get(f"/api/tasks/{tid}/activity", headers=AS(admin_id)).json()["activity"]
    return [l for l in log if l["field"] == "title"]


def _board_line(client, admin_id, bid, log_id):
    rows = client.get(f"/api/boards/{bid}/activity", headers=AS(admin_id)).json()["activity"]
    return next(r for r in rows if r["id"] == log_id)


def test_a_second_undo_of_the_same_line_is_refused_and_writes_nothing(client, admin_id):
    bid = _board(client, admin_id, "ביטול פעם אחת")
    try:
        tid = _item(client, admin_id, bid)
        _rename(client, admin_id, tid, "אחרי")
        line = next(l for l in _title_lines(client, admin_id, tid) if l["action"] == "update")

        first = client.post(f"/api/activity/{line['id']}/undo", headers=AS(admin_id), json={})
        assert first.status_code == 200, first.text
        assert first.json()["task_id"] == tid

        again = client.post(f"/api/activity/{line['id']}/undo", headers=AS(admin_id), json={})
        assert again.status_code == 409, again.text

        undos = [l for l in _title_lines(client, admin_id, tid) if l["action"] == "undo"]
        assert len(undos) == 1, "the refused undo still wrote a line"
        item = client.get(f"/api/tasks/{tid}", headers=AS(admin_id)).json()
        assert item["title"] == "לפני"
    finally:
        client.delete(f"/api/boards/{bid}", headers=AS(admin_id))


def test_an_undone_line_offers_no_button_and_says_it_was_undone(client, admin_id):
    bid = _board(client, admin_id, "ביטול — השורה אומרת שבוטלה")
    try:
        tid = _item(client, admin_id, bid)
        _rename(client, admin_id, tid, "אחרי")
        line = next(l for l in _title_lines(client, admin_id, tid) if l["action"] == "update")
        assert line["can_undo"] is True

        client.post(f"/api/activity/{line['id']}/undo", headers=AS(admin_id), json={})

        in_item = next(l for l in _title_lines(client, admin_id, tid) if l["id"] == line["id"])
        assert in_item["can_undo"] is False and in_item.get("undone") is True
        on_board = _board_line(client, admin_id, bid, line["id"])
        assert on_board["can_undo"] is False and on_board.get("undone") is True
    finally:
        client.delete(f"/api/boards/{bid}", headers=AS(admin_id))


def test_the_undo_row_names_the_line_it_undid(client, admin_id):
    bid = _board(client, admin_id, "ביטול — שורת הביטול")
    try:
        tid = _item(client, admin_id, bid)
        _rename(client, admin_id, tid, "אחרי")
        line = next(l for l in _title_lines(client, admin_id, tid) if l["action"] == "update")
        client.post(f"/api/activity/{line['id']}/undo", headers=AS(admin_id), json={})
        with Session(cityos_main.engine) as db:
            row = (db.query(AuditLog).filter(AuditLog.entity_id == tid, AuditLog.action == "undo")
                   .one())
            assert row.origin == {"undo_of": line["id"]}
            assert (row.old_value, row.new_value) == ("אחרי", "לפני")
    finally:
        client.delete(f"/api/boards/{bid}", headers=AS(admin_id))


def test_a_legacy_undo_counts_for_the_latest_matching_line_only(client, admin_id):
    """Two identical renames (לפני → אחרי, back by hand, and again), then an
    undo row of the old kind — no undo_of. It undid the SECOND rename; the
    first keeps its button."""
    bid = _board(client, admin_id, "ביטול — שורות ישנות")
    try:
        tid = _item(client, admin_id, bid)
        _rename(client, admin_id, tid, "אחרי")
        _rename(client, admin_id, tid, "לפני")
        _rename(client, admin_id, tid, "אחרי")
        ups = sorted((l for l in _title_lines(client, admin_id, tid)
                      if l["action"] == "update" and l["new"] == "אחרי"), key=lambda l: l["id"])
        assert len(ups) == 2
        with Session(cityos_main.engine) as db:
            db.add(AuditLog(entity_type="task", entity_id=tid, action="undo", field_name="title",
                            old_value="אחרי", new_value="לפני", changed_by=admin_id))
            db.commit()

        lines = {l["id"]: l for l in _title_lines(client, admin_id, tid)}
        assert lines[ups[1]["id"]]["can_undo"] is False, "the undone rename still offers בטל"
        assert lines[ups[0]["id"]]["can_undo"] is True, \
            "the earlier rename nobody undid lost its button"
        refused = client.post(f"/api/activity/{ups[1]['id']}/undo", headers=AS(admin_id), json={})
        assert refused.status_code == 409, refused.text
        # …and checked on its own, the earlier line does not take that undo
        ok = client.post(f"/api/activity/{ups[0]['id']}/undo", headers=AS(admin_id), json={})
        assert ok.status_code == 200, ok.text
    finally:
        client.delete(f"/api/boards/{bid}", headers=AS(admin_id))
