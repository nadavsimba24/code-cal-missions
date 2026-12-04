"""הרשאות עמודה on the built-in columns — אחראים, סטטוס, עדיפות, תאריך יעד.

A custom column has carried a per-user permission (none / view / edit) for a
long time, and the server has enforced it on every door. The four columns
every board is born with had none: a board admin could hide "תקציב" from a
contractor but not the status of the contractor's own items, and not who else
is on them. This file pins the same rule on those four keys.

What is pinned, and why each part matters:

- The setting is the board admin's, on the same endpoint the custom columns
  use (POST /api/boards/{id}/columns/{key}/permissions), stored in
  board.settings["builtin_perms"]. Anybody else is refused 403; an unknown
  board is 404; "item" (the item's own name, which cannot be withheld) and a
  key that is no column at all are a 4xx — never a 500.
- Without an override the effective permission is the role's default, exactly
  as for a custom column, and GET /api/boards/{id} states it in col_perms for
  the four keys. The overrides themselves (who was restricted) are the admin's
  business and travel only to a board admin.
- "none" means the value never reaches that person — not on the board, not on
  a sub-item, not in the item's own page, not through the server-side filter
  (a row set IS an answer: filtering by a hidden status tells you the status),
  not through the order of a sort, not through a dashboard. Including the
  board-defined status/priority key that rides in custom_fields, which is the
  sideways door a "status: null" alone would leave open.
- "view" and "none" both refuse the person's writes to that field — the
  single-item PATCH, the bulk edit and the assignee endpoint — and the stored
  value is the same afterwards. Somebody else's writes, and automations, are
  not limited: the restriction is on a person, not on the column.

Every test builds its own board and deletes it in a `finally`, so the file can
run again and again against the same seeded database.
"""
import pytest
from sqlalchemy.orm import Session

import main as cityos_main
from conftest import join_primary_env
from models import Board, Task

BUILTIN_KEYS = ("assignees", "status", "priority", "due")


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


def _invite(client, admin_id, bid, uid, role):
    r = client.post(f"/api/boards/{bid}/members", headers=AS(admin_id),
                    json={"user_id": uid, "role": role})
    assert r.status_code == 200, r.text


def _new_item(client, admin_id, bid, title, parent_id=None, status=None,
              priority=None, due=None, assignee=None):
    body = {"board_id": bid, "title": title}
    if parent_id:
        body["parent_id"] = parent_id
    r = client.post("/api/tasks", headers=AS(admin_id), json=body)
    assert r.status_code == 200, r.text
    tid = r.json()["id"]
    patch = {k: v for k, v in (("status", status), ("priority", priority),
                               ("due_date", due)) if v}
    if patch:
        r = client.patch(f"/api/tasks/{tid}", headers=AS(admin_id), json=patch)
        assert r.status_code == 200, r.text
    if assignee:
        # the header names the actor; user_id in the body is the person put on it
        r = client.post(f"/api/tasks/{tid}/assignees", headers=AS(admin_id),
                        json={"user_id": assignee})
        assert r.status_code == 200, r.text
    return tid


@pytest.fixture
def board(client, admin_id, guinea_id, member_id):
    """A board with two editors on it and two items that differ in every
    built-in column, the first with a sub-item that carries values too.

    guinea is the one the tests restrict; member is the bystander whose view
    must not change. Item A has a board-defined status (הקפאה, `x_frozen`),
    which is stored in custom_fields["status_key"] — the copy of the status a
    redaction of the `status` field alone would miss."""
    r = client.post("/api/boards", headers=AS(admin_id),
                    json={"name": "הרשאות עמודות מובנות", "workspace_id": 1})
    assert r.status_code == 200, r.text
    bid = r.json()["id"]
    try:
        _invite(client, admin_id, bid, guinea_id, "editor")
        _invite(client, admin_id, bid, member_id, "editor")
        a = _new_item(client, admin_id, bid, "פריט א", status="x_frozen",
                      priority="high", due="2026-12-25", assignee=member_id)
        sub = _new_item(client, admin_id, bid, "תת-פריט", parent_id=a,
                        status="in_progress", priority="critical",
                        due="2026-12-26", assignee=member_id)
        b = _new_item(client, admin_id, bid, "פריט ב", status="done", priority="low")
        yield {"bid": bid, "a": a, "sub": sub, "b": b, "admin": admin_id,
               "blind": guinea_id, "other": member_id}
    finally:
        client.delete(f"/api/boards/{bid}", headers=AS(admin_id))


