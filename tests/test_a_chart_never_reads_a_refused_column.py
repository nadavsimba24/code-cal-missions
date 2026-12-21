"""A chart never shows a reader the values of a column they may not see.

A board can close a column to one member (column permission "none") while
leaving them the rest of the board. A dashboard widget used to be checked
against the columns its METRICS, FILTERS and the date mapping named — but not
the column a chart is grouped or split by. Once a chart's split and dimension
could be any column of the board (the monday "פורטפוליו" chart, stacked by a
city column — tests/test_a_chart_stacks_by_a_board_column.py), that gap read
the closed column straight into the legend: a member with "none" on a status
column saw ['SECRET_A'] as a series, and the drill-down with
`series=m::SECRET_A` handed over the record behind it.

The leak had four doors, and each is pinned here because each was open:

(a) the split names the column by its raw id with an EMPTY mapping — the
    widget saves as needs_fix, yet the reader's chart computed anyway;
(b) the split key is spelled as a built-in field ("priority", "title", "due",
    "assignees") and the mapping points that key at the closed column;
(c) the same unmapped raw id used as the DIMENSION rather than the split;
(d) the restricted member owns the dashboard and builds the widget
    themself.

What "closed" must mean in every case: the reader's chart is `blocked` with no
categories and no series, and the drill-down returns no rows and no word of
the value. Every one of these saves is accepted (an unmapped one as
needs_fix), which is exactly why the block has to hold at read time. The admin, who may see the column,
still gets the chart computed, so the block is about the reader and not a
chart that is simply broken.

Every board and dashboard is made by the test and deleted when it ends; the
column permission goes with its board.
"""
import pytest

from conftest import join_primary_env

SECRET = "SECRET_A"
COUNT = [{"key": "m", "calc": "count"}]


def AS(uid):
    return {"X-CityOS-User": str(uid)}


@pytest.fixture
def made(client, admin_id):
    got = {"boards": [], "dashes": []}
    try:
        yield got
    finally:
        for did in reversed(got["dashes"]):
            client.delete(f"/api/dashboards/{did}", headers=AS(admin_id))
        for bid in reversed(got["boards"]):
            client.delete(f"/api/boards/{bid}", headers=AS(admin_id))


def _env(client, admin_id):
    for e in client.get("/api/environments", headers=AS(admin_id)).json()["environments"]:
        if e.get("is_primary"):
            return e["id"]


def _closed_board(client, admin_id, guinea_id, made):
    """A board guinea edits, with one status column closed to guinea that
    holds SECRET_A on its only item."""
    join_primary_env(client, guinea_id)
    bid = client.post("/api/boards", json={"name": "עמודה סגורה",
                                           "user_id": admin_id}).json()["id"]
    made["boards"].append(bid)
    for t in client.get(f"/api/boards/{bid}").json()["tasks"]:
        client.delete(f"/api/tasks/{t['id']}", headers=AS(admin_id))
    r = client.post(f"/api/boards/{bid}/members",
                    json={"actor_id": admin_id, "user_id": guinea_id, "role": "editor"})
    assert r.status_code == 200, r.text
    cols = client.get(f"/api/boards/{bid}").json()["columns"] + [{
        "type": "status", "title": "סוד",
        "options": [{"label": SECRET, "color": "#00c875"},
                    {"label": "SECRET_B", "color": "#e2445c"}]}]
    client.patch(f"/api/boards/{bid}", json={"actor_id": admin_id, "columns": cols})
    col = client.get(f"/api/boards/{bid}").json()["columns"][-1]
    r = client.post(f"/api/boards/{bid}/columns/{col['id']}/permissions",
                    headers=AS(admin_id), json={"user_id": guinea_id, "perm": "none"})
    assert r.status_code == 200, r.text
    tid = client.post("/api/tasks", json={"board_id": bid, "title": "רשומה חסויה",
                                          "status": "done", "user_id": admin_id}).json()["id"]
    r = client.patch(f"/api/tasks/{tid}", json={"user_id": admin_id,
                                                "custom_fields": {col["id"]: SECRET}})
    assert r.status_code == 200, r.text
    return bid, col


def _dash(client, admin_id, made, bid):
    r = client.post("/api/dashboards", headers=AS(admin_id),
                    json={"environment_id": _env(client, admin_id), "name": "סוד בתרשים",
                          "sources": [{"board_id": bid, "groups": None}]})
    assert r.status_code == 200, r.text
    made["dashes"].append(r.json()["id"])
    return r.json()


def _save(client, uid, d, **kw):
    ver = client.get(f"/api/dashboards/{d['id']}", headers=AS(uid)).json()["config_version"]
    return client.post(f"/api/dashboards/{d['id']}/widgets", headers=AS(uid),
                       json={"config_version": ver, "type": "chart", "title": "תרשים",
                             "metrics": COUNT, **kw})


