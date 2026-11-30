"""A folder in the sidebar is shown only to somebody who may open a board in it.

A folder is a way of finding boards. To a member who was invited to none of the
boards inside it, it is a heading over nothing — clutter in the sidebar — and its
name alone can say more than they were invited to know. So /api/folders leaves
it out for them, by the same visibility rule /api/boards uses (invitation, or a
public board in an environment they belong to).

The environment's manager and the system admin still see every folder: arranging
boards into folders is their job, and an empty folder somebody just made has to
be there to drop a board into.
"""


def _folders(client, uid):
    r = client.get(f"/api/folders?user_id={uid}")
    assert r.status_code == 200, r.text
    return {f["id"] for f in r.json()["folders"]}


def test_a_member_sees_only_the_folders_that_hold_a_board_they_can_open(
        client, admin_id, guinea_id, member_id):
    env = client.post("/api/environments", json={"actor_id": admin_id, "name": "סביבת תיקיות נסתרות"}).json()
    eid = env["id"]
    boards = []
    try:
        client.post(f"/api/environments/{eid}/members",
                    json={"actor_id": admin_id, "user_id": guinea_id, "role": "manager"})
        client.post(f"/api/environments/{eid}/members",
                    json={"actor_id": admin_id, "user_id": member_id, "role": "member"})
        mk = lambda name: client.post("/api/folders", json={
            "actor_id": guinea_id, "environment_id": eid, "name": name}).json()["id"]
        f_mine, f_others, f_empty = mk("שלי"), mk("של אחרים"), mk("ריקה")

        def board(name, fid):
            bid = client.post("/api/boards", json={"name": name, "user_id": admin_id,
                                                   "environment_id": eid, "folder_id": fid}).json()["id"]
            boards.append(bid)
            return bid

        mine = board("לוח שהוזמנתי אליו", f_mine)
        others = board("לוח פרטי של אחרים", f_others)
        r = client.post(f"/api/boards/{mine}/members",
                        json={"actor_id": admin_id, "user_id": member_id, "role": "editor"})
        assert r.status_code == 200, r.text

        seen = _folders(client, member_id)
        assert f_mine in seen
        assert f_others not in seen, "a folder of boards she was not invited to is hidden"
        assert f_empty not in seen, "an empty folder is hidden from a plain member"

        # the manager arranges the environment, so every folder is there for her
        assert {f_mine, f_others, f_empty} <= _folders(client, guinea_id)
        assert {f_mine, f_others, f_empty} <= _folders(client, admin_id)

        # invited to a board in it, the folder appears
        r = client.post(f"/api/boards/{others}/members",
                        json={"actor_id": admin_id, "user_id": member_id, "role": "viewer"})
        assert r.status_code == 200, r.text
        assert f_others in _folders(client, member_id)
    finally:
        for bid in boards:
            client.delete(f"/api/boards/{bid}?user_id={admin_id}")
        client.delete(f"/api/environments/{eid}?actor_id={admin_id}")


def test_a_public_board_makes_its_folder_visible_to_the_environment(
        client, admin_id, member_id):
    env = client.post("/api/environments", json={"actor_id": admin_id, "name": "סביבת לוח ציבורי"}).json()
    eid = env["id"]
    bid = None
    try:
        client.post(f"/api/environments/{eid}/members",
                    json={"actor_id": admin_id, "user_id": member_id, "role": "member"})
        fid = client.post("/api/folders", json={"actor_id": admin_id, "environment_id": eid,
                                                "name": "ציבורית"}).json()["id"]
        bid = client.post("/api/boards", json={"name": "לוח לכולם", "user_id": admin_id,
                                               "environment_id": eid, "folder_id": fid}).json()["id"]
        assert fid not in _folders(client, member_id)
        r = client.patch(f"/api/boards/{bid}", json={"actor_id": admin_id, "visibility": "public"})
        assert r.status_code == 200, r.text
        assert fid in _folders(client, member_id)
    finally:
        if bid:
            client.delete(f"/api/boards/{bid}?user_id={admin_id}")
        client.delete(f"/api/environments/{eid}?actor_id={admin_id}")
