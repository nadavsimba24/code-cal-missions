"""שכפול קבוצה מתפריט ה־⋯ שלה — עם העדכונים או בלעדיהם, כמו ב־monday.

"שכפול קבוצה, עם או בלי העדכונים": a board admin opens a group's ⋯ menu and
gets a second group holding the same items, the same sub-items and the same
cells, directly below the first — and, if asked, the same conversations.

POST /api/groups/{id}/duplicate, body {"with_updates": bool, "request_id": str}.

Pinned here, and why each one matters:

  · where it lands — on the same board, immediately after the original, with
    the groups after it pushed down and every other group in the same order.
    A copy that lands at the foot of a long board reads as nothing happening;
  · what it holds — same colour, same items in the same order, same sub-items,
    same titles, the same cells except the ones _duplicable_cells deliberately
    leaves behind (a files cell, a connect link), all under NEW ids, while the
    original and everything in it is left exactly as it was;
  · the updates — with_updates copies comments and threaded replies as new rows
    on the copies (replies re-parented, same author, same words) and adds
    nothing to the originals; without it the copies are silent. What the
    automation engine wrote is not a person's update and does not travel;
  · its name — "<name> – עותק", then "<name> – עותק 2";
  · what it does not set off — no rule "when an item is created" runs and
    nobody is notified: a copy is the admin rearranging, not work arriving;
  · that it is all-or-nothing — a failure part way leaves no half group;
  · that a retried click (the same request_id) makes one copy, not two;
  · that the bin and the archive stay where they are;
  · who may — the board's admin. An editor fills a board in but does not
    decide what groups it has (create_group_api says the same), and somebody
    who is not on the board is refused.
"""
import pytest
from sqlalchemy.orm import Session

import main as cityos_main
from models import AuditLog, Comment, Group, Notification, Task

COPY = " – עותק"          # en dash, as the spec writes it


def AS(uid):
    return {"X-CityOS-User": str(uid)}


# ── setup helpers ───────────────────────────────────────────────────────────

def _new_board(client, admin_id, name):
    r = client.post("/api/boards", headers=AS(admin_id),
                    json={"name": name, "workspace_id": 1})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _group(client, bid, admin_id, name, color="#0073ea"):
    r = client.post("/api/groups", headers=AS(admin_id),
                    json={"board_id": bid, "name": name, "color": color})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _add(client, admin_id, bid, gid, title, parent=None, **kw):
    body = {"board_id": bid, "group_id": gid, "title": title, **kw}
    if parent is not None:
        body["parent_id"] = parent
    r = client.post("/api/tasks", headers=AS(admin_id), json=body)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _comment(client, uid, tid, content, parent=None):
    body = {"content": content}
    if parent is not None:
        body["parent_id"] = parent
    r = client.post(f"/api/tasks/{tid}/comments", headers=AS(uid), json=body)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _columns(client, bid, admin_id, *specs):
    cols = client.get(f"/api/boards/{bid}", headers=AS(admin_id)).json()["columns"]
    cols = list(cols) + [dict(s) for s in specs]
    r = client.patch(f"/api/boards/{bid}", headers=AS(admin_id), json={"columns": cols})
    assert r.status_code == 200, r.text


def _member(client, admin_id, bid, uid, role):
    r = client.post(f"/api/boards/{bid}/members", headers=AS(admin_id),
                    json={"user_id": uid, "role": role})
    assert r.status_code == 200, r.text


def _dup(client, gid, uid, **body):
    return client.post(f"/api/groups/{gid}/duplicate", headers=AS(uid), json=body)


# ── reading the board back ──────────────────────────────────────────────────

def _groups(bid):
    """The board's live groups in the order the board draws them."""
    with Session(cityos_main.engine) as db:
        return [(g.id, g.name, g.position, g.color)
                for g in db.query(Group).filter(Group.board_id == bid)
                .order_by(Group.position, Group.id).all()]


