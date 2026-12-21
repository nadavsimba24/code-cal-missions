"""A chart can be grouped or stacked by a "קישור בין לוחות" column.

The chart that asked for this is the prod board "פורטפוליו": contracts by
month, stacked by «לקוחות» — and «לקוחות» is not a status column of the board
but a CONNECT column, a link from each contract to an item on a customers
board. The split list offered status, dropdown, person, date and checkbox
columns, so the one column the chart is really split by was nowhere to pick,
and the server refused it as a dimension it could not group by
(tests/test_a_chart_stacks_by_a_board_column.py pins the status-column
version of the same chart).

A connect column is not just another list, because its values are ITEMS ON
ANOTHER BOARD, named on that board, under that board's permissions. So what
is pinned here is the chart and also who may read it:

· each linked item is a category / a series, keyed by its id and named by its
  title — or by the column's display_field when one is set and the reader may
  read it there, falling back to the title when that far column is closed to
  them (the same name the reader's cell chip shows); an empty cell is
  "ללא ערך", and a contract linked to two customers counts under both, with
  the overlap flagged;
· the column's target boards are boards the widget reads: a reader who was
  not given the customers board gets the chart `blocked`, and its drill-down
  empty — not a legend that spells out a board they were refused;
· a linked item closed to the reader (item permission "none") is NOT LINKED
  for them: its name is nowhere in the chart's response, a contract whose
  only link it was falls into "ללא ערך", and a drill-down by its id opens
  nothing;
· a drill-down by a linked item's id opens exactly that customer's contracts;
· a text column is still refused, and the refusal now names the connect
  column among the kinds that may group a chart.

The editor's half — the split list offering a connect column — is in
tests/frontend/dashboard_split_by_column.mjs, driven from
tests/test_a_chart_stacks_by_a_board_column.py.

Every board and dashboard here is made by the test and deleted when it ends;
memberships, item and column permissions go with their boards.
"""
import pytest

from conftest import join_primary_env

COUNT = [{"key": "m", "calc": "count"}]
SECRET = "עיר B סודית"


def AS(uid):
    return {"X-CityOS-User": str(uid)}


@pytest.fixture
def made(client, admin_id):
    """Boards and dashboards a test makes, taken away when it ends — the
    suite runs repeatedly against one seeded temp DB."""
    got = {"boards": [], "dashes": []}
    try:
        yield got
    finally:
        for did in reversed(got["dashes"]):
            client.delete(f"/api/dashboards/{did}", headers=AS(admin_id))
        for bid in reversed(got["boards"]):
            client.delete(f"/api/boards/{bid}", headers=AS(admin_id))


def _board(client, admin_id, made, name):
    r = client.post("/api/boards", json={"name": name, "user_id": admin_id})
    assert r.status_code == 200, r.text
    bid = r.json()["id"]
    made["boards"].append(bid)
    for t in client.get(f"/api/boards/{bid}").json()["tasks"]:
        client.delete(f"/api/tasks/{t['id']}", headers=AS(admin_id))
    return bid


def _add_col(client, bid, admin_id, col):
    cols = client.get(f"/api/boards/{bid}").json()["columns"] + [col]
    r = client.patch(f"/api/boards/{bid}", json={"actor_id": admin_id, "columns": cols})
    assert r.status_code == 200, r.text
    return next(c for c in client.get(f"/api/boards/{bid}").json()["columns"]
                if c.get("title") == col["title"] and c.get("type") == col["type"])


def _item(client, bid, admin_id, title, cf=None):
    r = client.post("/api/tasks", json={"board_id": bid, "title": title,
                                        "user_id": admin_id})
    assert r.status_code == 200, r.text
    tid = r.json()["id"]
    if cf:
        r = client.patch(f"/api/tasks/{tid}", json={"user_id": admin_id,
                                                    "custom_fields": cf})
        assert r.status_code == 200, r.text
    return tid


def _env(client, admin_id):
    for e in client.get("/api/environments", headers=AS(admin_id)).json()["environments"]:
        if e.get("is_primary"):
            return e["id"]


def _dash(client, admin_id, made, bid):
    r = client.post("/api/dashboards", headers=AS(admin_id),
                    json={"environment_id": _env(client, admin_id), "name": "פורטפוליו",
                          "sources": [{"board_id": bid, "groups": None}]})
    assert r.status_code == 200, r.text
    made["dashes"].append(r.json()["id"])
    return r.json()


