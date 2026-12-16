"""A connect question may offer only the items in some of the linked board's groups.

The case that asked for it: a "דיווחי פגישות" form links each report to a
contract on the "חוזים" board, and the person filling it in should be offered
the contracts in "חוזים פעילים" — never the ones in "חוזים לא פעילים". The
question carries `settings.groups`, a list of group ids on the linked board.

What is pinned here, and why each line matters:

- The setting is a list of group ids and nothing else. Garbage is refused
  ("קבוצות לא תקינות"), and so is a group that is not on the board the column
  links to ("קבוצה שנבחרה אינה בלוח המקושר") — a group id from another board
  would otherwise either restrict to nothing or, worse, name a board the
  builder was never shown. A question on any other kind of column may not
  carry it at all.
- The restriction narrows the list; it never widens it. Every visibility rule
  test_form_connect_question.py pins still holds inside the chosen groups.
- The list is per QUESTION, not per target board. The public JSON caches
  connect options by the boards a column links to — two questions over the
  same board with different groups must not share one cached list.
- The respondent is not told which groups were chosen, by id or by name: a
  group's name is board structure the form does not grant.
- The list is a courtesy and the submission is the rule. An id outside the
  groups is refused at submit — including a contract that was active when the
  page opened and was moved to "חוזים לא פעילים" before the respondent pressed
  send.
- A column retyped away from connect takes the setting with it; and a
  question with no groups behaves exactly as it did before this existed.
"""
import pathlib
import re
import shutil
import subprocess

import pytest
from sqlalchemy.orm import Session

import main as cityos_main
from models import ItemLink, Task

AS = lambda uid: {"X-CityOS-User": str(uid)}
ANON = {"X-CityOS-User": ""}

BAD_GROUPS = "קבוצות לא תקינות"
NOT_ON_TARGET = "קבוצה שנבחרה אינה בלוח המקושר"
UNAVAILABLE = "אחד הפריטים שנבחרו אינו זמין"

ACTIVE = "חוזים פעילים"
INACTIVE = "חוזים לא פעילים"


# ── building blocks ──────────────────────────────────────────────────

def _board(client, admin_id, name):
    r = client.post("/api/boards", json={"name": name, "user_id": admin_id})
    assert r.status_code == 200, r.text[:300]
    return r.json()["id"]


def _group(client, bid, admin_id, name):
    r = client.post("/api/groups", json={"board_id": bid, "name": name},
                    headers=AS(admin_id))
    assert r.status_code == 200, r.text[:300]
    return r.json()["id"]


def _item(client, bid, admin_id, title, group_id=None):
    body = {"board_id": bid, "title": title, "user_id": admin_id}
    if group_id is not None:
        body["group_id"] = group_id
    r = client.post("/api/tasks", json=body)
    assert r.status_code == 200, r.text[:300]
    tid = r.json()["id"]
    if group_id is not None:
        assert _group_of(tid) == group_id, "the item did not land in the group asked for"
    return tid


def _group_of(tid):
    with Session(cityos_main.engine) as db:
        return db.query(Task.group_id).filter(Task.id == tid).scalar()


def _cols(client, bid):
    return client.get(f"/api/boards/{bid}", headers=AS(1)).json()["columns"]


def _add_cols(client, bid, admin_id, *new):
    r = client.patch(f"/api/boards/{bid}",
                     json={"actor_id": admin_id, "columns": _cols(client, bid) + list(new)},
                     headers=AS(admin_id))
    assert r.status_code == 200, r.text[:300]


def _member(client, bid, admin_id, uid, role="editor"):
    r = client.post(f"/api/boards/{bid}/members",
                    json={"actor_id": admin_id, "user_id": uid, "role": role})
    assert r.status_code == 200, r.text[:300]


def _drop(client, admin_id, *bids):
    for bid in bids:
        client.delete(f"/api/boards/{bid}", headers=AS(admin_id))


HARNESS = pathlib.Path(__file__).resolve().parent / "frontend" / "form_connect_groups.mjs"


class Setup:
    """A "חוזים" board with an active and an inactive group, a contract in
    each, a "דיווחי פגישות" board with a connect column onto it, and a
    published PUBLIC_LINK form on the reports board asking that question."""