def _tree(gid):
    """A group's live, unarchived items as the board draws them: top-level
    items in order, each with its sub-items in order. Ids and everything a copy
    is compared on."""
    with Session(cityos_main.engine) as db:
        tops = (db.query(Task).filter(Task.group_id == gid, Task.parent_id == None,  # noqa: E711
                                      Task.is_archived == False)                    # noqa: E712
                .order_by(Task.position, Task.id).all())
        out = []
        for t in tops:
            subs = (db.query(Task).filter(Task.parent_id == t.id,
                                          Task.is_archived == False)                 # noqa: E712
                    .order_by(Task.position, Task.id).all())
            out.append({"id": t.id, "title": t.title, "cells": dict(t.custom_fields or {}),
                        "subs": [{"id": s.id, "title": s.title,
                                  "cells": dict(s.custom_fields or {})} for s in subs]})
        return out


def _ids(tree):
    return [t["id"] for t in tree] + [s["id"] for t in tree for s in t["subs"]]


def _comments(task_ids):
    """Every comment on the given items: id → (task, author, parent, content)."""
    with Session(cityos_main.engine) as db:
        return {c.id: (c.task_id, c.user_id, c.parent_id, c.content)
                for c in db.query(Comment).filter(Comment.task_id.in_(task_ids)).all()}


def _everything(bid):
    """Every task row on the board — the bin and the archive included — and
    every group row, binned ones too: what "nothing partial was left" counts."""
    with Session(cityos_main.engine) as db:
        tasks = {t.id for t in db.query(Task).execution_options(include_deleted=True)
                 .filter(Task.board_id == bid).all()}
        groups = {g.id for g in db.query(Group).execution_options(include_deleted=True)
                  .filter(Group.board_id == bid).all()}
        comments = db.query(Comment).filter(Comment.task_id.in_(tasks or [0])).count()
    return tasks, groups, comments


def _notifications():
    with Session(cityos_main.engine) as db:
        return db.query(Notification).count()


# ── the board every test copies from ────────────────────────────────────────

ENGINE_SAYS = "נכתב בידי המנוע — לא עדכון של אדם"


@pytest.fixture
def board(client, admin_id, guinea_id):
    """A board of its own, deleted afterwards.

    Three groups — לפני, מקור, אחרי — so "right after the original" and "the
    ones after it moved down" can both be seen. מקור holds:

      A   a text cell and a files cell; a comment with a reply, by two people
      B   two sub-items, the first with a comment of its own
      C   in the recycle bin                       — must not be copied
      D   archived                                 — must not be copied

    Two live rules on the board, "when an item is created": one writes an
    update (post_update), the other notifies guinea. Every item made through
    the API below therefore already carries one engine-written update — which
    a duplicate must leave behind — and a duplicate that set the rules off
    would show as a new engine update or a new notification.
    """
    bid = _new_board(client, admin_id, "שכפול קבוצה")
    try:
        _member(client, admin_id, bid, guinea_id, "editor")
        _columns(client, bid, admin_id,
                 {"id": "col_text0", "type": "text", "title": "הערה"},
                 {"id": "col_files0", "type": "files", "title": "קבצים"})
        before = _group(client, bid, admin_id, "לפני", "#579bfc")
        src = _group(client, bid, admin_id, "מקור", "#e2445c")
        after = _group(client, bid, admin_id, "אחרי", "#00c875")

        r = client.post(f"/api/boards/{bid}/automations", headers=AS(admin_id),
                        json={"recipe_id": "created_set_priority",
                              "config": {"a_priority": "high",
                                         "actions": [{"key": "post_update",
                                                      "values": {"text": ENGINE_SAYS}}]}})
        assert r.status_code == 200, r.text
        r = client.post(f"/api/boards/{bid}/automations", headers=AS(admin_id),
                        json={"recipe_id": "created_notify_person",
                              "config": {"a_person": {"kind": "user", "value": guinea_id}}})
        assert r.status_code == 200, r.text

        a = _add(client, admin_id, bid, src, "פריט א",
                 custom_fields={"col_text0": "צפון"})
        b = _add(client, admin_id, bid, src, "פריט ב")
        b1 = _add(client, admin_id, bid, src, "תת ב1", parent=b)
        b2 = _add(client, admin_id, bid, src, "תת ב2", parent=b)
        c = _add(client, admin_id, bid, src, "פריט בסל")
        d = _add(client, admin_id, bid, src, "פריט בארכיון")
        _add(client, admin_id, bid, before, "שכן מלמעלה")
        _add(client, admin_id, bid, after, "שכן מלמטה")

        # A files cell names uploads on disk under the cell that owns them;
        # written directly, since what is pinned is only that it stays behind.
        with Session(cityos_main.engine) as db:
            t = db.query(Task).filter(Task.id == a).first()
            t.custom_fields = {**(t.custom_fields or {}),
                               "col_files0": [{"name": "תוכנית.pdf", "url": "/uploads/x.pdf"}]}
            db.query(Task).filter(Task.id == d).first().is_archived = True
            db.commit()
        assert client.delete(f"/api/tasks/{c}", headers=AS(admin_id)).status_code == 200

        top = _comment(client, admin_id, a, "עדכון ראשון על א")
        _comment(client, guinea_id, a, "תשובה של עורך", parent=top)
        _comment(client, admin_id, b1, "עדכון על תת־פריט")

        yield {"id": bid, "before": before, "src": src, "after": after,
               "a": a, "b": b, "b1": b1, "b2": b2, "binned": c, "archived": d}
    finally:
        client.delete(f"/api/boards/{bid}", headers=AS(admin_id))


