"""מיון לפי עמודה בלוח גדול — ממיין את כל הלוח, לא את העמוד שבידיים.

Past FILTER_CLIENT_MAX the browser holds the server's answer fifty rows at a
time. A column header's arrows used to sort only the page in hand: page one
was the first fifty rows BY POSITION, ordered against themselves, and page two
repeated and skipped what page one had. On board 285 that read as "the sort
does not give the full answer", which is exactly what it was.

So the header's sort travels to POST /api/boards/{id}/items/query as
`col_sort: {key, dir}` and is applied over every matching row before the page
is cut. The rules pinned here:

  · the pages, stitched together, ARE the full sort — every row once, in the
    order a single sort over the board would give, for built-in columns
    (item, due, status), a custom text column ("2" before "10", the browser's
    localeCompare numeric order), a number column and a single connect column
  · descending reverses the key and nothing else: an empty date that sorts
    last ascending sorts FIRST descending, and rows that tie keep board order
    in both directions
  · groups keep board order — the sort is inside each group, never across
  · `col_sort` beats the toolbar's `sort`, and the answer says so (`sort: ""`)
  · a column the reader may not see, a built-in the board hid (col_hidden),
    an unknown key, or a malformed body is DROPPED — 200 with `col_sort: null`,
    never a 500 and never a sort that leaks a hidden column through row order

And the strongest check of all: the browser re-sorts every page it holds with
its own colCompare, and pages only stitch together if both sides put every
pair of rows in the same order. test_the_servers_order_is_the_browsers_order
hands the server's stitched answer to tests/frontend/col_sort_matches_the_browser.mjs,
which runs index.html's real sortVal/colCompare over the same rows.

A separate test at the bottom pins a suspicion raised while building this:
a search on a board with a mirror column warms the link cache over the whole
board, and the page's own warm-up then appended every two-way link a second
time — see test_a_search_on_a_board_with_a_mirror_does_not_double_two_way_links.
"""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
from datetime import date, timedelta

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
import main as cityos_main  # noqa: E402

HARNESS = ROOT / "tests" / "frontend" / "col_sort_matches_the_browser.mjs"
ADMIN = 1

# Small vocabularies, so the expected order can be written down by hand and
# so most rows TIE — ties are where "keeps board order" is actually tested.
TITLES = ["בית", "אבא", "Zeta", "alpha", "10", "2", "גמל"]
# localeCompare('he', {numeric: true}) on the lower-cased titles: digit runs
# as numbers, then Hebrew (the 'he' tailoring puts it first), then Latin.
TITLE_RANK = {"2": 0, "10": 1, "אבא": 2, "בית": 3, "גמל": 4, "alpha": 5, "zeta": 6}
TEXTS = ["2", "10", "1", "", None, "x10", "x2", "אבא"]
# an empty text cell sorts as "" — FIRST ascending, unlike a date
TEXT_RANK = {"": 0, None: 0, "1": 1, "2": 2, "10": 3, "אבא": 4, "x2": 5, "x10": 6}
NUMS = [2, 10, None, 3, 10, 7]
FAR_TITLES = ["בית", "אבא", "10", "2", "Zeta"]
FAR_RANK = {"2": 0, "10": 1, "אבא": 2, "בית": 3, "zeta": 4}
STATUSES = ["todo", "in_progress", "done", "review", "on_hold"]


def _clear_limits():
    # A few hundred creates in one fixture; the per-test reset in conftest
    # does not run between them.
    cityos_main._rl_hits.clear()
    cityos_main._form_hits.clear()


