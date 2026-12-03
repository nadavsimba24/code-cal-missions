"""A folder can hold folders — three levels deep, never inside itself.

Folders nest (Folder.parent_id; null is the top level of the environment), the
way monday's do, and the tree is capped at MAX_FOLDER_DEPTH = 3 with a top-level
folder counted as depth 1. Past three, a sidebar tree stops being a way of
finding a board: the names are indented off the panel.

What this file pins, and why each rule matters:

- parent_id comes back on every folder, so the sidebar can draw the tree.
- Creating under a parent checks the parent: unknown → 404, another
  environment → 400 (its managers may be other people), too deep → 400, and a
  parent_id that is not an integer → 400 (a string would slip past the cycle
  check, which compares integer ids). Positions count within a sibling group.
- Moving (PATCH parent_id) refuses a folder into itself or its own subtree —
  that would cut the subtree off from the root and loop every walk over it —
  and refuses a move whose deepest descendant would land past depth 3. A
  rename-only PATCH does not move the folder; that was the easy regression
  (a body without parent_id read as "move to the top level").
- Deleting a folder never deletes what it held: its boards and its direct
  subfolders move up to its own parent.
- A plain member sees the ancestors of a folder holding a board they can open
  (or that folder hangs under a parent the sidebar never draws), but not a
  sibling subfolder with nothing visible in it.
- The reorder endpoint sets positions only; re-parenting a folder goes through
  PATCH, where the cycle and depth checks live. A board may be put into a
  nested folder there.
- Only an environment manager (or system admin) makes folders, nested or not.
"""
import pytest


def _env(client, admin_id, manager_id, name="סביבת תיקיות מקוננות", member_id=None):
    eid = client.post("/api/environments", json={"actor_id": admin_id, "name": name}).json()["id"]
    r = client.post(f"/api/environments/{eid}/members",
                    json={"actor_id": admin_id, "user_id": manager_id, "role": "manager"})
    assert r.status_code == 200, r.text
    if member_id is not None:
        r = client.post(f"/api/environments/{eid}/members",
                        json={"actor_id": admin_id, "user_id": member_id, "role": "member"})
        assert r.status_code == 200, r.text
    return eid