def _setup(client, admin_id, tag, *, groups=None, multiple=True, two_way=False):
    s = Setup()
    s.dst = _board(client, admin_id, f"חוזים {tag}")
    s.src = _board(client, admin_id, f"דיווחי פגישות {tag}")
    s.other = _board(client, admin_id, f"לוח אחר {tag}")
    s.boards = (s.src, s.dst, s.other)
    s.active = _group(client, s.dst, admin_id, ACTIVE)
    s.inactive = _group(client, s.dst, admin_id, INACTIVE)
    s.on = _item(client, s.dst, admin_id, f"חוזה פעיל {tag}", s.active)
    s.off = _item(client, s.dst, admin_id, f"חוזה לא פעיל {tag}", s.inactive)
    _add_cols(client, s.src, admin_id,
              {"type": "connect", "title": "חוזה",
               "connect": {"board_ids": [s.dst], "multiple": multiple,
                           "two_way": two_way}})
    s.col = next(c for c in _cols(client, s.src)
                 if c["type"] == "connect" and c["title"] == "חוזה")
    f = client.post(f"/api/boards/{s.src}/forms", json={}, headers=AS(admin_id))
    assert f.status_code == 200, f.text[:300]
    s.fid = f.json()["id"]
    body = {"kind": "question", "field_key": s.col["id"], "label": "איזה חוזה"}
    if groups is not None:
        body["settings"] = {"groups": groups(s) if callable(groups) else groups}
    q = client.post(f"/api/forms/{s.fid}/components", json=body, headers=AS(admin_id))
    assert q.status_code == 200, f"the connect question could not be made: {q.text[:300]}"
    s.qid = q.json()["id"]
    client.patch(f"/api/forms/{s.fid}", json={"access": "PUBLIC_LINK"}, headers=AS(admin_id))
    client.patch(f"/api/forms/{s.fid}", json={"status": "PUBLISHED"}, headers=AS(admin_id))
    s.tok = client.get(f"/api/forms/{s.fid}", headers=AS(admin_id)).json()["public_token"]
    return s


def _only_active(s):
    return [s.active]


def _set(client, s, settings, admin_id, qid=None):
    return client.patch(f"/api/forms/{s.fid}/components/{qid or s.qid}",
                        json={"settings": settings}, headers=AS(admin_id))


def _builder_q(client, s, admin_id, qid=None):
    doc = client.get(f"/api/forms/{s.fid}", headers=AS(admin_id)).json()
    return next(c for c in doc["components"] if c.get("id") == (qid or s.qid))


def _q(doc, qid):
    return next((c for c in doc["components"] if c.get("id") == qid), None)


def _public(client, s, headers):
    r = client.get(f"/api/public/forms/{s.tok}", headers=headers)
    assert r.status_code == 200, r.text[:300]
    return r


def _offered(client, s, headers, qid=None):
    q = _q(_public(client, s, headers).json(), qid or s.qid)
    assert q is not None, "the connect question was not sent at all"
    return [o["value"] for o in q.get("options") or []]


def _preview_offered(client, s, admin_id, qid=None):
    r = client.get(f"/api/forms/{s.fid}/preview", headers=AS(admin_id))
    assert r.status_code == 200, r.text[:300]
    return [o["value"] for o in (_q(r.json(), qid or s.qid).get("options") or [])]


def _submit(client, s, answer, headers):
    return client.post(f"/api/public/forms/{s.tok}/submit",
                       json={"answers": {str(s.qid): answer}}, headers=headers)


def _made(s):
    with Session(cityos_main.engine) as db:
        return [t.id for t in db.query(Task)
                .execution_options(include_deleted=True)
                .filter(Task.form_view_id == s.fid).order_by(Task.id).all()]


def _cell(client, tid, col_id, uid):
    t = client.get(f"/api/tasks/{tid}", headers=AS(uid)).json()
    return (t.get("custom_fields") or {}).get(col_id) or []


def _refused(r, why):
    assert r.status_code == 400, f"{r.status_code}: {r.text[:300]}"
    assert why in r.text, f"refused, but not with {why!r}: {r.text[:300]}"


# ── the setting itself ───────────────────────────────────────────────

def test_a_connect_question_keeps_the_groups_it_was_given_once_each(client, admin_id):
    s = _setup(client, admin_id, "keep")
    try:
        r = _set(client, s, {"groups": [s.active, s.active]}, admin_id)
        assert r.status_code == 200, r.text[:300]
        assert r.json()["settings"].get("groups") == [s.active], \
            f"duplicates did not collapse: {r.json()['settings']}"
        assert _builder_q(client, s, admin_id)["settings"].get("groups") == [s.active], \
            "the builder does not read back the groups it saved"
        r = _set(client, s, {"groups": [s.inactive, s.active]}, admin_id)
        assert r.status_code == 200, r.text[:300]
        assert sorted(r.json()["settings"]["groups"]) == sorted([s.active, s.inactive])
        assert all(isinstance(g, int) and not isinstance(g, bool)
                   for g in r.json()["settings"]["groups"]), "a group id is a number"
    finally:
        _drop(client, admin_id, *s.boards)


def test_the_groups_can_be_set_when_the_question_is_created(client, admin_id, member_id):
    s = _setup(client, admin_id, "create", groups=_only_active)
    try:
        assert _builder_q(client, s, admin_id)["settings"].get("groups") == [s.active]
        _member(client, s.dst, admin_id, member_id)
        got = _offered(client, s, AS(member_id))
        assert s.on in got and s.off not in got, got
    finally:
        _drop(client, admin_id, *s.boards)


