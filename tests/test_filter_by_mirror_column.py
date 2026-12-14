"""סינון לפי עמודת מראה — הלוח מסנן לפי מה שהעמודה מציגה, לא לפי מה שנשמר בה.

A mirror column is the most common way a board shows "which רשות", "which
contractor", "what stage the parent project is at": a connect column points at
an item on another board, and the mirror shows one of that item's fields. The
free-text search already reads it (tests/test_search_reads_the_whole_row.py).
The filter did not offer it at all — the column was drawn, its values were in
every row, and neither the column panel nor סינון מתקדם had a row for it.

The rule pinned here has three parts, each a way the two engines could agree
on the wrong answer:

  * **A mirror cell is a LIST.** A row linked to two items shows two values,
    so "שווה ל עיריית חיפה" means "one of the linked items is עיריית חיפה" and
    "לא שווה ל" is its exact negation. Read as text, the list came back as its
    repr and "מכיל text" matched every row on the board.
  * **The server evaluates the computed value, not the stored one.** A mirror
    stores nothing — custom_fields holds nothing (or a stale leftover) under
    its id — so a server that matched what is stored would answer every rule
    as if every cell were empty. On a board large enough for the server to do
    the filtering, that is the whole of what the screen shows.
  * **Only what this reader may see.** A mirror column whose permission is
    'none' is not one they may filter by — the surviving rows would be the
    answer the column was withheld to keep from them — and a linked item they
    may not open contributes nothing to the match, as it contributes nothing
    to the cell they see.

The browser's half (advCell / advRuleMatch / colFilterChips / qfCounts) is
pinned by tests/frontend/filter_by_mirror_column.mjs, driven at the bottom.
"""
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
import filter_ast as F  # noqa: E402

HARNESS = ROOT / "tests" / "frontend" / "filter_by_mirror_column.mjs"
TODAY = "2026-12-14"
FIELDS = {"c_mir": "mirror"}


def _cell(v):
    return F._cell({"title": "x", "custom_fields": {"c_mir": v}}, "c_mir", "mirror", 0)


def _m(v, op, value=None):
    rule = {"type": "rule", "field": "c_mir", "operator": op,
            "value": value, "value2": None}
    return F.match_rule({"title": "x", "custom_fields": {"c_mir": v}},
                        rule, FIELDS, TODAY, 0, None)


def E(*texts):
    """A computed mirror cell, in the shape _mirror_cells hands the board."""
    return [{"item_id": 100 + i, "text": t, "color": None} for i, t in enumerate(texts)]


# ── the tables ─────────────────────────────────────────────────────────────
def test_a_mirror_column_is_a_kind_the_filter_can_ask_about():
    assert F.KINDS.get("mirror") == "mirror"


def test_a_mirror_takes_the_questions_a_text_column_takes_in_the_same_order():
    """A mirror is read as the text it displays, so the operators are the text
    operators — and in the same order, because the order IS the menu."""
    assert F.OPS.get("mirror") == ("eq", "ne", "has", "nhas", "empty", "filled")
    assert F.OPS["mirror"] == F.OPS["text"]


