"""A dashboard widget can be limited to chosen groups of its boards.

Asked for on 2026-12-20, for the dashboard module and the dashboard tab on a
board alike: "לבחור עבור כל ווידג'ט אילו קבוצות בלוח צריך להציג".

The server has taken a widget source as {board_id, groups} since the
dashboards were built (R02), and _dash_population filters by it — but the
editor sent every board as `groups: null`, so nobody could reach it. The
editor now offers the choice (tests/frontend/dashboard_editor.mjs). What is
pinned here is the other half, the answer such a widget computes:

  · a count limited to one group counts that group's items and no others —
    on a standalone dashboard and on a board's own dashboard tab;
  · a widget saved without groups still counts every group;
  · a widget's choice narrows the dashboard's and never widens it.
"""
AS = lambda uid: {"X-CityOS-User": str(uid)}


def _board(client, admin_id, name):
    return client.post("/api/boards", json={"name": name, "user_id": admin_id}).json()["id"]


def _groups(client, bid):
    return [g["id"] for g in client.get(f"/api/boards/{bid}").json()["groups"]]


def _item(client, bid, admin_id, title, gid):
    r = client.post("/api/tasks", json={"board_id": bid, "title": title,
                                        "user_id": admin_id, "group_id": gid})
    assert r.status_code == 200, r.text


def _env(client, admin_id):
    for e in client.get("/api/environments", headers=AS(admin_id)).json()["environments"]:
        if e.get("is_primary"):
            return e["id"]


def _filled_board(client, admin_id, name):
    """A board with items in its first two groups: the three a new board starts
    with in the first, and three added to the second. The counts below are read
    against the board rather than assumed, so a change to the starter items
    does not break them."""
    bid = _board(client, admin_id, name)
    g1, g2 = _groups(client, bid)[:2]
    for i in range(3):
        _item(client, bid, admin_id, f"בביצוע {i}", g2)
    return bid, g1, g2


def _count_widget(client, admin_id, dash, sources):
    r = client.post(f"/api/dashboards/{dash['id']}/widgets", headers=AS(admin_id),
                    json={"config_version": dash["config_version"], "type": "numbers",
                          "title": "ספירה", "sources": sources})
    assert r.status_code == 200, r.text
    return r.json()["widget"]


def _count(client, admin_id, dash_id, wid):
    r = client.post(f"/api/dashboards/{dash_id}/widgets/{wid}/compute",
                    headers=AS(admin_id), json={})
    assert r.status_code == 200, r.text
    m = r.json()["metrics"][0]
    assert m["state"] == "ok", m
    return m["result"]


def _in_group(client, bid, gid):
    return sum(1 for t in client.get(f"/api/boards/{bid}").json()["tasks"]
               if t.get("group_id") == gid and not t.get("parent_id"))


def test_a_standalone_dashboard_widget_counts_only_its_chosen_group(client, admin_id):
    bid, g1, g2 = _filled_board(client, admin_id, "לוח קבוצות לווידג׳ט")
    r = client.post("/api/dashboards", headers=AS(admin_id),
                    json={"environment_id": _env(client, admin_id), "name": "דש קבוצות",
                          "sources": [{"board_id": bid, "groups": None}]})
    assert r.status_code == 200, r.text
    dash = r.json()
    w = _count_widget(client, admin_id, dash, [{"board_id": bid, "groups": [g2]}])
    assert w["sources"] == [{"board_id": bid, "groups": [g2]}]
    assert _count(client, admin_id, dash["id"], w["id"]) == _in_group(client, bid, g2) == 3


def test_a_board_dashboard_tab_widget_counts_only_its_chosen_groups(client, admin_id):
    bid, g1, g2 = _filled_board(client, admin_id, "לוח עם לשונית דשבורד")
    r = client.post(f"/api/boards/{bid}/dashboards", headers=AS(admin_id), json={"name": "סיכום"})
    assert r.status_code == 200, r.text
    dash = r.json()
    one = _count_widget(client, admin_id, dash, [{"board_id": bid, "groups": [g1]}])
    dash = client.get(f"/api/dashboards/{dash['id']}", headers=AS(admin_id)).json()
    every = _count_widget(client, admin_id, dash, [])
    assert _count(client, admin_id, dash["id"], one["id"]) == _in_group(client, bid, g1)
    assert _count(client, admin_id, dash["id"], every["id"]) == (
        _in_group(client, bid, g1) + _in_group(client, bid, g2))


def test_a_widget_cannot_widen_the_groups_its_dashboard_allows(client, admin_id):
    bid, g1, g2 = _filled_board(client, admin_id, "לוח מוגבל בדשבורד")
    r = client.post("/api/dashboards", headers=AS(admin_id),
                    json={"environment_id": _env(client, admin_id), "name": "דש מוגבל",
                          "sources": [{"board_id": bid, "groups": [g2]}]})
    assert r.status_code == 200, r.text
    dash = r.json()
    w = _count_widget(client, admin_id, dash, [{"board_id": bid, "groups": None}])
    assert _count(client, admin_id, dash["id"], w["id"]) == _in_group(client, bid, g2)


def test_a_widget_may_not_name_a_group_its_dashboard_excludes(client, admin_id):
    """Found in review: the widget's list REPLACED the dashboard's, so a widget
    saved with an excluded group counted it. Refused at save now."""
    bid, g1, g2 = _filled_board(client, admin_id, "לוח קבוצה מחוץ לדשבורד")
    dash = client.post("/api/dashboards", headers=AS(admin_id),
                       json={"environment_id": _env(client, admin_id), "name": "דש צר",
                             "sources": [{"board_id": bid, "groups": [g2]}]}).json()
    r = client.post(f"/api/dashboards/{dash['id']}/widgets", headers=AS(admin_id),
                    json={"config_version": dash["config_version"], "type": "numbers",
                          "title": "ספירה", "sources": [{"board_id": bid, "groups": [g1]}]})
    assert r.status_code == 400, r.text
    assert "קבוצות שהדשבורד כולל" in r.json()["detail"]


def test_narrowing_the_dashboard_narrows_a_widget_saved_before_it(client, admin_id):
    """The widget's groups are cut to the dashboard's at calculation time, so a
    widget saved while the dashboard took every group stops counting a group
    the dashboard later leaves out, rather than counting it alone."""
    bid, g1, g2 = _filled_board(client, admin_id, "לוח שהדשבורד שלו צומצם")
    dash = client.post("/api/dashboards", headers=AS(admin_id),
                       json={"environment_id": _env(client, admin_id), "name": "דש שיצומצם",
                             "sources": [{"board_id": bid, "groups": None}]}).json()
    w = _count_widget(client, admin_id, dash, [{"board_id": bid, "groups": [g1, g2]}])
    assert _count(client, admin_id, dash["id"], w["id"]) == (
        _in_group(client, bid, g1) + _in_group(client, bid, g2))
    dash = client.get(f"/api/dashboards/{dash['id']}", headers=AS(admin_id)).json()
    r = client.patch(f"/api/dashboards/{dash['id']}", headers=AS(admin_id),
                     json={"config_version": dash["config_version"],
                           "sources": [{"board_id": bid, "groups": [g2]}]})
    assert r.status_code == 200, r.text
    assert _count(client, admin_id, dash["id"], w["id"]) == _in_group(client, bid, g2)