# ── where it lands, what it is called ───────────────────────────────────────

def test_the_copy_lands_right_after_the_original_and_the_rest_keep_their_order(
        client, admin_id, board):
    bid = board["id"]
    was = _groups(bid)
    r = _dup(client, board["src"], admin_id)
    assert r.status_code == 200, r.text
    new = r.json()["group"]["id"]
    now = _groups(bid)

    order_was = [g[0] for g in was]
    order_now = [g[0] for g in now]
    i = order_was.index(board["src"])
    assert order_now == order_was[:i + 1] + [new] + order_was[i + 1:], (
        "the copy is not directly after its original, or the others moved", order_was, order_now)
    # stored positions are strictly increasing, so the order is not left to an id tiebreak
    positions = [g[2] for g in now]
    assert positions == sorted(positions) and len(set(positions)) == len(positions), now
    assert r.json()["group"]["position"] == dict((g[0], g[2]) for g in now)[new]


def test_the_copy_has_the_originals_colour_and_its_name_says_it_is_a_copy(
        client, admin_id, board):
    r = _dup(client, board["src"], admin_id)
    assert r.status_code == 200, r.text
    body = r.json()
    g = body["group"]
    assert set(g) >= {"id", "name", "position", "color", "task_status"}, g
    assert g["name"] == "מקור" + COPY
    assert g["color"] == "#e2445c"
    assert g["id"] != board["src"]

    r2 = _dup(client, board["src"], admin_id)
    assert r2.status_code == 200, r2.text
    assert r2.json()["group"]["name"] == "מקור" + COPY + " 2", (
        "a second copy of the same group must be told apart from the first")


# ── what it holds ───────────────────────────────────────────────────────────