@pytest.fixture(scope="module")
def heavy(client):
    """One board past the threshold, built through the API, deleted after."""
    n = cityos_main.FILTER_CLIENT_MAX + 30
    made = []
    try:
        far = client.post("/api/boards", json={"name": "יעד מיון", "user_id": ADMIN}).json()["id"]
        made.append(far)
        far_ids = [client.post("/api/tasks", json={"board_id": far, "user_id": ADMIN,
                                                   "title": t}).json()["id"]
                   for t in FAR_TITLES]
        bid = client.post("/api/boards", json={"name": "לוח מיון כבד", "user_id": ADMIN}).json()["id"]
        made.append(bid)
        for name in ("קבוצה ב", "קבוצה ג"):
            r = client.post("/api/groups", json={"board_id": bid, "name": name, "user_id": ADMIN})
            assert r.status_code == 200, r.text
        # a new board arrives with starter items; they are not part of the
        # vocabulary the expected orders are written against
        for t in _walk(client, bid)[0]:
            r = client.delete(f"/api/tasks/{t['id']}?user_id={ADMIN}")
            assert r.status_code == 200, r.text
        board = client.get(f"/api/boards/{bid}?user_id={ADMIN}").json()
        groups = [g["id"] for g in board["groups"]]
        assert len(groups) >= 3, groups
        cols = client.patch(f"/api/boards/{bid}", json={"user_id": ADMIN, "columns": (board.get("columns") or []) + [
            {"type": "text", "title": "טקסט"},
            {"type": "number", "title": "מספר"},
            {"type": "connect", "title": "קישור יחיד",
             "connect": {"board_ids": [far], "multiple": False}},
        ]}).json()["columns"]
        cid = {c["title"]: c["id"] for c in cols}
        txt, num, con = cid["טקסט"], cid["מספר"], cid["קישור יחיד"]
        base = date(2026, 1, 1)
        for i in range(n):
            if i % 50 == 0:
                _clear_limits()
            cf = {txt: TEXTS[i % len(TEXTS)], num: NUMS[i % len(NUMS)],
                  con: [] if i % 4 == 0 else [far_ids[i % len(far_ids)]]}
            body = {"board_id": bid, "user_id": ADMIN, "group_id": groups[i % 3],
                    "title": TITLES[i % len(TITLES)], "status": STATUSES[i % len(STATUSES)],
                    "priority": ["low", "high", "medium"][i % 3], "custom_fields": cf}
            if i % 5:
                body["due_date"] = (base + timedelta(days=(i * 7) % 40)).isoformat()
            r = client.post("/api/tasks", json=body)
            assert r.status_code == 200, r.text
        _clear_limits()
        yield {"bid": bid, "far": far, "groups": groups, "n": n,
               "txt": txt, "num": num, "con": con}
    finally:
        for b in reversed(made):
            client.delete(f"/api/boards/{b}?user_id={ADMIN}")


def _page(client, bid, uid=ADMIN, **body):
    r = client.post(f"/api/boards/{bid}/items/query",
                    json={"today": "2026-11-29", **body},
                    headers={"X-CityOS-User": str(uid)})
    assert r.status_code == 200, r.text
    return r.json()


def _walk(client, bid, uid=ADMIN, limit=50, **body):
    """Every page the browser would fetch by scrolling, stitched together."""
    rows, link_display, off, last = [], {}, 0, None
    for _ in range(100):
        last = _page(client, bid, uid, limit=limit, offset=off, **body)
        rows += last["items"]
        for k, m in (last.get("link_display") or {}).items():
            link_display.setdefault(k, {}).update(m)
        if not last["has_more"]:
            return rows, link_display, last
        assert last["next_offset"] > off
        off = last["next_offset"]
    raise AssertionError("the walk never ends")


def _ids(rows):
    return [r["id"] for r in rows]


def _expected(base_rows, groups, key, desc=False):
    """A stable sort of the board's own order by `key`, inside each group —
    what the browser's `colCompare * -1` does: reverse the key, keep ties."""
    gpos = {g: i for i, g in enumerate(groups)}
    s = sorted(base_rows, key=key, reverse=desc)
    s = sorted(s, key=lambda r: gpos.get(r.get("group_id"), 10 ** 9))
    return _ids(s)


@pytest.fixture(scope="module")
def base(client, heavy):
    rows, _, last = _walk(client, heavy["bid"])
    assert last["col_sort"] is None
    return rows


# ── the board really is past the threshold ────────────────────────────────
def test_the_board_under_test_is_past_the_client_threshold(client, heavy, base):
    assert len(base) == heavy["n"] > cityos_main.FILTER_CLIENT_MAX
    assert len(set(_ids(base))) == len(base)