def _widget(client, uid, d, **kw):
    ver = client.get(f"/api/dashboards/{d['id']}", headers=AS(uid)).json()["config_version"]
    return client.post(f"/api/dashboards/{d['id']}/widgets", headers=AS(uid),
                       json={"config_version": ver, "type": "chart",
                             "title": "חוזים לפי חודש", "metrics": COUNT, **kw})


def _chart(client, uid, d, wid):
    r = client.post(f"/api/dashboards/{d['id']}/widgets/{wid}/chart",
                    headers=AS(uid), json={})
    assert r.status_code == 200, r.text
    return r


def _drill(client, uid, d, wid, category, series=None):
    r = client.post(f"/api/dashboards/{d['id']}/widgets/{wid}/records",
                    headers=AS(uid), json={"category": category, "series": series})
    return r


def _titles(r):
    assert r.status_code == 200, r.text
    return sorted(x["title"] for x in (r.json().get("rows") or []))


def _portfolio(client, admin_id, made, two_way=False):
    """The prod shape: a customers board, and a portfolio board whose
    contracts carry a date and a «לקוחות» link to it.

    חוזה 1 → A (Jan) · חוזה 2 → A and B (Mar) · חוזה 3 → B (Mar) ·
    חוזה 4 → nobody (Mar)."""
    cust = _board(client, admin_id, made, "לקוחות")
    a = _item(client, cust, admin_id, "עיר A")
    b = _item(client, cust, admin_id, SECRET)
    port = _board(client, admin_id, made, "פורטפוליו")
    when = _add_col(client, port, admin_id, {"type": "date", "title": "תאריך חוזה"})
    conn = _add_col(client, port, admin_id, {
        "type": "connect", "title": "לקוחות",
        "connect": {"board_ids": [cust], "multiple": True, "two_way": two_way}})
    t = {
        1: _item(client, port, admin_id, "חוזה 1", {when["id"]: "2027-01-10", conn["id"]: [a]}),
        2: _item(client, port, admin_id, "חוזה 2", {when["id"]: "2027-03-05", conn["id"]: [a, b]}),
        3: _item(client, port, admin_id, "חוזה 3", {when["id"]: "2027-03-20", conn["id"]: [b]}),
        4: _item(client, port, admin_id, "חוזה 4", {when["id"]: "2027-03-21"}),
    }
    return {"cust": cust, "a": a, "b": b, "port": port, "when": when, "conn": conn, "t": t}


def _mapping(p, *cols):
    return {str(p["port"]): {c["id"]: c["id"] for c in cols}}


def _stacked(client, admin_id, made, p):
    d = _dash(client, admin_id, made, p["port"])
    r = _widget(client, admin_id, d, mapping=_mapping(p, p["when"], p["conn"]),
                chart={"type": "stacked", "dimension": p["when"]["id"],
                       "period": "month", "split": p["conn"]["id"]})
    assert r.status_code == 200, r.text
    return d, r.json()["widget"]["id"]


def _grouped(client, admin_id, made, p, d=None):
    d = d or _dash(client, admin_id, made, p["port"])
    r = _widget(client, admin_id, d, mapping=_mapping(p, p["conn"]),
                chart={"type": "vbar", "dimension": p["conn"]["id"]})
    assert r.status_code == 200, r.text
    return d, r.json()["widget"]["id"]


def _guinea_reads(client, admin_id, guinea_id, p, d, *, customers=True):
    """guinea views the portfolio board and the dashboard; the customers
    board only when asked."""
    join_primary_env(client, guinea_id)
    r = client.post(f"/api/boards/{p['port']}/members",
                    json={"actor_id": admin_id, "user_id": guinea_id, "role": "viewer"})
    assert r.status_code == 200, r.text
    r = client.post(f"/api/dashboards/{d['id']}/members", headers=AS(admin_id),
                    json={"user_id": guinea_id, "role": "viewer"})
    assert r.status_code == 200, r.text
    if customers:
        r = client.post(f"/api/boards/{p['cust']}/members",
                        json={"actor_id": admin_id, "user_id": guinea_id, "role": "viewer"})
        assert r.status_code == 200, r.text


# ── 1 · the portfolio chart itself ─────────────────────────────────────────