def test_an_empty_groups_list_is_no_restriction(client, admin_id, member_id):
    s = _setup(client, admin_id, "empty", groups=_only_active)
    try:
        _member(client, s.dst, admin_id, member_id)
        assert _set(client, s, {"groups": []}, admin_id).status_code == 200
        assert not _builder_q(client, s, admin_id)["settings"].get("groups")
        got = _offered(client, s, AS(member_id))
        assert s.on in got and s.off in got, \
            f"an empty list restricted the question to nothing: {got}"
        # …and so is taking the key out altogether
        assert _set(client, s, {"groups": [s.active]}, admin_id).status_code == 200
        assert _set(client, s, {}, admin_id).status_code == 200
        assert "groups" not in _builder_q(client, s, admin_id)["settings"]
        got = _offered(client, s, AS(member_id))
        assert s.on in got and s.off in got, got
    finally:
        _drop(client, admin_id, *s.boards)


def test_garbage_in_the_groups_setting_is_refused(client, admin_id):
    s = _setup(client, admin_id, "garbage", groups=_only_active)
    try:
        for why, val in (("a word", "abc"),
                         ("a lone number", 5),
                         ("an object", {"id": 1}),
                         ("a word in the list", ["abc"]),
                         ("true in the list", [True]),
                         ("a fraction in the list", [1.5]),
                         ("an object in the list", [{"id": 1}]),
                         ("a list in the list", [[1]])):
            r = _set(client, s, {"groups": val}, admin_id)
            assert r.status_code == 400, f"{why} was accepted: {r.status_code} {r.text[:200]}"
            assert BAD_GROUPS in r.text, f"{why}: {r.text[:200]}"
        # more than a hundred is too many, whatever they are
        r = _set(client, s, {"groups": list(range(10 ** 6, 10 ** 6 + 101))}, admin_id)
        assert r.status_code == 400, f"101 groups accepted: {r.status_code} {r.text[:200]}"
        assert _builder_q(client, s, admin_id)["settings"].get("groups") == [s.active], \
            "a refused save still changed the question's groups"
    finally:
        _drop(client, admin_id, *s.boards)


def test_a_group_that_is_not_on_the_linked_board_is_refused(client, admin_id):
    s = _setup(client, admin_id, "foreign", groups=_only_active)
    try:
        elsewhere = _group(client, s.other, admin_id, "קבוצה בלוח אחר")
        own = _group(client, s.src, admin_id, "קבוצה בלוח הטופס")
        for why, val in (("a group on an unrelated board", [elsewhere]),
                         ("a group on the form's own board", [own]),
                         ("a good group beside a foreign one", [s.active, elsewhere]),
                         ("a group that does not exist", [10 ** 9])):
            r = _set(client, s, {"groups": val}, admin_id)
            _refused(r, NOT_ON_TARGET)
        assert _builder_q(client, s, admin_id)["settings"].get("groups") == [s.active]
        # the same refusal when the question is created
        f = client.post(f"/api/boards/{s.src}/forms", json={}, headers=AS(admin_id)).json()
        r = client.post(f"/api/forms/{f['id']}/components",
                        json={"kind": "question", "field_key": s.col["id"],
                              "label": "איזה חוזה", "settings": {"groups": [elsewhere]}},
                        headers=AS(admin_id))
        _refused(r, NOT_ON_TARGET)
    finally:
        _drop(client, admin_id, *s.boards)


def test_a_group_in_the_bin_is_dropped_on_save_not_refused(client, admin_id, member_id):
    """Somebody binning a shelf on "חוזים" must not stop the meeting-report
    form's author saving the form. A binned group that IS on the target board
    is dropped from the stored list; only an id that was never a group there
    is refused."""
    s = _setup(client, admin_id, "binned")
    try:
        _member(client, s.dst, admin_id, member_id)
        spare = _group(client, s.dst, admin_id, "חוזים בארכיון")
        assert client.delete(f"/api/groups/{spare}", headers=AS(admin_id)).status_code == 200
        r = _set(client, s, {"groups": [s.active, spare]}, admin_id)
        assert r.status_code == 200, f"a binned group blocked the save: {r.text[:300]}"
        assert r.json()["settings"].get("groups") == [s.active], r.json()["settings"]
        assert _builder_q(client, s, admin_id)["settings"].get("groups") == [s.active], \
            "the binned group is still stored"
        got = _offered(client, s, AS(member_id))
        assert s.on in got and s.off not in got, got
        # the binned group alone: saved, and the question does NOT widen to
        # every group — it offers nothing
        r = _set(client, s, {"groups": [spare]}, admin_id)
        assert r.status_code == 200, f"a binned group blocked the save: {r.text[:300]}"
        got = _offered(client, s, AS(member_id))
        assert got == [], f"a question cut to a binned group was offered items: {got}"
        assert _preview_offered(client, s, admin_id) == []
        before = _made(s)
        _refused(_submit(client, s, [s.off], AS(member_id)), UNAVAILABLE)
        assert _made(s) == before
    finally:
        _drop(client, admin_id, *s.boards)


