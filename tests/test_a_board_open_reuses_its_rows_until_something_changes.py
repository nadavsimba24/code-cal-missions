"""A board's rows are reused between opens — until anything they show changes.

Opening board 244 spent ~920ms serializing rows that were, nearly every time,
exactly the rows the previous open had produced. get_board now keeps the rows
it handed a reader with a fingerprint of everything they were built from
(_rows_fingerprint) and reuses them while that fingerprint holds.

A cache like that has one way to be wrong, and it is the expensive way: a board
that quietly shows what it showed before. So most of this file is the list of
changes that MUST be seen on the next open — a cell, a comment, an assignee, a
new or deleted item, a per-item permission, a column, a name in the directory,
the reader's role, and on the OTHER side of a link: a far item renamed, closed
to the reader or binned, including through a column whose target list was
narrowed since — each asserted by the next open both missing the cache
(Server-Timing says which) and carrying the change.

The far side is where the first version of this was wrong: the fingerprint read
the connect column's targets under the wrong key, covered no far board at all,
and a reader went on seeing a linked item and its mirrored title after that
item was closed to them.

And the rule that matters most for information security: the key includes the
reader and their role, so rows built for one reader are never handed to
another.
"""
import pytest
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

import main as cityos_main
from conftest import join_primary_env
from models import Task, User


def AS(uid):
    return {"X-CityOS-User": str(uid)}


@pytest.fixture(autouse=True)
def _cache_on(monkeypatch):
    """On, and empty, for every test here — whatever the environment says."""
    monkeypatch.setattr(cityos_main, "BOARD_ROWS_CACHE_MB", 64)
    monkeypatch.setattr(cityos_main, "BOARD_ROWS_CACHE_TTL", 300)
    cityos_main._rows_cache_clear()
    yield
    cityos_main._rows_cache_clear()


@pytest.fixture
def board(client, admin_id, guinea_id):
    r = client.post("/api/boards", json={"actor_id": admin_id, "name": "מטמון שורות"},
                    headers=AS(admin_id))
    assert r.status_code == 200, r.text
    bid = r.json()["id"]
    join_primary_env(client, guinea_id)
    r = client.post(f"/api/boards/{bid}/members",
                    json={"actor_id": admin_id, "user_id": guinea_id, "role": "editor"},
                    headers=AS(admin_id))
    assert r.status_code == 200, r.text
    ids = []
    for title in ("ראשון", "שני", "שלישי"):
        r = client.post("/api/tasks", json={"actor_id": admin_id, "board_id": bid, "title": title},
                        headers=AS(admin_id))
        assert r.status_code == 200, r.text
        ids.append(r.json()["id"])
    try:
        yield bid, ids
    finally:
        client.delete(f"/api/boards/{bid}", headers=AS(admin_id))


def _open(client, bid, uid):
    r = client.get(f"/api/boards/{bid}", headers=AS(uid))
    assert r.status_code == 200, r.text
    timing = r.headers.get("server-timing", "")
    hit = "rows_cache_hit" in timing
    assert hit or "rows_cache_miss" in timing, timing
    return r.json(), hit


def _row(b, tid):
    return next((t for t in b["tasks"] if t["id"] == tid), None)


def _warm(client, bid, uid):
    """Open until the rows are reused. A board's first open can write — the
    item-id backfill gives new items their identifiers — and the fingerprint is
    taken before that write on purpose (a write it misses may only ever cost a
    rebuild), so the open after it rebuilds once more. By the third the board
    has settled; a fourth would mean something writes on every open."""
    for _ in range(3):
        b, hit = _open(client, bid, uid)
        if hit:
            return b
    raise AssertionError("an unchanged board never reused its rows")


# ── the point of it ───────────────────────────────────────────────────────

def test_an_unchanged_board_reuses_its_rows_and_answers_the_same(client, admin_id, board):
    bid, _ = board
    first, hit1 = _open(client, bid, admin_id)
    assert not hit1
    settled, _ = _open(client, bid, admin_id)         # see _warm: the backfill's one rebuild
    again, hit2 = _open(client, bid, admin_id)
    assert hit2
    assert again == settled, "the rows from memory are not the rows the board built"


