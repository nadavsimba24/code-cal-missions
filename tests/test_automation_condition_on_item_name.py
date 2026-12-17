"""תנאי על שם הפריט — "ורק אם בשם הפריט מופיע «…»".

The request, word for word: a rule written from scratch, "כשנוצר פריט, ורק אם
בשם הפריט מופיע טקסט מסוים, שנה את הסטטוס". There was no way to write it. A
condition names one of the board's columns, and the item's name is not one —
it lives on the item itself — so the builder did not offer it, and a rule that
named it anyway was held as "the column was deleted" and never fired.

The name is asked as text, with the questions a text column takes (מכיל, אינו
מכיל, שווה, ריק), under the field id the board filter already reads it by:
"title". What this pins:
  · "contains" fires on an item whose name holds the words, and not on one
    that does not — the example as asked;
  · "does not contain" and "equals" read the way they read on a text column;
  · the rule is not reported as standing on a deleted column;
  · the sentence names the column the way the board does — "שם הלקוח" where
    the board renamed its item column — and not as the id "title";
  · "title" stays a condition-only column: it is not added to the board's
    columns, where actions and imports would find it.
"""
from sqlalchemy.orm import Session

import main as cityos_main
from models import Board, Task


def _board(client, admin_id, name="לוח תנאי שם פריט"):
    return client.post("/api/boards", json={"name": name, "user_id": admin_id}).json()["id"]


def _status_keys(bid):
    with Session(cityos_main.engine) as db:
        b = db.query(Board).filter(Board.id == bid).first()
        return [s["key"] for s in cityos_main._board_statuses(b)]


def _rule(client, bid, admin_id, op, value, status):
    cond = {"col": "title", "type": "text", "op": op}
    if value is not None:
        cond["value"] = value
    return client.post(f"/api/boards/{bid}/automations?user_id={admin_id}",
                       json={"recipe_id": "created_set_status",
                             "config": {"a_status": status,
                                        "conditions": [{"kind": "column_is",
                                                        "value": cond}]}})


def _status_of_new(client, bid, admin_id, title):
    tid = client.post("/api/tasks", json={"board_id": bid, "title": title,
                                          "user_id": admin_id}).json()["id"]
    with Session(cityos_main.engine) as db:
        return cityos_main._task_status_key(db.query(Task).filter(Task.id == tid).first())


def _target_status(bid):
    """A status other than the one a new item starts in, so a fired rule shows."""
    keys = _status_keys(bid)
    return keys[-1]


def test_a_rule_fires_only_when_the_item_name_contains_the_words(client, admin_id):
    bid = _board(client, admin_id)
    target = _target_status(bid)
    r = _rule(client, bid, admin_id, "has", "בלה בלה", target)
    assert r.status_code == 200, r.text
    assert _status_of_new(client, bid, admin_id, "פנייה — בלה בלה בלה") == target
    assert _status_of_new(client, bid, admin_id, "פנייה רגילה") != target


def test_does_not_contain_and_equals_read_as_on_a_text_column(client, admin_id):
    bid = _board(client, admin_id, "לוח שם פריט אינו מכיל")
    target = _target_status(bid)
    assert _rule(client, bid, admin_id, "nhas", "טיוטה", target).status_code == 200
    assert _status_of_new(client, bid, admin_id, "חוזה סופי") == target
    assert _status_of_new(client, bid, admin_id, "חוזה טיוטה") != target

    bid2 = _board(client, admin_id, "לוח שם פריט שווה")
    target2 = _target_status(bid2)
    assert _rule(client, bid2, admin_id, "eq", "בדיקה", target2).status_code == 200
    assert _status_of_new(client, bid2, admin_id, "בדיקה") == target2
    assert _status_of_new(client, bid2, admin_id, "בדיקה נוספת") != target2


