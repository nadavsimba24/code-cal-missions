"""A chart can be stacked by a column of the board, over a date column by month.

The chart that asked for this is monday's "פורטפוליו" — contracts by month,
stacked by authority: the X axis is a DATE COLUMN of the board bucketed by
month, and every bar is split into its cities, a status column of about
nineteen labels. Before this the chart could not be built here at all:

· a date COLUMN as the dimension fell to the ordinary category sort and came
  out in Hebrew label order — "אוגוסט 2027" before "פברואר 2027" — with the
  empty months simply missing, which is a different chart that still looks
  like the right one (R06 "תאריך תמיד כרונולוגי", R07 fill the gaps);
· the split offered only group, status, person and source board, so a city
  column was nowhere to choose;
· and at the old cap of ten series nineteen cities were refused as
  "too_many" outright.

What is pinned here, each for that reason: a date column is a calendar axis
whatever the sort settings say; a split may name a groupable column of the
board, resolved per source board through the mapping, and is refused by name
when it is missing or of a kind nobody can split by; a click on a segment
opens only that city's records; with one measure the legend reads the bare
value ("אבן יהודה", as monday's does); a status column's own option colours
paint its series; and nineteen cities draw.

The editor's half — the split list offering the board's columns — is
tests/frontend/dashboard_split_by_column.mjs, driven from the bottom of this
file.

Every board and dashboard here is made by the test and deleted when it ends.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "dashboard_split_by_column.mjs"

COUNT = [{"key": "m", "calc": "count"}]
CITIES = ["אבן יהודה", "אילת", "אשדוד", "באר שבע", "בית שמש", "חדרה", "חולון",
          "חיפה", "טבריה", "ירושלים", "כפר סבא", "נתניה", "עכו", "עפולה",
          "פתח תקווה", "צפת", "קריית שמונה", "רחובות", "תל אביב"]
# monday's own status colours, one per city, so no two series share one.
COLOURS = ["#00c875", "#e2445c", "#fdab3d", "#579bfc", "#ffcb00", "#0073ea",
           "#9cd326", "#ff642e", "#037f4c", "#bb3354", "#784bd1", "#66ccff",
           "#ff158a", "#7f5347", "#cab641", "#225091", "#ffadad", "#175a63",
           "#333333"]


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
    return client.get(f"/api/boards/{bid}").json()["columns"][-1]


def _item(client, bid, admin_id, title, cf):
    tid = client.post("/api/tasks", json={"board_id": bid, "title": title,
                                          "user_id": admin_id}).json()["id"]
    r = client.patch(f"/api/tasks/{tid}", json={"user_id": admin_id, "custom_fields": cf})
    assert r.status_code == 200, r.text
    return tid


def _env(client, admin_id):
    for e in client.get("/api/environments", headers=AS(admin_id)).json()["environments"]:
        if e.get("is_primary"):
            return e["id"]


def _dash(client, admin_id, made, sources):
    r = client.post("/api/dashboards", headers=AS(admin_id),
                    json={"environment_id": _env(client, admin_id), "name": "פורטפוליו",
                          "sources": [{"board_id": b, "groups": None} for b in sources]})
    assert r.status_code == 200, r.text
    made["dashes"].append(r.json()["id"])
    return r.json()


def _fresh(client, admin_id, d):
    return client.get(f"/api/dashboards/{d['id']}", headers=AS(admin_id)).json()


def _widget(client, admin_id, d, **kw):
    return client.post(f"/api/dashboards/{d['id']}/widgets", headers=AS(admin_id),
                       json={"config_version": _fresh(client, admin_id, d)["config_version"],
                             "type": "chart", "title": "חוזים לפי חודש", **kw})


def _chart(client, admin_id, d, wid):
    r = client.post(f"/api/dashboards/{d['id']}/widgets/{wid}/chart",
                    headers=AS(admin_id), json={})
    assert r.status_code == 200, r.text
    return r.json()


def _portfolio_board(client, admin_id, made, name="חוזים", cities=CITIES[:3],
                     colours=COLOURS[:3]):
    """A board shaped like the monday one: a contract date and a city."""
    bid = _board(client, admin_id, made, name)
    when = _add_col(client, bid, admin_id, {"type": "date", "title": "תאריך חוזה"})
    city = _add_col(client, bid, admin_id, {
        "type": "status", "title": "רשות",
        "options": [{"label": c, "color": k} for c, k in zip(cities, colours)]})
    return bid, when, city


def _months(out):
    return [c["label"] for c in out["categories"]]


# ── 1 · a date column is a calendar ────────────────────────────────────────

def test_a_date_column_axis_runs_in_calendar_order_with_the_empty_months_filled(
        client, admin_id, made):
    """Alphabetically "אוגוסט" < "אפריל" < "פברואר", which is exactly the
    order the chart used to draw; and March, May, June and July had no
    contract, so they were not on it at all."""
    bid, when, _city = _portfolio_board(client, admin_id, made)
    for day in ("2027-08-03", "2027-02-10", "2027-04-21", "2027-02-11"):
        _item(client, bid, admin_id, day, {when["id"]: day})
    d = _dash(client, admin_id, made, [bid])
    want = ["פברואר 2027", "מרץ 2027", "אפריל 2027", "מאי 2027", "יוני 2027",
            "יולי 2027", "אוגוסט 2027"]
    for sort in ({}, {"sort": "label", "direction": "desc"},
                 {"sort": "value", "direction": "desc"},
                 {"sort": "value", "direction": "asc"}):
        r = _widget(client, admin_id, d, metrics=COUNT,
                    mapping={str(bid): {when["id"]: when["id"]}},
                    chart={"type": "vbar", "dimension": when["id"],
                           "period": "month", **sort})
        assert r.status_code == 200, r.text
        out = _chart(client, admin_id, d, r.json()["widget"]["id"])
        assert out["state"] == "ok", out
        assert _months(out) == want, f"{sort}: {_months(out)}"
        assert out["series"][0]["points"] == [2, 0, 1, 0, 0, 0, 1], sort


# ── 2 · a split by a column of the board ───────────────────────────────────

def test_a_chart_is_stacked_by_a_status_column_of_the_board(client, admin_id, made):
    """The portfolio chart itself: months along the axis, a segment per city.
    Each cell shape a status column really holds — a bare label, and the
    whole {id,label,color} option a form or a monday import writes — lands
    in its city."""
    bid, when, city = _portfolio_board(client, admin_id, made)
    opt = {o["label"]: o for o in city["options"]}
    _item(client, bid, admin_id, "א1", {when["id"]: "2027-01-05", city["id"]: "אבן יהודה"})
    _item(client, bid, admin_id, "א2", {when["id"]: "2027-01-20", city["id"]: "אבן יהודה"})
    _item(client, bid, admin_id, "ב1", {when["id"]: "2027-01-09", city["id"]: dict(opt["אילת"])})
    _item(client, bid, admin_id, "ב2", {when["id"]: "2027-03-01", city["id"]: "אילת"})
    d = _dash(client, admin_id, made, [bid])
    r = _widget(client, admin_id, d, metrics=COUNT,
                mapping={str(bid): {when["id"]: when["id"], city["id"]: city["id"]}},
                chart={"type": "stacked", "dimension": when["id"], "period": "month",
                       "split": city["id"]})
    assert r.status_code == 200, r.text
    out = _chart(client, admin_id, d, r.json()["widget"]["id"])
    assert out["state"] == "ok", out
    assert _months(out) == ["ינואר 2027", "פברואר 2027", "מרץ 2027"]
    by = {s["label"]: s["points"] for s in out["series"]}
    assert by == {"אבן יהודה": [2, 0, 0], "אילת": [1, 0, 1]}, by


def test_a_column_split_is_resolved_on_each_source_board_through_the_mapping(
        client, admin_id, made):
    """Two boards each have their own "רשות" column, with different ids. The
    widget names the split by the first one's id and the mapping says which
    column that is on the second — so both boards' Eilat contracts are one
    segment, not one per board."""
    b1, w1, c1 = _portfolio_board(client, admin_id, made, "חוזים צפון")
    b2, w2, c2 = _portfolio_board(client, admin_id, made, "חוזים דרום")
    assert c1["id"] != c2["id"]
    _item(client, b1, admin_id, "צ", {w1["id"]: "2027-05-02", c1["id"]: "אילת"})
    _item(client, b2, admin_id, "ד", {w2["id"]: "2027-05-09", c2["id"]: "אילת"})
    _item(client, b2, admin_id, "ד2", {w2["id"]: "2027-05-10", c2["id"]: "אשדוד"})
    d = _dash(client, admin_id, made, [b1, b2])
    r = _widget(client, admin_id, d, metrics=COUNT,
                mapping={str(b1): {w1["id"]: w1["id"], c1["id"]: c1["id"]},
                         str(b2): {w1["id"]: w2["id"], c1["id"]: c2["id"]}},
                chart={"type": "stacked", "dimension": w1["id"], "period": "month",
                       "split": c1["id"]})
    assert r.status_code == 200, r.text
    out = _chart(client, admin_id, d, r.json()["widget"]["id"])
    by = {s["label"]: s["points"] for s in out["series"]}
    assert by == {"אילת": [2], "אשדוד": [1]}, by


def test_a_split_by_a_column_the_board_does_not_have_is_refused_by_name(
        client, admin_id, made):
    bid, when, _city = _portfolio_board(client, admin_id, made)
    d = _dash(client, admin_id, made, [bid])
    r = _widget(client, admin_id, d, metrics=COUNT,
                mapping={str(bid): {when["id"]: when["id"]}},
                chart={"type": "stacked", "dimension": when["id"],
                       "split": "col_that_is_not_there"})
    assert r.status_code == 400, r.text
    assert r.json()["detail"] == "העמודה שנבחרה לפיצול אינה קיימת בלוח המקור"


def test_a_split_by_a_free_text_column_is_refused_and_says_which(
        client, admin_id, made):
    """A series per free-text value is a legend with an entry per record —
    the chart R06 bars as a dimension, turned sideways."""
    bid, when, _city = _portfolio_board(client, admin_id, made)
    note = _add_col(client, bid, admin_id, {"type": "text", "title": "הערה"})
    d = _dash(client, admin_id, made, [bid])
    r = _widget(client, admin_id, d, metrics=COUNT,
                mapping={str(bid): {when["id"]: when["id"], note["id"]: note["id"]}},
                chart={"type": "stacked", "dimension": when["id"], "split": note["id"]})
    assert r.status_code == 400, r.text
    assert r.json()["detail"].startswith('לא ניתן לפצל לפי "הערה" —'), r.text


def test_splitting_by_the_column_that_is_the_axis_is_still_refused(
        client, admin_id, made):
    bid, _when, city = _portfolio_board(client, admin_id, made)
    d = _dash(client, admin_id, made, [bid])
    r = _widget(client, admin_id, d, metrics=COUNT,
                mapping={str(bid): {city["id"]: city["id"]}},
                chart={"type": "stacked", "dimension": city["id"], "split": city["id"]})
    assert r.status_code == 400, r.text
    assert "אותו שדה" in r.json()["detail"]


def test_a_pie_is_still_not_split_even_by_a_column(client, admin_id, made):
    """R06 — "עוגה ודונאט משתמשות במדד אחד וללא פיצול נוסף"."""
    bid, when, city = _portfolio_board(client, admin_id, made)
    d = _dash(client, admin_id, made, [bid])
    for kind in ("pie", "donut"):
        r = _widget(client, admin_id, d, metrics=COUNT,
                    mapping={str(bid): {when["id"]: when["id"], city["id"]: city["id"]}},
                    chart={"type": kind, "dimension": when["id"], "split": city["id"]})
        assert r.status_code == 400, f"{kind}: {r.text}"
        assert "פיצול" in r.json()["detail"]


def test_a_click_on_a_city_segment_opens_only_that_citys_contracts(
        client, admin_id, made):
    """DASH-26.3 — "לחיצה על מקטע תזהה את הקטגוריה, הסדרה והמדד שלו". The
    drill-down narrows by the split COLUMN, or a click on Eilat's slice of
    January would open the whole January bar."""
    bid, when, city = _portfolio_board(client, admin_id, made)
    _item(client, bid, admin_id, "ינואר אבן יהודה", {when["id"]: "2027-01-05",
                                                    city["id"]: "אבן יהודה"})
    _item(client, bid, admin_id, "ינואר אילת", {when["id"]: "2027-01-06",
                                               city["id"]: "אילת"})
    _item(client, bid, admin_id, "ינואר אילת 2", {when["id"]: "2027-01-07",
                                                 city["id"]: "אילת"})
    _item(client, bid, admin_id, "פברואר אילת", {when["id"]: "2027-02-07",
                                                city["id"]: "אילת"})
    d = _dash(client, admin_id, made, [bid])
    w = _widget(client, admin_id, d, metrics=COUNT,
                mapping={str(bid): {when["id"]: when["id"], city["id"]: city["id"]}},
                chart={"type": "stacked", "dimension": when["id"], "period": "month",
                       "split": city["id"]}).json()["widget"]
    out = _chart(client, admin_id, d, w["id"])
    jan = next(c for c in out["categories"] if c["label"] == "ינואר 2027")
    eilat = next(s for s in out["series"] if s["label"] == "אילת")
    assert eilat["key"] == "m::אילת"
    r = client.post(f"/api/dashboards/{d['id']}/widgets/{w['id']}/records",
                    headers=AS(admin_id),
                    json={"category": jan["key"], "series": eilat["key"]})
    assert r.status_code == 200, r.text
    page = r.json()
    assert page["records"] == 2
    assert {x["title"] for x in page["rows"]} == {"ינואר אילת", "ינואר אילת 2"}


# ── 4 · the legend reads the value ─────────────────────────────────────────

def test_with_one_measure_a_segment_is_named_by_its_city_alone_and_with_two_it_is_not(
        client, admin_id, made):
    """monday's legend reads "אבן יהודה". "ספירה · אבן יהודה" nineteen times
    over says "ספירה" nineteen times and nothing else. With two measures the
    prefix is the only thing telling "ספירה · X" from "סכום · X", so it
    stays."""
    bid, when, city = _portfolio_board(client, admin_id, made)
    amount = _add_col(client, bid, admin_id, {"type": "number", "title": "סכום חוזה"})
    _item(client, bid, admin_id, "א", {when["id"]: "2027-01-05", city["id"]: "אבן יהודה",
                                      amount["id"]: 100})
    d = _dash(client, admin_id, made, [bid])
    base = {str(bid): {when["id"]: when["id"], city["id"]: city["id"]}}
    chart = {"type": "vbar", "dimension": when["id"], "split": city["id"]}
    one = _widget(client, admin_id, d, metrics=COUNT, mapping=base, chart=chart)
    assert one.status_code == 200, one.text
    out = _chart(client, admin_id, d, one.json()["widget"]["id"])
    assert [s["label"] for s in out["series"]] == ["אבן יהודה"]

    two = _widget(client, admin_id, d,
                  mapping={str(bid): dict(base[str(bid)], amount=amount["id"])},
                  metrics=[{"key": "m", "calc": "count"},
                           {"key": "s", "field": "amount", "calc": "sum"}],
                  chart=chart)
    assert two.status_code == 200, two.text
    out2 = _chart(client, admin_id, d, two.json()["widget"]["id"])
    labels = sorted(s["label"] for s in out2["series"])
    assert len(labels) == 2
    assert all(lbl.endswith(" · אבן יהודה") for lbl in labels), labels
    assert labels[0] != labels[1]


# ── 5 · the city keeps its colour ──────────────────────────────────────────

def test_a_status_column_split_paints_each_city_in_its_own_option_colour(
        client, admin_id, made):
    """DASH-22.2 — "ברירת המחדל לצבעי סטטוס תילקח מהלוח". A stack whose
    segments ignore the colours the board shows its cities in is a chart that
    has to be learned twice."""
    bid, when, city = _portfolio_board(client, admin_id, made)
    for c in CITIES[:3]:
        _item(client, bid, admin_id, c, {when["id"]: "2027-01-05", city["id"]: c})
    d = _dash(client, admin_id, made, [bid])
    w = _widget(client, admin_id, d, metrics=COUNT,
                mapping={str(bid): {when["id"]: when["id"], city["id"]: city["id"]}},
                chart={"type": "stacked", "dimension": when["id"],
                       "split": city["id"]}).json()["widget"]
    out = _chart(client, admin_id, d, w["id"])
    got = {s["label"]: s["color"].lower() for s in out["series"]}
    assert got == {c: k.lower() for c, k in zip(CITIES[:3], COLOURS[:3])}, got


# ── 3 · nineteen cities draw ───────────────────────────────────────────────

def test_nineteen_cities_draw_where_ten_were_once_the_limit(client, admin_id, made):
    """The portfolio chart had nineteen authorities. Under the old cap of ten
    it came back "too_many" and drew nothing."""
    bid, when, city = _portfolio_board(client, admin_id, made, cities=CITIES,
                                       colours=COLOURS)
    for i, c in enumerate(CITIES):
        _item(client, bid, admin_id, c, {when["id"]: f"2027-{(i % 12) + 1:02d}-10",
                                         city["id"]: c})
    d = _dash(client, admin_id, made, [bid])
    w = _widget(client, admin_id, d, metrics=COUNT,
                mapping={str(bid): {when["id"]: when["id"], city["id"]: city["id"]}},
                chart={"type": "stacked", "dimension": when["id"], "period": "month",
                       "split": city["id"]}).json()["widget"]
    out = _chart(client, admin_id, d, w["id"])
    assert out["state"] == "ok", out
    assert len(out["categories"]) == 12
    assert {s["label"] for s in out["series"]} == set(CITIES)
    assert sum(sum(s["points"]) for s in out["series"]) == len(CITIES)
    assert len({s["color"].lower() for s in out["series"]}) == len(CITIES)


def test_nineteen_values_of_a_colourless_column_take_nineteen_palette_colours(
        client, admin_id, made):
    """A dropdown carries no colours, so its series fall to the shared
    palette — which now holds at least 25, so nineteen cities never share
    one by cycling round it."""
    bid, when, _city = _portfolio_board(client, admin_id, made)
    dd = _add_col(client, bid, admin_id, {"type": "dropdown", "title": "עיר",
                                          "options": list(CITIES)})
    for c in CITIES:
        _item(client, bid, admin_id, c, {when["id"]: "2027-06-10", dd["id"]: [c]})
    d = _dash(client, admin_id, made, [bid])
    w = _widget(client, admin_id, d, metrics=COUNT,
                mapping={str(bid): {when["id"]: when["id"], dd["id"]: dd["id"]}},
                chart={"type": "stacked", "dimension": when["id"],
                       "split": dd["id"]}).json()["widget"]
    out = _chart(client, admin_id, d, w["id"])
    assert out["state"] == "ok", out
    assert {s["label"] for s in out["series"]} == set(CITIES)
    assert len({s["color"].lower() for s in out["series"]}) == len(CITIES)


# ── the editor ─────────────────────────────────────────────────────────────

def test_the_editor_offers_the_boards_columns_as_a_split():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
