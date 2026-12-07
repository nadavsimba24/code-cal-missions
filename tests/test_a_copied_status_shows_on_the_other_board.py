"""A status copied to another board is stored as that board's option, and shows.

Reported 2026-12-07 on «B2 מחשוב - נהלים בהכנה» → «B3 מחשוב - מעקב
התקשרויות»: the run said «הצליחה», text, numbers and dates arrived, and every
status column of the new item read "טרם הוגדר". The data held all of them —
as the bare word ("פרק א"), while the grid draws only the whole option
{id, label, color}. Two halves are pinned: the copy now writes the target's own
option, and the grid draws a cell that already holds the bare word (the items
made before this fix).
"""
import pathlib
import shutil
import subprocess

import pytest
from sqlalchemy.orm import Session

import main as cityos_main
from models import Task

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "status_cell_bare_word.mjs"


def _cols(client, bid):
    return client.get(f"/api/boards/{bid}").json()["columns"]


def test_a_mapped_status_lands_as_the_target_boards_own_option(client, admin_id):
    a = client.post("/api/boards", json={"name": "מקור פרק", "user_id": admin_id}).json()["id"]
    b = client.post("/api/boards", json={"name": "יעד פרק", "user_id": admin_id}).json()["id"]
    client.patch(f"/api/boards/{a}", json={"actor_id": admin_id, "columns": _cols(client, a) + [
        {"id": "c_src", "type": "status", "title": "פרק",
         "options": [{"id": "o_s1", "label": "פרק א", "color": "#216edf"}]},
        {"type": "connect", "title": "קישור",
         "connect": {"board_ids": [b], "multiple": True, "two_way": True}}]})
    client.patch(f"/api/boards/{b}", json={"actor_id": admin_id, "columns": _cols(client, b) + [
        {"id": "c_dst", "type": "status", "title": "פרק",
         "options": [{"id": "o_d9", "label": "פרק ג", "color": "#4eccc6"},
                     {"id": "o_d1", "label": "פרק א", "color": "#579bfc"}]}]})
    link = next(x for x in _cols(client, a) if x["type"] == "connect")
    grp = client.get(f"/api/boards/{b}").json()["groups"][0]["id"]
    r = client.post(f"/api/boards/{a}/automations",
                    json={"actor_id": admin_id, "recipe_id": "status_create_mapped_and_link",
                          "config": {"t_status": "done", "a_connect": link["id"], "a_board": b,
                                     "a_target_group": grp, "a_text": "נוצר פרק",
                                     "a_map": [{"from": "c_src", "to": "c_dst"}]}})
    assert r.status_code == 200, r.text
    tid = client.post("/api/tasks", json={"board_id": a, "title": "מקור",
                                          "user_id": admin_id}).json()["id"]
    # the shape the grid writes when somebody picks a status by hand
    client.patch(f"/api/tasks/{tid}", json={"custom_fields": {"c_src": {
        "id": "o_s1", "label": "פרק א", "color": "#216edf"}}, "user_id": admin_id})
    client.patch(f"/api/tasks/{tid}", json={"status": "done", "user_id": admin_id})
    with Session(cityos_main.engine) as db:
        made = db.query(Task).filter(Task.board_id == b, Task.title == "נוצר פרק").all()
        assert len(made) == 1, "the rule did not make exactly one item"
        got = (made[0].custom_fields or {}).get("c_dst")
    assert got == {"id": "o_d1", "label": "פרק א", "color": "#579bfc"}, got


def test_the_grid_draws_a_status_cell_that_holds_the_bare_word():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