def _set(client, bid, key, uid, perm, actor):
    return client.post(f"/api/boards/{bid}/columns/{key}/permissions",
                       headers=AS(actor), json={"user_id": uid, "perm": perm})


def _restrict(client, board, key, perm, uid=None):
    r = _set(client, board["bid"], key, uid or board["blind"], perm, board["admin"])
    assert r.status_code == 200, r.text
    return r.json()


def _stored(tid):
    """What the database holds, read past every permission."""
    with Session(cityos_main.engine) as db:
        t = db.query(Task).filter(Task.id == tid).first()
        return {"status": cityos_main._task_status_key(t),
                "priority": cityos_main._task_priority_key(t),
                "due": t.due_date.date().isoformat() if t.due_date else None,
                "assignees": sorted(u.id for u in t.assignees)}


def _board_payload(client, bid, uid):
    r = client.get(f"/api/boards/{bid}", headers=AS(uid))
    assert r.status_code == 200, r.text
    return r.json()


def _all_tasks(payload):
    """Every task in a board payload, sub-items included, by id — whether the
    payload nests them under `subtasks` or lists them flat."""
    out = {}

    def walk(ts):
        for t in ts or []:
            out[t["id"]] = t
            walk(t.get("subtasks"))
    walk(payload.get("tasks"))
    return out


def _withheld(t, key):
    """Whether task JSON `t` carries nothing of the built-in column `key`."""
    cf = t.get("custom_fields") or {}
    if key == "status":
        return t.get("status") is None and "status_key" not in cf
    if key == "priority":
        return t.get("priority") is None and "priority_key" not in cf
    if key == "due":
        return t.get("due_date") is None
    if key == "assignees":
        return not t.get("assignees")
    raise AssertionError(key)


def _shown(t, key):
    """The value of `key` as task JSON shows it, for comparing with _stored."""
    if key == "status":
        return (t.get("custom_fields") or {}).get("status_key") or t.get("status")
    if key == "priority":
        return (t.get("custom_fields") or {}).get("priority_key") or t.get("priority")
    if key == "due":
        return str(t.get("due_date"))[:10] if t.get("due_date") else None
    if key == "assignees":
        return sorted((a["id"] if isinstance(a, dict) else a) for a in t.get("assignees") or [])
    raise AssertionError(key)


# ── setting it ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("key", BUILTIN_KEYS)
def test_a_board_admin_sets_a_permission_on_a_built_in_column_and_it_is_stored(
        client, board, key):
    j = _restrict(client, board, key, "none")
    assert "columns" in j, j
    assert j["builtin_perms"][key][str(board["blind"])] == "none", j
    with Session(cityos_main.engine) as db:
        b = db.query(Board).filter(Board.id == board["bid"]).first()
        assert (b.settings or {})["builtin_perms"][key][str(board["blind"])] == "none"


def test_a_null_permission_clears_the_override(client, board):
    _restrict(client, board, "status", "view")
    j = _restrict(client, board, "status", None)
    assert str(board["blind"]) not in (j["builtin_perms"].get("status") or {}), j
    mine = _board_payload(client, board["bid"], board["blind"])
    assert mine["col_perms"]["status"] == "edit", "the role default did not come back"


def test_setting_a_built_in_column_permission_leaves_the_custom_columns_alone(client, board):
    """The answer carries the board's columns as the custom-column endpoint
    always has; restricting a built-in must not rewrite or drop them."""
    before = _board_payload(client, board["bid"], board["admin"])["columns"]
    j = _restrict(client, board, "priority", "none")
    assert j["columns"] == before


def test_an_editor_may_not_set_a_built_in_column_permission(client, board):
    r = _set(client, board["bid"], "status", board["other"], "none", board["blind"])
    assert r.status_code == 403, r.text
    mine = _board_payload(client, board["bid"], board["other"])
    assert mine["col_perms"]["status"] == "edit", "the refused request was written anyway"


