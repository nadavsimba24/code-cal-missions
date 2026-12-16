"""The edit that set a rule off says so in its own answer.

"כאשר «סטטוס הבהרות» משתנה ל«סיום סבב 1 - מלב», העבר את הפריט לקבוצה «סבב
למלב»": the rule ran, the item was filed, and the person who changed the
status went on seeing it in the old group until F5. The grid applies the
PATCH answer to the row instead of reading it again, and for a board-defined
status column it never read the answer's group at all; everything else was
left to the live stream's automation.ran, which on a paged board refetches the
board and not the rows on screen.

So the answer counts the rules this write set running (`automations_ran`),
and the client reads the row again whenever that is not zero. Pinned here:
the count is there and right for both kinds of status, zero when nothing
fired, and the group in the same answer is already the one the rule chose.
"""
from conftest import ADMIN_ID


def _board(client):
    bid = client.post("/api/boards", json={"name": "תשובה עם אוטומציה",
                                           "user_id": ADMIN_ID}).json()["id"]
    b = client.get(f"/api/boards/{bid}?user_id={ADMIN_ID}").json()
    return bid, [g["id"] for g in b["groups"]]


def _item(client, bid, gid):
    return client.post("/api/tasks", json={"board_id": bid, "title": "פריט",
                                           "group_id": gid,
                                           "user_id": ADMIN_ID}).json()["id"]


def _rule(client, bid, config):
    r = client.post(f"/api/boards/{bid}/automations?user_id={ADMIN_ID}",
                    json={"recipe_id": "status_move_group", "config": config,
                          "is_active": True})
    assert r.status_code in (200, 201), r.text


def test_a_builtin_status_that_files_the_item_says_a_rule_ran(client):
    bid, groups = _board(client)
    _rule(client, bid, {"t_status": "done", "a_group": groups[-1]})
    tid = _item(client, bid, groups[0])
    r = client.patch(f"/api/tasks/{tid}", json={"user_id": ADMIN_ID, "status": "done"})
    assert r.status_code == 200, r.text
    assert r.json()["automations_ran"] == 1
    assert r.json()["group_id"] == groups[-1]


def test_a_status_column_that_files_the_item_says_a_rule_ran(client):
    """The case from the report — a status column of the board's own, not the
    built-in one, which is the write path that ignored the group."""
    bid, groups = _board(client)
    cols = client.patch(f"/api/boards/{bid}", json={
        "user_id": ADMIN_ID,
        "columns": [{"type": "status", "title": "סטטוס הבהרות",
                     "options": [{"label": "פתוח", "color": "#c4c4c4"},
                                 {"label": "סיום סבב 1", "color": "#00c875"}]}]}).json()["columns"]
    col = cols[0]
    opt = next(o for o in col["options"] if o["label"] == "סיום סבב 1")
    _rule(client, bid, {"t_status": opt["id"], "t_status_col": col["id"],
                        "a_group": groups[-1]})
    tid = _item(client, bid, groups[0])
    r = client.patch(f"/api/tasks/{tid}?user_id={ADMIN_ID}", json={"custom_fields": {
        col["id"]: {"id": opt["id"], "label": opt["label"], "color": opt["color"]}}})
    assert r.status_code == 200, r.text
    assert r.json()["automations_ran"] == 1
    assert r.json()["group_id"] == groups[-1]


def test_an_edit_no_rule_hears_says_none_ran(client):
    """Zero is what keeps an ordinary edit from costing a second request."""
    bid, groups = _board(client)
    _rule(client, bid, {"t_status": "done", "a_group": groups[-1]})
    tid = _item(client, bid, groups[0])
    r = client.patch(f"/api/tasks/{tid}", json={"user_id": ADMIN_ID,
                                                "status": "in_progress"})
    assert r.status_code == 200, r.text
    assert r.json()["automations_ran"] == 0
    assert r.json()["group_id"] == groups[0]
