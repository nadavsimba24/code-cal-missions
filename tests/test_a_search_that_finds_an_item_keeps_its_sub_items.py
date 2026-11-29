"""A search that finds an item by its own words shows it with its sub-items.

On a board past the client threshold the search is answered by
/items/query, whose hierarchy rule is "a matching parent shows only the
sub-items that match". Applied to the words in the search box, that rule
answered "הסבות" with the item "הסבות ניסיון…" and none of its four
sub-items, which read as the sub-items being gone. That is how it was reported
on board 204. The browser under the threshold already answers the other way
(searchedSubs): a parent found by its own title opens on all of its
sub-items, and narrows to the ones the search names only when some do.

So the search no longer cuts the sub-items of a parent it found by itself,
but everything else still does. A view's conditions still hide a sub-item
that does not answer them (the "שלי" view must not start showing other
people's sub-items because a word was typed), and a search that names a
sub-item still narrows the panel to it.
"""


def _setup(client, admin_id):
    bid = client.post("/api/boards", json={"name": "לוח חיפוש ותתי-פריטים",
                                           "user_id": admin_id}).json()["id"]
    p = client.post("/api/tasks", json={"board_id": bid, "title": "הסבות ניסיון",
                                        "user_id": admin_id}).json()["id"]
    client.post(f"/api/tasks/{p}/assignees", json={"user_id": admin_id})
    client.post("/api/tasks", json={"board_id": bid, "title": "מעקב חוזים",
                                    "parent_id": p, "user_id": admin_id})
    mine = client.post("/api/tasks", json={"board_id": bid, "title": "פורטפוליו",
                                           "parent_id": p, "user_id": admin_id}).json()["id"]
    client.post(f"/api/tasks/{mine}/assignees", json={"user_id": admin_id})
    return bid


def _ask(client, bid, body):
    r = client.post(f"/api/boards/{bid}/items/query", json=body)
    assert r.status_code == 200, r.text
    return {t["title"]: [s["title"] for s in t.get("subtasks", [])] for t in r.json()["items"]}


def _mine(admin_id):
    return {"operator": "and", "rules": [
        {"field": "assignees", "operator": "has", "value": admin_id},
        {"field": "status", "operator": "ne", "value": "review"},
        {"field": "status", "operator": "ne", "value": "done"}]}


def test_an_item_found_by_its_own_name_comes_with_its_sub_items(client, admin_id):
    bid = _setup(client, admin_id)
    try:
        assert _ask(client, bid, {"q": "הסבות"}) == {"הסבות ניסיון": ["מעקב חוזים", "פורטפוליו"]}
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def test_a_search_naming_a_sub_item_still_narrows_to_it(client, admin_id):
    bid = _setup(client, admin_id)
    try:
        assert _ask(client, bid, {"q": "חוזים"}) == {"הסבות ניסיון": ["מעקב חוזים"]}
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def test_inside_a_view_the_view_still_decides_which_sub_items_show(client, admin_id):
    bid = _setup(client, admin_id)
    try:
        # the item is found by its name; of its sub-items, only the one the
        # "mine" view admits comes with it, search or no search
        assert _ask(client, bid, {"filter": _mine(admin_id)}) == {"הסבות ניסיון": ["פורטפוליו"]}
        assert _ask(client, bid, {"filter": _mine(admin_id), "q": "הסבות"}) == \
            {"הסבות ניסיון": ["פורטפוליו"]}
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")