def test_naming_the_admin_in_the_body_does_not_let_an_editor_set_it(client, board):
    """Identity is the transport's (invariant 2): actor_id in the body is nobody."""
    r = client.post(f"/api/boards/{board['bid']}/columns/status/permissions",
                    headers=AS(board["blind"]),
                    json={"actor_id": board["admin"], "user_id": board["other"],
                          "perm": "none"})
    assert r.status_code == 403, r.text


def test_an_unknown_board_is_404(client, admin_id, guinea_id):
    r = _set(client, 987654321, "status", guinea_id, "none", admin_id)
    assert r.status_code == 404, r.text


@pytest.mark.parametrize("key", ["item", "no_such_column", "status; drop"])
def test_the_item_column_and_a_key_that_is_no_column_are_refused_not_a_500(
        client, board, key):
    r = _set(client, board["bid"], key, board["blind"], "none", board["admin"])
    assert r.status_code in (400, 404), (r.status_code, r.text)


def test_the_item_name_cannot_be_hidden(client, board):
    """Refused, and nothing was stored under the name either."""
    _set(client, board["bid"], "item", board["blind"], "none", board["admin"])
    t = _all_tasks(_board_payload(client, board["bid"], board["blind"]))[board["a"]]
    assert t["title"] == "פריט א"


# ── what the board says about it ───────────────────────────────────────────

def test_without_an_override_the_built_in_columns_follow_the_role_default(
        client, board, admin_id):
    viewer = _user(client, admin_id, "צופה עמודות מובנות", "builtin.colperm.viewer@cityos.test")
    _invite(client, admin_id, board["bid"], viewer, "viewer")
    ed = _board_payload(client, board["bid"], board["blind"])["col_perms"]
    vw = _board_payload(client, board["bid"], viewer)["col_perms"]
    ad = _board_payload(client, board["bid"], admin_id)["col_perms"]
    for key in BUILTIN_KEYS:
        assert ed.get(key) == "edit", (key, ed)
        assert vw.get(key) == "view", (key, vw)
        assert ad.get(key) == "edit", (key, ad)
    assert "item" not in ed or ed["item"] != "none"


@pytest.mark.parametrize("perm", ["none", "view"])
def test_an_override_is_the_effective_permission_for_that_person_only(client, board, perm):
    _restrict(client, board, "due", perm)
    assert _board_payload(client, board["bid"], board["blind"])["col_perms"]["due"] == perm
    assert _board_payload(client, board["bid"], board["other"])["col_perms"]["due"] == "edit"


def test_the_overrides_travel_to_a_board_admin_and_to_nobody_else(client, board):
    _restrict(client, board, "assignees", "none")
    adm = _board_payload(client, board["bid"], board["admin"])
    assert adm["builtin_perms"]["assignees"][str(board["blind"])] == "none"
    for uid in (board["blind"], board["other"]):
        assert "builtin_perms" not in _board_payload(client, board["bid"], uid), uid


# ── "none": the value does not reach them ──────────────────────────────────

@pytest.mark.parametrize("key", BUILTIN_KEYS)
def test_a_hidden_built_in_column_is_not_in_the_board_they_are_sent(client, board, key):
    _restrict(client, board, key, "none")
    mine = _all_tasks(_board_payload(client, board["bid"], board["blind"]))
    for tid in (board["a"], board["sub"], board["b"]):
        assert tid in mine, f"item {tid} vanished — it is the column that is hidden, not the row"
        assert _withheld(mine[tid], key), (key, tid, mine[tid])


@pytest.mark.parametrize("key", BUILTIN_KEYS)
def test_a_hidden_built_in_column_is_not_in_the_items_own_page(client, board, key):
    _restrict(client, board, key, "none")
    for tid in (board["a"], board["sub"]):
        r = client.get(f"/api/tasks/{tid}", headers=AS(board["blind"]))
        assert r.status_code == 200, r.text
        t = r.json()
        assert _withheld(t, key), (key, tid, t)
        for s in t.get("subtasks") or []:
            assert _withheld(s, key), (key, s)


