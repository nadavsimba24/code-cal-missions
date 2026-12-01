"""Every item whose status changes gets its own item on the other board — not only the first.

Reported (2026-12-01): with "כאשר הסטטוס משתנה ל-X, צור פריט בלוח B" the
first item that reached X was handed over, and the OTHER items that reached
the same status afterwards were not. That is not the ledger's intended
behaviour: AutomationCreation allows one target per (rule, SOURCE item), so a
second, a third, a fortieth source item must each get theirs.

Every way a status reaches the rule is driven here, because each goes through
its own code path to _run_automations:
  · one PATCH per item (the status cell, one item at a time);
  · the bulk edit of ticked items (POST /api/boards/{id}/bulk-update, commit
    290803c), where every selected item must get its own target;
  · a custom status column (t_status_col), one item at a time and in bulk;
  · the status set by ANOTHER rule (moved_to_group → set_status), which reaches
    this one as a follow-on event inside a chain;
  · the "…and move" template, whose second action moves the source item.
And the ledger's own rule is pinned beside them: the SAME item reaching the
status twice gets one target, which is the only "once" there is meant to be.

Each test builds its own boards and moves them to the bin in a `finally`.
"""
from sqlalchemy.orm import Session

import main as cityos_main
from models import Task

STATUS_COL = {"id": "c_phase", "type": "status", "title": "שלב",
              "options": [{"label": "בטיפול", "color": "#fdab3d"},
                          {"label": "מאושר", "color": "#00c875"}]}


def _cols(client, bid):
    return client.get(f"/api/boards/{bid}").json()["columns"]


def _board(client, admin_id, name, extra=()):
    bid = client.post("/api/boards", json={"name": name, "user_id": admin_id}).json()["id"]
    if extra:
        r = client.patch(f"/api/boards/{bid}",
                         json={"actor_id": admin_id, "columns": _cols(client, bid) + list(extra)})
        assert r.status_code == 200, r.text
    return bid


def _first_group(client, bid):
    return client.get(f"/api/boards/{bid}").json()["groups"][0]["id"]


def _rule(client, admin_id, src, dst, recipe="status_create_in_board", t_status="done",
          t_col=None, actions=None):
    """What Automations.save() posts: the name carries the source's name, so
    every target item says which source it came from."""
    cfg = {"t_status": t_status, "a_board": int(dst),
           "a_target_group": int(_first_group(client, dst)),
           "a_text": "{{item.name}}",
           "a_map": [{"from": "description", "to": "description"}]}
    if t_col:
        cfg["t_status_col"] = t_col
    if actions:
        cfg["actions"] = actions
    r = client.post(f"/api/boards/{src}/automations?user_id={admin_id}",
                    json={"recipe_id": recipe, "status": "active", "name": "",
                          "description": "", "config": cfg})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _items(client, admin_id, src, n, tag):
    out = []
    grp = _first_group(client, src)
    for k in range(n):
        r = client.post("/api/tasks", json={"board_id": src, "group_id": grp,
                                            "title": f"{tag} {k + 1}",
                                            "user_id": admin_id, "status": "todo",
                                            "description": f"תיאור {k + 1}"})
        assert r.status_code == 200, r.text
        out.append(r.json()["id"])
    return out


def _targets(dst, tag):
    """The items on B made from this test's source items. A new board arrives
    with sample items of its own (פריט 1..3), so only titles carrying the
    test's tag are counted."""
    with Session(cityos_main.engine) as db:
        return sorted(t.title for t in db.query(Task).filter(
            Task.board_id == dst, Task.deleted_at == None).all()   # noqa: E711
            if t.title.startswith(tag + " "))


def _runs(client, admin_id, src):
    got = client.get(f"/api/boards/{src}/automations/runs?user_id={admin_id}").json()
    rows = got.get("runs", got) if isinstance(got, dict) else got
    return [(r.get("task_id"), r.get("outcome") or r.get("status"),
             r.get("reason") or r.get("error") or "") for r in rows]


