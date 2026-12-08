"""A mapping copies a connect column onto a connect column linking to the same board.

Asked 2026-12-08 for «B2 מחשוב - נהלים בהכנה» → «B3 מחשוב - מעקב
התקשרויות»: both boards have a «לקוחות» column linking to the board «לקוחות»,
and the item the rule creates on B3 arrived without its customer — a connect
column could not be mapped at all. Pinned here: the new item is linked to the
same customer items, through a one-way and through a two-way target column; a
pair of connect columns linking to DIFFERENT boards is refused when the rule
is saved, in words; and the capabilities answer says which board each connect
column links to, which is how the mapping dialog offers only the pairs that
can carry.
"""
from sqlalchemy.orm import Session

import main as cityos_main
from models import Task

RECIPE = "status_create_mapped_and_link"


def _cols(client, bid):
    return client.get(f"/api/boards/{bid}").json()["columns"]


def _board(client, admin_id, name):
    return client.post("/api/boards", json={"name": name, "user_id": admin_id}).json()["id"]


def _add_cols(client, admin_id, bid, extra):
    r = client.patch(f"/api/boards/{bid}", json={"actor_id": admin_id,
                                                 "columns": _cols(client, bid) + extra})
    assert r.status_code == 200, r.text
    return _cols(client, bid)


def _setup(client, admin_id, tag, two_way_target, other_target_board=False):
    cust = _board(client, admin_id, f"לקוחות {tag}")
    other = _board(client, admin_id, f"פרויקטים {tag}")
    src = _board(client, admin_id, f"מקור {tag}")
    dst = _board(client, admin_id, f"יעד {tag}")
    customers = [client.post("/api/tasks", json={"board_id": cust, "title": f"רשות {i} {tag}",
                                                 "user_id": admin_id}).json()["id"]
                 for i in range(2)]
    scols = _add_cols(client, admin_id, src, [
        {"id": "c_cust_src", "type": "connect", "title": "לקוחות",
         "connect": {"board_ids": [cust], "multiple": True, "two_way": False}},
        {"type": "connect", "title": "חיבור ליעד",
         "connect": {"board_ids": [dst], "multiple": True, "two_way": True}}])
    _add_cols(client, admin_id, dst, [
        {"id": "c_cust_dst", "type": "connect", "title": "לקוחות",
         "connect": {"board_ids": [other if other_target_board else cust],
                     "multiple": True, "two_way": two_way_target}}])
    link = next(c for c in scols if c["type"] == "connect" and c["title"] == "חיבור ליעד")
    grp = client.get(f"/api/boards/{dst}").json()["groups"][0]["id"]
    r = client.post(f"/api/boards/{src}/automations",
                    json={"actor_id": admin_id, "recipe_id": RECIPE,
                          "config": {"t_status": "done", "a_connect": link["id"], "a_board": dst,
                                     "a_target_group": grp, "a_text": f"נוצר {tag}",
                                     "a_map": [{"from": "c_cust_src", "to": "c_cust_dst"}]}})
    return src, dst, cust, customers, r


def _fire(client, admin_id, src, customers):
    tid = client.post("/api/tasks", json={"board_id": src, "title": "מקור",
                                          "user_id": admin_id}).json()["id"]
    r = client.patch(f"/api/tasks/{tid}", json={"custom_fields": {"c_cust_src": customers},
                                                "user_id": admin_id})
    assert r.status_code == 200, r.text
    client.patch(f"/api/tasks/{tid}", json={"status": "done", "user_id": admin_id})
    return tid


def _made(dst, tag):
    with Session(cityos_main.engine) as db:
        made = db.query(Task).filter(Task.board_id == dst, Task.title == f"נוצר {tag}").all()
        assert len(made) == 1, "the rule did not make exactly one item"
        return made[0].id


def test_the_new_item_is_linked_to_the_same_customers_through_a_one_way_column(client, admin_id):
    src, dst, _, customers, r = _setup(client, admin_id, "חד", two_way_target=False)
    assert r.status_code == 200, r.text
    _fire(client, admin_id, src, customers)
    mid = _made(dst, "חד")
    with Session(cityos_main.engine) as db:
        cell = (db.get(Task, mid).custom_fields or {}).get("c_cust_dst")
    assert sorted(cell or []) == sorted(customers), cell


def test_the_new_item_is_linked_to_the_same_customers_through_a_two_way_column(client, admin_id):
    src, dst, _, customers, r = _setup(client, admin_id, "דו", two_way_target=True)
    assert r.status_code == 200, r.text
    _fire(client, admin_id, src, customers)
    mid = _made(dst, "דו")
    with Session(cityos_main.engine) as db:
        got = cityos_main._linked_ids(db, mid, "c_cust_dst")
    assert sorted(got) == sorted(customers), got


def test_connect_columns_linking_to_different_boards_are_refused_in_words(client, admin_id):
    _, _, _, _, r = _setup(client, admin_id, "שונה", two_way_target=False,
                           other_target_board=True)
    assert r.status_code == 400, r.text
    assert "מקשרות ללוחות שונים" in r.json()["detail"], r.text