# ── stitched pages are the full sort ──────────────────────────────────────
def _check(client, heavy, base, ckey, rank, desc=False):
    rows, _, last = _walk(client, heavy["bid"],
                          col_sort={"key": ckey, "dir": "desc" if desc else "asc"})
    assert last["col_sort"] == {"key": ckey, "dir": "desc" if desc else "asc"}, last["col_sort"]
    got = _ids(rows)
    assert len(got) == len(set(got)) == len(base), "a row was repeated or skipped across pages"
    want = _expected(base, heavy["groups"], rank, desc)
    first = next((i for i, (a, b) in enumerate(zip(want, got)) if a != b), None)
    assert got == want, f"order differs first at position {first}"
    return rows


def test_the_pages_of_an_item_sort_stitch_into_the_whole_boards_sort(client, heavy, base):
    _check(client, heavy, base, "item", lambda r: TITLE_RANK[r["title"].lower()])
    _check(client, heavy, base, "item", lambda r: TITLE_RANK[r["title"].lower()], desc=True)


def test_a_due_date_sort_puts_empty_dates_last_ascending_and_first_descending(client, heavy, base):
    rk = lambda r: r.get("due_date") or "9999-99-99"   # noqa: E731
    asc = _check(client, heavy, base, "due", rk)
    desc = _check(client, heavy, base, "due", rk, desc=True)
    g0 = heavy["groups"][0]
    a0 = [r for r in asc if r["group_id"] == g0]
    d0 = [r for r in desc if r["group_id"] == g0]
    assert a0[0]["due_date"] and not a0[-1]["due_date"], "ascending: empties belong at the end"
    assert not d0[0]["due_date"] and d0[-1]["due_date"], "descending: empties belong at the start"


def test_a_text_column_sorts_two_before_ten(client, heavy, base):
    t = heavy["txt"]
    rows = _check(client, heavy, base, t, lambda r: TEXT_RANK[(r.get("custom_fields") or {}).get(t)])
    _check(client, heavy, base, t, lambda r: TEXT_RANK[(r.get("custom_fields") or {}).get(t)], desc=True)
    vals = [(r.get("custom_fields") or {}).get(t) for r in rows if r["group_id"] == heavy["groups"][0]]
    assert vals.index("2") < vals.index("10"), "code-point order put '10' before '2'"


def test_a_number_column_sorts_numerically_with_empties_first(client, heavy, base):
    k = heavy["num"]

    def rk(r):
        v = (r.get("custom_fields") or {}).get(k)
        return (0, 0) if v in (None, "") else (1, float(v))
    _check(client, heavy, base, k, rk)
    _check(client, heavy, base, k, rk, desc=True)


def test_a_single_connect_column_sorts_by_the_linked_items_name_empty_last(client, heavy, base):
    k = heavy["con"]
    far_rows = _walk(client, heavy["far"])[0]
    titles = {r["id"]: r["title"].lower() for r in far_rows}

    def rk(r):
        ids = (r.get("custom_fields") or {}).get(k) or []
        return FAR_RANK[titles[ids[0]]] if ids else 99
    _check(client, heavy, base, k, rk)
    _check(client, heavy, base, k, rk, desc=True)


def test_a_status_sort_follows_the_boards_status_list(client, heavy, base):
    board = client.get(f"/api/boards/{heavy['bid']}?user_id={ADMIN}").json()
    order = {}
    for i, s in enumerate(board.get("statuses") or []):
        order.setdefault(str(s["key"]), i)

    def rk(r):
        if (r.get("custom_fields") or {}).get("status_unset"):
            return 999
        s = r.get("status_key") or r.get("status")
        return 999 if s is None else order.get(str(s), 998)
    _check(client, heavy, base, "status", rk)
    _check(client, heavy, base, "status", rk, desc=True)


def test_rows_that_tie_keep_board_order_in_both_directions(client, heavy, base):
    pos = {r["id"]: i for i, r in enumerate(base)}
    for d in ("asc", "desc"):
        rows, _, _ = _walk(client, heavy["bid"], col_sort={"key": "item", "dir": d})
        for a, b in zip(rows, rows[1:]):
            if a["group_id"] == b["group_id"] and a["title"].lower() == b["title"].lower():
                assert pos[a["id"]] < pos[b["id"]], f"{d}: tied rows {a['id']},{b['id']} swapped"