@pytest.mark.parametrize("key", BUILTIN_KEYS)
def test_hiding_one_built_in_column_leaves_the_other_three_and_the_other_people_alone(
        client, board, key):
    _restrict(client, board, key, "none")
    mine = _all_tasks(_board_payload(client, board["bid"], board["blind"]))[board["a"]]
    theirs = _all_tasks(_board_payload(client, board["bid"], board["other"]))[board["a"]]
    held = _stored(board["a"])
    for other in BUILTIN_KEYS:
        assert _shown(theirs, other) == held[other], (other, theirs)
        if other != key:
            assert _shown(mine, other) == held[other], (other, mine)


def test_view_only_still_shows_the_value(client, board):
    for key in BUILTIN_KEYS:
        _restrict(client, board, key, "view")
    mine = _all_tasks(_board_payload(client, board["bid"], board["blind"]))[board["a"]]
    held = _stored(board["a"])
    for key in BUILTIN_KEYS:
        assert _shown(mine, key) == held[key], (key, mine)


# ── "none": the filter, the sort and the dashboard are not side doors ──────

_RULE_THAT_EXCLUDES_B = {
    "status": {"field": "status", "op": "eq", "v": "x_frozen"},
    "priority": {"field": "priority", "op": "eq", "v": "high"},
    "due": {"field": "due", "op": "filled"},
    "assignees": {"field": "assignees", "op": "filled"},
}


def _query(client, bid, uid, **body):
    return client.post(f"/api/boards/{bid}/items/query", headers=AS(uid),
                       json={"today": "2026-12-03", "tz_offset": 120, **body})


@pytest.mark.parametrize("key", BUILTIN_KEYS)
def test_a_filter_on_a_hidden_built_in_column_does_not_narrow_their_answer(client, board, key):
    """A rule on a column you may not see is an answer to a question about it.
    It comes out of the tree and is reported as denied — or, under the "block"
    policy, the whole request is a 403. Either way no row set comes back that
    the hidden value decided."""
    flt = {"op": "and", "rules": [_RULE_THAT_EXCLUDES_B[key]]}
    # the rule really does separate the two rows, for somebody who may see it
    base = _query(client, board["bid"], board["other"], filter=flt, ids_only=True)
    assert base.status_code == 200, base.text
    assert board["b"] not in base.json()["item_ids"], "the rule does not discriminate — test is vacuous"

    _restrict(client, board, key, "none")
    r = _query(client, board["bid"], board["blind"], filter=flt, ids_only=True)
    if r.status_code == 403:
        return
    assert r.status_code == 200, r.text
    j = r.json()
    assert key in j["denied_fields"], j
    assert j["conditions"] == 0, j
    assert {board["a"], board["b"]} <= set(j["item_ids"]), j


@pytest.mark.parametrize("key,toolbar", [
    ("status", {"status": "x_frozen"}),
    ("priority", {"priority": "high"}),
    ("assignees", {"people": "MEMBER"}),
])
def test_the_toolbar_filter_on_a_hidden_built_in_column_does_not_narrow_their_answer(
        client, board, key, toolbar):
    if toolbar.get("people") == "MEMBER":
        toolbar = {"people": [board["other"]]}
    base = _query(client, board["bid"], board["other"], ids_only=True, **toolbar)
    assert base.status_code == 200, base.text
    assert board["b"] not in base.json()["item_ids"], "the toolbar filter does not discriminate"

    _restrict(client, board, key, "none")
    r = _query(client, board["bid"], board["blind"], ids_only=True, **toolbar)
    if r.status_code == 403:
        return
    assert r.status_code == 200, r.text
    assert {board["a"], board["b"]} <= set(r.json()["item_ids"]), r.json()


@pytest.mark.parametrize("key", BUILTIN_KEYS)
def test_a_header_sort_on_a_hidden_built_in_column_is_not_applied(client, board, key):
    """The order of the rows would read the hidden values out one by one."""
    seen = _query(client, board["bid"], board["other"], col_sort={"key": key, "dir": "asc"})
    assert seen.status_code == 200, seen.text
    assert seen.json()["col_sort"] == {"key": key, "dir": "asc"}, \
        "the sort is not applied even for somebody who may see the column — test is vacuous"

    _restrict(client, board, key, "none")
    r = _query(client, board["bid"], board["blind"], col_sort={"key": key, "dir": "asc"})
    assert r.status_code == 200, r.text
    assert r.json()["col_sort"] is None, r.json()["col_sort"]