def test_a_board_past_the_threshold_does_not_use_it(client, admin_id, board, monkeypatch):
    """Up there no rows travel with the board, so there is nothing to keep."""
    bid, _ = board
    monkeypatch.setattr(cityos_main, "FILTER_CLIENT_MAX", 1)
    r = client.get(f"/api/boards/{bid}", headers=AS(admin_id))
    assert "rows_cache" not in r.headers.get("server-timing", "")
    assert not cityos_main._ROWS_CACHE


# ── one reader's rows are never another's ─────────────────────────────────

def test_rows_built_for_one_reader_are_not_handed_to_another(client, admin_id, guinea_id, board):
    bid, _ = board
    _warm(client, bid, admin_id)
    _, hit = _open(client, bid, guinea_id)
    assert not hit, "a second reader was served the first reader's rows"


def test_a_new_role_on_the_board_is_a_new_answer(client, admin_id, guinea_id, board):
    bid, ids = board
    before = _warm(client, bid, guinea_id)
    assert _row(before, ids[0])["my_perm"] != "view"
    r = client.patch(f"/api/boards/{bid}/members/{guinea_id}",
                     json={"actor_id": admin_id, "role": "viewer"}, headers=AS(admin_id))
    assert r.status_code == 200, r.text
    after, hit = _open(client, bid, guinea_id)
    assert not hit
    assert _row(after, ids[0])["my_perm"] == "view"


def test_a_per_item_permission_is_seen_at_once(client, admin_id, guinea_id, board):
    bid, ids = board
    _warm(client, bid, guinea_id)
    with Session(cityos_main.engine) as db:
        t = db.get(Task, ids[1])
        t.permissions = {**(t.permissions or {}), str(guinea_id): "none"}
        flag_modified(t, "permissions")
        db.commit()
    after, hit = _open(client, bid, guinea_id)
    assert not hit
    assert _row(after, ids[1]) is None, "an item the reader was just refused is still on their board"


# ── every change the rows show is seen on the next open ───────────────────

def test_a_cell_edit_is_seen(client, admin_id, board):
    bid, ids = board
    _warm(client, bid, admin_id)
    r = client.patch(f"/api/tasks/{ids[0]}", json={"actor_id": admin_id, "title": "שונה"},
                     headers=AS(admin_id))
    assert r.status_code == 200, r.text
    after, hit = _open(client, bid, admin_id)
    assert not hit and _row(after, ids[0])["title"] == "שונה"


def test_a_comment_is_seen(client, admin_id, board):
    bid, ids = board
    _warm(client, bid, admin_id)
    r = client.post(f"/api/tasks/{ids[0]}/comments",
                    json={"actor_id": admin_id, "content": "הערה"}, headers=AS(admin_id))
    assert r.status_code == 200, r.text
    after, hit = _open(client, bid, admin_id)
    assert not hit and _row(after, ids[0])["comment_count"] == 1


def test_an_assignee_is_seen(client, admin_id, guinea_id, board):
    """An association row — it moves no updated_at, which is why the
    assignees have their own part in the fingerprint."""
    bid, ids = board
    _warm(client, bid, admin_id)
    r = client.post(f"/api/tasks/{ids[2]}/assignees",
                    json={"actor_id": admin_id, "user_id": guinea_id}, headers=AS(admin_id))
    assert r.status_code == 200, r.text
    after, hit = _open(client, bid, admin_id)
    assert not hit
    assert guinea_id in [a["id"] for a in _row(after, ids[2])["assignees"]]


def test_a_new_item_is_seen(client, admin_id, board):
    bid, _ = board
    _warm(client, bid, admin_id)
    r = client.post("/api/tasks", json={"actor_id": admin_id, "board_id": bid, "title": "רביעי"},
                    headers=AS(admin_id))
    assert r.status_code == 200, r.text
    after, hit = _open(client, bid, admin_id)
    assert not hit and _row(after, r.json()["id"]) is not None


def test_a_deleted_item_is_gone(client, admin_id, board):
    bid, ids = board
    _warm(client, bid, admin_id)
    r = client.delete(f"/api/tasks/{ids[1]}", headers=AS(admin_id))
    assert r.status_code == 200, r.text
    after, hit = _open(client, bid, admin_id)
    assert not hit and _row(after, ids[1]) is None