def test_the_items_sub_items_and_cells_are_copied_in_order_under_new_ids(
        client, admin_id, board):
    bid = board["id"]
    src_before = _tree(board["src"])
    r = _dup(client, board["src"], admin_id)
    assert r.status_code == 200, r.text
    new = r.json()["group"]["id"]
    copy = _tree(new)

    assert [t["title"] for t in copy] == [t["title"] for t in src_before] == ["פריט א", "פריט ב"], (
        "the copy's items, titles or order differ — or the binned/archived ones came along",
        [t["title"] for t in copy])
    for o, c in zip(src_before, copy):
        assert [s["title"] for s in c["subs"]] == [s["title"] for s in o["subs"]], (o, c)
    assert r.json()["items"] == 2
    assert r.json()["subitems"] == 2

    # new ids everywhere, and every copied row is on this board and in the copy
    assert not set(_ids(copy)) & set(_ids(src_before)), "a copy reused an original's id"
    with Session(cityos_main.engine) as db:
        for t in db.query(Task).filter(Task.id.in_(_ids(copy))).all():
            assert t.board_id == bid and t.group_id == new, (t.id, t.board_id, t.group_id)

    # cells: the text cell travels, the files cell is left behind
    a_copy = copy[0]["cells"]
    assert a_copy.get("col_text0") == "צפון", a_copy
    assert "col_files0" not in a_copy or not a_copy["col_files0"], (
        "a files cell was copied — two cells would name one upload", a_copy)
    for o, c in zip(src_before, copy):
        want = {k: v for k, v in o["cells"].items() if k != "col_files0"}
        got = {k: v for k, v in c["cells"].items() if k != "col_files0"}
        assert got == want, (o["title"], want, got)
        for os_, cs in zip(o["subs"], c["subs"]):
            assert cs["cells"] == os_["cells"], (os_["title"], os_["cells"], cs["cells"])


def test_the_original_group_and_everything_in_it_are_left_as_they_were(
        client, admin_id, board):
    src = board["src"]
    with Session(cityos_main.engine) as db:
        g = db.query(Group).filter(Group.id == src).first()
        g_was = (g.name, g.color)
    tree_was = _tree(src)
    comments_was = _comments(_ids(tree_was))
    others_was = [x for x in _groups(board["id"]) if x[0] != src]

    r = _dup(client, src, admin_id, with_updates=True)
    assert r.status_code == 200, r.text

    with Session(cityos_main.engine) as db:
        g = db.query(Group).filter(Group.id == src).first()
        assert (g.name, g.color) == g_was
    assert _tree(src) == tree_was, "the original's items changed"
    assert _comments(_ids(tree_was)) == comments_was, (
        "the original's conversations changed — copying must add to the copy only")
    # the other groups keep name and colour; only positions after the copy move
    others_now = {x[0]: x for x in _groups(board["id"]) if x[0] not in (src, r.json()["group"]["id"])}
    for gid, name, _pos, color in others_was:
        assert (others_now[gid][1], others_now[gid][3]) == (name, color)


def test_the_bin_and_the_archive_stay_behind(client, admin_id, board):
    r = _dup(client, board["src"], admin_id)
    assert r.status_code == 200, r.text
    new = r.json()["group"]["id"]
    with Session(cityos_main.engine) as db:
        titles = [t.title for t in db.query(Task).execution_options(include_deleted=True)
                  .filter(Task.group_id == new).all()]
    assert "פריט בסל" not in titles, "an item in the recycle bin was copied"
    assert "פריט בארכיון" not in titles, "an archived item was copied"


# ── the updates ─────────────────────────────────────────────────────────────

def _people_said(task_ids):
    """What people wrote on the given items, leaving the engine out."""
    return {k: v for k, v in _comments(task_ids).items() if v[3] != ENGINE_SAYS}


