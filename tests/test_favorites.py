"""מועדפים — a person's own shortlist of boards and standalone dashboards.

The rules pinned here, and why each one matters:

1. A favorite is personal. Identity comes from the transport (the
   X-CityOS-User header in dev mode), never from a parameter: one user can
   neither read, delete, move nor file into another user's favorites or
   folders — every such attempt is a 404, the same answer as "no such thing",
   so the ids themselves leak nothing.

2. A favorite never outranks the permission behind it. GET lists only targets
   the caller may open right now, that are not archived and not in the
   recycle bin. A target that stops qualifying is omitted ENTIRELY — its name
   must not appear anywhere in the response, or the favorites list becomes a
   side door that tells a removed member what the private board is called.
   But it is kept, not deleted: when access (or the board) comes back, the
   favorite returns to exactly the place it held. Only a board purged for good
   takes its favorite with it.

3. The list is the person's arrangement and it survives everything they do to
   it: adding twice makes no duplicate; undoing a removal (re-POSTing with the
   folder_id/position the DELETE returned) puts it back where it was; a layout
   saved here is what a fresh GET — another device — sees; deleting a folder
   moves its contents to the end of the root list, in order, and loses none.

4. The favorite shows the target's CURRENT name. A renamed board is the same
   favorite under its new name, not a stale label.

5. Status codes per CLAUDE.md: missing body 422, unknown target 404, no access
   403 to a board — but 404 to a private dashboard, which (as _dash_or_404
   does) must not be told apart from one that does not exist — bad argument 400 (a bad kind, a board-kind dashboard, an empty or
   duplicate folder name, a favorite listed twice in a layout, a folder nested
   inside a folder).

Every test works as two dedicated users created for this file, so the counts
and orders asserted here do not depend on whatever else the suite did to the
shared fixture users — and every favorite, folder, pref, membership and board a
test creates or changes is undone in a `finally`.
"""
import uuid

from sqlalchemy.orm import Session

import main as cityos_main
from models import Board
from conftest import join_primary_env, ADMIN_ID

AS = lambda uid: {"X-CityOS-User": str(uid)}


# ── setup ───────────────────────────────────────────────────────────────────

def _ensure_user(client, name, email):
    for u in client.get("/api/users", headers=AS(ADMIN_ID)).json():
        if u.get("email") == email:
            return u["id"]
    r = client.post("/api/users", headers=AS(ADMIN_ID),
                    json={"name": name, "email": email, "role": "member"})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _user_a(client):
    uid = _ensure_user(client, "בודק מועדפים א", "test.favorites.a@cityos.test")
    join_primary_env(client, uid)
    return uid


def _user_b(client):
    uid = _ensure_user(client, "בודק מועדפים ב", "test.favorites.b@cityos.test")
    join_primary_env(client, uid)
    return uid


