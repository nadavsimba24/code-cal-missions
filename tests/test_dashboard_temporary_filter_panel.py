"""דשבורד — הסינון במסננים עובד, גם על עמודה שהווידג׳ט לא מודד.

"פילטור בתצוגת דשבורד לא עובד" (board 250). The "מסננים" button opened a
sentence about temporary filtering and a close button: Dash.setTemp existed
and nothing called it. The panel now builds conditions with the widget
editor's own rows (Dash.TempFilter) and sends them as temp_filter.

And on the server, the filter has to be readable. A visitor filters on the
dashboard's sources, not on a widget's fields, so the condition names a board
column the widget's mapping may never have heard of — read through the
widget's mapping alone it was "unmapped", and every widget went blank. The
filter now carries its own mapping, laid over the widget's.

What is pinned: a count widget narrows under a temporary filter on a column
it does not measure; a filter written against the widget's own field without
a mapping still works; a malformed mapping is a 400; and the panel calls into
the filter rather than only describing it.
"""
import pathlib

from conftest import join_primary_env  # noqa: F401  (kept for the shared fixtures' import order)

AS = lambda uid: {"X-CityOS-User": str(uid)}
INDEX = pathlib.Path(__file__).resolve().parent.parent / "frontend" / "index.html"


def _setup(client, admin_id):
    env = next(e["id"] for e in client.get("/api/environments",
                                           headers=AS(admin_id)).json()["environments"]
               if e.get("is_primary"))
    bid = client.post("/api/boards", json={"name": "לוח ערים",
                                           "user_id": admin_id}).json()["id"]
    for t in client.get(f"/api/boards/{bid}").json()["tasks"]:
        client.delete(f"/api/tasks/{t['id']}", headers=AS(admin_id))
    cols = client.get(f"/api/boards/{bid}").json()["columns"] + [
        {"type": "text", "title": "עיר"}, {"type": "number", "title": "סכום"}]
    client.patch(f"/api/boards/{bid}", json={"actor_id": admin_id, "columns": cols})
    allc = client.get(f"/api/boards/{bid}").json()["columns"]
    city = next(c for c in allc if c["title"] == "עיר")
    amt = next(c for c in allc if c["title"] == "סכום")
    for name, c, a in (("א", "חיפה", 10), ("ב", "חיפה", 20), ("ג", "אילת", 30)):
        tid = client.post("/api/tasks", json={"board_id": bid, "title": name,
                                              "user_id": admin_id}).json()["id"]
        client.patch(f"/api/tasks/{tid}", json={"user_id": admin_id,
                                                "custom_fields": {city["id"]: c, amt["id"]: a}})
    d = client.post("/api/dashboards", headers=AS(admin_id),
                    json={"environment_id": env, "name": "דשבורד ערים", "visibility": "private",
                          "sources": [{"board_id": bid, "groups": None}]}).json()
    made = client.post(f"/api/dashboards/{d['id']}/widgets", headers=AS(admin_id),
                       json={"type": "numbers", "title": "סכום",
                             "config_version": d["config_version"],
                             "mapping": {str(bid): {"amount": amt["id"]}},
                             "metrics": [{"key": "m", "field": "amount", "calc": "sum"}]}).json()
    return bid, city, d, made["widget"]


def _compute(client, admin_id, d, w, temp=None):
    return client.post(f"/api/dashboards/{d['id']}/widgets/{w['id']}/compute",
                       headers=AS(admin_id), json={"temp_filter": temp} if temp else {})


def test_a_filter_on_a_column_the_widget_does_not_measure_narrows_it(client, admin_id):
    bid, city, d, w = _setup(client, admin_id)
    assert _compute(client, admin_id, d, w).json()["metrics"][0]["result"] == 60
    temp = {"adv": {"type": "group", "operator": "and", "rules": [
                {"type": "rule", "field": city["id"], "operator": "eq", "value": "חיפה"}]},
            "mapping": {str(bid): {city["id"]: city["id"]}}}
    r = _compute(client, admin_id, d, w, temp)
    assert r.status_code == 200, r.text
    assert r.json()["metrics"][0]["result"] == 30, r.json()