def test_when_every_chosen_group_is_deleted_the_question_offers_nothing(
        client, admin_id, member_id):
    """Deleted after the form was set up. The groups are ignored at render
    and at submit — and a question left with none does not widen to the
    whole board: "חוזים לא פעילים" must never surface because "חוזים פעילים"
    went to the bin."""
    s = _setup(client, admin_id, "alldeleted", groups=_only_active)
    try:
        _member(client, s.dst, admin_id, member_id)
        # a contract in a third, unchosen group, so "offers nothing" is not
        # just the binned group's items having left with it
        third = _group(client, s.dst, admin_id, "חוזים בהמתנה")
        waiting = _item(client, s.dst, admin_id, "חוזה בהמתנה", third)
        assert client.delete(f"/api/groups/{s.active}", headers=AS(admin_id)).status_code == 200
        for who, got in (("a member", _offered(client, s, AS(member_id))),
                         ("the admin", _offered(client, s, AS(admin_id))),
                         ("the preview", _preview_offered(client, s, admin_id))):
            assert got == [], f"{who}: the question widened past its deleted group: {got}"
        before = _made(s)
        for x in (s.off, waiting):
            _refused(_submit(client, s, [x], AS(member_id)), UNAVAILABLE)
        assert _made(s) == before
        # saving the form afterwards is not blocked by the binned group
        r = client.patch(f"/api/forms/{s.fid}/components/{s.qid}",
                         json={"label": "איזה חוזה (עודכן)"}, headers=AS(admin_id))
        assert r.status_code == 200, r.text[:300]
        assert _offered(client, s, AS(member_id)) == [], "a label save widened the question"
    finally:
        _drop(client, admin_id, *s.boards)


def test_one_deleted_group_among_several_is_ignored(client, admin_id, member_id):
    s = _setup(client, admin_id, "somedeleted",
               groups=lambda s: [s.active, s.inactive])
    try:
        _member(client, s.dst, admin_id, member_id)
        assert client.delete(f"/api/groups/{s.inactive}", headers=AS(admin_id)).status_code == 200
        assert _offered(client, s, AS(member_id)) == [s.on]
        r = _submit(client, s, [s.on], AS(member_id))
        assert r.status_code == 200, r.text[:300]
        # the builder saves the list it holds, binned group and all: not
        # refused, and the binned one is dropped from what is stored
        r = _set(client, s, {"groups": [s.active, s.inactive]}, admin_id)
        assert r.status_code == 200, f"a group binned since it was chosen blocked the save: {r.text[:300]}"
        assert _builder_q(client, s, admin_id)["settings"].get("groups") == [s.active], \
            "the binned group is still stored"
    finally:
        _drop(client, admin_id, *s.boards)


def test_choosing_groups_needs_access_to_the_linked_board(client, admin_id, guinea_id):
    """Choosing groups reads the far board's group ids. Someone who may edit
    the form but was never invited to "חוזים" may not set or change them."""
    s = _setup(client, admin_id, "noaccess")
    try:
        _member(client, s.src, admin_id, guinea_id, role="admin")
        # guinea may edit this form — a plain label change goes through
        r = client.patch(f"/api/forms/{s.fid}/components/{s.qid}",
                         json={"label": "איזה חוזה?"}, headers=AS(guinea_id))
        assert r.status_code == 200, f"guinea cannot edit the form at all: {r.text[:300]}"
        for why, val in (("setting groups", [s.active]),
                         ("a group that is not on the board", [10 ** 9])):
            r = _set(client, s, {"groups": val}, guinea_id)
            assert r.status_code == 403, f"{why}: {r.status_code} {r.text[:300]}"
            assert "אין לך גישה ללוח המקושר" in r.text, r.text[:300]
        assert not _builder_q(client, s, admin_id)["settings"].get("groups")
        # …and changing groups the admin already set
        assert _set(client, s, {"groups": [s.active]}, admin_id).status_code == 200
        r = _set(client, s, {"groups": [s.active, s.inactive]}, guinea_id)
        assert r.status_code == 403, f"{r.status_code} {r.text[:300]}"
        assert _builder_q(client, s, admin_id)["settings"].get("groups") == [s.active]
        # the same rule when the question is created with groups
        f = client.post(f"/api/boards/{s.src}/forms", json={}, headers=AS(guinea_id))
        assert f.status_code == 200, f.text[:300]
        r = client.post(f"/api/forms/{f.json()['id']}/components",
                        json={"kind": "question", "field_key": s.col["id"], "label": "חוזה",
                              "settings": {"groups": [s.active]}}, headers=AS(guinea_id))
        assert r.status_code == 403, f"{r.status_code} {r.text[:300]}"
        # once invited to the contracts board, they may
        _member(client, s.dst, admin_id, guinea_id, role="viewer")
        r = _set(client, s, {"groups": [s.active, s.inactive]}, guinea_id)
        assert r.status_code == 200, r.text[:300]
    finally:
        _drop(client, admin_id, *s.boards)