def test_with_updates_the_conversations_come_along_as_new_rows_threaded_the_same_way(
        client, admin_id, guinea_id, board):
    src_tree = _tree(board["src"])
    orig_comments = _comments(_ids(src_tree))
    r = _dup(client, board["src"], admin_id, with_updates=True)
    assert r.status_code == 200, r.text
    new_tree = _tree(r.json()["group"]["id"])
    copied = _comments(_ids(new_tree))

    # original item id → copy id, by position in the tree
    pair = dict(zip(_ids(src_tree), _ids(new_tree)))
    assert len(pair) == len(_ids(src_tree)) == len(_ids(new_tree))

    people = {k: v for k, v in orig_comments.items() if v[3] != ENGINE_SAYS}
    assert len(people) == 3, people
    # the originals really do carry engine-written updates, or leaving them
    # behind below would prove nothing
    assert sum(1 for v in orig_comments.values() if v[3] == ENGINE_SAYS) >= 2, orig_comments
    assert r.json()["updates"] == 3, r.json()

    assert not set(copied) & set(orig_comments), "a copied update reused an original's id"
    assert ENGINE_SAYS not in {v[3] for v in copied.values()}, (
        "an update the automation engine wrote was copied as if a person had written it")
    # same author, same words, on the copy of the same item
    want = sorted((pair[t], u, p is not None, txt) for t, u, p, txt in people.values())
    got = sorted((t, u, p is not None, txt) for t, u, p, txt in copied.values())
    assert got == want, (want, got)
    # the reply hangs off the COPY of its parent, not off the original
    for cid, (t, u, parent, txt) in copied.items():
        if parent is not None:
            assert parent in copied, ("a copied reply still points at the original thread",
                                      cid, parent)
            assert copied[parent][0] == t and copied[parent][3] == "עדכון ראשון על א"
    assert {v[1] for v in copied.values()} == {admin_id, guinea_id}

    # the originals did not grow
    assert _comments(_ids(src_tree)) == orig_comments


def test_without_updates_the_copies_start_silent(client, admin_id, board):
    for body in ({}, {"with_updates": False}):
        r = _dup(client, board["src"], admin_id, **body)
        assert r.status_code == 200, r.text
        new_tree = _tree(r.json()["group"]["id"])
        assert _comments(_ids(new_tree)) == {}, (
            "updates arrived on a copy nobody asked to copy them to", body)
        assert r.json()["updates"] == 0


def test_the_activity_log_of_the_originals_is_not_copied(client, admin_id, board):
    r = _dup(client, board["src"], admin_id, with_updates=True)
    assert r.status_code == 200, r.text
    new_ids = _ids(_tree(r.json()["group"]["id"]))
    with Session(cityos_main.engine) as db:
        rows = (db.query(AuditLog).filter(AuditLog.entity_type == "task",
                                          AuditLog.entity_id.in_(new_ids)).all())
        # an item's own history is what happened to IT — a copy's starts at
        # its creation, it does not inherit the original's edits and comments
        copied_history = [(x.action, x.field_name) for x in rows
                          if x.action not in ("create",)]
    assert not [h for h in copied_history if h[0] in ("update", "comment")], copied_history


# ── what it does not set off ────────────────────────────────────────────────

def test_a_duplicate_runs_no_rule_and_notifies_nobody(client, admin_id, board):
    """Both board rules are live and fire on "an item is created". The copies
    are items being created, but by an admin rearranging the board, not by
    work arriving — so the engine writes nothing on them and nobody hears."""
    bid = board["id"]
    with Session(cityos_main.engine) as db:
        db.query(Task).filter(Task.id == board["a"]).first().priority = \
            cityos_main.Priority.LOW
        db.commit()
    notes = _notifications()
    with Session(cityos_main.engine) as db:
        runs = db.query(cityos_main.AutomationRun).count()

    r = _dup(client, board["src"], admin_id)
    assert r.status_code == 200, r.text
    new_tree = _tree(r.json()["group"]["id"])

    assert _notifications() == notes, "duplicating a group sent notifications"
    assert _comments(_ids(new_tree)) == {}, (
        "the engine wrote on a copy — a 'when an item is created' rule ran")
    with Session(cityos_main.engine) as db:
        a_copy = db.query(Task).filter(Task.id == new_tree[0]["id"]).first()
        assert a_copy.priority == cityos_main.Priority.LOW, (
            "the copy's priority was set by the rule, not copied from the original")
        assert db.query(cityos_main.AutomationRun).count() == runs, "an automation run was recorded"

    # …and the rules were live all along: an item made the ordinary way sets
    # both off, so the silence above was the duplicate's and not the board's
    fresh = _add(client, admin_id, bid, board["src"], "נוצר כרגיל")
    assert _notifications() > notes, "the notify rule is not live — the check above proved nothing"
    assert ENGINE_SAYS in {v[3] for v in _comments([fresh]).values()}, (
        "the post_update rule is not live — the check above proved nothing")


