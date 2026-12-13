"""The organisation's directory is the system administrator's, not every member's.

The penetration test of 2026-11 read five administrative listings with a
member's session and got the same answer an administrator gets: every user's
address, phone and last sign-in (/api/users), every workspace member and role
(/api/workspace/members), the whole permission matrix (/api/role-permissions)
and the size and activity of every unit (/api/departments).

Pinned here, both directions: a member gets what the app needs to draw people
and gate its own features — colleagues' names and pictures, their own full row,
their own role's permissions — and nothing the directory screen is for; an
administrator still gets all of it. /api/environments was already filtered to
the caller's environments and is pinned elsewhere.
"""

H = lambda uid: {"X-CityOS-User": str(uid)}
PRIVATE = ("email", "phone", "last_login", "created_at", "notif_prefs", "email_notifications")


def test_a_member_sees_colleagues_without_their_private_details(client, member_id, admin_id):
    rows = client.get("/api/users", headers=H(member_id)).json()
    others = [u for u in rows if u["id"] != member_id]
    assert others, "the member must still see colleagues — people columns are drawn from this"
    for u in others:
        assert u.get("name") is not None and "avatar_url" in u
        leaked = [k for k in PRIVATE if k in u]
        assert not leaked, (u["id"], leaked)
    mine = next(u for u in rows if u["id"] == member_id)
    assert mine.get("email"), "the caller's own row is whole"


def test_an_administrator_still_gets_the_directory(client, admin_id):
    rows = client.get("/api/users", headers=H(admin_id)).json()
    assert any("email" in u and "last_login" in u for u in rows if u["id"] != admin_id)


def test_a_member_sees_only_their_own_workspace_row(client, member_id, admin_id):
    d = client.get("/api/workspace/members", headers=H(member_id)).json()
    assert {m["user_id"] for m in d["members"]} <= {member_id}
    assert d["available"] == []
    full = client.get("/api/workspace/members", headers=H(admin_id)).json()
    assert len(full["members"]) > 1


def test_a_member_reads_only_their_own_roles_permissions(client, member_id, admin_id):
    m = client.get("/api/role-permissions", headers=H(member_id)).json()["matrix"]
    assert set(m) <= {"admin", "member"}, set(m)
    assert "member" in m                          # hasCap needs exactly this row
    full = client.get("/api/role-permissions", headers=H(admin_id)).json()["matrix"]
    assert {"guest", "viewer", "manager"} <= set(full)


def test_a_member_sees_unit_names_but_not_their_size(client, member_id, admin_id):
    ds = client.get("/api/departments", headers=H(member_id)).json()
    for d in ds:
        assert d.get("name") is not None
        assert not {"user_count", "board_count", "active_user_count"} & set(d), d
    full = client.get("/api/departments", headers=H(admin_id)).json()
    if full:
        assert "user_count" in full[0]


def test_a_member_sees_the_people_they_work_with_not_the_whole_organisation(client, admin_id, member_id):
    """The retest of 2026-11-26 counted every account in /api/users from a
    member's session. A member is shown the people they share a space with; an
    account that shares nothing with them is not listed at all."""
    stranger = client.post("/api/users", json={"name": "זר", "email": "no-shared-space@example.com"},
                           headers=H(admin_id)).json()["id"]
    try:
        ids = {u["id"] for u in client.get("/api/users", headers=H(member_id)).json()}
        assert member_id in ids
        assert stranger not in ids
        # the administrator's directory still has them
        assert stranger in {u["id"] for u in client.get("/api/users", headers=H(admin_id)).json()}
        # and the stranger, sharing nothing, sees themselves and the system
        # administrators (who may be tagged on any board) — not the member
        seen = {u["id"] for u in client.get("/api/users", headers=H(stranger)).json()}
        assert stranger in seen and member_id not in seen and admin_id in seen
    finally:
        client.delete(f"/api/users/{stranger}", headers=H(admin_id))


def test_a_board_colleague_is_listed(client, admin_id, member_id):
    """A colleague on the member's board is listed: the people column draws its
    faces from here."""
    mate = client.post("/api/users", json={"name": "שותף", "email": "board-mate@example.com"},
                       headers=H(admin_id)).json()["id"]
    boards = client.get("/api/boards", headers=H(member_id)).json()
    assert boards, "the fixture member belongs to at least one board"
    board = boards[0]
    try:
        if board.get("environment_id"):
            r = client.post(f"/api/environments/{board['environment_id']}/members",
                            json={"user_id": mate, "role": "member"}, headers=H(admin_id))
            assert r.status_code in (200, 201), r.text
        r = client.post(f"/api/boards/{board['id']}/members", json={"user_id": mate, "role": "editor"},
                        headers=H(admin_id))
        assert r.status_code in (200, 201), r.text
        ids = {u["id"] for u in client.get("/api/users", headers=H(member_id)).json()}
        assert mate in ids
    finally:
        client.delete(f"/api/users/{mate}", headers=H(admin_id))


def test_a_person_named_on_a_board_item_stays_listed_after_leaving(client, admin_id, member_id):
    """Somebody in a people column who shares nothing else with the member is
    still a name on the member's board; dropping them would draw the cell
    empty. Written straight into the item, the way an import or a person who
    has since left the board leaves it; the column and the item are removed
    afterwards."""
    import copy
    import main as m
    gone = client.post("/api/users", json={"name": "עזב", "email": "left-the-board@example.com"},
                       headers=H(admin_id)).json()["id"]
    bid = client.get("/api/boards", headers=H(member_id)).json()[0]["id"]
    tid, saved = None, None
    try:
        with m.Session(m.engine) as db:
            b = db.query(m.Board).filter(m.Board.id == bid).first()
            saved = copy.deepcopy(b.settings or {})
            st = copy.deepcopy(saved)
            st.setdefault("columns", []).append({"id": "pc_left", "type": "people", "title": "אחראי"})
            b.settings = st
            t = m.Task(board_id=bid, title="נשאר עם שם", custom_fields={"pc_left": [gone, "שם מיובא"]})
            db.add(t); db.commit(); tid = t.id
        m._colleague_cache.clear()
        ids = {u["id"] for u in client.get("/api/users", headers=H(member_id)).json()}
        assert gone in ids
    finally:
        with m.Session(m.engine) as db:
            if tid is not None:
                db.query(m.Task).filter(m.Task.id == tid).delete()
            if saved is not None:
                db.query(m.Board).filter(m.Board.id == bid).first().settings = saved
            db.commit()
        client.delete(f"/api/users/{gone}", headers=H(admin_id))


def test_the_organisation_map_is_the_administrators(client, admin_id, member_id):
    """/api/graph/context lists every board, item and account — it answered
    any member, and with /api/users scoped it was the way round it."""
    assert client.get("/api/graph/context", headers=H(member_id)).status_code == 403
    assert client.get("/api/graph/context", headers=H(admin_id)).status_code == 200
