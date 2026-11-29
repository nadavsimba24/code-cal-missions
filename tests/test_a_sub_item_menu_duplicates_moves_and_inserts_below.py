"""The sub-item row's "…" menu: שכפול, העברה לפריט אחר, צור תת-פריט חדש מתחת.

Three server capabilities sit behind that menu, and each one is about WHERE a
row ends up as much as what it holds — a menu opened on a row promises that
the result appears next to that row, and a copy that lands at the foot of a
forty-row list, or a "below this one" that appends, reads to the person as
the action having done nothing.

Pinned here:

  שכפול      · POST /api/tasks/{id}/duplicate makes a copy named "<title> (עותק)"
               directly BELOW the original — next in the parent's sub-list for
               a sub-item, the next row of its group for a top-level item. It
               carries status, priority, description, dates, cells and the
               people who can still be assigned; it does NOT carry logged hours,
               the conversation, a files cell, or a top-level item's sub-items.
               A copy hands over everything the original holds, so it is gated
               like creating an item: a viewer or a stranger is refused.
  העברה      · POST /api/tasks/{id}/move with parent_id re-parents a SUB-item
               under another top-level item of the same board, at the bottom
               of that item's list and in its group. Everything else — a
               top-level item, a sub-item target, an archived target, another
               board — is a 400, an unknown target a 404. PATCH still refuses
               parent_id: the move is the one door.
  מתחת       · POST /api/tasks with parent_id + after_id puts the new sub-item
               right after that sibling; an anchor from another list is a 400,
               a missing one a 404, and without after_id the old behaviour
               (bottom of the list) is unchanged.

Order is read back the way the board draws it — GET /api/boards/{id} →
tasks[].subtasks — because that is the order the person sees.
"""
import pytest
from sqlalchemy.orm import Session

import main as cityos_main
from conftest import join_primary_env
from models import Task

COPY = " (עותק)"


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