def test_groups_keep_board_order_under_a_column_sort(client, heavy, base):
    gpos = {g: i for i, g in enumerate(heavy["groups"])}
    for d in ("asc", "desc"):
        rows, _, _ = _walk(client, heavy["bid"], col_sort={"key": "due", "dir": d})
        seq = [gpos[r["group_id"]] for r in rows]
        assert seq == sorted(seq), f"{d}: a sort moved rows across groups"


def test_a_page_is_cut_after_the_sort_not_before(client, heavy, base):
    """The very first page of an ascending due sort holds the earliest dates
    of the first group — not the first fifty rows by position, re-ordered."""
    d = _page(client, heavy["bid"], limit=50, offset=0, col_sort={"key": "due", "dir": "asc"})
    g0 = [r for r in base if r["group_id"] == heavy["groups"][0] and r.get("due_date")]
    earliest = min(r["due_date"] for r in g0)
    assert d["items"][0]["due_date"] == earliest, (d["items"][0]["due_date"], earliest)


def test_a_dir_other_than_asc_means_descending(client, heavy, base):
    want = _ids(_walk(client, heavy["bid"], col_sort={"key": "due", "dir": "desc"})[0])
    for dir_ in ("DESC", "down", None, 5):
        rows, _, last = _walk(client, heavy["bid"], col_sort={"key": "due", "dir": dir_})
        assert last["col_sort"] == {"key": "due", "dir": "desc"}, (dir_, last["col_sort"])
        assert _ids(rows) == want, dir_


# ── col_sort beats sort ───────────────────────────────────────────────────
def test_a_column_sort_beats_the_toolbar_sort(client, heavy, base):
    alone = _ids(_walk(client, heavy["bid"], col_sort={"key": "due", "dir": "desc"})[0])
    rows, _, last = _walk(client, heavy["bid"], sort="title", col_sort={"key": "due", "dir": "desc"})
    assert last["col_sort"] == {"key": "due", "dir": "desc"}
    assert last["sort"] == "", "the answer claims the toolbar sort was applied too"
    assert _ids(rows) == alone


def test_the_toolbar_sort_stands_when_the_column_sort_cannot_apply(client, heavy, base):
    rows, _, last = _walk(client, heavy["bid"], sort="title", col_sort={"key": "no_such_col"})
    assert last["col_sort"] is None and last["sort"] == "title"


# ── what is dropped, never refused ────────────────────────────────────────
@pytest.mark.parametrize("cs", [
    "item", ["item"], 5, {"key": None}, {"key": ""}, {"key": "   "}, {"key": ["a"]},
    {"key": True}, {"key": {"x": 1}}, {"dir": "asc"}, {"key": "no_such_column", "dir": "asc"},
])
def test_a_malformed_or_unknown_column_sort_is_dropped_not_a_500(client, heavy, cs):
    d = _page(client, heavy["bid"], limit=5, col_sort=cs)
    assert d["col_sort"] is None, (cs, d["col_sort"])
    assert len(d["items"]) == 5


def test_a_column_the_reader_may_not_see_is_not_sorted_by(client, heavy, guinea_id):
    """Sorting by a hidden column would read its values out through the row
    order — the same leak _redact_view_sort closes for a saved view."""
    bid, t = heavy["bid"], heavy["txt"]
    r = client.post(f"/api/boards/{bid}/members",
                    json={"actor_id": ADMIN, "user_id": guinea_id, "role": "editor"})
    assert r.status_code == 200, r.text
    try:
        r = client.post(f"/api/boards/{bid}/columns/{t}/permissions",
                        json={"user_id": guinea_id, "perm": "none"},
                        headers={"X-CityOS-User": str(ADMIN)})
        assert r.status_code == 200, r.text
        d = _page(client, bid, guinea_id, limit=50, col_sort={"key": t, "dir": "asc"})
        assert d["col_sort"] is None, d["col_sort"]
        plain = _page(client, bid, guinea_id, limit=50)
        assert _ids(d["items"]) == _ids(plain["items"]), "the hidden column still moved the rows"
        # …while the admin, who may see it, still gets it
        assert _page(client, bid, ADMIN, limit=5, col_sort={"key": t})["col_sort"] == {"key": t, "dir": "desc"}
    finally:
        client.post(f"/api/boards/{bid}/columns/{t}/permissions",
                    json={"user_id": guinea_id, "perm": ""},
                    headers={"X-CityOS-User": str(ADMIN)})
        client.delete(f"/api/boards/{bid}/members/{guinea_id}?actor_id={ADMIN}",
                      headers={"X-CityOS-User": str(ADMIN)})