def test_a_filter_on_the_widgets_own_field_still_needs_no_mapping(client, admin_id):
    _bid, _city, d, w = _setup(client, admin_id)
    temp = {"adv": {"type": "group", "operator": "and", "rules": [
        {"type": "rule", "field": "amount", "operator": "gt", "value": 15}]}}
    assert _compute(client, admin_id, d, w, temp).json()["metrics"][0]["result"] == 50


def test_a_malformed_mapping_is_refused(client, admin_id):
    _bid, _city, d, w = _setup(client, admin_id)
    temp = {"adv": {"type": "group", "operator": "and", "rules": []}, "mapping": ["x"]}
    assert _compute(client, admin_id, d, w, temp).status_code == 400


def test_the_filters_button_opens_a_filter_and_not_a_description():
    src = INDEX.read_text(encoding="utf-8")
    assert "filterPanel(){ Dash.TempFilter.open(); }" in src
    assert "Dash.TempFilter = Object.assign(Object.create(Dash.Editor)" in src
    assert "apply(){ Dash.setTemp(this.built()); closeModals(); }" in src


# ── "לא ניתן לשמור פילטר דשבורד בתצוגה נוכחית — אלא רק לחדשה" ──
# The panel saves into the dashboard that is open ("שמירה בדשבורד"). The
# saved filter is built the same way as the visitor's, so it carries the same
# mapping — and the save-time check and the run both read through it.

def _save(client, admin_id, d, filters):
    cur = client.get(f"/api/dashboards/{d['id']}", headers=AS(admin_id)).json()
    return client.patch(f"/api/dashboards/{d['id']}", headers=AS(admin_id),
                        json={"config_version": cur["config_version"], "filters": filters})


def test_a_filter_saved_into_the_open_dashboard_narrows_every_reading(client, admin_id):
    bid, city, d, w = _setup(client, admin_id)
    saved = {"adv": {"type": "group", "operator": "and", "rules": [
                 {"type": "rule", "field": city["id"], "operator": "eq", "value": "אילת"}]},
             "mapping": {str(bid): {city["id"]: city["id"]}}}
    r = _save(client, admin_id, d, saved)
    assert r.status_code == 200, r.text
    assert r.json()["filters"]["adv"]["rules"][0]["value"] == "אילת"
    assert _compute(client, admin_id, d, w).json()["metrics"][0]["result"] == 30

    # and saving no conditions clears it
    assert _save(client, admin_id, d, {}).status_code == 200
    assert _compute(client, admin_id, d, w).json()["metrics"][0]["result"] == 60


def test_a_saved_filter_without_a_mapping_for_its_column_is_still_refused(client, admin_id):
    _bid, city, d, _w = _setup(client, admin_id)
    bare = {"adv": {"type": "group", "operator": "and", "rules": [
        {"type": "rule", "field": city["id"], "operator": "eq", "value": "אילת"}]}}
    assert _save(client, admin_id, d, bare).status_code == 400


def test_the_panel_offers_to_save_into_the_open_dashboard():
    src = INDEX.read_text(encoding="utf-8")
    assert "Dash.TempFilter.save()" in src and "שמירה בתצוגה זו" in src
    assert "Dash.saveTemp(this.built()||null)" in src
    assert "filters:tree||{}" in src


# On a dashboard TAB the strip's save button was the board's: it froze the
# table's filter as a new TABLE view, and that was the only save the tab
# offered. It now writes the dashboard's own filter into the open dashboard.
def test_the_tab_strip_on_a_dashboard_saves_into_that_dashboard_not_a_new_table():
    src = INDEX.read_text(encoding="utf-8")
    i = src.index("const onDash=(typeof Dash!=='undefined')&&Dash.onBoard();")
    branch = src[i:src.index("} else if(st.board&&openV&&changed){", i)]
    assert 'onclick="Dash.saveTemp()"' in branch
    assert "Views.saveNew()" not in branch
