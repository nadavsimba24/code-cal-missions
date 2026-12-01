"""ווידג׳ט — כמה תנאי סינון, מחוברים ב"וגם" או ב"או".

"פילטר ברמת ווידג׳ט — במידה ורוצים מעל פילטור אחד, אין אפשרות להגדיר ו/או."
The editor built every condition list as an 'and' group and printed "כל
התנאים חייבים להתקיים יחד" under it, though filter_ast has always read an
'or' group. The list now carries a choice — כולם (וגם) / לפחות אחד (או) —
and the group is saved with the operator chosen.

What is pinned: a widget whose two conditions are joined by 'or' measures the
records matching either one, the same two joined by 'and' measure the records
matching both, and the editor offers the choice and keeps it on the group.
"""
import pathlib

AS = lambda uid: {"X-CityOS-User": str(uid)}
INDEX = pathlib.Path(__file__).resolve().parent.parent / "frontend" / "index.html"


def _setup(client, admin_id):
    env = next(e["id"] for e in client.get("/api/environments",
                                           headers=AS(admin_id)).json()["environments"]
               if e.get("is_primary"))
    bid = client.post("/api/boards", json={"name": "לוח וגם או",
                                           "user_id": admin_id}).json()["id"]
    for t in client.get(f"/api/boards/{bid}").json()["tasks"]:
        client.delete(f"/api/tasks/{t['id']}", headers=AS(admin_id))
    cols = client.get(f"/api/boards/{bid}").json()["columns"] + [
        {"type": "text", "title": "עיר"}, {"type": "number", "title": "סכום"}]
    client.patch(f"/api/boards/{bid}", json={"actor_id": admin_id, "columns": cols})
    allc = client.get(f"/api/boards/{bid}").json()["columns"]
    city = next(c for c in allc if c["title"] == "עיר")
    amt = next(c for c in allc if c["title"] == "סכום")
    for name, c, a in (("א", "חיפה", 10), ("ב", "חיפה", 200), ("ג", "אילת", 30), ("ד", "עכו", 5)):
        tid = client.post("/api/tasks", json={"board_id": bid, "title": name,
                                              "user_id": admin_id}).json()["id"]
        client.patch(f"/api/tasks/{tid}", json={"user_id": admin_id,
                                                "custom_fields": {city["id"]: c, amt["id"]: a}})
    d = client.post("/api/dashboards", headers=AS(admin_id),
                    json={"environment_id": env, "name": "וגם או", "visibility": "private",
                          "sources": [{"board_id": bid, "groups": None}]}).json()
    return bid, city, amt, d


def _widget_count(client, admin_id, bid, city, amt, d, operator):
    cur = client.get(f"/api/dashboards/{d['id']}", headers=AS(admin_id)).json()
    made = client.post(f"/api/dashboards/{d['id']}/widgets", headers=AS(admin_id), json={
        "type": "numbers", "title": operator, "config_version": cur["config_version"],
        "mapping": {str(bid): {"city": city["id"], "amount": amt["id"]}},
        "filters": {"adv": {"type": "group", "operator": operator, "rules": [
            {"type": "rule", "field": "city", "operator": "eq", "value": "אילת"},
            {"type": "rule", "field": "amount", "operator": "gt", "value": 100}]}},
        "metrics": [{"key": "c", "calc": "count"}]})
    assert made.status_code == 200, made.text
    w = made.json()["widget"]
    r = client.post(f"/api/dashboards/{d['id']}/widgets/{w['id']}/compute",
                    headers=AS(admin_id), json={})
    assert r.status_code == 200, r.text
    return r.json()["metrics"][0]["result"]


def test_or_counts_records_matching_either_condition(client, admin_id):
    bid, city, amt, d = _setup(client, admin_id)
    # אילת (ג) or more than 100 (ב)
    assert _widget_count(client, admin_id, bid, city, amt, d, "or") == 2


def test_and_counts_records_matching_both(client, admin_id):
    bid, city, amt, d = _setup(client, admin_id)
    assert _widget_count(client, admin_id, bid, city, amt, d, "and") == 0


def test_the_editor_offers_the_choice_and_keeps_it_on_the_group():
    src = INDEX.read_text(encoding="utf-8")
    assert "setJoiner(this.value)" in src
    assert "כולם (וגם)" in src and "לפחות אחד (או)" in src
    assert "{adv:{type:'group', operator:this.joiner(), rules}}" in src
    assert "כל התנאים חייבים להתקיים יחד" not in src