def _group(client, bid, admin_id, name):
    r = client.post("/api/groups", headers=AS(admin_id),
                    json={"board_id": bid, "name": name})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _add(client, admin_id, title, bid=None, gid=None, parent=None, **kw):
    body = {"title": title, **kw}
    if bid is not None:
        body["board_id"] = bid
    if gid is not None:
        body["group_id"] = gid
    if parent is not None:
        body["parent_id"] = parent
    r = client.post("/api/tasks", headers=AS(admin_id), json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _board_json(client, bid, uid):
    r = client.get(f"/api/boards/{bid}", headers=AS(uid))
    assert r.status_code == 200, r.text
    return r.json()


def _subs(client, bid, admin_id, pid):
    """A parent's sub-items, by id, in the order the board hands them over."""
    for t in _board_json(client, bid, admin_id)["tasks"]:
        if t["id"] == pid:
            return [s["id"] for s in (t.get("subtasks") or [])]
    raise AssertionError(f"parent {pid} is not on board {bid}")


def _rows(client, bid, admin_id, gid):
    return [t["id"] for t in _board_json(client, bid, admin_id)["tasks"]
            if t["group_id"] == gid]


@pytest.fixture
def board(client, admin_id):
    """A fresh board of its own, deleted afterwards: two groups, one parent in
    each, three sub-items under the first."""
    bid = _new_board(client, admin_id, "תפריט תת-פריט")
    try:
        g1 = _group(client, bid, admin_id, "קבוצה א")
        g2 = _group(client, bid, admin_id, "קבוצה ב")
        p1 = _add(client, admin_id, "אב 1", bid, g1)["id"]
        p2 = _add(client, admin_id, "אב 2", bid, g2)["id"]
        a, b, c = (_add(client, admin_id, n, bid, g1, parent=p1)["id"]
                   for n in ("א", "ב", "ג"))
        yield {"id": bid, "g1": g1, "g2": g2, "p1": p1, "p2": p2,
               "a": a, "b": b, "c": c}
    finally:
        client.delete(f"/api/boards/{bid}", headers=AS(admin_id))


@pytest.fixture
def viewer(client, admin_id, board):
    uid = _user(client, admin_id, "צופה בתפריט", "submenu.viewer@cityos.test")
    r = client.post(f"/api/boards/{board['id']}/members", headers=AS(admin_id),
                    json={"user_id": uid, "role": "viewer"})
    assert r.status_code == 200, r.text
    return uid


@pytest.fixture
def stranger(client, admin_id):
    """In the workspace, never invited to the board."""
    return _user(client, admin_id, "זר לתפריט", "submenu.stranger@cityos.test")


# ── שכפול ─────────────────────────────────────────────────────────────────

def test_a_duplicated_sub_item_is_the_next_row_under_the_original(client, admin_id, board):
    r = client.post(f"/api/tasks/{board['b']}/duplicate", headers=AS(admin_id))
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["title"] == "ב" + COPY
    assert d["parent_id"] == board["p1"]
    assert d["board_id"] == board["id"] and d["group_id"] == board["g1"]
    assert d["id"] not in (board["a"], board["b"], board["c"])
    assert _subs(client, board["id"], admin_id, board["p1"]) == [
        board["a"], board["b"], d["id"], board["c"]]


def test_duplicating_the_last_sub_item_puts_the_copy_at_the_bottom(client, admin_id, board):
    d = client.post(f"/api/tasks/{board['c']}/duplicate", headers=AS(admin_id)).json()
    assert _subs(client, board["id"], admin_id, board["p1"]) == [
        board["a"], board["b"], board["c"], d["id"]]


def test_a_duplicated_top_level_item_is_the_next_row_of_its_group(client, admin_id, board):
    bid, g1 = board["id"], board["g1"]
    after = _add(client, admin_id, "שכן מתחת", bid, g1)["id"]
    r = client.post(f"/api/tasks/{board['p1']}/duplicate", headers=AS(admin_id))
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["title"] == "אב 1" + COPY
    assert d["parent_id"] is None and d["group_id"] == g1
    assert _rows(client, bid, admin_id, g1) == [board["p1"], d["id"], after]


def test_a_top_level_items_duplicate_does_not_copy_its_sub_items(client, admin_id, board):
    d = client.post(f"/api/tasks/{board['p1']}/duplicate", headers=AS(admin_id)).json()
    assert d["subtasks"] == []
    assert _subs(client, board["id"], admin_id, d["id"]) == []
    # and the original keeps all three
    assert _subs(client, board["id"], admin_id, board["p1"]) == [
        board["a"], board["b"], board["c"]]


def test_the_duplicate_answers_in_the_shape_a_created_item_does(client, admin_id, board):
    made = _add(client, admin_id, "לצורך השוואה", board["id"], board["g1"])
    d = client.post(f"/api/tasks/{made['id']}/duplicate", headers=AS(admin_id)).json()
    missing = set(made) - set(d)
    assert not missing, f"the duplicate answer lacks {sorted(missing)}"
    assert "event_ids" in d and d["event_ids"]


def test_the_copy_carries_values_cells_and_assignees(client, admin_id, member_id, board):
    bid = board["id"]
    r = client.post(f"/api/boards/{bid}/members", headers=AS(admin_id),
                    json={"user_id": member_id, "role": "editor"})
    assert r.status_code == 200, r.text
    cols = client.get(f"/api/boards/{bid}", headers=AS(admin_id)).json()["columns"]
    client.patch(f"/api/boards/{bid}", headers=AS(admin_id), json={"columns": cols + [
        {"id": "col_txt_submenu", "type": "text", "title": "הערות"}]})
    src = _add(client, admin_id, "מקור", bid, board["g1"], parent=board["p1"],
               status="working_on_it", priority="high", description="תיאור המקור",
               due_date="2026-12-01T00:00:00", start_date="2026-11-20T00:00:00",
               custom_fields={"col_txt_submenu": "ערך בתא"},
               assignee_ids=[member_id])
    d = client.post(f"/api/tasks/{src['id']}/duplicate", headers=AS(admin_id)).json()
    for k in ("status", "priority", "description", "due_date", "start_date"):
        assert d[k] == src[k], (k, d[k], src[k])
    assert d["custom_fields"].get("col_txt_submenu") == "ערך בתא"
    assert [u["id"] for u in d["assignees"]] == [member_id]


def test_the_copy_does_not_carry_logged_hours_the_conversation_or_files(
        client, admin_id, board):
    bid = board["id"]
    cols = client.get(f"/api/boards/{bid}", headers=AS(admin_id)).json()["columns"]
    client.patch(f"/api/boards/{bid}", headers=AS(admin_id), json={"columns": cols + [
        {"id": "col_files_submenu", "type": "files", "title": "קבצים"}]})
    src = board["b"]
    r = client.post(f"/api/tasks/{src}/comments", headers=AS(admin_id),
                    json={"content": "שיחה על המקור"})
    assert r.status_code == 200, r.text
    # logged hours and a files cell as time tracking and an upload leave them
    # — written directly, since neither path is what is under test
    with Session(cityos_main.engine) as db:
        t = db.query(Task).filter(Task.id == src).first()
        t.actual_hours = 11
        t.custom_fields = {**(t.custom_fields or {}), "col_files_submenu": [
            {"name": "plan.pdf", "url": "/uploads/plan.pdf", "token": "x"}]}
        db.commit()
    before = client.get(f"/api/tasks/{src}", headers=AS(admin_id)).json()
    assert before["actual_hours"] == 11 and before["comment_count"] == 1
    assert before["custom_fields"].get("col_files_submenu")

    d = client.post(f"/api/tasks/{src}/duplicate", headers=AS(admin_id)).json()
    assert not d["actual_hours"], d["actual_hours"]
    assert d["comment_count"] == 0
    assert not d["custom_fields"].get("col_files_submenu")
    assert client.get(f"/api/tasks/{d['id']}/comments",
                      headers=AS(admin_id)).json()["comments"] == []
    # the original is untouched
    after = client.get(f"/api/tasks/{src}", headers=AS(admin_id)).json()
    assert after["actual_hours"] == 11 and after["comment_count"] == 1
    assert after["title"] == "ב"


def test_duplicating_announces_a_created_item(client, admin_id, board, monkeypatch):
    seen = []
    real = cityos_main.bus.publish

    def spy(event, **kw):
        seen.append((event, kw))
        return real(event, **kw)

    monkeypatch.setattr(cityos_main.bus, "publish", spy)
    d = client.post(f"/api/tasks/{board['a']}/duplicate", headers=AS(admin_id)).json()
    assert ("task.created", d["id"]) in [(e, kw.get("task_id")) for e, kw in seen], seen


def test_duplicating_an_unknown_item_is_404(client, admin_id):
    assert client.post("/api/tasks/99999999/duplicate",
                       headers=AS(admin_id)).status_code == 404


def test_duplicating_an_item_in_the_recycle_bin_is_404(client, admin_id, board):
    gone = _add(client, admin_id, "לסל", board["id"], board["g1"])["id"]
    assert client.delete(f"/api/tasks/{gone}", headers=AS(admin_id)).status_code == 200
    assert client.post(f"/api/tasks/{gone}/duplicate",
                       headers=AS(admin_id)).status_code == 404


def test_a_board_viewer_cannot_duplicate(client, admin_id, board, viewer):
    r = client.post(f"/api/tasks/{board['b']}/duplicate", headers=AS(viewer))
    assert r.status_code == 403, r.text
    assert _subs(client, board["id"], admin_id, board["p1"]) == [
        board["a"], board["b"], board["c"]]


def test_someone_not_on_the_board_cannot_duplicate(client, admin_id, board, stranger):
    r = client.post(f"/api/tasks/{board['b']}/duplicate", headers=AS(stranger))
    assert r.status_code in (403, 404), r.text
    assert _subs(client, board["id"], admin_id, board["p1"]) == [
        board["a"], board["b"], board["c"]]


# ── העברה לפריט אחר ───────────────────────────────────────────────────────

def test_a_moved_sub_item_lands_at_the_bottom_of_the_new_parent_in_its_group(
        client, admin_id, board):
    bid, p1, p2 = board["id"], board["p1"], board["p2"]
    there = _add(client, admin_id, "כבר שם", bid, board["g2"], parent=p2)["id"]
    r = client.post(f"/api/tasks/{board['a']}/move", headers=AS(admin_id),
                    json={"parent_id": p2})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["status"] == "moved"
    assert j["from_parent_id"] == p1 and j["to_parent_id"] == p2
    assert j["task"]["id"] == board["a"]
    assert j["task"]["parent_id"] == p2 and j["task"]["group_id"] == board["g2"]
    assert _subs(client, bid, admin_id, p2) == [there, board["a"]]
    assert _subs(client, bid, admin_id, p1) == [board["b"], board["c"]]


def test_moving_a_sub_item_to_its_own_parent_changes_nothing(client, admin_id, board):
    r = client.post(f"/api/tasks/{board['a']}/move", headers=AS(admin_id),
                    json={"parent_id": board["p1"]})
    assert r.status_code == 200, r.text
    assert r.json()["from_parent_id"] == r.json()["to_parent_id"] == board["p1"]
    assert _subs(client, board["id"], admin_id, board["p1"]) == [
        board["a"], board["b"], board["c"]]


def test_a_top_level_item_is_not_moved_under_another(client, admin_id, board):
    r = client.post(f"/api/tasks/{board['p1']}/move", headers=AS(admin_id),
                    json={"parent_id": board["p2"]})
    assert r.status_code == 400, r.text
    assert client.get(f"/api/tasks/{board['p1']}",
                      headers=AS(admin_id)).json()["parent_id"] is None


def test_a_parent_id_that_is_not_a_number_is_400(client, admin_id, board):
    for bad in ("שלום", None, [1]):
        r = client.post(f"/api/tasks/{board['a']}/move", headers=AS(admin_id),
                        json={"parent_id": bad})
        assert r.status_code == 400, (bad, r.status_code, r.text)


def test_an_unknown_target_parent_is_404(client, admin_id, board):
    r = client.post(f"/api/tasks/{board['a']}/move", headers=AS(admin_id),
                    json={"parent_id": 99999999})
    assert r.status_code == 404, r.text


def test_a_sub_item_cannot_become_the_parent(client, admin_id, board):
    r = client.post(f"/api/tasks/{board['c']}/move", headers=AS(admin_id),
                    json={"parent_id": board["a"]})
    assert r.status_code == 400, r.text
    assert _subs(client, board["id"], admin_id, board["p1"]) == [
        board["a"], board["b"], board["c"]]


def test_an_archived_item_cannot_become_the_parent(client, admin_id, board):
    shelved = _add(client, admin_id, "בארכיון", board["id"], board["g2"])["id"]
    with Session(cityos_main.engine) as db:
        db.query(Task).filter(Task.id == shelved).update({"is_archived": True})
        db.commit()
    r = client.post(f"/api/tasks/{board['a']}/move", headers=AS(admin_id),
                    json={"parent_id": shelved})
    assert r.status_code == 400, r.text


def test_a_sub_item_is_not_moved_to_an_item_on_another_board(client, admin_id, board):
    other = _new_board(client, admin_id, "לוח אחר לתפריט")
    try:
        far = _add(client, admin_id, "פריט רחוק", other)["id"]
        r = client.post(f"/api/tasks/{board['a']}/move", headers=AS(admin_id),
                        json={"parent_id": far})
        assert r.status_code == 400, r.text
        assert client.get(f"/api/tasks/{board['a']}",
                          headers=AS(admin_id)).json()["parent_id"] == board["p1"]
    finally:
        client.delete(f"/api/boards/{other}", headers=AS(admin_id))


def test_a_board_viewer_cannot_move_a_sub_item(client, admin_id, board, viewer):
    r = client.post(f"/api/tasks/{board['a']}/move", headers=AS(viewer),
                    json={"parent_id": board["p2"]})
    assert r.status_code == 403, r.text
    assert _subs(client, board["id"], admin_id, board["p2"]) == []


def test_patch_still_refuses_to_change_a_parent(client, admin_id, board):
    """The move route is the one door: it checks the target and fixes group
    and position. A PATCH that re-parented would skip all of that."""
    r = client.patch(f"/api/tasks/{board['a']}", headers=AS(admin_id),
                     json={"parent_id": board["p2"]})
    assert r.status_code == 400, r.text
    assert _subs(client, board["id"], admin_id, board["p1"]) == [
        board["a"], board["b"], board["c"]]


# ── צור תת-פריט חדש מתחת ──────────────────────────────────────────────────

def test_a_sub_item_created_after_a_sibling_lands_right_below_it(client, admin_id, board):
    new = _add(client, admin_id, "חדש", parent=board["p1"], after_id=board["a"])["id"]
    assert _subs(client, board["id"], admin_id, board["p1"]) == [
        board["a"], new, board["b"], board["c"]]


def test_inserting_below_twice_keeps_each_new_row_under_its_anchor(client, admin_id, board):
    x = _add(client, admin_id, "x", parent=board["p1"], after_id=board["b"])["id"]
    y = _add(client, admin_id, "y", parent=board["p1"], after_id=board["a"])["id"]
    assert _subs(client, board["id"], admin_id, board["p1"]) == [
        board["a"], y, board["b"], x, board["c"]]


def test_without_an_anchor_a_new_sub_item_still_goes_to_the_bottom(client, admin_id, board):
    new = _add(client, admin_id, "בתחתית", parent=board["p1"])["id"]
    assert _subs(client, board["id"], admin_id, board["p1"]) == [
        board["a"], board["b"], board["c"], new]


def test_a_top_level_anchor_is_refused_and_nothing_is_created(client, admin_id, board):
    r = client.post("/api/tasks", headers=AS(admin_id),
                    json={"title": "לא ייווצר", "parent_id": board["p1"],
                          "after_id": board["p2"]})
    assert r.status_code == 400, r.text
    assert _subs(client, board["id"], admin_id, board["p1"]) == [
        board["a"], board["b"], board["c"]]


def test_an_anchor_from_another_parents_list_is_refused(client, admin_id, board):
    theirs = _add(client, admin_id, "של אב 2", board["id"], board["g2"],
                  parent=board["p2"])["id"]
    r = client.post("/api/tasks", headers=AS(admin_id),
                    json={"title": "לא ייווצר", "parent_id": board["p1"],
                          "after_id": theirs})
    assert r.status_code == 400, r.text
    assert _subs(client, board["id"], admin_id, board["p1"]) == [
        board["a"], board["b"], board["c"]]


def test_a_missing_anchor_is_404(client, admin_id, board):
    r = client.post("/api/tasks", headers=AS(admin_id),
                    json={"title": "לא ייווצר", "parent_id": board["p1"],
                          "after_id": 99999999})
    assert r.status_code == 404, r.text
    assert _subs(client, board["id"], admin_id, board["p1"]) == [
        board["a"], board["b"], board["c"]]


def test_a_board_viewer_cannot_create_a_sub_item_below_another(client, admin_id, board, viewer):
    r = client.post("/api/tasks", headers=AS(viewer),
                    json={"title": "לא ייווצר", "parent_id": board["p1"],
                          "after_id": board["a"]})
    assert r.status_code == 403, r.text
    assert _subs(client, board["id"], admin_id, board["p1"]) == [
        board["a"], board["b"], board["c"]]


# ── הרשאות פריט: מה שנסגר נשאר סגור ───────────────────────────────────────
# A board role is not the whole answer: an admin can close one item to one
# person. The first version of the menu checked only the board, so an editor
# could move a sub-item closed to them (and read it back in the answer), and a
# duplicate opened a closed item to everybody it had been closed to.

@pytest.fixture
def editor(client, admin_id, board):
    uid = _user(client, admin_id, "עורך בתפריט", "submenu.editor@cityos.test")
    r = client.post(f"/api/boards/{board['id']}/members", headers=AS(admin_id),
                    json={"user_id": uid, "role": "editor"})
    assert r.status_code == 200, r.text
    return uid


def _close(client, admin_id, tid, uid, perm="none"):
    r = client.post(f"/api/tasks/{tid}/permissions", headers=AS(admin_id),
                    json={"user_id": uid, "perm": perm})
    assert r.status_code == 200, r.text


def test_an_editor_cannot_move_a_sub_item_closed_to_them(client, admin_id, board, editor):
    _close(client, admin_id, board["a"], editor)
    r = client.post(f"/api/tasks/{board['a']}/move", headers=AS(editor),
                    json={"parent_id": board["p2"]})
    assert r.status_code in (403, 404), r.text
    assert "task" not in (r.json() if r.headers.get("content-type", "").startswith(
        "application/json") else {}), "the refusal handed the closed row over"
    assert _subs(client, board["id"], admin_id, board["p1"]) == [board["a"], board["b"], board["c"]]


def test_a_same_parent_move_does_not_read_out_a_closed_sub_item(client, admin_id, board, editor):
    _close(client, admin_id, board["a"], editor)
    r = client.post(f"/api/tasks/{board['a']}/move", headers=AS(editor),
                    json={"parent_id": board["p1"]})
    assert r.status_code in (403, 404), r.text


def test_a_sub_item_cannot_be_moved_under_an_item_the_mover_may_only_view(
        client, admin_id, board, editor):
    _close(client, admin_id, board["p2"], editor, perm="view")
    r = client.post(f"/api/tasks/{board['a']}/move", headers=AS(editor),
                    json={"parent_id": board["p2"]})
    assert r.status_code == 403, r.text
    assert _subs(client, board["id"], admin_id, board["p1"]) == [board["a"], board["b"], board["c"]]


def test_a_copy_stays_closed_to_whoever_the_original_was_closed_to(
        client, admin_id, board, viewer, editor):
    _close(client, admin_id, board["a"], viewer)
    r = client.post(f"/api/tasks/{board['a']}/duplicate", headers=AS(editor))
    assert r.status_code == 200, r.text
    copy = r.json()["id"]
    seen = _board_json(client, board["id"], viewer)
    ids = {s["id"] for t in seen["tasks"] for s in (t.get("subtasks") or [])}
    assert board["a"] not in ids
    assert copy not in ids, "the duplicate reopened a closed item to the person it was closed to"
