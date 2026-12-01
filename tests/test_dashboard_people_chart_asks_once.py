"""דשבורד — תרשים לפי עמודת אנשים שואל על כל אדם פעם אחת, לא על כל רשומה.

"שיפור ביצועים — הצגת התצוגה לאחר כניסה אליה." Measured on a 3,000-item
board with six widgets, opening the dashboard (the one /compute request)
took 444 ms, and most of it was one line: a chart grouped by a PEOPLE column
looked the people's names up with a query per record — 3,009 queries for one
chart. The chart's own name cache was handed in and not used. With it, the
same request took 92 ms.

What is pinned: the number of queries such a chart costs does not grow with
the number of records.
"""
from sqlalchemy import event

import main as cityos_main
from models import Task

AS = lambda uid: {"X-CityOS-User": str(uid)}


def _queries(fn):
    n = [0]

    def count(*_a, **_k):
        n[0] += 1
    event.listen(cityos_main.engine, "before_cursor_execute", count)
    try:
        r = fn()
    finally:
        event.remove(cityos_main.engine, "before_cursor_execute", count)
    return n[0], r


def _dashboard_over(client, admin_id, items):
    env = next(e["id"] for e in client.get("/api/environments",
                                           headers=AS(admin_id)).json()["environments"]
               if e.get("is_primary"))
    bid = client.post("/api/boards", json={"name": f"אנשים {items}",
                                           "user_id": admin_id}).json()["id"]
    for t in client.get(f"/api/boards/{bid}").json()["tasks"]:   # a new board's starter rows
        client.delete(f"/api/tasks/{t['id']}", headers=AS(admin_id))
    cols = client.get(f"/api/boards/{bid}").json()["columns"] + [
        {"type": "people", "title": "מנהל"}]
    client.patch(f"/api/boards/{bid}", json={"actor_id": admin_id, "columns": cols})
    ppl = next(c for c in client.get(f"/api/boards/{bid}").json()["columns"]
               if c["title"] == "מנהל")["id"]
    gid = client.get(f"/api/boards/{bid}").json()["groups"][0]["id"]
    from sqlalchemy.orm import Session
    with Session(cityos_main.engine) as db:
        for i in range(items):
            db.add(Task(board_id=bid, group_id=gid, title=f"פריט {i}", created_by=admin_id,
                        custom_fields={ppl: [admin_id]}))
        db.commit()
    d = client.post("/api/dashboards", headers=AS(admin_id),
                    json={"environment_id": env, "name": "אנשים", "visibility": "private",
                          "sources": [{"board_id": bid, "groups": None}]}).json()
    w = client.post(f"/api/dashboards/{d['id']}/widgets", headers=AS(admin_id),
                    json={"type": "chart", "title": "לפי מנהל", "config_version": d["config_version"],
                          "chart": {"type": "vbar", "dimension": ppl},
                          "metrics": [{"key": "c", "calc": "count"}]}).json()["widget"]
    return d, w


def test_a_people_column_chart_costs_the_same_queries_for_ten_or_two_hundred_records(client, admin_id):
    costs = {}
    for items in (10, 200):
        d, w = _dashboard_over(client, admin_id, items)
        call = lambda: client.post(f"/api/dashboards/{d['id']}/widgets/{w['id']}/chart",
                                   headers=AS(admin_id), json={})
        call()                                    # warm whatever is cached per process
        n, r = _queries(call)
        assert r.status_code == 200, r.text
        assert sum(r.json()["series"][0]["points"]) == items
        costs[items] = n
    assert costs[200] - costs[10] < 20, costs