@pytest.mark.parametrize("two_way", [False, True], ids=["one_way", "two_way"])
def test_contracts_by_month_stack_into_one_segment_per_linked_customer(
        client, admin_id, made, two_way):
    """End to end, the way prod's chart reads: months on the axis in calendar
    order with the empty February drawn, a segment per customer named by its
    title and keyed by its id, an unlinked contract under "ללא ערך", and the
    contract linked to both customers counted in both — flagged as overlap.
    A two-way column keeps its links in ItemLink rows rather than the cell,
    so it is run both ways."""
    p = _portfolio(client, admin_id, made, two_way=two_way)
    d, wid = _stacked(client, admin_id, made, p)
    out = _chart(client, admin_id, d, wid).json()
    assert out["state"] == "ok", out
    assert [c["label"] for c in out["categories"]] == ["ינואר 2027", "פברואר 2027", "מרץ 2027"]
    by = {s["key"]: (s["label"], s["points"]) for s in out["series"]}
    assert by == {
        f"m::{p['a']}": ("עיר A", [1, 0, 1]),
        f"m::{p['b']}": (SECRET, [0, 0, 2]),
        "m::__none__": ("ללא ערך", [0, 0, 1]),
    }, by
    assert out["overlap"] is True, out


def test_a_chart_grouped_by_the_linked_customer_has_a_bar_per_customer(
        client, admin_id, made):
    p = _portfolio(client, admin_id, made)
    d, wid = _grouped(client, admin_id, made, p)
    out = _chart(client, admin_id, d, wid).json()
    assert out["state"] == "ok", out
    cats = {c["key"]: c["label"] for c in out["categories"]}
    assert cats == {str(p["a"]): "עיר A", str(p["b"]): SECRET, "__none__": "ללא ערך"}, cats
    keys = [c["key"] for c in out["categories"]]
    got = dict(zip(keys, out["series"][0]["points"]))
    assert got == {str(p["a"]): 2, str(p["b"]): 2, "__none__": 1}, got
    assert out["overlap"] is True


# ── 2 · a click opens that customer's contracts ────────────────────────────

def test_a_drill_down_by_a_linked_item_id_opens_exactly_its_contracts(
        client, admin_id, made):
    p = _portfolio(client, admin_id, made)
    d, wid = _grouped(client, admin_id, made, p)
    assert _titles(_drill(client, admin_id, d, wid, str(p["a"]))) == ["חוזה 1", "חוזה 2"]
    assert _titles(_drill(client, admin_id, d, wid, str(p["b"]))) == ["חוזה 2", "חוזה 3"]
    assert _titles(_drill(client, admin_id, d, wid, "__none__")) == ["חוזה 4"]


def test_a_click_on_one_customers_segment_of_march_opens_only_those_contracts(
        client, admin_id, made):
    p = _portfolio(client, admin_id, made)
    d, wid = _stacked(client, admin_id, made, p)
    r = _drill(client, admin_id, d, wid, "2027-03", f"m::{p['b']}")
    assert _titles(r) == ["חוזה 2", "חוזה 3"]
    assert r.json()["records"] == 2
    r = _drill(client, admin_id, d, wid, "2027-01", f"m::{p['b']}")
    assert _titles(r) == []


# ── 3 · the customers board is a board the chart reads ─────────────────────

def test_a_reader_without_the_customers_board_gets_the_chart_blocked(
        client, admin_id, guinea_id, made):
    """guinea may read the portfolio and the dashboard but was never given
    «לקוחות». The names on the axis come from that board, so the chart is
    blocked, says no customer's name, and its drill-down opens nothing. The
    admin's chart, over the same widget, still computes."""
    p = _portfolio(client, admin_id, made)
    d, wid_stacked = _stacked(client, admin_id, made, p)
    _d, wid_grouped = _grouped(client, admin_id, made, p, d)
    _guinea_reads(client, admin_id, guinea_id, p, d, customers=False)

    assert _chart(client, admin_id, d, wid_grouped).json()["state"] == "ok"
    for wid in (wid_stacked, wid_grouped):
        r = _chart(client, guinea_id, d, wid)
        out = r.json()
        assert out["state"] == "blocked", out
        assert out["categories"] == [] and out["series"] == [], out
        assert "עיר A" not in r.text and SECRET not in r.text, r.text
    for cat, ser in ((str(p["a"]), None), (str(p["b"]), None), ("__none__", None)):
        r = _drill(client, guinea_id, d, wid_grouped, cat, ser)
        assert "עיר A" not in r.text and SECRET not in r.text, r.text
        if r.status_code == 200:
            assert not r.json().get("rows"), r.text
            assert not r.json().get("records"), r.text
        else:
            assert r.status_code in (403, 404), r.text
    r = _drill(client, guinea_id, d, wid_stacked, "2027-03", f"m::{p['a']}")
    if r.status_code == 200:
        assert not r.json().get("rows"), r.text
    else:
        assert r.status_code in (403, 404), r.text