def test_a_column_change_is_seen(client, admin_id, board):
    """Settings carry the columns and their permissions; a hidden column's
    values must leave the rows the moment it is hidden."""
    bid, _ = board
    _warm(client, bid, admin_id)
    with Session(cityos_main.engine) as db:
        b = db.get(cityos_main.Board, bid)
        s = dict(b.settings or {})
        s["columns"] = list(s.get("columns") or []) + [{"id": "zz", "title": "חדשה", "type": "text"}]
        b.settings = s
        db.commit()
    _, hit = _open(client, bid, admin_id)
    assert not hit


def test_a_renamed_person_is_seen_on_the_rows_they_are_assigned(client, admin_id, guinea_id, board):
    bid, ids = board
    r = client.post(f"/api/tasks/{ids[0]}/assignees",
                    json={"actor_id": admin_id, "user_id": guinea_id}, headers=AS(admin_id))
    assert r.status_code == 200, r.text
    _warm(client, bid, admin_id)
    with Session(cityos_main.engine) as db:
        u = db.get(User, guinea_id)
        old = u.name
        u.name = old + " (שם חדש)"
        db.commit()
    try:
        after, hit = _open(client, bid, admin_id)
        assert not hit
        names = [a["name"] for a in _row(after, ids[0])["assignees"]]
        assert any(n.endswith("(שם חדש)") for n in names), names
    finally:
        with Session(cityos_main.engine) as db:
            db.get(User, guinea_id).name = old
            db.commit()


def test_an_old_entry_is_not_used_past_its_age(client, admin_id, board, monkeypatch):
    """The ceiling under everything else: whatever the fingerprint misses is
    wrong for minutes, not for good."""
    bid, _ = board
    _warm(client, bid, admin_id)
    real = cityos_main.time.time
    monkeypatch.setattr(cityos_main.time, "time", lambda: real() + 3600)
    _, hit = _open(client, bid, admin_id)
    assert not hit


def test_the_cache_is_bounded_in_bytes(client, admin_id, board, monkeypatch):
    bid, _ = board
    _warm(client, bid, admin_id)
    assert cityos_main._ROWS_CACHE_BYTES[0] > 0
    monkeypatch.setattr(cityos_main, "BOARD_ROWS_CACHE_MB", 0)
    _, hit = _open_or_none(client, bid, admin_id)
    assert not hit, "switched off, it must not answer from what it held"


def _open_or_none(client, bid, uid):
    r = client.get(f"/api/boards/{bid}", headers=AS(uid))
    assert r.status_code == 200, r.text
    return r.json(), "rows_cache_hit" in r.headers.get("server-timing", "")


# ── the other side of a link ──────────────────────────────────────────────

@pytest.fixture
def linked(client, admin_id, guinea_id):
    """A near board whose connect column points at a far one, and a mirror of
    the far item's title — the reader is an editor on both."""
    far = client.post("/api/boards", json={"name": "רחוק", "actor_id": admin_id},
                      headers=AS(admin_id)).json()["id"]
    near = client.post("/api/boards", json={"name": "קרוב", "actor_id": admin_id},
                       headers=AS(admin_id)).json()["id"]
    join_primary_env(client, guinea_id)
    for b in (near, far):
        r = client.post(f"/api/boards/{b}/members",
                        json={"actor_id": admin_id, "user_id": guinea_id, "role": "editor"},
                        headers=AS(admin_id))
        assert r.status_code == 200, r.text
    cols = client.get(f"/api/boards/{near}", headers=AS(admin_id)).json()["columns"]
    cols += [{"id": "col_link", "type": "connect", "title": "קישור",
              "connect": {"board_ids": [far], "multiple": True}},
             {"id": "col_mir", "type": "mirror", "title": "שיקוף",
              "mirror_of": {"connect": "col_link", "field": "title"}}]
    r = client.patch(f"/api/boards/{near}", json={"actor_id": admin_id, "columns": cols},
                     headers=AS(admin_id))
    assert r.status_code == 200, r.text
    ft = client.post("/api/tasks", json={"board_id": far, "title": "כותרת רחוקה",
                                         "actor_id": admin_id}, headers=AS(admin_id)).json()["id"]
    nt = client.post("/api/tasks", json={"board_id": near, "title": "קרוב",
                                         "actor_id": admin_id}, headers=AS(admin_id)).json()["id"]
    r = client.patch(f"/api/tasks/{nt}", json={"custom_fields": {"col_link": [ft]}},
                     headers=AS(admin_id))
    assert r.status_code == 200, r.text
    try:
        yield near, far, nt, ft
    finally:
        for b in (near, far):
            client.delete(f"/api/boards/{b}", headers=AS(admin_id))