def _cleanup(client, admin_id, *bids):
    for b in bids:
        if b:
            client.delete(f"/api/boards/{b}?user_id={admin_id}")


def _expect_all(client, admin_id, src, dst, tag, n):
    want = sorted(f"{tag} {k + 1}" for k in range(n))
    got = _targets(dst, tag)
    assert got == want, (f"expected a target for every source item {want}, "
                         f"board B holds {got}; runs: {_runs(client, admin_id, src)}")


def test_each_item_patched_in_turn_gets_its_own_target(client, admin_id):
    src = dst = None
    try:
        src, dst = _board(client, admin_id, "כל פריט מקור 1"), _board(client, admin_id, "כל פריט יעד 1")
        _rule(client, admin_id, src, dst)
        for tid in _items(client, admin_id, src, 3, "מקור"):
            r = client.patch(f"/api/tasks/{tid}", json={"status": "done", "user_id": admin_id})
            assert r.status_code == 200, r.text
        _expect_all(client, admin_id, src, dst, "מקור", 3)
    finally:
        _cleanup(client, admin_id, src, dst)


def test_each_ticked_item_in_a_bulk_edit_gets_its_own_target(client, admin_id):
    src = dst = None
    try:
        src, dst = _board(client, admin_id, "כל פריט מקור 2"), _board(client, admin_id, "כל פריט יעד 2")
        _rule(client, admin_id, src, dst)
        ids = _items(client, admin_id, src, 3, "מסומן")
        r = client.post(f"/api/boards/{src}/bulk-update",
                        json={"task_ids": ids, "field": "status", "value": "done",
                              "user_id": admin_id})
        assert r.status_code == 200, r.text
        assert sorted(r.json()["updated"]) == sorted(ids), r.json()
        _expect_all(client, admin_id, src, dst, "מסומן", 3)
    finally:
        _cleanup(client, admin_id, src, dst)


def test_the_bulk_edit_as_the_grid_sends_it_after_the_edited_item_changed(client, admin_id):
    """BulkEdit.run: setCell writes the edited item first, then ONE bulk
    request names every ticked item, the edited one included (it comes back
    `unchanged`). The others must each still get a target."""
    src = dst = None
    try:
        src, dst = _board(client, admin_id, "כל פריט מקור 3"), _board(client, admin_id, "כל פריט יעד 3")
        _rule(client, admin_id, src, dst)
        ids = _items(client, admin_id, src, 3, "רשת")
        client.patch(f"/api/tasks/{ids[0]}", json={"status": "done", "user_id": admin_id})
        r = client.post(f"/api/boards/{src}/bulk-update",
                        json={"task_ids": ids, "field": "status", "value": "done",
                              "user_id": admin_id})
        assert r.status_code == 200, r.text
        _expect_all(client, admin_id, src, dst, "רשת", 3)
    finally:
        _cleanup(client, admin_id, src, dst)


def test_a_custom_status_column_hands_over_every_item(client, admin_id):
    src = dst = None
    try:
        src = _board(client, admin_id, "כל פריט מקור 4", [STATUS_COL])
        dst = _board(client, admin_id, "כל פריט יעד 4")
        # a status-column rule stores the option's id (see _status_cell_key),
        # which the server assigns when the column is saved
        col = next(c for c in _cols(client, src) if c["id"] == "c_phase")
        approved = next(o["id"] for o in col["options"] if o["label"] == "מאושר")
        _rule(client, admin_id, src, dst, t_status=approved, t_col="c_phase")
        ids = _items(client, admin_id, src, 3, "שלב")
        for tid in ids[:2]:
            r = client.patch(f"/api/tasks/{tid}", json={
                "custom_fields": {"c_phase": {"id": None, "label": "מאושר", "color": "#00c875"}},
                "user_id": admin_id})
            assert r.status_code == 200, r.text
        r = client.post(f"/api/boards/{src}/bulk-update",
                        json={"task_ids": [ids[2]], "field": "col:c_phase",
                              "value": {"id": None, "label": "מאושר", "color": "#00c875"},
                              "user_id": admin_id})
        assert r.status_code == 200, r.text
        _expect_all(client, admin_id, src, dst, "שלב", 3)
    finally:
        _cleanup(client, admin_id, src, dst)