@pytest.mark.parametrize("key", ["due", "priority"])
def test_the_toolbar_sort_on_a_hidden_built_in_column_is_not_applied(client, board, key):
    assert _query(client, board["bid"], board["other"], sort=key).json()["sort"] == key
    _restrict(client, board, key, "none")
    r = _query(client, board["bid"], board["blind"], sort=key)
    assert r.status_code == 200, r.text
    assert r.json()["sort"] == "", r.json()["sort"]


@pytest.mark.parametrize("key", BUILTIN_KEYS)
def test_the_rows_a_query_pages_back_carry_no_hidden_built_in_value(client, board, key):
    _restrict(client, board, key, "none")
    r = _query(client, board["bid"], board["blind"])
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert {board["a"], board["b"]} <= {t["id"] for t in items}
    for t in items:
        assert _withheld(t, key), (key, t)
        for s in t.get("subtasks") or []:
            assert _withheld(s, key), (key, s)


def test_a_dashboard_widget_filtering_on_a_hidden_built_in_column_is_blocked(
        client, board):
    """R01 — a widget that needs a column the viewer may not see is blocked
    whole, as it already is for a custom column (test_dashboard_permissions)."""
    admin, blind = board["admin"], board["blind"]
    env = next(e["id"] for e in client.get("/api/environments", headers=AS(admin))
               .json()["environments"] if e.get("is_primary"))
    d = client.post("/api/dashboards", headers=AS(admin),
                    json={"environment_id": env, "name": "לפי סטטוס",
                          "sources": [{"board_id": board["bid"], "groups": None}]}).json()
    try:
        assert d.get("id"), d
        client.post(f"/api/dashboards/{d['id']}/members", headers=AS(admin),
                    json={"user_id": blind, "role": "viewer"})
        flt = {"adv": {"type": "group", "operator": "and", "rules": [
            {"type": "rule", "field": "status", "operator": "eq", "value": "done"}]}}
        w = client.post(f"/api/dashboards/{d['id']}/widgets", headers=AS(admin),
                        json={"config_version": d["config_version"], "type": "numbers",
                              "title": "כמה", "filters": flt,
                              "metrics": [{"key": "m", "calc": "count"}]})
        assert w.status_code == 200, w.text
        wid = w.json()["widget"]["id"]

        def run(uid):
            r = client.post(f"/api/dashboards/{d['id']}/widgets/{wid}/compute",
                            headers=AS(uid), json={})
            assert r.status_code == 200, r.text
            return r.json()

        assert run(blind)["state"] == "ok", "the widget is blocked before any restriction"
        _restrict(client, board, "status", "none")
        assert run(admin)["state"] == "ok"
        theirs = run(blind)
        assert theirs["state"] == "blocked", theirs
        assert "metrics" not in theirs or not any(
            m.get("result") for m in theirs.get("metrics") or []), theirs
    finally:
        if d.get("id"):
            client.delete(f"/api/dashboards/{d['id']}", headers=AS(admin))


# ── "view" and "none": their writes do not land ────────────────────────────

_PATCH = {"status": {"status": "done"}, "priority": {"priority": "critical"},
          "due": {"due_date": "2027-01-01"}}
_AFTER = {"status": "done", "priority": "critical", "due": "2027-01-01"}


@pytest.mark.parametrize("perm", ["view", "none"])
@pytest.mark.parametrize("key", ["status", "priority", "due"])
def test_their_edit_of_a_restricted_built_in_column_is_refused(client, board, key, perm):
    _restrict(client, board, key, perm)
    before = _stored(board["a"])
    r = client.patch(f"/api/tasks/{board['a']}", headers=AS(board["blind"]), json=_PATCH[key])
    assert r.status_code in (200, 403), (r.status_code, r.text)
    assert _stored(board["a"]) == before, "the restricted write landed"