# ── 4 · a linked item the reader may not see is not linked, for them ───────

def test_a_linked_item_closed_to_the_reader_is_nowhere_in_their_chart(
        client, admin_id, guinea_id, made):
    """B is closed to guinea by item permission. Their cell shows only A, so
    their chart must too: B's name and id are in no category, no series, no
    part of the response; חוזה 3, linked only to B, is "ללא ערך" with חוזה 4;
    and nothing is flagged as overlap, because for guinea nothing overlaps."""
    p = _portfolio(client, admin_id, made)
    d, wid_stacked = _stacked(client, admin_id, made, p)
    _d, wid_grouped = _grouped(client, admin_id, made, p, d)
    _guinea_reads(client, admin_id, guinea_id, p, d)
    r = client.post(f"/api/tasks/{p['b']}/permissions", headers=AS(admin_id),
                    json={"user_id": guinea_id, "perm": "none"})
    assert r.status_code == 200, r.text

    r = _chart(client, guinea_id, d, wid_grouped)
    out = r.json()
    assert SECRET not in r.text, r.text
    assert out["state"] == "ok", out
    keys = [c["key"] for c in out["categories"]]
    assert sorted(keys) == sorted([str(p["a"]), "__none__"]), out["categories"]
    got = dict(zip(keys, out["series"][0]["points"]))
    assert got == {str(p["a"]): 2, "__none__": 2}, got
    assert not out.get("overlap"), out

    r = _chart(client, guinea_id, d, wid_stacked)
    out = r.json()
    assert SECRET not in r.text, r.text
    assert out["state"] == "ok", out
    by = {s["key"]: s["points"] for s in out["series"]}
    assert by == {f"m::{p['a']}": [1, 0, 1], "m::__none__": [0, 0, 2]}, by


def test_a_drill_down_by_a_hidden_linked_item_opens_nothing(
        client, admin_id, guinea_id, made):
    """The id is guessable — it is a plain item id — so the drill-down must
    not hand over the contracts behind it; and the contract whose only link
    is hidden is where guinea's chart put it, under "ללא ערך"."""
    p = _portfolio(client, admin_id, made)
    d, wid_stacked = _stacked(client, admin_id, made, p)
    _d, wid_grouped = _grouped(client, admin_id, made, p, d)
    _guinea_reads(client, admin_id, guinea_id, p, d)
    r = client.post(f"/api/tasks/{p['b']}/permissions", headers=AS(admin_id),
                    json={"user_id": guinea_id, "perm": "none"})
    assert r.status_code == 200, r.text

    r = _drill(client, guinea_id, d, wid_grouped, str(p["b"]))
    assert SECRET not in r.text, r.text
    assert _titles(r) == []
    r = _drill(client, guinea_id, d, wid_stacked, "2027-03", f"m::{p['b']}")
    assert SECRET not in r.text, r.text
    assert _titles(r) == []
    assert _titles(_drill(client, guinea_id, d, wid_grouped, "__none__")) == ["חוזה 3", "חוזה 4"]
    assert _titles(_drill(client, guinea_id, d, wid_grouped, str(p["a"]))) == ["חוזה 1", "חוזה 2"]


# ── 5 · the name is the one the cell shows ─────────────────────────────────