def test_the_create_and_move_template_hands_over_every_item(client, admin_id):
    src = dst = None
    try:
        src, dst = _board(client, admin_id, "כל פריט מקור 5"), _board(client, admin_id, "כל פריט יעד 5")
        moved = client.post("/api/groups", json={"board_id": src, "name": "הועבר",
                                                 "user_id": admin_id}).json()["id"]
        _rule(client, admin_id, src, dst, recipe="status_create_in_board_and_move",
              actions=[{"key": "move_to_group", "values": {"group": moved}}])
        ids = _items(client, admin_id, src, 3, "מועבר")
        for tid in ids:
            client.patch(f"/api/tasks/{tid}", json={"status": "done", "user_id": admin_id})
        _expect_all(client, admin_id, src, dst, "מועבר", 3)
        with Session(cityos_main.engine) as db:
            groups = {t.group_id for t in db.query(Task).filter(Task.id.in_(ids)).all()}
        assert groups == {moved}, groups
    finally:
        _cleanup(client, admin_id, src, dst)


def test_a_status_another_rule_sets_hands_over_every_item(client, admin_id):
    src = dst = None
    try:
        src, dst = _board(client, admin_id, "כל פריט מקור 6"), _board(client, admin_id, "כל פריט יעד 6")
        ready = client.post("/api/groups", json={"board_id": src, "name": "מוכן",
                                                 "user_id": admin_id}).json()["id"]
        r = client.post(f"/api/boards/{src}/automations?user_id={admin_id}",
                        json={"recipe_id": "moved_group_set_status", "status": "active",
                              "config": {"t_group": ready, "a_status": "done"}})
        assert r.status_code == 200, r.text
        _rule(client, admin_id, src, dst)
        ids = _items(client, admin_id, src, 3, "שרשרת")
        for tid in ids:
            # a group move is its own route (update_task takes no group_id)
            r = client.post(f"/api/tasks/{tid}/move", json={"group_id": ready, "user_id": admin_id})
            assert r.status_code == 200, r.text
        _expect_all(client, admin_id, src, dst, "שרשרת", 3)
    finally:
        _cleanup(client, admin_id, src, dst)


def test_the_same_item_reaching_the_status_twice_gets_one_target(client, admin_id):
    """The only "once" there is: per (rule, source item). Pinned so a fix for
    the above does not become a duplicate per status flip."""
    src = dst = None
    try:
        src, dst = _board(client, admin_id, "כל פריט מקור 7"), _board(client, admin_id, "כל פריט יעד 7")
        _rule(client, admin_id, src, dst)
        tid = _items(client, admin_id, src, 1, "חוזר")[0]
        for s in ("done", "todo", "done"):
            client.patch(f"/api/tasks/{tid}", json={"status": s, "user_id": admin_id})
        assert _targets(dst, "חוזר") == ["חוזר 1"], _runs(client, admin_id, src)
        assert any("פריט יעד כבר קיים" in (why or "") for _t, _o, why in _runs(client, admin_id, src))
    finally:
        _cleanup(client, admin_id, src, dst)


def test_a_kanban_drag_hands_over_every_item(client, admin_id):
    """The kanban drag and the sub-item status cell set a status through
    POST /api/tasks/{id}/move, a firing site of its own beside update_task."""
    src = dst = None
    try:
        src, dst = _board(client, admin_id, "כל פריט מקור 8"), _board(client, admin_id, "כל פריט יעד 8")
        _rule(client, admin_id, src, dst)
        for tid in _items(client, admin_id, src, 3, "קנבן"):
            r = client.post(f"/api/tasks/{tid}/move",
                            json={"status": "done", "actor_id": admin_id})
            assert r.status_code == 200, r.text
        _expect_all(client, admin_id, src, dst, "קנבן", 3)
    finally:
        _cleanup(client, admin_id, src, dst)