def test_the_rule_is_not_reported_as_standing_on_a_deleted_column(client, admin_id):
    bid = _board(client, admin_id, "לוח שם פריט חוסמים")
    aid = _rule(client, bid, admin_id, "has", "דחוף", _target_status(bid)).json()["id"]
    with Session(cityos_main.engine) as db:
        from models import Automation
        b = db.query(Board).filter(Board.id == bid).first()
        a = db.query(Automation).filter(Automation.id == aid).first()
        said = [x["text"] for x in cityos_main._automation_blockers(db, b, a)]
    assert not any("נמחקה" in t for t in said), said


def test_the_condition_names_the_item_column_the_way_the_board_does(client, admin_id):
    bid = _board(client, admin_id, "לוח שם פריט כותרת")
    with Session(cityos_main.engine) as db:
        b = db.query(Board).filter(Board.id == bid).first()
        before = dict(b.settings or {})
        b.settings = {**before, "col_labels": {**(before.get("col_labels") or {}),
                                               "item": "שם הלקוח"}}
        db.commit()
        shown = cityos_main._column_cond_shown(
            db, b, {"col": "title", "type": "text", "op": "has", "value": "x"})
        assert "שם הלקוח" in shown["column"], shown
        assert cityos_main._cond_col(db, bid, "title")["title"] == "שם הלקוח"
        # and only a condition resolves it: the board's own columns do not grow
        assert cityos_main._find_col(db, bid, "title") is None


def test_the_builder_offers_the_item_name_first_in_the_condition_picker():
    """The builder side: the name is in the condition's column list, marked to
    be offered by itself ahead of the column kinds, and a saved rule naming
    "title" reloads with the board's own name for it rather than the id."""
    import pathlib
    src = (pathlib.Path(__file__).resolve().parent.parent
           / "frontend" / "index.html").read_text(encoding="utf-8")
    cond_cols = src[src.index("  _condCols(){"):src.index("  _itemNameCol(){")]
    assert "this._itemNameCol()" in cond_cols, cond_cols
    name_col = src[src.index("  _itemNameCol(){"):]
    name_col = name_col[:name_col.index("\n  },")]
    assert "id:'title'" in name_col and "type:'text'" in name_col and "top:true" in name_col
    assert "labels.item" in name_col, name_col
    picker = src[src.index("  colPickOpen(anchor,cols,onPick,empty){"):]
    picker = picker[:picker.index("\n  },")]
    assert "c.top" in picker and "Automations.colPickTop(" in picker, picker
    assert "colPickTop(j){" in src
    loaded = src[src.index("  _condFrom(c){"):]
    assert "this._itemNameCol()" in loaded[:1200]


def test_a_column_compared_with_the_item_name_fires_when_they_agree(client, admin_id):
    """The other side of a comparison may be the item's name too — "רק אם
    «קוד» הוא הערך שבעמודה «שם הפריט»". It saved, read the name, and then lost
    it on the way into the comparison, so the rule held its fire every time
    while nothing reported it as broken."""
    bid = _board(client, admin_id, "לוח השוואה לשם פריט")
    r = client.patch(f"/api/boards/{bid}", json={"user_id": admin_id, "columns": [
        {"type": "text", "title": "קוד"}]})
    assert r.status_code == 200, r.text
    cid = r.json()["columns"][0]["id"]
    target = _target_status(bid)
    r = client.post(f"/api/boards/{bid}/automations?user_id={admin_id}",
                    json={"recipe_id": "created_set_status",
                          "config": {"a_status": target, "conditions": [
                              {"kind": "column_is",
                               "value": {"col": cid, "type": "text", "op": "eq",
                                         "value": {"col": "title", "type": "text"}}}]}})
    assert r.status_code == 200, r.text

    def made(title, code):
        tid = client.post("/api/tasks", json={"board_id": bid, "title": title,
                                              "user_id": admin_id,
                                              "custom_fields": {cid: code}}).json()["id"]
        with Session(cityos_main.engine) as db:
            return cityos_main._task_status_key(db.query(Task).filter(Task.id == tid).first())

    assert made("AB1", "AB1") == target
    assert made("AB1", "ZZ9") != target