def _js_adv_ops():
    """ADV_OPS as the browser evaluates it — including a `ADV_OPS.mirror = …`
    written after the table, which a text parser of the literal would miss."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS), "--dump-tables"],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_the_browser_offers_a_mirror_the_same_operators_in_the_same_order():
    """One table in Python, one in JavaScript. A rule built in the browser on
    an operator the server does not list for the kind is either refused or
    answered differently on the two sides of the wire."""
    js = _js_adv_ops()
    assert js["kinds"].get("mirror") == "mirror"
    assert tuple(js["ops"].get("mirror") or ()) == F.OPS["mirror"]


# ── the cell reads as the list of what it shows ────────────────────────────
def test_a_mirror_cell_reads_as_the_texts_it_shows_and_not_as_its_repr():
    assert _cell(E("עיריית חיפה", "עיריית עכו")) == ["עיריית חיפה", "עיריית עכו"]


def test_an_entry_with_no_text_is_not_a_value():
    """A linked item whose mirrored field is blank contributes an entry with
    nothing in it; counted as a value it would make an empty row "filled"."""
    assert _cell(E("עיריית חיפה", "", "  ")) == ["עיריית חיפה"]
    assert _cell([{"text": None, "color": None}]) == []


def test_a_bare_string_in_the_list_is_read_as_its_own_text():
    assert _cell(["עיריית חיפה", {"text": "עיריית עכו", "color": "#00c875"}]) \
        == ["עיריית חיפה", "עיריית עכו"]


def test_a_cell_with_nothing_linked_is_empty():
    assert F.is_empty(_cell([]))
    assert F.is_empty(_cell(None))


# ── each operator ──────────────────────────────────────────────────────────
def test_equal_means_one_of_the_linked_items_shows_it():
    assert _m(E("עיריית חיפה"), "eq", "עיריית חיפה") is True
    assert _m(E("עיריית עכו", "עיריית חיפה"), "eq", "עיריית חיפה") is True
    assert _m(E("עיריית עכו"), "eq", "עיריית חיפה") is False
    # whole value, not a part of one
    assert _m(E("עיריית חיפה"), "eq", "חיפה") is False


def test_not_equal_is_the_exact_negation_of_equal():
    for cell in (E("עיריית חיפה"), E("עיריית עכו", "עיריית חיפה"),
                 E("עיריית עכו"), [], None):
        assert _m(cell, "eq", "עיריית חיפה") is not _m(cell, "ne", "עיריית חיפה")


def test_contains_finds_the_word_inside_any_one_of_the_values():
    assert _m(E("עיריית עכו", "עיריית חיפה"), "has", "חיפה") is True
    assert _m(E("עיריית עכו"), "has", "חיפה") is False
    assert _m([], "has", "חיפה") is False


def test_does_not_contain_is_the_exact_negation_of_contains():
    for cell in (E("עיריית חיפה"), E("עיריית עכו", "עיריית חיפה"),
                 E("עיריית עכו"), [], None):
        assert _m(cell, "has", "חיפה") is not _m(cell, "nhas", "חיפה")


def test_the_case_of_what_was_typed_does_not_decide_the_answer():
    assert _m(E("Haifa Port"), "eq", "haifa port") is True
    assert _m(E("Haifa Port"), "ne", "HAIFA PORT") is False
    assert _m(E("Haifa Port"), "has", "PORT") is True
    assert _m(E("Haifa Port"), "nhas", "port") is False


def test_empty_and_filled_are_about_whether_anything_is_shown():
    assert _m([], "empty") is True
    assert _m(None, "empty") is True
    assert _m(E(""), "empty") is True, "an entry with no text shows nothing"
    assert _m(E("עיריית חיפה"), "empty") is False
    assert _m(E("עיריית חיפה"), "filled") is True
    assert _m([], "filled") is False


def test_the_word_text_does_not_match_every_row():
    """The bug a stringified list makes: the repr carries the key names, so
    "מכיל text" (or "color", or "item_id") matched the whole board."""
    for word in ("text", "color", "item_id", "None"):
        assert _m(E("עיריית חיפה"), "has", word) is False, word


def test_a_rule_with_no_value_yet_does_not_hide_the_board():
    assert _m(E("עיריית חיפה"), "eq", "") is True
    assert _m([], "has", None) is True


# ── through the API, on two linked boards ─────────────────────────────────
def _board(client, admin_id, name):
    bid = client.post("/api/boards", json={"actor_id": admin_id, "name": name}).json()["id"]
    # A new board comes with starter rows: real items, linked to nothing, so
    # three more correct answers to "ריק" that would read as noise below.
    for t in client.get(f"/api/boards/{bid}?user_id={admin_id}").json().get("tasks") or []:
        client.delete(f"/api/tasks/{t['id']}?user_id={admin_id}")
    return bid


def _cols(client, bid, admin_id, extra):
    cur = client.get(f"/api/boards/{bid}?user_id={admin_id}").json()["columns"]
    r = client.patch(f"/api/boards/{bid}", json={"actor_id": admin_id, "columns": cur + extra})
    assert r.status_code == 200, r.text
    got = r.json()["columns"]
    return [next(c["id"] for c in got if c.get("title") == x["title"]) for x in extra]


def _item(client, bid, admin_id, title, cells=None):
    tid = client.post("/api/tasks", json={"actor_id": admin_id, "board_id": bid,
                                          "title": title}).json()["id"]
    if cells:
        r = client.patch(f"/api/tasks/{tid}", json={"actor_id": admin_id, "custom_fields": cells})
        assert r.status_code == 200, r.text
    return tid


def _ask(client, bid, uid, col, op, value=None):
    """The board's answer to one condition, asked the way the browser asks on
    a board it cannot filter itself."""
    r = client.post(f"/api/boards/{bid}/items/query",
                    json={"user_id": uid, "ids_only": True,
                          "today": TODAY, "tz_offset": 120,
                          "filter": {"type": "group", "operator": "and",
                                     "rules": [{"type": "rule", "field": col,
                                                "operator": op, "value": value}]}})
    assert r.status_code == 200, r.text
    return r.json()


def _ids(client, bid, uid, col, op, value=None):
    return set(_ask(client, bid, uid, col, op, value)["item_ids"])


@pytest.fixture
def linked(client, admin_id):
    """Board "רשויות" holds the authorities, each with a מחוז; board "עבודות"
    links to them and mirrors both the title and the מחוז.

        haifa_job   → עיריית חיפה                (צפון)
        both_job    → עיריית חיפה + עיריית תל אביב (צפון, מרכז)
        tlv_job     → עיריית תל אביב             (מרכז)
        port_job    → Eilat Port                 (no מחוז)
        lone_job    → nothing
    """
    far = _board(client, admin_id, "רשויות למסנן מראה")
    work = _board(client, admin_id, "עבודות למסנן מראה")
    try:
        (region,) = _cols(client, far, admin_id, [{"type": "text", "title": "מחוז"}])
        haifa = _item(client, far, admin_id, "עיריית חיפה", {region: "צפון"})
        tlv = _item(client, far, admin_id, "עיריית תל אביב", {region: "מרכז"})
        eilat = _item(client, far, admin_id, "Eilat Port")
        (link,) = _cols(client, work, admin_id, [
            {"type": "connect", "title": "רשות",
             "connect": {"board_ids": [far], "multiple": True}}])
        m_title, m_region = _cols(client, work, admin_id, [
            {"type": "mirror", "title": "שם הרשות",
             "mirror_of": {"connect": link, "field": "title"}},
            {"type": "mirror", "title": "מחוז הרשות",
             "mirror_of": {"connect": link, "field": region}}])
        ids = {
            "haifa_job": _item(client, work, admin_id, "תיקון מדרכה", {link: [haifa]}),
            "both_job":  _item(client, work, admin_id, "תאורת רחוב", {link: [haifa, tlv]}),
            "tlv_job":   _item(client, work, admin_id, "גיזום עצים", {link: [tlv]}),
            "port_job":  _item(client, work, admin_id, "שיפוץ רציף", {link: [eilat]}),
            "lone_job":  _item(client, work, admin_id, "בלי רשות"),
        }
        yield {"work": work, "far": far, "title": m_title, "region": m_region,
               "link": link, **ids}
    finally:
        client.delete(f"/api/boards/{work}?user_id={admin_id}")
        client.delete(f"/api/boards/{far}?user_id={admin_id}")


def test_the_board_holds_nothing_under_the_mirror_so_the_server_must_compute_it(
        client, admin_id, linked):
    """The premise of the server half: what is STORED under a mirror's id is
    nothing. If this ever starts failing, mirrors are being written and the
    reason for computing them in the filter has changed."""
    r = client.get(f"/api/tasks/{linked['haifa_job']}?user_id={admin_id}")
    stored = (r.json().get("custom_fields") or {}).get(linked["title"])
    assert not stored or isinstance(stored, list), stored


def test_equal_on_a_mirror_finds_every_row_linked_to_that_item(client, admin_id, linked):
    L = linked
    j = _ask(client, L["work"], admin_id, L["title"], "eq", "עיריית חיפה")
    assert L["title"] not in (j.get("dropped_fields") or []), \
        "the server does not know a mirror column is filterable"
    assert set(j["item_ids"]) == {L["haifa_job"], L["both_job"]}
    assert _ids(client, L["work"], admin_id, L["title"], "eq", "עיריית תל אביב") \
        == {L["both_job"], L["tlv_job"]}


def test_equal_on_a_mirror_ignores_the_case_of_what_was_typed(client, admin_id, linked):
    L = linked
    assert _ids(client, L["work"], admin_id, L["title"], "eq", "eilat port") == {L["port_job"]}


def test_not_equal_is_the_rest_of_the_board(client, admin_id, linked):
    L = linked
    every = {L[k] for k in ("haifa_job", "both_job", "tlv_job", "port_job", "lone_job")}
    yes = _ids(client, L["work"], admin_id, L["title"], "eq", "עיריית חיפה")
    no = _ids(client, L["work"], admin_id, L["title"], "ne", "עיריית חיפה")
    assert yes | no == every and not (yes & no)


def test_contains_on_a_mirror_reads_every_linked_value(client, admin_id, linked):
    L = linked
    assert _ids(client, L["work"], admin_id, L["title"], "has", "תל אביב") \
        == {L["both_job"], L["tlv_job"]}
    assert _ids(client, L["work"], admin_id, L["title"], "nhas", "עיריית") \
        == {L["port_job"], L["lone_job"]}


def test_empty_on_a_mirror_is_the_rows_linked_to_nothing(client, admin_id, linked):
    L = linked
    assert _ids(client, L["work"], admin_id, L["title"], "empty") == {L["lone_job"]}
    assert _ids(client, L["work"], admin_id, L["title"], "filled") \
        == {L["haifa_job"], L["both_job"], L["tlv_job"], L["port_job"]}


def test_a_mirror_of_a_custom_column_answers_by_the_linked_items_value(
        client, admin_id, linked):
    """Not only the title: a mirror of the far board's own column, where the
    linked item with no value contributes nothing and the row reads empty."""
    L = linked
    assert _ids(client, L["work"], admin_id, L["region"], "eq", "צפון") \
        == {L["haifa_job"], L["both_job"]}
    assert _ids(client, L["work"], admin_id, L["region"], "eq", "מרכז") \
        == {L["both_job"], L["tlv_job"]}
    assert _ids(client, L["work"], admin_id, L["region"], "empty") \
        == {L["port_job"], L["lone_job"]}


def test_a_mirror_rule_combines_with_the_rest_of_the_tree(client, admin_id, linked):
    L = linked
    r = client.post(f"/api/boards/{L['work']}/items/query",
                    json={"user_id": admin_id, "ids_only": True, "today": TODAY,
                          "filter": {"type": "group", "operator": "and", "rules": [
                              {"type": "rule", "field": L["title"], "operator": "eq",
                               "value": "עיריית חיפה"},
                              {"type": "rule", "field": L["region"], "operator": "eq",
                               "value": "מרכז"}]}})
    assert r.status_code == 200, r.text
    assert set(r.json()["item_ids"]) == {L["both_job"]}


# ── and only what this reader may see ─────────────────────────────────────
def test_a_linked_item_the_reader_may_not_open_does_not_count(
        client, admin_id, guinea_id, linked):
    """The mirror they see on the board is empty when they cannot open the far
    board, so the filter must answer from the same empty cell — otherwise the
    row set reads a title off a board they were never let into."""
    L = linked
    client.post(f"/api/boards/{L['work']}/members",
                json={"actor_id": admin_id, "user_id": guinea_id, "role": "editor"})
    assert _ids(client, L["work"], guinea_id, L["title"], "eq", "עיריית חיפה") == set(), \
        "a reader with no access to the far board matched by a title on it"
    every = {L[k] for k in ("haifa_job", "both_job", "tlv_job", "port_job", "lone_job")}
    assert _ids(client, L["work"], guinea_id, L["title"], "empty") == every
    client.post(f"/api/boards/{L['far']}/members",
                json={"actor_id": admin_id, "user_id": guinea_id, "role": "viewer"})
    assert _ids(client, L["work"], guinea_id, L["title"], "eq", "עיריית חיפה") \
        == {L["haifa_job"], L["both_job"]}, "…and one who may open it is told nothing"


def test_a_mirror_column_the_reader_may_not_see_does_not_narrow_the_board(
        client, admin_id, guinea_id, linked):
    """The column-permission half. The rule is taken out of the tree and
    reported as denied — not as deleted, and not answered."""
    L = linked
    for bid, role in ((L["work"], "editor"), (L["far"], "viewer")):
        client.post(f"/api/boards/{bid}/members",
                    json={"actor_id": admin_id, "user_id": guinea_id, "role": role})
    assert _ids(client, L["work"], guinea_id, L["title"], "eq", "עיריית חיפה") \
        == {L["haifa_job"], L["both_job"]}, "precondition: the rule works for them"
    r = client.post(f"/api/boards/{L['work']}/columns/{L['title']}/permissions",
                    json={"actor_id": admin_id, "user_id": guinea_id, "perm": "none"})
    assert r.status_code == 200, r.text
    j = _ask(client, L["work"], guinea_id, L["title"], "eq", "עיריית חיפה")
    every = {L[k] for k in ("haifa_job", "both_job", "tlv_job", "port_job", "lone_job")}
    assert set(j["item_ids"]) == every, "a hidden mirror narrowed the board"
    assert L["title"] in (j.get("denied_fields") or []), j
    assert L["title"] not in (j.get("dropped_fields") or []), \
        "told the column was deleted when it was withheld"
    # the admin is unaffected
    assert _ids(client, L["work"], admin_id, L["title"], "eq", "עיריית חיפה") \
        == {L["haifa_job"], L["both_job"]}


# ── and the dashboard's temporary filter, which no save ever checked ──────
# A visitor's temp_filter is the third layer _dash_matching intersects, and
# unlike the saved two it is never read by _widget_required, so nothing asks
# whether the visitor may see the columns it names. While a mirror had no
# filter kind that did not matter — the rule was pruned as unknown. Now that
# the mirror's cells are computed for the match, a temporary rule on a mirror
# the visitor may not see would make every count widget an oracle for the
# hidden column. It is refused the way an unmapped field is: needs_fix, named.
AS = lambda uid: {"X-CityOS-User": str(uid)}


def _env(client, admin_id):
    return next(e["id"] for e in client.get("/api/environments",
                                            headers=AS(admin_id)).json()["environments"]
                if e.get("is_primary"))


def _dash_count(client, uid, d, w, temp):
    r = client.post(f"/api/dashboards/{d}/widgets/{w}/compute",
                    headers=AS(uid), json={"temp_filter": temp})
    assert r.status_code == 200, r.text
    return r.json()


def test_a_temporary_dashboard_filter_on_a_hidden_mirror_is_refused_not_answered(
        client, admin_id, guinea_id, linked):
    L = linked
    for bid, role in ((L["work"], "editor"), (L["far"], "viewer")):
        r = client.post(f"/api/boards/{bid}/members",
                        json={"actor_id": admin_id, "user_id": guinea_id, "role": role})
        assert r.status_code == 200, r.text
    made = client.post("/api/dashboards", headers=AS(admin_id),
                       json={"environment_id": _env(client, admin_id),
                             "name": "דשבורד מראה מוסתרת", "visibility": "private",
                             "sources": [{"board_id": L["work"], "groups": None}]})
    assert made.status_code == 200, made.text
    d = made.json()
    try:
        r = client.post(f"/api/dashboards/{d['id']}/members", headers=AS(admin_id),
                        json={"user_id": guinea_id, "role": "viewer"})
        assert r.status_code == 200, r.text
        r = client.post(f"/api/dashboards/{d['id']}/widgets", headers=AS(admin_id),
                        json={"type": "numbers", "title": "ספירה",
                              "config_version": d["config_version"],
                              "mapping": {},
                              "metrics": [{"key": "m", "calc": "count"}]})
        assert r.status_code == 200, r.text
        w = r.json()["widget"]["id"]
        temp = {"adv": {"type": "group", "operator": "and", "rules": [
                    {"type": "rule", "field": L["title"], "operator": "eq",
                     "value": "עיריית חיפה"}]},
                "mapping": {str(L["work"]): {L["title"]: L["title"]}}}

        # the admin's temp filter counts by what the mirror shows
        j = _dash_count(client, admin_id, d["id"], w, temp)
        assert j["state"] == "ok", j
        assert j["metrics"][0]["result"] == 2, j
        # …and without it, the whole board — so the 2 above is the filter's
        assert _dash_count(client, admin_id, d["id"], w, None)["metrics"][0]["result"] == 5

        # precondition: guinea, who may see the column, is answered the same
        j = _dash_count(client, guinea_id, d["id"], w, temp)
        assert j["state"] == "ok" and j["metrics"][0]["result"] == 2, j

        r = client.post(f"/api/boards/{L['work']}/columns/{L['title']}/permissions",
                        json={"actor_id": admin_id, "user_id": guinea_id, "perm": "none"})
        assert r.status_code == 200, r.text

        j = _dash_count(client, guinea_id, d["id"], w, temp)
        assert j["state"] == "needs_fix", j
        assert j.get("field") == L["title"], j
        assert j.get("metrics") == [], "a hidden mirror was counted by: " + json.dumps(j)
        assert "records" not in j, "the population size leaked: " + json.dumps(j)

        # the widget itself is not broken for them — only the filter is refused
        j = _dash_count(client, guinea_id, d["id"], w, None)
        assert j["state"] == "ok" and j["metrics"][0]["result"] == 5, j
        # …and the admin's same filter still answers by the mirror
        j = _dash_count(client, admin_id, d["id"], w, temp)
        assert j["state"] == "ok" and j["metrics"][0]["result"] == 2, j
    finally:
        client.delete(f"/api/dashboards/{d['id']}", headers=AS(admin_id))


# ── an automation condition reads a mirror as text ───────────────────────
COND_HARNESS = ROOT / "tests" / "frontend" / "automation_condition_on_mirror.mjs"


def test_an_automation_condition_on_a_mirror_column_can_be_given_a_value():
    """Driven harness: tests/frontend/automation_condition_on_mirror.mjs.

    ADV_KINDS.mirror = 'mirror' was added for the board filter. The automation
    builder read the same table, had no 'mirror' branch, and offered a mirror
    condition "אין אפשרויות זמינות בעמודה הזאת" though the engine
    (automations.FIELD_MATRIX["mirror"]) answers it as text."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(COND_HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr


def test_the_automation_engine_reads_a_mirror_as_text_as_the_builder_now_does():
    import automations
    assert automations.FIELD_MATRIX["mirror"]["kind"] == "text"


# ── and the engine in the browser, which answers first ────────────────────
def test_the_browser_answers_the_same_questions_about_a_mirror():
    """Driven harness: tests/frontend/filter_by_mirror_column.mjs — the cell
    as a list, every operator, the column panel offering one chip per value on
    the rows in hand, and the counts beside those chips."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