def test_capabilities_say_which_board_a_connect_column_links_to(client, admin_id):
    src, _, cust, _, r = _setup(client, admin_id, "יכולות", two_way_target=False)
    d = client.get(f"/api/automation-capabilities?board_id={src}&user_id={admin_id}").json()
    col = next(c for c in d["columns"] if c["id"] == "c_cust_src")
    assert col["board_ids"] == [cust], col


def _runs(client, bid, admin_id):
    return client.get(f"/api/boards/{bid}/automations/runs?user_id={admin_id}").json()["runs"]


def _setup_custom(client, admin_id, tag, src_two_way, dst_multi):
    """A variant of _setup with the source column two-way or the target one-link."""
    cust = _board(client, admin_id, f"לקוחות {tag}")
    src = _board(client, admin_id, f"מקור {tag}")
    dst = _board(client, admin_id, f"יעד {tag}")
    customers = [client.post("/api/tasks", json={"board_id": cust, "title": f"רשות {i} {tag}",
                                                 "user_id": admin_id}).json()["id"]
                 for i in range(3)]
    scols = _add_cols(client, admin_id, src, [
        {"id": "c_cust_src", "type": "connect", "title": "לקוחות",
         "connect": {"board_ids": [cust], "multiple": True, "two_way": src_two_way}},
        {"type": "connect", "title": "חיבור ליעד",
         "connect": {"board_ids": [dst], "multiple": True, "two_way": True}}])
    _add_cols(client, admin_id, dst, [
        {"id": "c_cust_dst", "type": "connect", "title": "לקוחות",
         "connect": {"board_ids": [cust], "multiple": dst_multi, "two_way": False}}])
    link = next(c for c in scols if c["type"] == "connect" and c["title"] == "חיבור ליעד")
    grp = client.get(f"/api/boards/{dst}").json()["groups"][0]["id"]
    r = client.post(f"/api/boards/{src}/automations",
                    json={"actor_id": admin_id, "recipe_id": RECIPE,
                          "config": {"t_status": "done", "a_connect": link["id"], "a_board": dst,
                                     "a_target_group": grp, "a_text": f"נוצר {tag}",
                                     "a_map": [{"from": "c_cust_src", "to": "c_cust_dst"}]}})
    assert r.status_code == 200, r.text
    return src, dst, customers


def test_a_two_way_source_column_is_read_from_its_links(client, admin_id):
    src, dst, customers = _setup_custom(client, admin_id, "מקור-דו", True, True)
    _fire(client, admin_id, src, customers[:2])
    mid = _made(dst, "מקור-דו")
    with Session(cityos_main.engine) as db:
        cell = (db.get(Task, mid).custom_fields or {}).get("c_cust_dst")
    assert sorted(cell or []) == sorted(customers[:2]), cell


def test_a_one_link_column_takes_one_and_the_run_says_how_many_were_left(client, admin_id):
    src, dst, customers = _setup_custom(client, admin_id, "יחיד", False, False)
    _fire(client, admin_id, src, customers)
    mid = _made(dst, "יחיד")
    with Session(cityos_main.engine) as db:
        cell = (db.get(Task, mid).custom_fields or {}).get("c_cust_dst")
    assert len(cell or []) == 1 and cell[0] in customers, cell
    reason = next(r for r in _runs(client, src, admin_id) if r["outcome"] == "ran")["reason"]
    assert "2 נוספים לא קושרו" in reason, reason


def test_a_customer_in_the_recycle_bin_is_not_linked_and_no_name_reaches_the_history(
        client, admin_id):
    src, dst, customers = _setup_custom(client, admin_id, "סל", False, True)
    tid = _fire(client, admin_id, src, customers)
    # trash one AFTER it was linked on the source, then fire on a fresh item
    client.delete(f"/api/tasks/{customers[2]}?user_id={admin_id}")
    tid2 = client.post("/api/tasks", json={"board_id": src, "title": "מקור 2",
                                           "user_id": admin_id}).json()["id"]
    with Session(cityos_main.engine) as db:
        t = db.get(Task, tid2)
        t.custom_fields = {**(t.custom_fields or {}), "c_cust_src": customers}
        db.commit()
    client.patch(f"/api/tasks/{tid2}", json={"status": "done", "user_id": admin_id})
    with Session(cityos_main.engine) as db:
        made = (db.query(Task).filter(Task.board_id == dst, Task.title == "נוצר סל")
                  .order_by(Task.id).all())
        cell = (made[-1].custom_fields or {}).get("c_cust_dst")
    assert sorted(cell or []) == sorted(customers[:2]), cell
    reason = next(r for r in _runs(client, src, admin_id)
                  if r["task_id"] == tid2 and r["outcome"] == "ran")["reason"]
    assert "1 פריטים" in reason and "רשות 2 סל" not in reason, reason