def _cells(b, nt):
    cf = _row(b, nt)["custom_fields"]
    return cf.get("col_link") or [], [e["text"] for e in (cf.get("col_mir") or [])]


def test_a_far_item_renamed_is_seen_through_the_mirror(client, admin_id, guinea_id, linked):
    near, far, nt, ft = linked
    before = _warm(client, near, guinea_id)
    assert _cells(before, nt) == ([ft], ["כותרת רחוקה"])
    r = client.patch(f"/api/tasks/{ft}", json={"title": "שם חדש"}, headers=AS(admin_id))
    assert r.status_code == 200, r.text
    after, hit = _open(client, near, guinea_id)
    assert not hit and _cells(after, nt) == ([ft], ["שם חדש"])


def test_a_far_item_closed_to_the_reader_leaves_their_board_at_once(client, guinea_id, linked):
    """The leak the review reproduced: the link and the mirrored title stayed
    on the reader's board, from memory, after the far item was closed to them."""
    near, far, nt, ft = linked
    _warm(client, near, guinea_id)
    with Session(cityos_main.engine) as db:
        t = db.get(Task, ft)
        t.permissions = {str(guinea_id): "none"}
        flag_modified(t, "permissions")
        db.commit()
    after, hit = _open(client, near, guinea_id)
    assert not hit
    assert _cells(after, nt) == ([], []), "an item closed to the reader is still linked on their board"


def test_a_far_item_binned_is_answered_as_a_fresh_build_would(client, admin_id, guinea_id, linked):
    """What a binned far item looks like is the link column's business — it is
    kept and marked, not dropped, so a restore brings it back (_link_states).
    What matters here is only that the board does not go on answering from
    before the bin: the next open rebuilds, and says what a build with no
    cache at all says."""
    near, far, nt, ft = linked
    _warm(client, near, guinea_id)
    r = client.delete(f"/api/tasks/{ft}", headers=AS(admin_id))
    assert r.status_code == 200, r.text
    after, hit = _open(client, near, guinea_id)
    assert not hit
    cityos_main._rows_cache_clear()
    fresh, _ = _open(client, near, guinea_id)
    assert _row(after, nt) == _row(fresh, nt)


def test_a_board_taken_off_the_columns_list_is_still_watched(client, admin_id, guinea_id, linked):
    """A cell keeps the ids it holds when its column stops naming their board,
    and they go on being shown — so that board is followed because the rows
    were SEEN reading it, not because the column says so."""
    near, far, nt, ft = linked
    cols = client.get(f"/api/boards/{near}", headers=AS(admin_id)).json()["columns"]
    for c in cols:
        if c.get("id") == "col_link":
            c["connect"]["board_ids"] = []
    with Session(cityos_main.engine) as db:
        b = db.get(cityos_main.Board, near)
        s = dict(b.settings or {})
        s["columns"] = cols
        b.settings = s
        db.commit()
    first = _warm(client, near, guinea_id)
    if _cells(first, nt)[0] != [ft]:
        pytest.skip("a narrowed column no longer shows the old ids — nothing to follow")
    with Session(cityos_main.engine) as db:
        t = db.get(Task, ft)
        t.permissions = {str(guinea_id): "none"}
        flag_modified(t, "permissions")
        db.commit()
    after, hit = _open(client, near, guinea_id)
    assert not hit and _cells(after, nt) == ([], [])