def _chart(client, uid, d, wid):
    r = client.post(f"/api/dashboards/{d['id']}/widgets/{wid}/chart",
                    headers=AS(uid), json={})
    assert r.status_code == 200, r.text
    return r


def _assert_closed_to(client, guinea_id, d, wid, category="done"):
    """The reader learns nothing: blocked chart, empty drill-down."""
    r = _chart(client, guinea_id, d, wid)
    out = r.json()
    assert SECRET not in r.text, r.text
    assert out["state"] == "blocked", out
    assert out["series"] == [] and out["categories"] == [], out
    for series in (f"m::{SECRET}", "m::SECRET_B", "m"):
        drill = client.post(f"/api/dashboards/{d['id']}/widgets/{wid}/records",
                            headers=AS(guinea_id),
                            json={"category": category, "series": series})
        assert SECRET not in drill.text, f"{series}: {drill.text}"
        if drill.status_code == 200:
            body = drill.json()
            assert body.get("rows") in ([], None), f"{series}: {drill.text}"
            assert not body.get("records"), f"{series}: {drill.text}"
        else:
            assert drill.status_code in (403, 404), f"{series}: {drill.text}"


def test_a_split_by_the_closed_column_by_its_mapped_id_is_closed_to_the_reader(
        client, admin_id, guinea_id, made):
    """The ordinary case, and the control: the admin's chart still computes
    and shows the value, so the block below is guinea's alone."""
    bid, col = _closed_board(client, admin_id, guinea_id, made)
    d = _dash(client, admin_id, made, bid)
    r = _save(client, admin_id, d, mapping={str(bid): {col["id"]: col["id"]}},
              chart={"type": "stacked", "dimension": "status", "split": col["id"]})
    assert r.status_code == 200, r.text
    wid = r.json()["widget"]["id"]
    mine = _chart(client, admin_id, d, wid).json()
    assert mine["state"] == "ok", mine
    assert [s["label"] for s in mine["series"]] == [SECRET]
    _assert_closed_to(client, guinea_id, d, wid)


def test_a_an_unmapped_raw_id_split_does_not_read_the_closed_column(
        client, admin_id, guinea_id, made):
    """(a) — saved with mapping={}, the widget is needs_fix for its owner,
    and guinea's chart used to compute regardless."""
    bid, col = _closed_board(client, admin_id, guinea_id, made)
    d = _dash(client, admin_id, made, bid)
    r = _save(client, admin_id, d, mapping={},
              chart={"type": "stacked", "dimension": "status", "split": col["id"]})
    assert r.status_code == 200, r.text
    _assert_closed_to(client, guinea_id, d, r.json()["widget"]["id"])


@pytest.mark.parametrize("key", ["priority", "title", "due", "assignees"])
def test_b_a_builtin_name_mapped_onto_the_closed_column_does_not_read_it(
        client, admin_id, guinea_id, made, key):
    """(b) — the key looked like a built-in field, so the column it resolved
    to was never asked about."""
    bid, col = _closed_board(client, admin_id, guinea_id, made)
    d = _dash(client, admin_id, made, bid)
    r = _save(client, admin_id, d, mapping={str(bid): {key: col["id"]}},
              chart={"type": "stacked", "dimension": "status", "split": key})
    assert r.status_code == 200, r.text
    _assert_closed_to(client, guinea_id, d, r.json()["widget"]["id"])


def test_c_an_unmapped_raw_id_dimension_does_not_read_the_closed_column(
        client, admin_id, guinea_id, made):
    """(c) — the same door, through the axis instead of the legend: the
    categories were the closed column's values."""
    bid, col = _closed_board(client, admin_id, guinea_id, made)
    d = _dash(client, admin_id, made, bid)
    r = _save(client, admin_id, d, mapping={},
              chart={"type": "vbar", "dimension": col["id"]})
    assert r.status_code == 200, r.text
    _assert_closed_to(client, guinea_id, d, r.json()["widget"]["id"], category=SECRET)


@pytest.mark.parametrize("mapped", [False, True], ids=["unmapped", "mapped"])
def test_d_owning_the_dashboard_does_not_open_the_closed_column(
        client, admin_id, guinea_id, made, mapped):
    """(d) — guinea made owner of the dashboard and building the widget
    themself. Owning a dashboard is not a grant on the boards it reads."""
    bid, col = _closed_board(client, admin_id, guinea_id, made)
    d = _dash(client, admin_id, made, bid)
    r = client.post(f"/api/dashboards/{d['id']}/members", headers=AS(admin_id),
                    json={"user_id": guinea_id, "role": "owner"})
    assert r.status_code == 200, r.text
    mapping = {str(bid): {col["id"]: col["id"]}} if mapped else {}
    r = _save(client, guinea_id, d, mapping=mapping,
              chart={"type": "stacked", "dimension": "status", "split": col["id"]})
    assert r.status_code == 200, r.text
    _assert_closed_to(client, guinea_id, d, r.json()["widget"]["id"])