@pytest.mark.parametrize("perm", ["view", "none"])
def test_a_refused_field_does_not_take_the_rest_of_the_edit_down_with_it_or_through(
        client, board, perm):
    """One PATCH, a restricted field and a free one. Whether the server drops
    the field or refuses the request, the restricted value must not change."""
    _restrict(client, board, "status", perm)
    before = _stored(board["a"])
    r = client.patch(f"/api/tasks/{board['a']}", headers=AS(board["blind"]),
                     json={"status": "done", "priority": "critical"})
    assert r.status_code in (200, 403), (r.status_code, r.text)
    assert _stored(board["a"])["status"] == before["status"]


@pytest.mark.parametrize("perm", ["view", "none"])
def test_they_cannot_put_people_on_an_item_or_take_them_off_it(client, board, perm):
    _restrict(client, board, "assignees", perm)
    before = _stored(board["a"])["assignees"]
    for body in ({"user_id": board["blind"]},
                 {"user_id": board["other"], "action": "remove"}):
        r = client.post(f"/api/tasks/{board['a']}/assignees",
                        headers=AS(board["blind"]), json=body)
        assert r.status_code in (200, 403), (r.status_code, r.text)
        assert _stored(board["a"])["assignees"] == before, (body, r.text)


_BULK = {"status": ("status", "done"), "priority": ("priority", "critical"),
         "due": ("due_date", "2027-01-01"), "assignees": ("assignees", [])}


@pytest.mark.parametrize("perm", ["view", "none"])
@pytest.mark.parametrize("key", BUILTIN_KEYS)
def test_a_bulk_edit_of_a_restricted_built_in_column_writes_nothing(client, board, key, perm):
    _restrict(client, board, key, perm)
    ids = [board["a"], board["b"]]
    before = {tid: _stored(tid) for tid in ids}
    field, value = _BULK[key]
    r = client.post(f"/api/boards/{board['bid']}/bulk-update", headers=AS(board["blind"]),
                    json={"task_ids": ids, "field": field, "value": value})
    assert r.status_code in (200, 403), (r.status_code, r.text)
    if r.status_code == 200:
        assert r.json()["updated"] == [], r.json()
    for tid in ids:
        assert _stored(tid) == before[tid], (tid, r.text)


def test_with_no_override_the_same_editor_writes_the_status(client, board):
    """The baseline the refusals above are measured against — without it a
    PATCH that never wrote anything for anyone would pass them all."""
    r = client.patch(f"/api/tasks/{board['a']}", headers=AS(board["blind"]),
                     json={"status": "done"})
    assert r.status_code == 200, r.text
    assert _stored(board["a"])["status"] == "done"


@pytest.mark.parametrize("key", ["status", "priority", "due"])
def test_somebody_else_still_writes_the_column_that_is_closed_to_one_person(
        client, board, key):
    _restrict(client, board, key, "none")
    for who in (board["other"], board["admin"]):
        r = client.patch(f"/api/tasks/{board['b']}", headers=AS(who), json=_PATCH[key])
        assert r.status_code == 200, r.text
        assert _stored(board["b"])[key] == _AFTER[key], who
        # back, so the second writer's change is a change too
        client.patch(f"/api/tasks/{board['b']}", headers=AS(board["admin"]),
                     json={"status": "done", "priority": "low", "due_date": None})


def test_somebody_else_still_assigns_on_a_column_closed_to_one_person(client, board):
    _restrict(client, board, "assignees", "none")
    r = client.post(f"/api/tasks/{board['b']}/assignees", headers=AS(board["other"]),
                    json={"user_id": board["other"]})
    assert r.status_code == 200, r.text
    assert board["other"] in _stored(board["b"])["assignees"]


def test_an_automation_still_sets_the_status_on_an_item_they_create(client, board):
    """Automations are not limited by a person's column permission: the rule
    is the board's, set by its admin, and the status it writes is not the
    editor's write even though the editor's action triggered it."""
    r = client.post(f"/api/boards/{board['bid']}/automations", headers=AS(board["admin"]),
                    json={"recipe_id": "created_set_status", "config": {"a_status": "done"}})
    assert r.status_code == 200, r.text
    _restrict(client, board, "status", "view")
    r = client.post("/api/tasks", headers=AS(board["blind"]),
                    json={"board_id": board["bid"], "title": "נוצר בידי עורך"})
    assert r.status_code == 200, r.text
    assert _stored(r.json()["id"])["status"] == "done"