def test_an_assigned_only_reader_gets_their_own_rows_and_keeps_them(client, admin_id, guinea_id, board):
    """The context-shell path is cached as well — and an item assigned to the
    reader after the rows were kept has to arrive."""
    bid, ids = board
    r = client.patch(f"/api/boards/{bid}/members/{guinea_id}",
                     json={"actor_id": admin_id, "role": "assigned_only"}, headers=AS(admin_id))
    assert r.status_code == 200, r.text
    before = _warm(client, bid, guinea_id)
    assert _row(before, ids[0]) is None, "an assigned_only reader sees an item not assigned to them"
    r = client.post(f"/api/tasks/{ids[0]}/assignees",
                    json={"actor_id": admin_id, "user_id": guinea_id}, headers=AS(admin_id))
    assert r.status_code == 200, r.text
    after, hit = _open(client, bid, guinea_id)
    assert not hit and _row(after, ids[0]) is not None


def test_memory_is_counted_in_bytes_not_characters(client, admin_id, board):
    """Board text is mostly Hebrew — two bytes a character — so a cap counted
    in characters would hold twice what it says."""
    bid, _ = board
    _warm(client, bid, admin_id)
    held = sum(len(v[2]) for v in cityos_main._ROWS_CACHE.values() if v[2] is not None)
    assert cityos_main._ROWS_CACHE_BYTES[0] == held
    assert all(isinstance(v[2], bytes) for v in cityos_main._ROWS_CACHE.values() if v[2] is not None)


# ── a write that lands while the board is being opened ────────────────────

def test_a_column_hidden_mid_open_is_not_stored_as_current(client, admin_id, guinea_id, board, monkeypatch):
    """The board row is loaded at the top of the request, before the
    automation sweeps, and the session hands that same object to the rows.
    A column hidden from the reader in that window was built from the old
    copy and stored under a fingerprint describing the new one — the second
    open then served the hidden value from memory, beside a col_perms saying
    it was hidden. Here the write lands just before the fingerprint is taken,
    which is the latest point of that window."""
    bid, ids = board
    cols = client.get(f"/api/boards/{bid}", headers=AS(admin_id)).json()["columns"]
    cols += [{"id": "col_sal", "type": "text", "title": "שכר"}]
    r = client.patch(f"/api/boards/{bid}", json={"actor_id": admin_id, "columns": cols},
                     headers=AS(admin_id))
    assert r.status_code == 200, r.text
    r = client.patch(f"/api/tasks/{ids[0]}", json={"custom_fields": {"col_sal": "סודי"}},
                     headers=AS(admin_id))
    assert r.status_code == 200, r.text

    real, fired = cityos_main._rows_fingerprint, []

    def another_request_commits_first(db, b, user_id, far):
        if not fired:
            fired.append(1)
            with Session(cityos_main.engine) as s2:
                bb = s2.get(cityos_main.Board, bid)
                st = dict(bb.settings)
                cs = [dict(c) for c in st["columns"]]
                for c in cs:
                    if c.get("id") == "col_sal":
                        c["perms"] = {str(guinea_id): "none"}
                st["columns"] = cs
                bb.settings = st
                flag_modified(bb, "settings")
                s2.commit()
        return real(db, b, user_id, far)

    monkeypatch.setattr(cityos_main, "_rows_fingerprint", another_request_commits_first)
    for _ in range(3):                                   # first, settled, and from memory
        b, _hit = _open(client, bid, guinea_id)
        assert b["col_perms"].get("col_sal") == "none"
        assert "col_sal" not in (_row(b, ids[0])["custom_fields"] or {}), \
            "a value from a column hidden from the reader reached their board"


def test_a_far_board_no_longer_linked_stops_being_followed(client, admin_id, guinea_id, linked):
    near, far, nt, ft = linked
    _warm(client, near, guinea_id)
    key = next(k for k in cityos_main._ROWS_CACHE if k[0] == near and k[1] == guinea_id)
    assert far in cityos_main._ROWS_CACHE[key][3]
    r = client.patch(f"/api/tasks/{nt}", json={"custom_fields": {"col_link": []}},
                     headers=AS(admin_id))
    assert r.status_code == 200, r.text
    _warm(client, near, guinea_id)
    assert far not in cityos_main._ROWS_CACHE[key][3], "the far set only ever grows"