def test_moving_a_question_with_groups_to_another_field_checks_them_again(
        client, admin_id):
    """The groups were chosen on the old column's linked board. A PATCH that
    changes only field_key keeps them, so they must be asked about again."""
    s = _setup(client, admin_id, "rebind", groups=_only_active)
    try:
        _add_cols(client, s.src, admin_id,
                  {"type": "text", "title": "הערות"},
                  {"type": "connect", "title": "קישור אחר",
                   "connect": {"board_ids": [s.other], "multiple": True,
                               "two_way": False}})
        cols = _cols(client, s.src)
        text_col = next(c for c in cols if c["title"] == "הערות")
        other_col = next(c for c in cols if c["title"] == "קישור אחר")
        for why, key in (("a text column", text_col["id"]),
                         ("a connect column onto another board", other_col["id"])):
            r = client.patch(f"/api/forms/{s.fid}/components/{s.qid}",
                             json={"field_key": key}, headers=AS(admin_id))
            assert r.status_code == 400, f"{why}: {r.status_code} {r.text[:200]}"
            q = _builder_q(client, s, admin_id)
            assert q["field_key"] == s.col["id"] and q["settings"].get("groups") == [s.active], \
                f"{why}: a refused move still changed the question: {q}"
        # a label change alone is not stopped by the groups it holds
        r = client.patch(f"/api/forms/{s.fid}/components/{s.qid}",
                         json={"label": "איזה חוזה פעיל"}, headers=AS(admin_id))
        assert r.status_code == 200, r.text[:200]
    finally:
        _drop(client, admin_id, *s.boards)


def test_the_builder_reads_the_linked_boards_groups_from_their_own_route(
        client, admin_id, member_id, guinea_id):
    """GET /api/boards/{id}/groups — what the builder's group picker asks.
    Live groups in board order, names and colours and nothing about items,
    to someone who may open the board; 403 to someone who may not."""
    s = _setup(client, admin_id, "route")
    try:
        spare = _group(client, s.dst, admin_id, "קבוצה שתימחק")
        assert client.delete(f"/api/groups/{spare}", headers=AS(admin_id)).status_code == 200
        _member(client, s.dst, admin_id, member_id)
        r = client.get(f"/api/boards/{s.dst}/groups", headers=AS(member_id))
        assert r.status_code == 200, r.text[:300]
        got = r.json()
        ids = [g["id"] for g in got]
        assert s.active in ids and s.inactive in ids
        assert ids.index(s.active) < ids.index(s.inactive), "not in board order"
        assert spare not in ids, "a group in the bin was listed"
        assert {g["name"] for g in got if g["id"] in (s.active, s.inactive)} == {ACTIVE, INACTIVE}
        assert all(set(g) <= {"id", "name", "color"} for g in got), \
            f"the picker's list carries more than a group's name: {got[0]}"
        assert "חוזה פעיל" not in r.text, "an item's title came with the groups"
        r = client.get(f"/api/boards/{s.dst}/groups", headers=AS(guinea_id))
        assert r.status_code == 403, f"a board guinea was never invited to: {r.status_code}"
        r = client.get(f"/api/boards/{s.dst}/groups", headers=ANON)
        assert r.status_code in (401, 403), f"anonymous: {r.status_code}"
        assert client.get("/api/boards/999999999/groups",
                          headers=AS(admin_id)).status_code == 404
    finally:
        _drop(client, admin_id, *s.boards)


def test_groups_on_a_question_that_is_not_a_connect_column_are_refused(client, admin_id):
    s = _setup(client, admin_id, "notconnect")
    try:
        _add_cols(client, s.src, admin_id, {"type": "text", "title": "הערות"})
        text_col = next(c for c in _cols(client, s.src) if c["title"] == "הערות")
        for key in ("title", text_col["id"]):
            r = client.post(f"/api/forms/{s.fid}/components",
                            json={"kind": "question", "field_key": key, "label": key,
                                  "settings": {"groups": [s.active]}},
                            headers=AS(admin_id))
            assert r.status_code == 400, \
                f"groups accepted on {key!r}: {r.status_code} {r.text[:200]}"
            # and added plain, then given groups afterwards
            q = client.post(f"/api/forms/{s.fid}/components",
                            json={"kind": "question", "field_key": key, "label": key},
                            headers=AS(admin_id))
            assert q.status_code == 200, q.text[:200]
            r = _set(client, s, {"groups": [s.active]}, admin_id, qid=q.json()["id"])
            assert r.status_code == 400, \
                f"groups patched onto {key!r}: {r.status_code} {r.text[:200]}"
            assert "groups" not in _builder_q(client, s, admin_id, q.json()["id"])["settings"]
    finally:
        _drop(client, admin_id, *s.boards)