def test_a_built_in_column_the_board_hid_is_not_sorted_by(client, heavy):
    bid = heavy["bid"]
    r = client.patch(f"/api/boards/{bid}", json={"user_id": ADMIN, "col_hidden": ["status"]})
    assert r.status_code == 200, r.text
    try:
        d = _page(client, bid, limit=5, col_sort={"key": "status", "dir": "asc"})
        assert d["col_sort"] is None, d["col_sort"]
        assert _page(client, bid, limit=5, col_sort={"key": "due"})["col_sort"] is not None
    finally:
        client.patch(f"/api/boards/{bid}", json={"user_id": ADMIN, "col_hidden": []})


def test_ids_only_and_only_answers_carry_no_column_sort(client, heavy, base):
    d = _page(client, heavy["bid"], ids_only=True, col_sort={"key": "item"})
    assert d["col_sort"] is None
    d = _page(client, heavy["bid"], only=_ids(base)[:3], col_sort={"key": "item"})
    assert d.get("col_sort") is None


# ── the browser agrees, pair for pair ─────────────────────────────────────
def test_the_servers_order_is_the_browsers_order(client, heavy, base):
    """Run index.html's own colCompare over the rows the server handed back,
    and check it would put them in exactly the server's stitched order. If it
    would not, the browser re-sorting each page it holds would visibly jump
    at every page boundary."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    bid = heavy["bid"]
    board = client.get(f"/api/boards/{bid}?user_id={ADMIN}").json()
    far_rows = _walk(client, heavy["far"])[0]
    out = {"base": _ids(base), "users": client.get("/api/users").json(),
           "board": {"statuses": board.get("statuses"), "priorities": board.get("priorities"),
                     "columns": board.get("columns") or []},
           "titles": {str(r["id"]): r["title"] for r in far_rows}, "keys": []}
    for key in ("item", "status", "priority", "due", "assignees",
                heavy["txt"], heavy["num"], heavy["con"]):
        for d in ("asc", "desc"):
            rows, ld, last = _walk(client, bid, col_sort={"key": key, "dir": d})
            out["keys"].append({"key": key, "dir": d, "applied": last["col_sort"],
                                "ids": _ids(rows), "rows": {str(r["id"]): r for r in rows},
                                "ld": ld})
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, default=str)
        path = fh.name
    try:
        r = subprocess.run([node, str(HARNESS), path], capture_output=True, text=True, timeout=120)
    finally:
        pathlib.Path(path).unlink(missing_ok=True)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr


# ── a suspicion: a search warms the link cache, then the page warms it again ──
def test_a_search_on_a_board_with_a_mirror_does_not_double_two_way_links(client):
    """_prefetch_links APPENDS two-way links to the `_links_by` cache. A search
    `q` on a board that has a mirror column warms it over the whole board, and
    the page's own warm-up runs over the same rows afterwards — so unless one
    of them clears it, every two-way cell on the page comes back with each
    link listed twice."""
    made = []
    try:
        far = client.post("/api/boards", json={"name": "יעד מראה", "user_id": ADMIN}).json()["id"]
        made.append(far)
        bid = client.post("/api/boards", json={"name": "לוח מראה", "user_id": ADMIN}).json()["id"]
        made.append(bid)
        far_item = client.post("/api/tasks", json={"board_id": far, "user_id": ADMIN,
                                                   "title": "פריט רחוק"}).json()["id"]
        cols = client.patch(f"/api/boards/{bid}", json={"user_id": ADMIN, "columns": [
            {"type": "connect", "title": "קישור דו",
             "connect": {"board_ids": [far], "multiple": True, "two_way": True}}]}).json()["columns"]
        conn = next(c["id"] for c in cols if c["type"] == "connect")
        cols = client.patch(f"/api/boards/{bid}", json={"user_id": ADMIN, "columns": cols + [
            {"type": "mirror", "title": "מראה", "mirror_of": {"connect": conn, "field": "title"}}]}
                            ).json()["columns"]
        assert any(c["type"] == "mirror" for c in cols), cols
        near = client.post("/api/tasks", json={"board_id": bid, "user_id": ADMIN,
                                               "title": "פריט חיפוש"}).json()["id"]
        r = client.patch(f"/api/tasks/{near}?user_id={ADMIN}",
                         json={"custom_fields": {conn: [far_item]}})
        assert r.status_code == 200, r.text

        plain = _page(client, bid, limit=50)
        row = next(x for x in plain["items"] if x["id"] == near)
        assert row["custom_fields"].get(conn) == [far_item], row["custom_fields"].get(conn)

        hit = _page(client, bid, limit=50, q="חיפוש")
        row = next((x for x in hit["items"] if x["id"] == near), None)
        assert row is not None, "the search did not find the item"
        assert row["custom_fields"].get(conn) == [far_item], (
            "two-way link ids doubled after a search: %r" % row["custom_fields"].get(conn))
        mir = next(c["id"] for c in cols if c["type"] == "mirror")
        cells = row["custom_fields"].get(mir)
        if isinstance(cells, list):
            assert len(cells) == 1, "the mirror shows the linked item twice: %r" % cells
    finally:
        for b in reversed(made):
            client.delete(f"/api/boards/{b}?user_id={ADMIN}")


# ── after the review: the toolbar sort, odd item ids, a connect with no config ──
# These run on small boards walked two rows at a time: the sort is applied by
# the server before the page is cut whatever the board's size, and a page of
# two makes every boundary a place where a disagreement would show.
def _small_board(client, name, columns=None):
    bid = client.post("/api/boards", json={"name": name, "user_id": ADMIN}).json()["id"]
    for t in _walk(client, bid)[0]:              # the starter items
        client.delete(f"/api/tasks/{t['id']}?user_id={ADMIN}")
    cols = None
    if columns is not None:
        cols = client.patch(f"/api/boards/{bid}", json={"user_id": ADMIN, "columns": columns}).json()["columns"]
    return bid, cols


def test_the_toolbar_title_sort_collates_like_the_browser(client):
    """By code point a heavy board read "Alpha, Zed, beta, אלף" where the same
    board under the threshold — and the item column's own arrows — read
    "אלף, Alpha, beta, Zed": Hebrew first, case ignored."""
    bid = None
    try:
        bid, _ = _small_board(client, "מיון כותרת")
        for t in ["Zed", "beta", "אלף", "Alpha"]:
            client.post("/api/tasks", json={"board_id": bid, "user_id": ADMIN, "title": t})
        rows, _, last = _walk(client, bid, limit=2, sort="title")
        assert last["sort"] == "title" and last["col_sort"] is None
        assert [r["title"] for r in rows] == ["אלף", "Alpha", "beta", "Zed"], [r["title"] for r in rows]
        same = _walk(client, bid, limit=2, col_sort={"key": "item", "dir": "asc"})[0]
        assert _ids(rows) == _ids(same), "the toolbar and the header disagree about titles"
    finally:
        if bid:
            client.delete(f"/api/boards/{bid}?user_id={ADMIN}")


def test_the_toolbar_priority_sort_puts_unknown_then_nothing_chosen_last(client):
    """prioOrder: a priority the board no longer lists is 998, nothing chosen
    is 999 — so the unknown one stays visible just before the blanks. A task
    created without a priority is "nothing chosen" (priority_unset), even
    though its stored enum keeps the "medium" default."""
    bid = None
    try:
        bid, _ = _small_board(client, "מיון עדיפות")
        mk = lambda title, **kw: client.post("/api/tasks", json={  # noqa: E731
            "board_id": bid, "user_id": ADMIN, "title": title, **kw}).json()["id"]
        none_ = mk("בלי עדיפות")
        gone = mk("עדיפות שנמחקה", priority="high")
        crit = mk("קריטית", priority="critical")
        low = mk("נמוכה", priority="low")
        med = mk("בינונית", priority="medium")
        r = client.patch(f"/api/tasks/{gone}?user_id={ADMIN}",
                         json={"custom_fields": {"priority_key": "x_gone"}})
        assert r.status_code == 200, r.text
        rows, _, last = _walk(client, bid, limit=2, sort="priority")
        assert last["sort"] == "priority"
        want = [low, med, crit, gone, none_]
        assert _ids(rows) == want, {"got": [r["title"] for r in rows]}
        header = _walk(client, bid, limit=2, col_sort={"key": "priority", "dir": "asc"})[0]
        assert _ids(header) == want, {"header got": [r["title"] for r in header]}
    finally:
        if bid:
            client.delete(f"/api/boards/{bid}?user_id={ADMIN}")


def test_an_item_id_that_is_nan_or_four_hundred_digits_sorts_and_does_not_500(client):
    """item_uid is minted by the server and read-only through the API, so the
    odd values are written straight into this test's own temp DB — the only
    way a stored "nan" or a digit string past float range can be reached."""
    from sqlalchemy.orm import Session
    from models import Task
    bid = None
    try:
        bid, cols = _small_board(client, "מיון מזהה", [{"type": "item_id", "title": "מזהה"}])
        iid = next(c["id"] for c in cols if c["type"] == "item_id")
        ids = [client.post("/api/tasks", json={"board_id": bid, "user_id": ADMIN,
                                               "title": f"פריט {i}"}).json()["id"] for i in range(4)]
        odd = {ids[0]: "nan", ids[1]: "9" * 400, ids[2]: "12", ids[3]: "3"}
        with Session(cityos_main.engine) as db:
            for t in db.query(Task).filter(Task.id.in_(ids)):
                t.item_uid = odd[t.id]
            db.commit()
        for d in ("asc", "desc"):
            rows, _, last = _walk(client, bid, limit=2, col_sort={"key": iid, "dir": d})
            assert last["col_sort"] == {"key": iid, "dir": d}
            got = _ids(rows)
            assert sorted(got) == sorted(ids), "a row went missing or came twice"
            assert (got.index(ids[3]) < got.index(ids[2])) == (d == "asc"), "3 and 12 out of order"
    finally:
        if bid:
            client.delete(f"/api/boards/{bid}?user_id={ADMIN}")


def test_a_connect_column_with_no_config_sorts_as_single_like_the_browser(client):
    """connectIsMulti reads a missing `connect` config as SINGLE, so the
    browser sorts such a column by the first linked item's name, empty last —
    not by how many links a cell holds."""
    made = []
    try:
        far = client.post("/api/boards", json={"name": "יעד ללא הגדרה", "user_id": ADMIN}).json()["id"]
        made.append(far)
        f = {t: client.post("/api/tasks", json={"board_id": far, "user_id": ADMIN, "title": t}).json()["id"]
             for t in ("בית", "אבא", "10")}
        bid, cols = _small_board(client, "קישור ללא הגדרה", [{"type": "connect", "title": "קישור"}])
        made.append(bid)
        con = cols[0]["id"]
        assert not cols[0].get("connect"), cols[0]
        mk = lambda title, links: client.post("/api/tasks", json={  # noqa: E731
            "board_id": bid, "user_id": ADMIN, "title": title, "custom_fields": {con: links}}).json()["id"]
        r1 = mk("ר1", [f["בית"]])
        r2 = mk("ר2", [f["אבא"], f["10"]])     # single reads the first: אבא
        r3 = mk("ר3", [])
        r4 = mk("ר4", [f["10"]])
        rows, _, last = _walk(client, bid, limit=2, col_sort={"key": con, "dir": "asc"})
        assert last["col_sort"] == {"key": con, "dir": "asc"}
        # by name: 10, אבא, בית, then the empty cell (by count it would be r3, r1, r4, r2)
        assert _ids(rows) == [r4, r2, r1, r3], [r["title"] for r in rows]
        rows = _walk(client, bid, limit=2, col_sort={"key": con, "dir": "desc"})[0]
        assert _ids(rows) == [r3, r1, r2, r4], [r["title"] for r in rows]
    finally:
        for b in reversed(made):
            client.delete(f"/api/boards/{b}?user_id={ADMIN}")
