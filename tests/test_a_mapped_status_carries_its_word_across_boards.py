"""A status mapped from one board to another arrives as the word it shows.

Every board keeps its own status vocabulary: the built-in סטטוס is keyed
("done", "x_3f…"), a status column is keyed by option id ("o_6eb02711") and its
cells may hold the label, the id or the whole option. A mapping read the source
value raw and looked it up in the target's vocabulary, where none of those keys
exist even when the same word does. Into the target's built-in סטטוס or עדיפות
the miss was silent — the item was created, its text columns came across, and
every status was left empty (prod, «B3 מחשוב - מעקב התקשרויות», 2026-11-30).
Into a status column an option id was refused and took the new item with it.

The word is what two boards share, so the word is what is carried: the same
key still wins where both boards have it, then the same label.
"""
from sqlalchemy.orm import Session

import main as cityos_main
from models import Task

RECIPE = "status_create_in_group_and_link"
SRC_OPTS = [{"id": "o_src_done", "label": "בוצע", "color": "#00c875"},
            {"id": "o_src_stuck", "label": "תקוע", "color": "#e2445c"},
            {"id": "o_src_high", "label": "גבוהה", "color": "#fdab3d"}]


def _cols(client, bid):
    return client.get(f"/api/boards/{bid}").json()["columns"]


def _setup(client, admin_id, tag, mapping, dst_cols=()):
    a = client.post("/api/boards", json={"name": f"מקור סטטוס {tag}", "user_id": admin_id}).json()["id"]
    b = client.post("/api/boards", json={"name": f"יעד סטטוס {tag}", "user_id": admin_id}).json()["id"]
    client.patch(f"/api/boards/{a}", json={"actor_id": admin_id, "columns": _cols(client, a) + [
        {"id": "c_src", "type": "status", "title": "מצב", "options": SRC_OPTS},
        {"type": "connect", "title": "קישור",
         "connect": {"board_ids": [b], "multiple": True, "two_way": True}}]})
    if dst_cols:
        client.patch(f"/api/boards/{b}", json={"actor_id": admin_id,
                                               "columns": _cols(client, b) + list(dst_cols)})
    link = next(x for x in _cols(client, a) if x["type"] == "connect")
    grp = client.get(f"/api/boards/{b}").json()["groups"][0]["id"]
    r = client.post(f"/api/boards/{a}/automations",
                    json={"actor_id": admin_id, "recipe_id": RECIPE,
                          "config": {"t_status": "done", "a_connect": link["id"], "a_board": b,
                                     "a_target_group": grp, "a_text": f"נוצר {tag}",
                                     "a_map": mapping}})
    assert r.status_code == 200, r.text
    return a, b


def _fire(client, admin_id, a, cell):
    tid = client.post("/api/tasks", json={"board_id": a, "title": "מקור", "user_id": admin_id}).json()["id"]
    client.patch(f"/api/tasks/{tid}", json={"custom_fields": {"c_src": cell}, "user_id": admin_id})
    client.patch(f"/api/tasks/{tid}", json={"status": "done", "user_id": admin_id})


def _made(b, tag):
    with Session(cityos_main.engine) as db:
        made = db.query(Task).filter(Task.board_id == b, Task.title == f"נוצר {tag}").all()
        assert len(made) == 1, "the rule did not leave exactly one new item"
        return cityos_main._task_status_key(made[0]), cityos_main._task_priority_key(made[0]), \
            dict(made[0].custom_fields or {})


def test_a_status_column_lands_in_the_targets_own_status(client, admin_id):
    """The prod case: מצב → the target's built-in סטטוס, by its word."""
    for i, cell in enumerate(["תקוע", "o_src_stuck",
                              {"id": "o_src_stuck", "label": "תקוע", "color": "#e2445c"}]):
        tag = f"s{i}"
        a, b = _setup(client, admin_id, tag, [{"from": "c_src", "to": "status"}])
        _fire(client, admin_id, a, cell)
        status, _, _ = _made(b, tag)
        with Session(cityos_main.engine) as db:
            board = db.get(cityos_main.Board, b)
            assert cityos_main._status_label(board, None, status) == "תקוע", (cell, status)


def test_a_status_column_lands_in_the_targets_priority(client, admin_id):
    a, b = _setup(client, admin_id, "p", [{"from": "c_src", "to": "priority"}])
    _fire(client, admin_id, a, "גבוהה")
    _, prio, _ = _made(b, "p")
    with Session(cityos_main.engine) as db:
        board = db.get(cityos_main.Board, b)
        assert cityos_main._status_label(board, cityos_main.PRIORITY_AS_STATUS, prio) == "גבוהה"


def test_an_option_id_lands_in_a_status_column_by_its_word(client, admin_id):
    """An id from the source column is not in the target column's list — the
    word is, and the item is no longer taken back for it."""
    dst = {"id": "c_dst", "type": "status", "title": "מצב יעד",
           "options": [{"id": "o_dst_1", "label": "תקוע"}, {"id": "o_dst_2", "label": "בוצע"}]}
    a, b = _setup(client, admin_id, "id", [{"from": "c_src", "to": "c_dst"}], [dst])
    _fire(client, admin_id, a, "o_src_stuck")
    _, _, cf = _made(b, "id")
    got = cf.get("c_dst")
    assert (got.get("label") if isinstance(got, dict) else got) == "תקוע", got


def test_the_built_in_status_lands_in_a_status_column_by_its_word(client, admin_id):
    """The other direction: סטטוס «בוצע» (key "done") into a column that says בוצע."""
    dst = {"id": "c_dst2", "type": "status", "title": "מצב יעד",
           "options": [{"id": "o_d1", "label": "בוצע"}, {"id": "o_d2", "label": "תקוע"}]}
    a, b = _setup(client, admin_id, "bi", [{"from": "status", "to": "c_dst2"}], [dst])
    _fire(client, admin_id, a, "תקוע")
    _, _, cf = _made(b, "bi")
    got = cf.get("c_dst2")
    assert (got.get("label") if isinstance(got, dict) else got) == "בוצע", got
