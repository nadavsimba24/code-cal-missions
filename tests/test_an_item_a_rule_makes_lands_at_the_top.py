"""An item an automation makes lands at the TOP of its group.

The two ways a person adds an item each land it at a fixed place: the
"+ הוסף פריט" line at the foot of a group puts it last, and the "פריט חדש"
button at the top of the board puts it first in the first group. An item a
rule makes is the third way, and it first never said where — it took the
column default, 0, tied with the group's first row, and showed up second.

It was then filed last, like "+ הוסף פריט" (826624b). That was the wrong one
of the two: what a rule makes is news — the rule fired because something just
happened — and on a long group the bottom is where nobody sees it arrive. It
was asked for at the top of the target group, which is what this pins, for
each of the actions that make an item: create_item, duplicate_item, and
create_in_board on another board.

The other half of the old pin still holds and still matters: the group's
numbers keep matching the order on screen, so a person's next "+ הוסף פריט"
goes under every row, the rule's included, and a second rule-made item goes
above the first.
"""
from sqlalchemy.orm import Session

import main as cityos_main
from models import Task


def _order(bid, gid):
    with Session(cityos_main.engine) as db:
        rows = (db.query(Task).filter(Task.board_id == bid, Task.group_id == gid,
                                      Task.parent_id == None)          # noqa: E711
                .order_by(Task.position, Task.id).all())
        return [t.title for t in rows]


def _board(client, admin_id, name):
    bid = client.post("/api/boards", json={"name": name, "user_id": admin_id}).json()["id"]
    gid = client.post("/api/groups", json={"board_id": bid, "name": "יעד",
                                           "actor_id": admin_id}).json()["id"]
    for title in ("ראשון", "שני", "שלישי"):
        r = client.post("/api/tasks", json={"board_id": bid, "group_id": gid,
                                            "title": title, "user_id": admin_id})
        assert r.status_code == 200, r.text
    return bid, gid


def _rule(client, admin_id, bid, action):
    r = client.post(f"/api/boards/{bid}/automations?user_id={admin_id}",
                    json={"recipe_id": "status_set_priority",
                          "config": {"t_status": "done", "a_priority": "high",
                                     "actions": [action]}})
    assert r.status_code == 200, r.text


def _fire(client, admin_id, bid, title="מפעיל"):
    tid = client.post("/api/tasks", json={"board_id": bid, "title": title,
                                          "user_id": admin_id}).json()["id"]
    r = client.patch(f"/api/tasks/{tid}", json={"status": "done", "user_id": admin_id})
    assert r.status_code == 200, r.text
    return tid


def test_an_item_a_rule_makes_is_the_first_row_of_its_group(client, admin_id):
    bid, gid = _board(client, admin_id, "לוח פריט מכלל בראש")
    try:
        _rule(client, admin_id, bid, {"key": "create_item",
                                      "values": {"text": "מהכלל", "group": gid}})
        _fire(client, admin_id, bid)
        assert _order(bid, gid) == ["מהכלל", "ראשון", "שני", "שלישי"]

        # the group still counts properly afterwards: a person's next
        # "+ הוסף פריט" goes under every row, the rule's included…
        client.post("/api/tasks", json={"board_id": bid, "group_id": gid,
                                        "title": "רביעי", "user_id": admin_id})
        assert _order(bid, gid) == ["מהכלל", "ראשון", "שני", "שלישי", "רביעי"]

        # …and the next item the rule makes goes above the last one it made
        _fire(client, admin_id, bid, title="מפעיל שני")
        assert _order(bid, gid)[:2] == ["מהכלל", "מהכלל"]
        assert _order(bid, gid)[2:] == ["ראשון", "שני", "שלישי", "רביעי"]
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def test_a_duplicate_a_rule_makes_is_the_first_row_of_its_group(client, admin_id):
    bid, gid = _board(client, admin_id, "לוח שכפול מכלל בראש")
    try:
        _rule(client, admin_id, bid, {"key": "duplicate_item",
                                      "values": {"text": "עותק", "group": gid}})
        _fire(client, admin_id, bid)
        assert _order(bid, gid) == ["עותק", "ראשון", "שני", "שלישי"]
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def test_an_item_a_rule_makes_on_another_board_is_the_first_row_there(client, admin_id):
    src = client.post("/api/boards", json={"name": "לוח מקור לכלל",
                                           "user_id": admin_id}).json()["id"]
    bid, gid = _board(client, admin_id, "לוח יעד לכלל בראש")
    try:
        _rule(client, admin_id, src, {"key": "create_in_board",
                                      "values": {"board": bid, "target_group": gid,
                                                 "text": "מלוח אחר"}})
        _fire(client, admin_id, src)
        assert _order(bid, gid) == ["מלוח אחר", "ראשון", "שני", "שלישי"]
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")
        client.delete(f"/api/boards/{src}?user_id={admin_id}")