def _mk(client, actor, eid, name, parent_id=None):
    body = {"actor_id": actor, "environment_id": eid, "name": name}
    if parent_id is not None:
        body["parent_id"] = parent_id
    r = client.post("/api/folders", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _folders_by_id(client, uid):
    r = client.get(f"/api/folders?user_id={uid}")
    assert r.status_code == 200, r.text
    return {f["id"]: f for f in r.json()["folders"]}


def _board(client, uid, board_id):
    return next(b for b in client.get(f"/api/boards?user_id={uid}").json() if b["id"] == board_id)


def _drop_env(client, admin_id, eid, boards=()):
    for bid in boards:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")
    client.delete(f"/api/environments/{eid}?actor_id={admin_id}")


# ── creating ────────────────────────────────────────────────────────────────

def test_a_folder_made_inside_another_says_so_in_every_response(client, admin_id, guinea_id):
    eid = _env(client, admin_id, guinea_id)
    try:
        top = _mk(client, guinea_id, eid, "עליונה")
        assert top["parent_id"] is None, "a folder made without a parent is at the top level"
        child = _mk(client, guinea_id, eid, "ילדה", parent_id=top["id"])
        assert child["parent_id"] == top["id"]
        assert child["environment_id"] == eid

        listed = _folders_by_id(client, guinea_id)
        assert listed[top["id"]]["parent_id"] is None
        assert listed[child["id"]]["parent_id"] == top["id"]

        renamed = client.patch(f"/api/folders/{child['id']}",
                               json={"actor_id": guinea_id, "name": "שם חדש"})
        assert renamed.status_code == 200, renamed.text
        assert "parent_id" in renamed.json()
    finally:
        _drop_env(client, admin_id, eid)


def test_folders_nest_three_deep_and_a_fourth_level_is_refused(client, admin_id, guinea_id):
    eid = _env(client, admin_id, guinea_id)
    try:
        d1 = _mk(client, guinea_id, eid, "רמה 1")
        d2 = _mk(client, guinea_id, eid, "רמה 2", parent_id=d1["id"])
        d3 = _mk(client, guinea_id, eid, "רמה 3", parent_id=d2["id"])
        assert d3["parent_id"] == d2["id"]

        r = client.post("/api/folders", json={"actor_id": guinea_id, "environment_id": eid,
                                              "name": "רמה 4", "parent_id": d3["id"]})
        assert r.status_code == 400, r.text
        assert not any(f["name"] == "רמה 4" for f in _folders_by_id(client, guinea_id).values()), \
            "a refused folder is not created anyway"
    finally:
        _drop_env(client, admin_id, eid)


def test_a_folder_under_a_parent_that_does_not_exist_is_404(client, admin_id, guinea_id):
    eid = _env(client, admin_id, guinea_id)
    try:
        r = client.post("/api/folders", json={"actor_id": guinea_id, "environment_id": eid,
                                              "name": "יתומה", "parent_id": 99999999})
        assert r.status_code == 404, r.text
    finally:
        _drop_env(client, admin_id, eid)


def test_a_folder_cannot_be_made_under_a_folder_of_another_environment(client, admin_id, guinea_id):
    eid = _env(client, admin_id, guinea_id, name="סביבה א")
    other = _env(client, admin_id, guinea_id, name="סביבה ב")
    try:
        foreign = _mk(client, guinea_id, other, "בסביבה אחרת")
        r = client.post("/api/folders", json={"actor_id": guinea_id, "environment_id": eid,
                                              "name": "חוצת סביבות", "parent_id": foreign["id"]})
        assert r.status_code == 400, r.text
    finally:
        _drop_env(client, admin_id, eid)
        _drop_env(client, admin_id, other)


@pytest.mark.parametrize("bad", ["1", "abc", True, 1.5, [1], {"id": 1}])
def test_a_parent_id_that_is_not_an_integer_is_a_bad_argument(client, admin_id, guinea_id, bad):
    eid = _env(client, admin_id, guinea_id)
    try:
        # a real folder exists, so a "1" mistaken for an id could find one
        _mk(client, guinea_id, eid, "עליונה")
        r = client.post("/api/folders", json={"actor_id": guinea_id, "environment_id": eid,
                                              "name": "x", "parent_id": bad})
        assert r.status_code == 400, f"create with parent_id={bad!r}: {r.status_code} {r.text}"
        child = _mk(client, guinea_id, eid, "ילדה")
        r = client.patch(f"/api/folders/{child['id']}", json={"actor_id": guinea_id, "parent_id": bad})
        assert r.status_code == 400, f"move with parent_id={bad!r}: {r.status_code} {r.text}"
        assert _folders_by_id(client, guinea_id)[child["id"]]["parent_id"] is None
    finally:
        _drop_env(client, admin_id, eid)


def test_positions_count_within_each_group_of_siblings(client, admin_id, guinea_id):
    eid = _env(client, admin_id, guinea_id)
    try:
        # Top-level positions are asserted relative to each other: a new
        # environment is not guaranteed an empty top level (see
        # test_deleting_an_environment_leaves_no_folders_behind). A new parent
        # is guaranteed no children, so the child positions are absolute.
        a = _mk(client, guinea_id, eid, "א")
        b = _mk(client, guinea_id, eid, "ב")
        assert b["position"] == a["position"] + 1
        a1 = _mk(client, guinea_id, eid, "א1", parent_id=a["id"])
        a2 = _mk(client, guinea_id, eid, "א2", parent_id=a["id"])
        b1 = _mk(client, guinea_id, eid, "ב1", parent_id=b["id"])
        assert (a1["position"], a2["position"]) == (0, 1), \
            "the first child of a folder is first among its siblings, not after the top level"
        assert b1["position"] == 0
        c = _mk(client, guinea_id, eid, "ג")
        assert c["position"] == b["position"] + 1, \
            "children do not take positions in the top-level group"
    finally:
        _drop_env(client, admin_id, eid)


def test_a_plain_member_cannot_make_a_subfolder(client, admin_id, guinea_id, member_id):
    eid = _env(client, admin_id, guinea_id, member_id=member_id)
    try:
        top = _mk(client, guinea_id, eid, "של המנהלת")
        r = client.post("/api/folders", json={"actor_id": member_id, "environment_id": eid,
                                              "name": "אסורה", "parent_id": top["id"]})
        assert r.status_code == 403, r.text
        r = client.patch(f"/api/folders/{top['id']}", json={"actor_id": member_id, "parent_id": None})
        assert r.status_code == 403, r.text
        assert not any(f["name"] == "אסורה" for f in _folders_by_id(client, guinea_id).values())
    finally:
        _drop_env(client, admin_id, eid)


# ── moving ──────────────────────────────────────────────────────────────────

def test_a_folder_moves_under_another_and_back_to_the_top_level(client, admin_id, guinea_id):
    eid = _env(client, admin_id, guinea_id)
    try:
        a = _mk(client, guinea_id, eid, "א")
        b = _mk(client, guinea_id, eid, "ב")
        _mk(client, guinea_id, eid, "ב-ילדה קיימת", parent_id=b["id"])
        # Give the folder a position far from where it is going, so a move
        # that counts the folder's own old position among its new siblings
        # shows (it lands at 51, not 1) — on a clean DB א sits at 0 and the
        # mistake would hide behind max(0, 0) + 1.
        r = client.post(f"/api/environments/{eid}/reorder", json={
            "actor_id": guinea_id, "folders": [{"id": a["id"], "position": 50}]})
        assert r.status_code == 200, r.text

        r = client.patch(f"/api/folders/{a['id']}", json={"actor_id": guinea_id, "parent_id": b["id"]})
        assert r.status_code == 200, r.text
        assert r.json()["parent_id"] == b["id"]
        assert r.json()["position"] == 1, "a moved folder lands last among its new siblings"

        r = client.patch(f"/api/folders/{a['id']}", json={"actor_id": guinea_id, "parent_id": None})
        assert r.status_code == 200, r.text
        assert r.json()["parent_id"] is None, "an explicit null moves it to the top level"
        top_positions = [f["position"] for f in _folders_by_id(client, guinea_id).values()
                         if f["environment_id"] == eid and f["parent_id"] is None and f["id"] != a["id"]]
        assert r.json()["position"] > max(top_positions), "and it lands last there too"
    finally:
        _drop_env(client, admin_id, eid)


def test_renaming_a_nested_folder_leaves_it_where_it_is(client, admin_id, guinea_id):
    eid = _env(client, admin_id, guinea_id)
    try:
        top = _mk(client, guinea_id, eid, "עליונה")
        child = _mk(client, guinea_id, eid, "ילדה", parent_id=top["id"])
        r = client.patch(f"/api/folders/{child['id']}", json={"actor_id": guinea_id, "name": "שם אחר"})
        assert r.status_code == 200, r.text
        assert r.json()["name"] == "שם אחר"
        assert r.json()["parent_id"] == top["id"], "a rename is not a move to the top level"
        assert r.json()["position"] == child["position"]
        assert _folders_by_id(client, guinea_id)[child["id"]]["parent_id"] == top["id"]
    finally:
        _drop_env(client, admin_id, eid)


def test_a_folder_cannot_move_into_itself_or_its_own_subtree(client, admin_id, guinea_id):
    eid = _env(client, admin_id, guinea_id)
    try:
        a = _mk(client, guinea_id, eid, "א")
        b = _mk(client, guinea_id, eid, "ב", parent_id=a["id"])
        c = _mk(client, guinea_id, eid, "ג", parent_id=b["id"])
        for target in (a["id"], b["id"], c["id"]):
            r = client.patch(f"/api/folders/{a['id']}", json={"actor_id": guinea_id, "parent_id": target})
            assert r.status_code == 400, f"move א under {target}: {r.status_code} {r.text}"
        r = client.patch(f"/api/folders/{b['id']}", json={"actor_id": guinea_id, "parent_id": c["id"]})
        assert r.status_code == 400, r.text
        tree = _folders_by_id(client, guinea_id)
        assert (tree[a["id"]]["parent_id"], tree[b["id"]]["parent_id"], tree[c["id"]]["parent_id"]) \
            == (None, a["id"], b["id"]), "a refused move leaves the tree as it was"
    finally:
        _drop_env(client, admin_id, eid)


def test_a_move_that_would_put_the_subtree_past_three_levels_is_refused(client, admin_id, guinea_id):
    eid = _env(client, admin_id, guinea_id)
    try:
        # x → x1 is two levels; under y (depth 1) it would reach depth 3 — fine.
        # under y1 (depth 2) x1 would sit at depth 4 — refused.
        x = _mk(client, guinea_id, eid, "x")
        _mk(client, guinea_id, eid, "x1", parent_id=x["id"])
        y = _mk(client, guinea_id, eid, "y")
        y1 = _mk(client, guinea_id, eid, "y1", parent_id=y["id"])

        r = client.patch(f"/api/folders/{x['id']}", json={"actor_id": guinea_id, "parent_id": y1["id"]})
        assert r.status_code == 400, r.text
        assert _folders_by_id(client, guinea_id)[x["id"]]["parent_id"] is None

        r = client.patch(f"/api/folders/{x['id']}", json={"actor_id": guinea_id, "parent_id": y["id"]})
        assert r.status_code == 200, r.text
        assert r.json()["parent_id"] == y["id"]
    finally:
        _drop_env(client, admin_id, eid)


def test_a_move_under_an_unknown_or_foreign_parent_is_refused(client, admin_id, guinea_id):
    eid = _env(client, admin_id, guinea_id, name="סביבה א")
    other = _env(client, admin_id, guinea_id, name="סביבה ב")
    try:
        f = _mk(client, guinea_id, eid, "נודדת")
        foreign = _mk(client, guinea_id, other, "זרה")
        r = client.patch(f"/api/folders/{f['id']}", json={"actor_id": guinea_id, "parent_id": 99999999})
        assert r.status_code == 404, r.text
        r = client.patch(f"/api/folders/{f['id']}", json={"actor_id": guinea_id, "parent_id": foreign["id"]})
        assert r.status_code == 400, r.text
        assert _folders_by_id(client, guinea_id)[f["id"]]["parent_id"] is None
    finally:
        _drop_env(client, admin_id, eid)
        _drop_env(client, admin_id, other)


# ── deleting ────────────────────────────────────────────────────────────────

def test_deleting_a_folder_hands_its_boards_and_subfolders_to_its_parent(client, admin_id, guinea_id):
    eid = _env(client, admin_id, guinea_id)
    boards = []
    try:
        top = _mk(client, guinea_id, eid, "סבתא")
        mid = _mk(client, guinea_id, eid, "אמא", parent_id=top["id"])
        leaf = _mk(client, guinea_id, eid, "נכדה", parent_id=mid["id"])
        bid = client.post("/api/boards", json={"name": "לוח באמצע", "user_id": admin_id,
                                               "environment_id": eid, "folder_id": mid["id"]}).json()["id"]
        boards.append(bid)
        assert _board(client, admin_id, bid)["folder_id"] == mid["id"]

        r = client.delete(f"/api/folders/{mid['id']}?actor_id={guinea_id}")
        assert r.status_code == 200, r.text

        tree = _folders_by_id(client, guinea_id)
        assert mid["id"] not in tree
        assert tree[leaf["id"]]["parent_id"] == top["id"], "the subfolder moved up, not away"
        assert _board(client, admin_id, bid)["folder_id"] == top["id"], \
            "the board moved to the grandparent, not to the root and not to the bin"

        # and a top-level folder's children land at the top level
        r = client.delete(f"/api/folders/{top['id']}?actor_id={guinea_id}")
        assert r.status_code == 200, r.text
        tree = _folders_by_id(client, guinea_id)
        assert tree[leaf["id"]]["parent_id"] is None
        assert _board(client, admin_id, bid)["folder_id"] is None
    finally:
        _drop_env(client, admin_id, eid, boards)


def test_deleting_an_environment_leaves_no_folders_behind(client, admin_id, guinea_id):
    """An environment's folders go with it. Left behind, they are listed by
    /api/folders under an environment that no longer exists — and SQLite hands
    the freed environment id to the next environment created, which then
    inherits the dead one's folder tree, names and all, for its own managers to
    see."""
    eid = _env(client, admin_id, guinea_id, name="סביבה שתימחק")
    top = _mk(client, guinea_id, eid, "תיקייה שתימחק")
    child = _mk(client, guinea_id, eid, "תת־תיקייה שתימחק", parent_id=top["id"])
    r = client.delete(f"/api/environments/{eid}?actor_id={admin_id}")
    assert r.status_code == 200, r.text
    left = {top["id"], child["id"]} & set(_folders_by_id(client, admin_id))
    assert not left, f"folders {sorted(left)} of deleted environment {eid} are still listed"


# ── who sees what ───────────────────────────────────────────────────────────

def test_a_member_sees_the_ancestors_of_a_folder_holding_her_board_but_not_its_empty_siblings(
        client, admin_id, guinea_id, member_id):
    eid = _env(client, admin_id, guinea_id, member_id=member_id)
    boards = []
    try:
        top = _mk(client, guinea_id, eid, "עליונה")
        mid = _mk(client, guinea_id, eid, "אמצעית", parent_id=top["id"])
        leaf = _mk(client, guinea_id, eid, "תחתונה", parent_id=mid["id"])
        sibling = _mk(client, guinea_id, eid, "אחות ריקה", parent_id=top["id"])
        other_sib = _mk(client, guinea_id, eid, "אחות עם לוח זר", parent_id=mid["id"])
        bid = client.post("/api/boards", json={"name": "הלוח שלה", "user_id": admin_id,
                                               "environment_id": eid, "folder_id": leaf["id"]}).json()["id"]
        boards.append(bid)
        foreign = client.post("/api/boards", json={"name": "לוח זר", "user_id": admin_id,
                                                   "environment_id": eid,
                                                   "folder_id": other_sib["id"]}).json()["id"]
        boards.append(foreign)

        assert not ({top["id"], mid["id"], leaf["id"]} & set(_folders_by_id(client, member_id))), \
            "before the invitation she sees none of the tree"

        r = client.post(f"/api/boards/{bid}/members",
                        json={"actor_id": admin_id, "user_id": member_id, "role": "editor"})
        assert r.status_code == 200, r.text

        seen = _folders_by_id(client, member_id)
        assert {top["id"], mid["id"], leaf["id"]} <= set(seen), \
            "the folder with her board, and every folder above it, so the tree can be drawn"
        assert seen[leaf["id"]]["parent_id"] == mid["id"]
        assert sibling["id"] not in seen, "an empty sibling subfolder stays hidden"
        assert other_sib["id"] not in seen, "a sibling holding only boards she cannot open stays hidden"

        # the manager arranges the tree, so all of it is there for her
        assert {top["id"], mid["id"], leaf["id"], sibling["id"], other_sib["id"]} \
            <= set(_folders_by_id(client, guinea_id))
    finally:
        _drop_env(client, admin_id, eid, boards)


# ── reorder ─────────────────────────────────────────────────────────────────

def test_reorder_sets_folder_positions_but_never_reparents_a_folder(client, admin_id, guinea_id):
    eid = _env(client, admin_id, guinea_id)
    try:
        top = _mk(client, guinea_id, eid, "עליונה")
        child = _mk(client, guinea_id, eid, "ילדה", parent_id=top["id"])
        loose = _mk(client, guinea_id, eid, "חופשית")
        r = client.post(f"/api/environments/{eid}/reorder", json={
            "actor_id": guinea_id,
            "folders": [
                {"id": child["id"], "position": 7, "parent_id": None},
                # the cycle the PATCH would refuse must not sneak in this way
                {"id": top["id"], "position": 3, "parent_id": child["id"]},
                {"id": loose["id"], "position": 5, "parent_id": top["id"]},
            ],
        })
        assert r.status_code == 200, r.text
        tree = _folders_by_id(client, guinea_id)
        assert tree[child["id"]]["position"] == 7
        assert tree[top["id"]]["position"] == 3
        assert tree[loose["id"]]["position"] == 5
        assert tree[child["id"]]["parent_id"] == top["id"]
        assert tree[top["id"]]["parent_id"] is None
        assert tree[loose["id"]]["parent_id"] is None
    finally:
        _drop_env(client, admin_id, eid)


def test_reorder_puts_a_board_into_a_nested_folder(client, admin_id, guinea_id):
    eid = _env(client, admin_id, guinea_id)
    boards = []
    try:
        top = _mk(client, guinea_id, eid, "עליונה")
        deep = _mk(client, guinea_id, eid, "עמוקה", parent_id=
                   _mk(client, guinea_id, eid, "אמצעית", parent_id=top["id"])["id"])
        bid = client.post("/api/boards", json={"name": "לוח נודד", "user_id": admin_id,
                                               "environment_id": eid}).json()["id"]
        boards.append(bid)
        r = client.post(f"/api/environments/{eid}/reorder", json={
            "actor_id": guinea_id,
            "boards": [{"id": bid, "folder_id": deep["id"], "position": 0}],
        })
        assert r.status_code == 200, r.text
        b = _board(client, admin_id, bid)
        assert b["folder_id"] == deep["id"] and b["position"] == 0
    finally:
        _drop_env(client, admin_id, eid, boards)
