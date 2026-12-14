"""Hovering a message's thumbs-up says who liked it, by name and photo.

The count alone told the reader that somebody agreed and left them to guess
who. The thread now carries `like_users` beside `likes`: one entry per person,
with the name and avatar the popup draws, in the order the likes were given,
and it follows an unlike away instead of keeping a stale name.
"""


def test_a_liked_message_names_who_liked_it_with_their_photo(client, admin_id, guinea_id):
    bid = client.post("/api/boards", json={"name": "לוח לייקים", "user_id": admin_id}).json()["id"]
    try:
        client.post(f"/api/boards/{bid}/members",
                    json={"actor_id": admin_id, "user_id": guinea_id, "role": "editor"})
        tid = client.post("/api/tasks", json={"board_id": bid, "title": "פריט",
                                              "user_id": admin_id}).json()["id"]
        cid = client.post(f"/api/tasks/{tid}/comments",
                          json={"actor_id": admin_id, "content": "הערה"}).json()["id"]

        def thread_entry():
            r = client.get(f"/api/tasks/{tid}/comments", headers={"X-CityOS-User": str(admin_id)})
            assert r.status_code == 200, r.text
            body = r.json()
            items = body if isinstance(body, list) else body.get("comments", body)
            return next(c for c in items if c["id"] == cid)

        assert thread_entry()["like_users"] == []

        assert client.post(f"/api/comments/{cid}/like", json={"actor_id": guinea_id}).status_code == 200
        assert client.post(f"/api/comments/{cid}/like", json={"actor_id": admin_id}).status_code == 200

        c = thread_entry()
        ids = [u["id"] for u in c["like_users"]]
        assert ids == [guinea_id, admin_id], c["like_users"]   # first to like, first listed
        for u in c["like_users"]:
            assert u["name"]                 # the popup's label
            assert "avatar_url" in u          # the popup's photo (None draws initials)

        # an unlike takes the name off the list, not just the count down
        client.post(f"/api/comments/{cid}/like", json={"actor_id": guinea_id})
        assert [u["id"] for u in thread_entry()["like_users"]] == [admin_id]
    finally:
        client.delete(f"/api/boards/{bid}", headers={"X-CityOS-User": str(admin_id)})
