"""«כאשר מגיע תאריך X, העבר את הפריט לקבוצה Y» can be built from scratch.

A board that sorts its work by stage in groups moves an item on the day — and
after picking «כאשר מגיע תאריך היעד» the builder offered notifications, a
status and a priority, but nothing that moves the item. The pair is now a
recipe (due_move_group), so the builder offers it; X may be any date column
of the board (t_date_col), and the sweep moves the item when its day comes.
"""
from datetime import timedelta

from sqlalchemy.orm import Session

import automations as recipes
import main as cityos_main
from models import Automation, Board, Group, Task


def _drop(bid):
    with Session(cityos_main.engine) as db:
        db.query(Automation).filter(Automation.board_id == bid).delete()
        db.query(Task).filter(Task.board_id == bid).delete()
        db.query(Group).filter(Group.board_id == bid).delete()
        db.query(Board).filter(Board.id == bid).delete()
        db.commit()


def test_the_builder_offers_move_to_group_after_the_date_trigger():
    row = next(x for x in recipes.blueprint() if x["trigger"] == "due_date_arrives")
    acts = {a["action"]: a["recipe_id"] for a in row["actions"]}
    assert acts.get("move_to_group") == "due_move_group", acts


def test_the_item_moves_to_the_group_when_its_date_column_arrives(client, admin_id):
    bid = client.post("/api/boards", json={"name": "העברה בתאריך", "user_id": admin_id}).json()["id"]
    try:
        cols = client.get(f"/api/boards/{bid}").json()["columns"]
        client.patch(f"/api/boards/{bid}", json={"actor_id": admin_id, "columns": cols + [
            {"id": "col_when", "type": "date", "title": "מועד העברה"}]})
        groups = client.get(f"/api/boards/{bid}").json()["groups"]
        assert len(groups) >= 2, groups
        start, dest = groups[0]["id"], groups[1]["id"]
        r = client.post(f"/api/boards/{bid}/automations",
                        json={"actor_id": admin_id, "recipe_id": "due_move_group",
                              "config": {"a_group": dest, "t_date_col": "col_when"}})
        assert r.status_code == 200, r.text
        assert "העבר את הפריט לקבוצה" in r.json().get("sentence", ""), r.json()
        with Session(cityos_main.engine) as db:   # a date rule acts on moments after it was on
            db.query(Automation).filter(Automation.id == r.json()["id"]).update(
                {Automation.activated_at: cityos_main._now_naive() - timedelta(days=60)})
            db.commit()
        past = (cityos_main._now_naive() - timedelta(days=2)).date().isoformat()
        future = (cityos_main._now_naive() + timedelta(days=30)).date().isoformat()
        mk = lambda title, day: client.post("/api/tasks", json={
            "board_id": bid, "title": title, "user_id": admin_id, "group_id": start,
            "custom_fields": {"col_when": day}}).json()["id"]
        due, not_yet = mk("הגיע מועדו", past), mk("עוד לא", future)
        client.get(f"/api/boards/{bid}?user_id={admin_id}")   # the sweep runs on read
        with Session(cityos_main.engine) as db:
            assert db.get(Task, due).group_id == dest, "the item whose day came did not move"
            assert db.get(Task, not_yet).group_id == start, "an item whose day has not come moved"
    finally:
        _drop(bid)