def test_a_non_member_of_the_form_board_cannot_set_the_groups(client, admin_id, guinea_id):
    s = _setup(client, admin_id, "authz")
    try:
        r = _set(client, s, {"groups": [s.active]}, guinea_id)
        assert r.status_code in (403, 404), f"{r.status_code}: {r.text[:200]}"
        assert not _builder_q(client, s, admin_id)["settings"].get("groups")
    finally:
        _drop(client, admin_id, *s.boards)


# ── what is offered ──────────────────────────────────────────────────

def test_a_member_is_offered_only_the_contracts_in_the_chosen_groups(
        client, admin_id, member_id):
    s = _setup(client, admin_id, "offer", groups=_only_active)
    try:
        _member(client, s.dst, admin_id, member_id)
        second = _item(client, s.dst, admin_id, "חוזה פעיל נוסף", s.active)
        # a new board arrives with starter items in a default group — in
        # neither of the two, so not offered either
        starters = [t["id"] for t in client.get(f"/api/boards/{s.dst}",
                                                headers=AS(admin_id)).json()["tasks"]
                    if t.get("group_id") not in (s.active, s.inactive)]
        for who, got in (("the public page", _offered(client, s, AS(member_id))),
                         ("the preview", _preview_offered(client, s, admin_id))):
            assert s.on in got and second in got, f"{who}: active contracts missing: {got}"
            assert s.off not in got, f"{who}: an inactive contract was offered"
            assert not set(starters) & set(got), f"{who}: an item in no chosen group was offered"
    finally:
        _drop(client, admin_id, *s.boards)


def test_the_visibility_rules_still_hold_inside_the_chosen_groups(
        client, admin_id, member_id):
    s = _setup(client, admin_id, "visible", groups=_only_active)
    try:
        _member(client, s.dst, admin_id, member_id)
        shut = _item(client, s.dst, admin_id, "חוזה פעיל סגור", s.active)
        shelved = _item(client, s.dst, admin_id, "חוזה פעיל בארכיון", s.active)
        gone = _item(client, s.dst, admin_id, "חוזה פעיל שנמחק", s.active)
        r = client.post(f"/api/tasks/{shut}/permissions", headers=AS(admin_id),
                        json={"user_id": member_id, "perm": "none"})
        assert r.status_code == 200, r.text[:200]
        assert client.delete(f"/api/tasks/{gone}", headers=AS(admin_id)).status_code == 200
        with Session(cityos_main.engine) as db:
            db.query(Task).filter(Task.id == shelved).update({"is_archived": True})
            db.commit()
        got = _offered(client, s, AS(member_id))
        assert s.on in got
        assert shut not in got, "an item closed to this member was offered inside the group"
        assert shelved not in got, "an archived item was offered inside the group"
        assert gone not in got, "an item in the bin was offered inside the group"
        # the admin may see the closed one, and it is in the group
        assert shut in _offered(client, s, AS(admin_id))
    finally:
        _drop(client, admin_id, *s.boards)


def test_a_stranger_is_still_offered_nothing(client, admin_id, guinea_id):
    s = _setup(client, admin_id, "stranger", groups=_only_active)
    try:
        _member(client, s.src, admin_id, guinea_id)
        for who, headers in (("a stranger", ANON),
                             ("a signed-in account with no access to חוזים", AS(guinea_id))):
            q = _q(_public(client, s, headers).json(), s.qid)
            assert q is not None and q["type"] == "connect", who
            assert not q.get("options"), f"{who} was offered items: {q.get('options')}"
            assert q.get("may_see") is False, who
    finally:
        _drop(client, admin_id, *s.boards)