def test_a_display_field_names_the_customer_and_falls_back_to_the_title_where_closed(
        client, admin_id, guinea_id, made):
    """The column shows each customer by its "שם מלא", so the chart does too —
    unless "שם מלא" is closed to the reader, who then sees the title, as
    their chip does, and not a word of the full name."""
    p = _portfolio(client, admin_id, made)
    full = _add_col(client, p["cust"], admin_id, {"type": "text", "title": "שם מלא"})
    r = client.patch(f"/api/tasks/{p['a']}", json={"user_id": admin_id,
                                                  "custom_fields": {full["id"]: "עיר A - מועצה מקומית"}})
    assert r.status_code == 200, r.text
    cols = client.get(f"/api/boards/{p['port']}").json()["columns"]
    for c in cols:
        if c["id"] == p["conn"]["id"]:
            c["connect"] = dict(c.get("connect") or {}, display_field=full["id"])
    r = client.patch(f"/api/boards/{p['port']}", json={"actor_id": admin_id, "columns": cols})
    assert r.status_code == 200, r.text

    d, wid = _grouped(client, admin_id, made, p)
    _guinea_reads(client, admin_id, guinea_id, p, d)

    def labels(uid):
        return {c["key"]: c["label"] for c in _chart(client, uid, d, wid).json()["categories"]}

    assert labels(admin_id)[str(p["a"])] == "עיר A - מועצה מקומית"
    assert labels(guinea_id)[str(p["a"])] == "עיר A - מועצה מקומית"
    # B has no full name: its title stands in, as on its chip
    assert labels(admin_id)[str(p["b"])] == SECRET

    r = client.post(f"/api/boards/{p['cust']}/columns/{full['id']}/permissions",
                    headers=AS(admin_id), json={"user_id": guinea_id, "perm": "none"})
    assert r.status_code == 200, r.text
    r = _chart(client, guinea_id, d, wid)
    assert "מועצה מקומית" not in r.text, r.text
    assert {c["key"]: c["label"] for c in r.json()["categories"]}[str(p["a"])] == "עיר A"
    # …and the admin, who may read it, still sees the full name
    assert labels(admin_id)[str(p["a"])] == "עיר A - מועצה מקומית"


# ── 6 · what is still refused, and how it says so ──────────────────────────

def test_a_text_column_is_still_refused_and_the_refusal_names_the_linked_board_column(
        client, admin_id, made):
    p = _portfolio(client, admin_id, made)
    note = _add_col(client, p["port"], admin_id, {"type": "text", "title": "הערה"})
    d = _dash(client, admin_id, made, p["port"])
    r = _widget(client, admin_id, d, mapping=_mapping(p, note),
                chart={"type": "vbar", "dimension": note["id"]})
    assert r.status_code == 400, r.text
    assert r.json()["detail"] == ('לא ניתן לקבץ לפי "הערה" — קיבוץ אפשרי לפי סטטוס, '
                                  "רשימה נפתחת, אדם, תאריך, סימון או קישור בין לוחות"), r.text
    r = _widget(client, admin_id, d, mapping=_mapping(p, p["when"], note),
                chart={"type": "stacked", "dimension": p["when"]["id"], "split": note["id"]})
    assert r.status_code == 400, r.text
    assert r.json()["detail"].startswith('לא ניתן לפצל לפי "הערה" —'), r.text
    assert r.json()["detail"].endswith("סימון או קישור בין לוחות"), r.text


def test_splitting_by_the_connect_column_the_bars_are_grouped_by_is_refused(
        client, admin_id, made):
    p = _portfolio(client, admin_id, made)
    d = _dash(client, admin_id, made, p["port"])
    r = _widget(client, admin_id, d, mapping=_mapping(p, p["conn"]),
                chart={"type": "stacked", "dimension": p["conn"]["id"],
                       "split": p["conn"]["id"]})
    assert r.status_code == 400, r.text


# ── 7 · no query per contract ──────────────────────────────────────────────

def test_the_chart_reads_the_links_in_a_batch_not_one_query_per_contract(
        client, admin_id, made):
    """Prod's portfolio has thousands of contracts. Names and visibility are
    prefetched per chart, so sixty more linked contracts cost no more
    queries."""
    from sqlalchemy import event
    import main as cityos_main

    p = _portfolio(client, admin_id, made)
    d, wid = _grouped(client, admin_id, made, p)
    n = [0]

    def count(*_a, **_k):
        n[0] += 1

    event.listen(cityos_main.engine, "before_cursor_execute", count)
    try:
        _chart(client, admin_id, d, wid)
        small = n[0]
        event.remove(cityos_main.engine, "before_cursor_execute", count)
        for i in range(60):
            _item(client, p["port"], admin_id, f"חוזה נוסף {i}",
                  {p["when"]["id"]: "2027-02-01", p["conn"]["id"]: [p["a"], p["b"]]})
        event.listen(cityos_main.engine, "before_cursor_execute", count)
        n[0] = 0
        out = _chart(client, admin_id, d, wid).json()
        big = n[0]
    finally:
        if event.contains(cityos_main.engine, "before_cursor_execute", count):
            event.remove(cityos_main.engine, "before_cursor_execute", count)
    # each new contract is linked to both customers and counts under each
    got = dict(zip([c["key"] for c in out["categories"]], out["series"][0]["points"]))
    assert got == {str(p["a"]): 62, str(p["b"]): 62, "__none__": 1}, got
    assert big <= small + 3, f"4 contracts: {small} queries, 64 contracts: {big}"