def _uniq(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def _board(client, name=None, members=()):
    """A fresh (private by default) board, with the given users invited."""
    r = client.post("/api/boards", headers=AS(ADMIN_ID), json={"name": name or _uniq("לוח מועדף")})
    assert r.status_code == 200, r.text
    bid = r.json()["id"]
    for uid in members:
        _invite(client, bid, uid)
    return bid


def _invite(client, bid, uid, role="viewer"):
    r = client.post(f"/api/boards/{bid}/members", headers=AS(ADMIN_ID),
                    json={"user_id": uid, "role": role})
    assert r.status_code == 200, r.text


def _uninvite(client, bid, uid):
    r = client.delete(f"/api/boards/{bid}/members/{uid}", headers=AS(ADMIN_ID))
    assert r.status_code == 200, r.text


def _bin_board(client, bid):
    """Send to the recycle bin; tolerant, because it is used in `finally`."""
    client.delete(f"/api/boards/{bid}", headers=AS(ADMIN_ID))


def _env_id(client):
    for e in client.get("/api/environments", headers=AS(ADMIN_ID)).json()["environments"]:
        if e.get("is_primary"):
            return e["id"]
    return None


def _dashboard(client, name, visibility="main"):
    r = client.post("/api/dashboards", headers=AS(ADMIN_ID),
                    json={"environment_id": _env_id(client), "name": name,
                          "visibility": visibility, "sources": []})
    assert r.status_code == 200, r.text
    return r.json()["id"]


# ── favorites API helpers ───────────────────────────────────────────────────

def _get(client, uid):
    r = client.get("/api/favorites", headers=AS(uid))
    assert r.status_code == 200, r.text
    return r.json()


def _add(client, uid, kind, target_id, **extra):
    r = client.post("/api/favorites", headers=AS(uid),
                    json={"kind": kind, "target_id": target_id, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def _folder(client, uid, name):
    r = client.post("/api/favorites/folders", headers=AS(uid), json={"name": name})
    assert r.status_code == 200, r.text
    return r.json()


def _fav_ids(state):
    return {f["id"] for f in state["favorites"]}


def _fav(state, fav_id):
    return next((f for f in state["favorites"] if f["id"] == fav_id), None)


def _root_order(state):
    """The root list as [(type, id)], folders and loose favorites together,
    in the order the user arranged them."""
    items = [(f["position"], "folder", f["id"]) for f in state["folders"]]
    items += [(f["position"], "favorite", f["id"])
              for f in state["favorites"] if f["folder_id"] is None]
    return [(t, i) for _, t, i in sorted(items, key=lambda x: (x[0], x[1], x[2]))]


def _root_favs(state):
    return [i for t, i in _root_order(state) if t == "favorite"]


def _in_folder(state, fid):
    return [f["id"] for f in sorted((f for f in state["favorites"] if f["folder_id"] == fid),
                                    key=lambda f: (f["position"], f["id"]))]


def _clear(client, uid):
    """Remove every favorite and folder the user has — the `finally` of most
    tests, so each one starts from an empty shortlist. Hidden favorites are
    removed by target, since GET does not list them."""
    st = client.get("/api/favorites", headers=AS(uid)).json()
    for f in st.get("favorites", []):
        client.delete(f"/api/favorites/{f['id']}", headers=AS(uid))
    for fo in st.get("folders", []):
        client.delete(f"/api/favorites/folders/{fo['id']}", headers=AS(uid))
    st = client.get("/api/favorites", headers=AS(uid)).json()
    for f in st.get("favorites", []):
        client.delete(f"/api/favorites/{f['id']}", headers=AS(uid))


def _layout(state, root=None, folders=None):
    """A complete layout body built from the current state, with the given
    overrides — so a test that moves one thing does not drop the rest."""
    if root is None:
        root = [{"type": t, "id": i} for t, i in _root_order(state)]
    if folders is None:
        folders = {str(fo["id"]): _in_folder(state, fo["id"]) for fo in state["folders"]}
    return {"root": root, "folders": folders}


# ── the shape, adding, and no duplicates ────────────────────────────────────

def test_a_favorited_board_is_listed_under_its_current_name_and_only_once(client):
    a = _user_a(client)
    name = _uniq("לוח מועדף ראשון")
    bid = _board(client, name, members=[a])
    try:
        before = _get(client, a)
        assert set(before) >= {"section_collapsed", "folders", "favorites"}
        fav = _add(client, a, "board", bid)
        assert fav["kind"] == "board" and fav["target_id"] == bid
        assert fav["folder_id"] is None
        st = _get(client, a)
        got = _fav(st, fav["id"])
        assert got is not None, st
        assert got["name"] == name
        for key in ("id", "kind", "target_id", "folder_id", "position", "name",
                    "icon", "context", "created_at"):
            assert key in got, key
        # a second POST is the same favorite, not a second row
        again = _add(client, a, "board", bid)
        assert again["id"] == fav["id"]
        st = _get(client, a)
        assert [f["id"] for f in st["favorites"] if f["kind"] == "board"
                and f["target_id"] == bid] == [fav["id"]]
    finally:
        _clear(client, a)
        _bin_board(client, bid)


def test_a_new_favorite_is_appended_at_the_end_of_the_root_list(client):
    a = _user_a(client)
    b1, b2 = _board(client, members=[a]), _board(client, members=[a])
    try:
        f1 = _add(client, a, "board", b1)
        fo = _folder(client, a, _uniq("תיקייה"))
        f2 = _add(client, a, "board", b2)
        assert f2["folder_id"] is None
        assert _root_order(_get(client, a)) == [("favorite", f1["id"]),
                                                 ("folder", fo["id"]),
                                                 ("favorite", f2["id"])]
    finally:
        _clear(client, a)
        _bin_board(client, b1)
        _bin_board(client, b2)


def test_renaming_the_board_renames_the_same_favorite(client):
    a = _user_a(client)
    bid = _board(client, _uniq("שם ישן"), members=[a])
    new_name = _uniq("שם חדש")
    try:
        fav = _add(client, a, "board", bid)
        r = client.patch(f"/api/boards/{bid}", headers=AS(ADMIN_ID), json={"name": new_name})
        assert r.status_code == 200, r.text
        st = _get(client, a)
        got = _fav(st, fav["id"])
        assert got is not None and got["name"] == new_name
        assert len([f for f in st["favorites"] if f["target_id"] == bid
                    and f["kind"] == "board"]) == 1
    finally:
        _clear(client, a)
        _bin_board(client, bid)


# ── remove, and undo the removal ────────────────────────────────────────────

def test_removing_and_re_adding_with_the_returned_place_puts_it_back(client):
    """The undo toast: DELETE answers with the favorite as it was, and a POST
    carrying that folder_id/position restores it to the same folder and slot."""
    a = _user_a(client)
    boards = [_board(client, members=[a]) for _ in range(3)]
    try:
        fo = _folder(client, a, _uniq("תיקיית ביטול"))
        favs = [_add(client, a, "board", b)["id"] for b in boards]
        st = _get(client, a)
        r = client.put("/api/favorites/layout", headers=AS(a),
                       json=_layout(st, root=[{"type": "folder", "id": fo["id"]}],
                                    folders={str(fo["id"]): favs}))
        assert r.status_code == 200, r.text
        assert _in_folder(_get(client, a), fo["id"]) == favs

        r = client.delete(f"/api/favorites/{favs[1]}", headers=AS(a))
        assert r.status_code == 200, r.text
        body = r.json()
        assert "status" in body and body["favorite"]["id"] == favs[1]
        removed = body["favorite"]
        assert removed["folder_id"] == fo["id"]
        assert _in_folder(_get(client, a), fo["id"]) == [favs[0], favs[2]]

        back = _add(client, a, "board", boards[1],
                    folder_id=removed["folder_id"], position=removed["position"])
        assert back["folder_id"] == fo["id"]
        assert _in_folder(_get(client, a), fo["id"]) == [favs[0], back["id"], favs[2]]
    finally:
        _clear(client, a)
        for b in boards:
            _bin_board(client, b)


def test_removing_by_target_answers_like_removing_by_id(client):
    a = _user_a(client)
    bid = _board(client, members=[a])
    try:
        fav = _add(client, a, "board", bid)
        r = client.delete(f"/api/favorites/by-target/board/{bid}", headers=AS(a))
        assert r.status_code == 200, r.text
        assert r.json()["favorite"]["id"] == fav["id"]
        assert fav["id"] not in _fav_ids(_get(client, a))
        # nothing left to remove
        r = client.delete(f"/api/favorites/by-target/board/{bid}", headers=AS(a))
        assert r.status_code == 404, r.text
        r = client.delete(f"/api/favorites/{fav['id']}", headers=AS(a))
        assert r.status_code == 404, r.text
    finally:
        _clear(client, a)
        _bin_board(client, bid)


# ── layout: reorder, file into a folder, persisted ──────────────────────────

def test_a_saved_layout_is_what_a_fresh_read_sees(client):
    """Reordering and moving into a folder land on the server — a second
    device (a fresh GET) sees the same arrangement."""
    a = _user_a(client)
    boards = [_board(client, members=[a]) for _ in range(3)]
    try:
        f1, f2, f3 = (_add(client, a, "board", b)["id"] for b in boards)
        fo = _folder(client, a, _uniq("תיקיית סדר"))
        st = _get(client, a)
        body = _layout(st,
                       root=[{"type": "favorite", "id": f3},
                             {"type": "folder", "id": fo["id"]},
                             {"type": "favorite", "id": f1}],
                       folders={str(fo["id"]): [f2]})
        r = client.put("/api/favorites/layout", headers=AS(a), json=body)
        assert r.status_code == 200, r.text

        fresh = _get(client, a)
        assert _root_order(fresh) == [("favorite", f3), ("folder", fo["id"]), ("favorite", f1)]
        assert _in_folder(fresh, fo["id"]) == [f2]
        assert _fav(fresh, f2)["folder_id"] == fo["id"]
    finally:
        _clear(client, a)
        for b in boards:
            _bin_board(client, b)


def test_a_layout_listing_a_favorite_twice_is_refused_and_changes_nothing(client):
    a = _user_a(client)
    boards = [_board(client, members=[a]) for _ in range(2)]
    try:
        f1, f2 = (_add(client, a, "board", b)["id"] for b in boards)
        fo = _folder(client, a, _uniq("תיקייה כפולה"))
        before = _get(client, a)
        r = client.put("/api/favorites/layout", headers=AS(a),
                       json=_layout(before,
                                    root=[{"type": "favorite", "id": f1},
                                          {"type": "folder", "id": fo["id"]},
                                          {"type": "favorite", "id": f2}],
                                    folders={str(fo["id"]): [f1]}))
        assert r.status_code == 400, r.text
        after = _get(client, a)
        assert _root_order(after) == _root_order(before)
        assert _in_folder(after, fo["id"]) == _in_folder(before, fo["id"])
    finally:
        _clear(client, a)
        for b in boards:
            _bin_board(client, b)


def test_a_layout_nesting_a_folder_inside_a_folder_is_refused(client):
    a = _user_a(client)
    try:
        outer = _folder(client, a, _uniq("חיצונית"))
        inner = _folder(client, a, _uniq("פנימית"))
        before = _get(client, a)
        r = client.put("/api/favorites/layout", headers=AS(a),
                       json={"root": [{"type": "folder", "id": outer["id"]}],
                             "folders": {str(outer["id"]): [{"type": "folder", "id": inner["id"]}]}})
        assert r.status_code == 400, r.text
        assert _root_order(_get(client, a)) == _root_order(before)
    finally:
        _clear(client, a)


# ── folders ─────────────────────────────────────────────────────────────────

def test_deleting_a_folder_keeps_every_favorite_at_the_end_of_root_in_order(client):
    a = _user_a(client)
    boards = [_board(client, members=[a]) for _ in range(4)]
    try:
        loose, x, y, z = (_add(client, a, "board", b)["id"] for b in boards)
        fo = _folder(client, a, _uniq("תיקייה למחיקה"))
        st = _get(client, a)
        r = client.put("/api/favorites/layout", headers=AS(a),
                       json=_layout(st,
                                    root=[{"type": "folder", "id": fo["id"]},
                                          {"type": "favorite", "id": loose}],
                                    folders={str(fo["id"]): [z, x, y]}))
        assert r.status_code == 200, r.text

        r = client.delete(f"/api/favorites/folders/{fo['id']}", headers=AS(a))
        assert r.status_code == 200, r.text
        body = r.json()
        assert "status" in body and "moved" in body

        st = _get(client, a)
        assert fo["id"] not in {f["id"] for f in st["folders"]}
        assert _fav_ids(st) >= {loose, x, y, z}
        assert _root_order(st) == [("favorite", loose), ("favorite", z),
                                   ("favorite", x), ("favorite", y)]
    finally:
        _clear(client, a)
        for b in boards:
            _bin_board(client, b)


def test_a_folder_can_be_renamed_and_collapsed_and_it_stays_so(client):
    a = _user_a(client)
    try:
        fo = _folder(client, a, _uniq("לפני"))
        new = _uniq("אחרי")
        r = client.patch(f"/api/favorites/folders/{fo['id']}", headers=AS(a),
                         json={"name": new, "collapsed": True})
        assert r.status_code == 200, r.text
        got = next(f for f in _get(client, a)["folders"] if f["id"] == fo["id"])
        assert got["name"] == new and got["collapsed"] is True
    finally:
        _clear(client, a)


def test_a_folder_name_must_say_something_and_be_new(client):
    a = _user_a(client)
    try:
        for bad in ("", "   "):
            r = client.post("/api/favorites/folders", headers=AS(a), json={"name": bad})
            assert r.status_code == 400, (bad, r.text)
        _folder(client, a, "פרויקטים")
        r = client.post("/api/favorites/folders", headers=AS(a), json={"name": "  פרויקטים  "})
        assert r.status_code == 400, r.text
        _folder(client, a, "Projects")
        r = client.post("/api/favorites/folders", headers=AS(a), json={"name": " projects"})
        assert r.status_code == 400, r.text
        names = [f["name"] for f in _get(client, a)["folders"]]
        assert sorted(names) == sorted(["פרויקטים", "Projects"])
        # renaming one onto the other's name is the same duplicate
        other = next(f for f in _get(client, a)["folders"] if f["name"] == "Projects")
        r = client.patch(f"/api/favorites/folders/{other['id']}", headers=AS(a),
                         json={"name": "פרויקטים "})
        assert r.status_code == 400, r.text
    finally:
        _clear(client, a)


def test_the_same_folder_name_is_free_for_another_user(client):
    a, b = _user_a(client), _user_b(client)
    try:
        _folder(client, a, "משותף בשם בלבד")
        _folder(client, b, "משותף בשם בלבד")
    finally:
        _clear(client, a)
        _clear(client, b)


def test_the_section_collapsed_preference_persists(client):
    a = _user_a(client)
    was = _get(client, a)["section_collapsed"]
    try:
        r = client.patch("/api/favorites/prefs", headers=AS(a), json={"section_collapsed": True})
        assert r.status_code == 200, r.text
        assert _get(client, a)["section_collapsed"] is True
        r = client.patch("/api/favorites/prefs", headers=AS(a), json={"section_collapsed": False})
        assert r.status_code == 200, r.text
        assert _get(client, a)["section_collapsed"] is False
    finally:
        client.patch("/api/favorites/prefs", headers=AS(a), json={"section_collapsed": bool(was)})


# ── access: hidden, never leaked, and back in place ─────────────────────────

def test_a_member_removed_from_a_board_loses_the_favorite_and_gets_it_back_in_place(client):
    a = _user_a(client)
    secret = _uniq("לוח חסוי סודי")
    before_b, hidden_b, after_b = (_board(client, members=[a]),
                                   _board(client, secret, members=[a]),
                                   _board(client, members=[a]))
    removed = False
    try:
        f1 = _add(client, a, "board", before_b)["id"]
        fh = _add(client, a, "board", hidden_b)["id"]
        f3 = _add(client, a, "board", after_b)["id"]
        assert _root_favs(_get(client, a)) == [f1, fh, f3]

        _uninvite(client, hidden_b, a)
        removed = True
        r = client.get("/api/favorites", headers=AS(a))
        assert r.status_code == 200
        assert secret not in r.text
        assert fh not in _fav_ids(r.json())
        assert all(f["target_id"] != hidden_b or f["kind"] != "board"
                   for f in r.json()["favorites"])
        assert _root_favs(r.json()) == [f1, f3]

        _invite(client, hidden_b, a)
        removed = False
        st = _get(client, a)
        assert _root_favs(st) == [f1, fh, f3]
        assert _fav(st, fh)["name"] == secret
    finally:
        if removed:
            _invite(client, hidden_b, a)
        _clear(client, a)
        for b in (before_b, hidden_b, after_b):
            _bin_board(client, b)


def test_a_user_without_access_cannot_favorite_a_board_and_sees_nothing_of_it(client):
    a = _user_a(client)
    secret = _uniq("לוח לא שלך")
    bid = _board(client, secret)            # a is not invited
    try:
        r = client.post("/api/favorites", headers=AS(a), json={"kind": "board", "target_id": bid})
        assert r.status_code == 403, r.text
        g = client.get("/api/favorites", headers=AS(a))
        assert secret not in g.text
        assert all(not (f["kind"] == "board" and f["target_id"] == bid)
                   for f in g.json()["favorites"])
    finally:
        _clear(client, a)
        _bin_board(client, bid)


def test_a_binned_board_is_hidden_and_a_restored_one_comes_back(client):
    a = _user_a(client)
    name = _uniq("לוח לסל")
    bid = _board(client, name, members=[a])
    binned = False
    try:
        fav = _add(client, a, "board", bid)["id"]
        r = client.delete(f"/api/boards/{bid}", headers=AS(ADMIN_ID))
        assert r.status_code == 200, r.text
        binned = True
        g = client.get("/api/favorites", headers=AS(a))
        assert fav not in _fav_ids(g.json()) and name not in g.text

        r = client.post(f"/api/trash/boards/{bid}/restore", headers=AS(ADMIN_ID))
        assert r.status_code == 200, r.text
        binned = False
        st = _get(client, a)
        assert _fav(st, fav) is not None and _fav(st, fav)["name"] == name
    finally:
        if binned:
            client.post(f"/api/trash/boards/{bid}/restore", headers=AS(ADMIN_ID))
        _clear(client, a)
        _bin_board(client, bid)


def test_an_archived_board_is_hidden_and_an_unarchived_one_comes_back(client):
    a = _user_a(client)
    name = _uniq("לוח לארכיון")
    bid = _board(client, name, members=[a])
    try:
        fav = _add(client, a, "board", bid)["id"]
        with Session(cityos_main.engine) as db:
            db.query(Board).filter(Board.id == bid).update({"is_archived": True})
            db.commit()
        g = client.get("/api/favorites", headers=AS(a))
        assert fav not in _fav_ids(g.json()) and name not in g.text
        with Session(cityos_main.engine) as db:
            db.query(Board).filter(Board.id == bid).update({"is_archived": False})
            db.commit()
        assert _fav(_get(client, a), fav) is not None
    finally:
        with Session(cityos_main.engine) as db:
            db.query(Board).filter(Board.id == bid).update({"is_archived": False})
            db.commit()
        _clear(client, a)
        _bin_board(client, bid)


def test_a_board_purged_for_good_takes_its_favorite_with_it(client):
    a = _user_a(client)
    bid = _board(client, _uniq("לוח להשמדה"), members=[a])
    fav = _add(client, a, "board", bid)["id"]
    try:
        assert client.delete(f"/api/boards/{bid}", headers=AS(ADMIN_ID)).status_code == 200
        r = client.delete(f"/api/trash/boards/{bid}", headers=AS(ADMIN_ID))
        assert r.status_code == 200, r.text
        # the row itself is gone, not merely hidden
        assert client.delete(f"/api/favorites/{fav}", headers=AS(a)).status_code == 404
        assert client.delete(f"/api/favorites/by-target/board/{bid}",
                             headers=AS(a)).status_code == 404
        assert fav not in _fav_ids(_get(client, a))
    finally:
        _clear(client, a)


# ── dashboards ──────────────────────────────────────────────────────────────

def test_a_standalone_dashboard_can_be_a_favorite(client):
    a = _user_a(client)
    name = _uniq("דשבורד מועדף")
    did = _dashboard(client, name, visibility="main")
    try:
        fav = _add(client, a, "dashboard", did)
        assert fav["kind"] == "dashboard" and fav["target_id"] == did
        got = _fav(_get(client, a), fav["id"])
        assert got is not None and got["name"] == name
        assert _add(client, a, "dashboard", did)["id"] == fav["id"]
    finally:
        _clear(client, a)
        client.delete(f"/api/dashboards/{did}", headers=AS(ADMIN_ID))


def test_a_dashboard_the_user_cannot_open_cannot_be_a_favorite(client):
    a = _user_a(client)
    name = _uniq("דשבורד פרטי")
    did = _dashboard(client, name, visibility="private")
    try:
        # 404, not 403: like _dash_or_404, starring must not tell a private
        # dashboard from no dashboard, or looping POST over ids lists them.
        r = client.post("/api/favorites", headers=AS(a), json={"kind": "dashboard", "target_id": did})
        assert r.status_code == 404, r.text
        assert name not in client.get("/api/favorites", headers=AS(a)).text
    finally:
        _clear(client, a)
        client.delete(f"/api/dashboards/{did}", headers=AS(ADMIN_ID))


def test_a_board_kind_dashboard_is_not_a_favorite(client):
    """A board's dashboard tab is reached through its board; only standalone
    dashboards stand on their own in the sidebar."""
    bid = _board(client)
    try:
        r = client.post(f"/api/boards/{bid}/dashboards", headers=AS(ADMIN_ID),
                        json={"name": "תצוגת דשבורד"})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["kind"] == "board"
        r = client.post("/api/favorites", headers=AS(ADMIN_ID),
                        json={"kind": "dashboard", "target_id": d["id"]})
        assert r.status_code == 400, r.text
    finally:
        _bin_board(client, bid)


# ── status codes ────────────────────────────────────────────────────────────

def test_the_add_route_answers_each_mistake_with_its_own_code(client):
    a = _user_a(client)
    bid = _board(client, members=[a])
    try:
        r = client.post("/api/favorites", headers=AS(a))
        assert r.status_code == 422, r.text
        r = client.post("/api/favorites", headers=AS(a), json={"kind": "task", "target_id": bid})
        assert r.status_code == 400, r.text
        r = client.post("/api/favorites", headers=AS(a), json={"kind": "board", "target_id": 99999999})
        assert r.status_code == 404, r.text
        r = client.post("/api/favorites", headers=AS(a),
                        json={"kind": "dashboard", "target_id": 99999999})
        assert r.status_code == 404, r.text
        r = client.post("/api/favorites", headers=AS(a),
                        json={"kind": "board", "target_id": bid, "folder_id": 99999999})
        assert r.status_code == 404, r.text
        assert _get(client, a)["favorites"] == []
    finally:
        _clear(client, a)
        _bin_board(client, bid)


# ── one user's favorites are not another's ──────────────────────────────────

def test_another_user_cannot_read_delete_move_or_file_into_my_favorites(client):
    a, b = _user_a(client), _user_b(client)
    bid = _board(client, _uniq("לוח של א"), members=[a, b])
    try:
        fav = _add(client, a, "board", bid)["id"]
        fo = _folder(client, a, _uniq("תיקייה של א"))

        # B's own read does not show A's things — and naming A does not help
        mine = client.get(f"/api/favorites?user_id={a}", headers=AS(b))
        assert mine.status_code == 200
        assert fav not in _fav_ids(mine.json())
        assert fo["id"] not in {f["id"] for f in mine.json()["folders"]}

        # B cannot delete, rename, collapse, or empty A's folder
        assert client.delete(f"/api/favorites/{fav}", headers=AS(b)).status_code == 404
        assert client.patch(f"/api/favorites/folders/{fo['id']}", headers=AS(b),
                            json={"name": "נחטף"}).status_code == 404
        assert client.patch(f"/api/favorites/folders/{fo['id']}", headers=AS(b),
                            json={"collapsed": True}).status_code == 404
        assert client.delete(f"/api/favorites/folders/{fo['id']}",
                             headers=AS(b)).status_code == 404
        # nor move A's favorite or folder through a layout
        r = client.put("/api/favorites/layout", headers=AS(b),
                       json={"root": [{"type": "favorite", "id": fav}], "folders": {}})
        assert r.status_code == 404, r.text
        r = client.put("/api/favorites/layout", headers=AS(b),
                       json={"root": [{"type": "folder", "id": fo["id"]}],
                             "folders": {str(fo["id"]): []}})
        assert r.status_code == 404, r.text
        # nor file a favorite of their own into A's folder
        r = client.post("/api/favorites", headers=AS(b),
                        json={"kind": "board", "target_id": bid, "folder_id": fo["id"]})
        assert r.status_code == 404, r.text
        # a user_id in the body does not make B into A
        r = client.post("/api/favorites", headers=AS(b),
                        json={"kind": "board", "target_id": bid, "user_id": a})
        assert r.status_code == 200, r.text
        assert r.json()["id"] != fav

        st = _get(client, a)
        assert _fav(st, fav) is not None and _fav(st, fav)["folder_id"] is None
        got = next(f for f in st["folders"] if f["id"] == fo["id"])
        assert got["name"] == fo["name"] and not got["collapsed"]
        assert len([f for f in st["favorites"] if f["target_id"] == bid]) == 1
    finally:
        _clear(client, a)
        _clear(client, b)
        _bin_board(client, bid)


def test_the_section_preference_is_per_user(client):
    a, b = _user_a(client), _user_b(client)
    was_a, was_b = _get(client, a)["section_collapsed"], _get(client, b)["section_collapsed"]
    try:
        client.patch("/api/favorites/prefs", headers=AS(b), json={"section_collapsed": False})
        r = client.patch("/api/favorites/prefs", headers=AS(a), json={"section_collapsed": True})
        assert r.status_code == 200, r.text
        assert _get(client, b)["section_collapsed"] is False
    finally:
        client.patch("/api/favorites/prefs", headers=AS(a), json={"section_collapsed": bool(was_a)})
        client.patch("/api/favorites/prefs", headers=AS(b), json={"section_collapsed": bool(was_b)})