def test_two_questions_on_the_same_linked_board_get_their_own_lists(
        client, admin_id, member_id):
    """The public JSON caches a connect question's options by the boards its
    column links to. Two questions over "חוזים" — one restricted to the active
    group, one to the inactive — must not be served one cached list.

    The contract says two questions on the SAME column; a form cannot hold
    that today (ux_form_component_field is unique on form_id, field_key —
    see test_the_same_column_cannot_be_asked_twice_so_two_columns_stand_in).
    Two connect columns onto the same board exercise the same cache."""
    s = _setup(client, admin_id, "twoq", groups=_only_active)
    try:
        _member(client, s.dst, admin_id, member_id)
        _add_cols(client, s.src, admin_id,
                  {"type": "connect", "title": "חוזה קודם",
                   "connect": {"board_ids": [s.dst], "multiple": True, "two_way": False}})
        col2 = next(c for c in _cols(client, s.src) if c["title"] == "חוזה קודם")
        q2 = client.post(f"/api/forms/{s.fid}/components",
                         json={"kind": "question", "field_key": col2["id"],
                               "label": "איזה חוזה קודם",
                               "settings": {"groups": [s.inactive]}},
                         headers=AS(admin_id))
        assert q2.status_code == 200, q2.text[:300]
        q2 = q2.json()["id"]
        # a third, unrestricted, over the same board as well
        _add_cols(client, s.src, admin_id,
                  {"type": "connect", "title": "חוזה כלשהו",
                   "connect": {"board_ids": [s.dst], "multiple": True, "two_way": False}})
        col3 = next(c for c in _cols(client, s.src) if c["title"] == "חוזה כלשהו")
        q3 = client.post(f"/api/forms/{s.fid}/components",
                         json={"kind": "question", "field_key": col3["id"],
                               "label": "איזה חוזה כלשהו"}, headers=AS(admin_id))
        assert q3.status_code == 200, q3.text[:300]
        q3 = q3.json()["id"]
        for who, doc in (("public", _public(client, s, AS(member_id)).json()),
                         ("preview", client.get(f"/api/forms/{s.fid}/preview",
                                                headers=AS(admin_id)).json())):
            a = [o["value"] for o in _q(doc, s.qid).get("options") or []]
            b = [o["value"] for o in _q(doc, q2).get("options") or []]
            c = [o["value"] for o in _q(doc, q3).get("options") or []]
            assert s.on in a and s.off not in a, f"{who}: the active question: {a}"
            assert s.off in b and s.on not in b, \
                f"{who}: the inactive question was served the other's list: {b}"
            assert s.on in c and s.off in c, \
                f"{who}: the unrestricted question was served a restricted list: {c}"
    finally:
        _drop(client, admin_id, *s.boards)


def test_the_same_column_cannot_be_asked_twice_so_two_columns_stand_in(client, admin_id):
    """Pins the premise the test above leans on. If this starts failing, a
    form CAN ask one column twice, and the contract's literal case — two
    questions on one column with different groups — needs a test of its own."""
    s = _setup(client, admin_id, "dupe", groups=_only_active)
    try:
        r = client.post(f"/api/forms/{s.fid}/components",
                        json={"kind": "question", "field_key": s.col["id"],
                              "label": "שוב", "settings": {"groups": [s.inactive]}},
                        headers=AS(admin_id))
        assert r.status_code == 400, f"{r.status_code}: {r.text[:200]}"
    finally:
        _drop(client, admin_id, *s.boards)


def test_the_respondent_is_not_told_which_groups_were_chosen(client, admin_id, member_id):
    s = _setup(client, admin_id, "secret", groups=_only_active)
    try:
        _member(client, s.dst, admin_id, member_id)
        for who, r in (("a member", _public(client, s, AS(member_id))),
                       ("a stranger", _public(client, s, ANON)),
                       ("the preview", client.get(f"/api/forms/{s.fid}/preview",
                                                  headers=AS(admin_id)))):
            q = _q(r.json(), s.qid)
            assert "groups" not in q, f"{who}: the question carries its groups: {q}"
            assert "groups" not in (q.get("settings") or {}), \
                f"{who}: the settings sent to the respondent name the groups: {q['settings']}"
            assert ACTIVE not in r.text and INACTIVE not in r.text, \
                f"{who}: a group's name reached the respondent"
            assert '"groups"' not in r.text, f"{who}: a groups key reached the respondent"
    finally:
        _drop(client, admin_id, *s.boards)


# ── what is accepted and refused ─────────────────────────────────────

def test_a_contract_in_a_chosen_group_is_accepted_and_linked(client, admin_id, member_id):
    s = _setup(client, admin_id, "accept", groups=_only_active, two_way=True)
    try:
        _member(client, s.dst, admin_id, member_id)
        before = _made(s)
        r = _submit(client, s, [s.on], AS(member_id))
        assert r.status_code == 200, r.text[:300]
        (t,) = [i for i in _made(s) if i not in before]
        assert _cell(client, t, s.col["id"], admin_id) == [s.on]
        with Session(cityos_main.engine) as db:
            rows = db.query(ItemLink).filter(
                (ItemLink.a_task_id == t) | (ItemLink.b_task_id == t)).all()
            pairs = {frozenset((x.a_task_id, x.b_task_id)) for x in rows}
        assert pairs == {frozenset((t, s.on))}, f"not really linked: {pairs}"
    finally:
        _drop(client, admin_id, *s.boards)


def test_a_contract_outside_the_chosen_groups_is_refused(client, admin_id, member_id):
    s = _setup(client, admin_id, "outside", groups=_only_active)
    try:
        _member(client, s.dst, admin_id, member_id)
        starter = next(t["id"] for t in client.get(f"/api/boards/{s.dst}",
                                                   headers=AS(admin_id)).json()["tasks"]
                       if t.get("group_id") not in (s.active, s.inactive))
        before = _made(s)
        for why, answer in (("an inactive contract", [s.off]),
                            ("an active one beside an inactive one", [s.on, s.off]),
                            ("an item in no chosen group", [starter])):
            r = _submit(client, s, answer, AS(member_id))
            _refused(r, UNAVAILABLE)
        # the admin sees every group on the board, and is refused all the same
        _refused(_submit(client, s, [s.off], AS(admin_id)), UNAVAILABLE)
        assert _made(s) == before, "a refused submission still created an item"
    finally:
        _drop(client, admin_id, *s.boards)