# ── retry, failure ──────────────────────────────────────────────────────────

def test_the_same_request_id_twice_makes_one_copy_and_answers_the_same(
        client, admin_id, board):
    bid = board["id"]
    first = _dup(client, board["src"], admin_id, request_id="dup-group-retry-1")
    assert first.status_code == 200, first.text
    groups_after_first = _groups(bid)
    second = _dup(client, board["src"], admin_id, request_id="dup-group-retry-1")
    assert second.status_code == 200, second.text
    assert second.json() == first.json()
    assert _groups(bid) == groups_after_first, "a retried request made a second copy"


def test_a_failure_part_way_leaves_nothing_behind(client, admin_id, board, monkeypatch):
    """The copy is made in one transaction. Making the update copy fail — after
    the group and its items have been written and flushed — must leave the
    board exactly as it was: no group, no items, no updates.

    The failure is forced in _engine_comment, which the route asks about each
    update only once the group and every item are already in the session; a
    failure any earlier would prove nothing about a half-made copy."""
    bid = board["id"]
    was = _everything(bid)
    asked = []

    def boom(*a, **kw):
        asked.append(1)
        raise RuntimeError("forced failure while copying updates")

    monkeypatch.setattr(cityos_main, "_engine_comment", boom)
    try:
        r = _dup(client, board["src"], admin_id, with_updates=True)
        failed = r.status_code >= 500
    except RuntimeError:
        failed = True
    monkeypatch.undo()
    assert asked and failed, "the forced failure did not reach the copy — the test proves nothing"
    assert _everything(bid) == was, "a failed duplicate left part of a copy on the board"
    # and the same click can then succeed: a failed attempt keeps no claim on its request_id
    r = _dup(client, board["src"], admin_id, with_updates=True, request_id="after-a-failure")
    assert r.status_code == 200, r.text


# ── refusals ────────────────────────────────────────────────────────────────

def test_an_unknown_group_or_one_in_the_bin_is_not_found(client, admin_id, board):
    assert _dup(client, 99999999, admin_id).status_code == 404
    gone = _group(client, board["id"], admin_id, "לסל")
    assert client.delete(f"/api/groups/{gone}", headers=AS(admin_id)).status_code == 200
    r = _dup(client, gone, admin_id)
    assert r.status_code == 404, r.text


def test_only_the_boards_admin_may_duplicate_a_group(client, admin_id, guinea_id,
                                                     member_id, board):
    bid = board["id"]
    was = _everything(bid)
    r = _dup(client, board["src"], guinea_id)          # an editor of this board
    assert r.status_code == 403, r.text
    r = _dup(client, board["src"], member_id)          # not on this board at all
    assert r.status_code in (403, 404), r.text
    r = client.post(f"/api/groups/{board['src']}/duplicate", json={},
                    headers={"X-CityOS-User": ""})    # nobody
    assert r.status_code in (401, 403), r.text
    assert _everything(bid) == was


def test_the_acting_admin_comes_from_the_transport_not_the_body(
        client, admin_id, guinea_id, board):
    r = client.post(f"/api/groups/{board['src']}/duplicate", headers=AS(guinea_id),
                    json={"actor_id": admin_id, "user_id": admin_id})
    assert r.status_code == 403, r.text


@pytest.mark.parametrize("body", [
    {"with_updates": "yes"},
    {"with_updates": 1},
    {"with_updates": None, "request_id": 5},
    {"request_id": "x" * 101},
    {"request_id": ["a"]},
])
def test_a_malformed_body_is_a_bad_request_and_copies_nothing(client, admin_id, board, body):
    body = {k: v for k, v in body.items() if v is not None}
    was = _everything(board["id"])
    r = _dup(client, board["src"], admin_id, **body)
    assert r.status_code == 400, (body, r.status_code, r.text)
    assert _everything(board["id"]) == was