def test_a_contract_moved_out_of_the_group_after_the_page_opened_is_refused(
        client, admin_id, member_id):
    s = _setup(client, admin_id, "moved", groups=_only_active)
    try:
        _member(client, s.dst, admin_id, member_id)
        assert s.on in _offered(client, s, AS(member_id)), "the page did not offer it"
        r = client.post(f"/api/tasks/{s.on}/move", json={"group_id": s.inactive},
                        headers=AS(admin_id))
        assert r.status_code == 200, r.text[:300]
        assert _group_of(s.on) == s.inactive, "the move did not move it"
        before = _made(s)
        _refused(_submit(client, s, [s.on], AS(member_id)), UNAVAILABLE)
        assert _made(s) == before
        assert s.on not in _offered(client, s, AS(member_id))
    finally:
        _drop(client, admin_id, *s.boards)


# ── the column changes ───────────────────────────────────────────────

def test_retyping_the_column_away_from_connect_drops_the_groups(client, admin_id):
    s = _setup(client, admin_id, "retype", groups=_only_active)
    try:
        cols = [dict(c) for c in _cols(client, s.src)]
        for c in cols:
            if c["id"] == s.col["id"]:
                c["type"] = "text"
        r = client.patch(f"/api/boards/{s.src}",
                         json={"actor_id": admin_id, "columns": cols,
                               "confirm_columns": [s.col["id"]]},
                         headers=AS(admin_id))
        assert r.status_code == 200, r.text[:300]
        settings = _builder_q(client, s, admin_id)["settings"]
        assert "groups" not in settings, \
            f"a text question still carries the connect column's groups: {settings}"
        # and a text answer goes through as text
        r = client.post(f"/api/public/forms/{s.tok}/submit",
                        json={"answers": {str(s.qid): "חוזה כלשהו"}}, headers=ANON)
        assert r.status_code == 200, r.text[:300]
    finally:
        _drop(client, admin_id, *s.boards)


# ── nothing chosen, nothing changed ──────────────────────────────────

def test_without_groups_every_group_is_offered_and_accepted(client, admin_id, member_id):
    s = _setup(client, admin_id, "none")
    try:
        _member(client, s.dst, admin_id, member_id)
        assert "groups" not in _builder_q(client, s, admin_id)["settings"]
        got = _offered(client, s, AS(member_id))
        assert s.on in got and s.off in got, got
        before = _made(s)
        r = _submit(client, s, [s.on, s.off], AS(member_id))
        assert r.status_code == 200, r.text[:300]
        (t,) = [i for i in _made(s) if i not in before]
        assert sorted(_cell(client, t, s.col["id"], admin_id)) == sorted([s.on, s.off])
    finally:
        _drop(client, admin_id, *s.boards)


# ── the builder ──────────────────────────────────────────────────────

INDEX = pathlib.Path(__file__).resolve().parent.parent / "frontend" / "index.html"


def _form_editor_method(name):
    src = INDEX.read_text(encoding="utf-8")
    start = src.index("\nconst FormEditor={")
    at = src.index(f"\n  {name}(", start)
    nxt = re.compile(r"\n  (?:/\*|(?:async )?[A-Za-z_$][\w$]*\()").search(src, at + 1)
    return src[at:nxt.start() if nxt else None]


def test_the_builder_offers_the_groups_setting_on_a_connect_question():
    """Loading, one checkbox per group, escaping, ticking and unticking,
    403/404/500, a deleted group, two boards, a late answer. See the harness
    for each case."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr


def test_the_question_inspector_draws_the_groups_setting():
    """The harness runs groupsHTML; this is that the inspector calls it."""
    src = INDEX.read_text(encoding="utf-8")
    assert "+this.groupsHTML(c, fl)" in src, "the inspector never draws the groups setting"


def test_the_builder_asks_the_groups_route_and_not_the_whole_linked_board():
    """GET /api/boards/{id} is a board OPEN: it sweeps the board's timed
    automations (_sweep_due_date_automations, _sweep_at_datetime_automations)
    and, under the paging threshold, sends every item on it. The backend
    added GET /api/boards/{id}/groups for exactly this picker — its docstring
    says a picker of five names "must not set off rules on somebody else's
    board or read a thousand rows to throw them away". The builder should
    ask that route."""
    body = _form_editor_method("async loadLinkGroups")
    assert "/groups" in body, \
        "the builder fetches the whole linked board to list its groups:\n" + body.strip()[:600]
