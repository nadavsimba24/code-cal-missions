"""A link column ("קישור"): a cell that holds an address and the words shown for it.

The rule pinned here is the server's: a link cell is {"url", "text"}, the url is
always an http(s) address with a host, and nothing else is ever stored under it.
That matters for two reasons. The board draws the url as an <a href>, so a
`javascript:` or `data:` address that got past the server is stored XSS for
every person who opens the board — the browser cannot be the only line, because
the API is written to directly (AC-15) and by imports and automations. And a
refused write must leave the cell as it was (AC-18): a bad paste is not a
reason to lose the link that was there before it.

The rest follows the column through everything else that touches cells:
clearing, permissions, duplicating an item, sub-items, converting a column's
type, the advanced filter, the automation field matrix and the monday import.
Each test that maps to one of the spec's acceptance criteria says which.
"""
import json

import pytest

import automations
import filter_ast

H_ADMIN = {"X-CityOS-User": "1", "host": "localhost"}

BAD_URL = "יש להזין כתובת קישור תקינה"
LONG_TEXT = "טקסט התצוגה ארוך מדי (עד 255 תווים)"
BAD_TEXT = "טקסט התצוגה אינו תקין"

LINK_COL = {"id": "col_link", "type": "link", "title": "קישור",
            "default_text": "פתח", "new_tab": True, "show_icon": True}


# ── helpers ─────────────────────────────────────────────────────────────
def _board(client, admin_id, name="לוח קישורים", cols=None):
    r = client.post("/api/boards", json={"name": name, "department_id": 1, "user_id": admin_id})
    assert r.status_code == 200, r.text
    bid = r.json()["id"]
    r = client.patch(f"/api/boards/{bid}", json={"columns": cols or [dict(LINK_COL)],
                                                 "user_id": admin_id})
    assert r.status_code == 200, r.text
    return bid


def _task(client, bid, admin_id, title="פריט", **extra):
    r = client.post("/api/tasks", json={"board_id": bid, "title": title,
                                        "user_id": admin_id, **extra})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _write(client, tid, value, actor, col="col_link"):
    return client.patch(f"/api/tasks/{tid}", json={"custom_fields": {col: value},
                                                   "user_id": actor})


def _cell(client, tid, admin_id, col="col_link"):
    r = client.get(f"/api/tasks/{tid}?user_id={admin_id}")
    assert r.status_code == 200, r.text
    return (r.json().get("custom_fields") or {}).get(col)


def _is_cleared(v):
    """A cleared link cell is absent, null, or a value carrying no url."""
    if v in (None, "", {}):
        return True
    return isinstance(v, dict) and not (v.get("url") or "")


def _cols(client, bid, admin_id):
    return {c["id"]: c for c in client.get(f"/api/boards/{bid}?user_id={admin_id}").json()["columns"]}


# ── the column itself ───────────────────────────────────────────────────
def test_a_board_admin_can_add_a_link_column_and_its_settings_are_kept(client, admin_id):
    bid = _board(client, admin_id)
    try:
        col = _cols(client, bid, admin_id).get("col_link")
        assert col is not None, "the board PATCH dropped a column of type 'link'"
        assert col["type"] == "link"
        assert col["title"] == "קישור"
        assert col.get("default_text") == "פתח"
        assert col.get("new_tab") is True
        assert col.get("show_icon") is True
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def test_only_a_board_admin_may_add_a_link_column(client, admin_id, guinea_id):
    bid = _board(client, admin_id, cols=[{"id": "col_t", "type": "text", "title": "טקסט"}])
    try:
        client.post(f"/api/boards/{bid}/members",
                    json={"actor_id": admin_id, "user_id": guinea_id, "role": "editor"})
        r = client.patch(f"/api/boards/{bid}", json={"columns": [dict(LINK_COL)],
                                                     "user_id": guinea_id})
        assert r.status_code == 403, r.text
        assert "col_link" not in _cols(client, bid, admin_id)
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


# ── writing a cell ──────────────────────────────────────────────────────
def test_a_valid_link_is_saved_with_its_text(client, admin_id):
    # AC-02 valid url saved · AC-15 written through the API
    bid = _board(client, admin_id)
    try:
        tid = _task(client, bid, admin_id)
        v = {"url": "https://example.com/docs?a=1#top", "text": "המדריך"}
        r = _write(client, tid, v, admin_id)
        assert r.status_code == 200, r.text
        assert _cell(client, tid, admin_id) == v
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def test_a_bare_string_is_taken_as_the_url_with_no_text(client, admin_id):
    # AC-15
    bid = _board(client, admin_id)
    try:
        tid = _task(client, bid, admin_id)
        r = _write(client, tid, "https://example.org/page", admin_id)
        assert r.status_code == 200, r.text
        assert _cell(client, tid, admin_id) == {"url": "https://example.org/page", "text": ""}
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


@pytest.mark.parametrize("value, text", [
    ("example.com", ""),
    ({"url": "example.com", "text": "דוגמה"}, "דוגמה"),
])
def test_an_address_without_a_scheme_is_given_https(client, admin_id, value, text):
    # AC-03 https added
    bid = _board(client, admin_id)
    try:
        tid = _task(client, bid, admin_id)
        r = _write(client, tid, value, admin_id)
        assert r.status_code == 200, r.text
        assert _cell(client, tid, admin_id) == {"url": "https://example.com", "text": text}
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


@pytest.mark.parametrize("value, url", [
    ("example.com:8080/x", "https://example.com:8080/x"),
    ("localhost:3000", "https://localhost:3000"),
    ("//example.com/p", "https://example.com/p"),
], ids=["host-port-path", "localhost-port", "protocol-relative"])
def test_a_host_with_a_port_or_a_protocol_relative_address_is_given_https(client, admin_id, value, url):
    # AC-03 — "localhost:3000" is a host and a port, not a scheme called "localhost"
    bid = _board(client, admin_id)
    try:
        tid = _task(client, bid, admin_id)
        r = _write(client, tid, value, admin_id)
        assert r.status_code == 200, r.text
        assert _cell(client, tid, admin_id) == {"url": url, "text": ""}
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def test_a_plain_http_address_is_accepted_as_it_is(client, admin_id):
    bid = _board(client, admin_id)
    try:
        tid = _task(client, bid, admin_id)
        r = _write(client, tid, {"url": "http://intranet.example/x", "text": ""}, admin_id)
        assert r.status_code == 200, r.text
        assert _cell(client, tid, admin_id) == {"url": "http://intranet.example/x", "text": ""}
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


@pytest.mark.parametrize("bad", [
    "javascript:alert(1)",
    "JavaScript:alert(document.cookie)",
    "data:text/html,<script>alert(1)</script>",
    "file:///etc/passwd",
    "ftp://x",
    "mailto:a@b.c",
])
def test_an_address_that_is_not_http_is_refused_and_the_cell_keeps_its_value(client, admin_id, bad):
    # AC-16 javascript: refused · AC-06 invalid refused · AC-18 failure keeps the previous value
    bid = _board(client, admin_id)
    try:
        tid = _task(client, bid, admin_id)
        good = {"url": "https://example.com/keep", "text": "לשמור"}
        assert _write(client, tid, good, admin_id).status_code == 200
        for value in (bad, {"url": bad, "text": "לחץ כאן"}):
            r = _write(client, tid, value, admin_id)
            assert r.status_code == 400, f"{value!r} → {r.status_code} {r.text}"
            assert r.json().get("detail") == BAD_URL, r.text
            assert _cell(client, tid, admin_id) == good, \
                f"a refused write of {value!r} changed the cell"
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


@pytest.mark.parametrize("bad", [
    "https://exa mple.com",
    "https://example.com/a b",
    "https://",
    "https://example.com/" + "a" * 2030,   # 2050 characters
], ids=["space-in-host", "space-in-path", "no-host", "over-2048"])
def test_a_malformed_or_overlong_address_is_refused_and_the_cell_keeps_its_value(client, admin_id, bad):
    # AC-06 invalid refused · AC-18 failure keeps the previous value
    bid = _board(client, admin_id)
    try:
        tid = _task(client, bid, admin_id)
        good = {"url": "https://example.com/keep", "text": ""}
        assert _write(client, tid, good, admin_id).status_code == 200
        r = _write(client, tid, {"url": bad, "text": ""}, admin_id)
        assert r.status_code == 400, f"{bad[:60]!r} → {r.status_code} {r.text[:300]}"
        assert _cell(client, tid, admin_id) == good
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


@pytest.mark.parametrize("bad", [
    "https://evil.com\\@good.com",
    "https://google.com@evil.com",
    "https://u:p@x.com",
], ids=["backslash", "userinfo-host-spoof", "userinfo-credentials"])
def test_an_address_that_hides_its_real_host_is_refused(client, admin_id, bad):
    """A backslash and a user@ part both make an address read as one host and
    open another — "google.com@evil.com" goes to evil.com. Neither is something
    a board link needs, so both are refused outright."""
    # AC-06 · AC-18
    bid = _board(client, admin_id)
    try:
        tid = _task(client, bid, admin_id)
        good = {"url": "https://example.com/keep", "text": ""}
        assert _write(client, tid, good, admin_id).status_code == 200
        r = _write(client, tid, {"url": bad, "text": ""}, admin_id)
        assert r.status_code == 400, f"{bad!r} → {r.status_code} {r.text[:300]}"
        assert r.json().get("detail") == BAD_URL, r.text[:300]
        assert _cell(client, tid, admin_id) == good
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def test_an_address_of_exactly_2048_characters_is_accepted(client, admin_id):
    bid = _board(client, admin_id)
    try:
        tid = _task(client, bid, admin_id)
        url = "https://example.com/"
        url += "a" * (2048 - len(url))
        assert len(url) == 2048
        r = _write(client, tid, {"url": url, "text": ""}, admin_id)
        assert r.status_code == 200, r.text[:300]
        assert _cell(client, tid, admin_id)["url"] == url
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def test_display_text_is_limited_to_255_characters(client, admin_id):
    # AC-06 · AC-18
    bid = _board(client, admin_id)
    try:
        tid = _task(client, bid, admin_id)
        ok = {"url": "https://example.com", "text": "א" * 255}
        r = _write(client, tid, ok, admin_id)
        assert r.status_code == 200, r.text[:300]
        assert _cell(client, tid, admin_id) == ok
        r = _write(client, tid, {"url": "https://example.com/other", "text": "א" * 256}, admin_id)
        assert r.status_code == 400, r.text[:300]
        assert r.json().get("detail") == LONG_TEXT, r.text[:300]
        assert _cell(client, tid, admin_id) == ok
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


@pytest.mark.parametrize("bad_text", [123, ["א"], {"x": 1}], ids=["number", "list", "object"])
def test_display_text_that_is_not_a_string_is_refused(client, admin_id, bad_text):
    # AC-06 · AC-18
    bid = _board(client, admin_id)
    try:
        tid = _task(client, bid, admin_id)
        good = {"url": "https://example.com/keep", "text": "לשמור"}
        assert _write(client, tid, good, admin_id).status_code == 200
        r = _write(client, tid, {"url": "https://example.com", "text": bad_text}, admin_id)
        assert r.status_code == 400, r.text[:300]
        assert r.json().get("detail") == BAD_TEXT, r.text[:300]
        assert _cell(client, tid, admin_id) == good
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def test_display_text_is_stored_verbatim_as_plain_text(client, admin_id):
    """The server neither strips nor executes markup in the text; it stores the
    words, and the browser is the one that escapes them when it draws them."""
    bid = _board(client, admin_id)
    try:
        tid = _task(client, bid, admin_id)
        v = {"url": "https://example.com", "text": "<script>alert(1)</script>"}
        r = _write(client, tid, v, admin_id)
        assert r.status_code == 200, r.text
        assert _cell(client, tid, admin_id) == v
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


@pytest.mark.parametrize("empty", [None, "", {"url": ""}, {"url": "", "text": "שארית"}])
def test_an_empty_value_clears_the_cell(client, admin_id, empty):
    # AC-09 clear
    bid = _board(client, admin_id)
    try:
        tid = _task(client, bid, admin_id)
        assert _write(client, tid, {"url": "https://example.com", "text": "x"},
                      admin_id).status_code == 200
        r = _write(client, tid, empty, admin_id)
        assert r.status_code == 200, f"{empty!r} → {r.status_code} {r.text}"
        got = _cell(client, tid, admin_id)
        assert _is_cleared(got), f"clearing with {empty!r} left {got!r}"
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


# ── permissions ─────────────────────────────────────────────────────────
def test_a_board_viewer_cannot_write_a_link_and_an_editor_can(client, admin_id, guinea_id):
    """A viewer's write is dropped, not answered 403.

    That is the contract update_task keeps for every custom column: a cell the
    actor may not edit is removed from the request silently, so that a row the
    grid saves whole still saves the cells this person may edit. The answer is
    200, and what is pinned is the part that matters — the cell is unchanged.
    An editor's write of the same cell lands."""
    # AC-10 viewer cannot edit · AC-18
    bid = _board(client, admin_id)
    try:
        tid = _task(client, bid, admin_id)
        good = {"url": "https://example.com/admin", "text": "מנהל"}
        assert _write(client, tid, good, admin_id).status_code == 200

        client.post(f"/api/boards/{bid}/members",
                    json={"actor_id": admin_id, "user_id": guinea_id, "role": "viewer"})
        r = _write(client, tid, {"url": "https://example.com/viewer", "text": ""}, guinea_id)
        assert r.status_code == 200, r.text
        assert _cell(client, tid, admin_id) == good, "a viewer's write reached the cell"

        client.post(f"/api/boards/{bid}/members",
                    json={"actor_id": admin_id, "user_id": guinea_id, "role": "editor"})
        r = _write(client, tid, {"url": "https://example.com/editor", "text": ""}, guinea_id)
        assert r.status_code == 200, r.text
        assert _cell(client, tid, admin_id) == {"url": "https://example.com/editor", "text": ""}
    finally:
        client.delete(f"/api/boards/{bid}/members/{guinea_id}?actor_id={admin_id}")
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


# ── duplicating ─────────────────────────────────────────────────────────
def test_a_duplicated_item_carries_its_link(client, admin_id):
    # AC-11 duplicate
    bid = _board(client, admin_id)
    try:
        tid = _task(client, bid, admin_id)
        v = {"url": "https://example.com/copy", "text": "העתק"}
        assert _write(client, tid, v, admin_id).status_code == 200
        r = client.post(f"/api/tasks/{tid}/duplicate", json={"user_id": admin_id})
        assert r.status_code == 200, r.text
        copy_id = r.json()["id"]
        assert copy_id != tid
        assert _cell(client, copy_id, admin_id) == v
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


# ── sub-items ───────────────────────────────────────────────────────────
def test_a_sub_item_link_column_validates_saves_and_clears_like_an_item_one(client, admin_id):
    # AC-12 sub-item · AC-16 · AC-18 · AC-09
    bid = _board(client, admin_id)
    try:
        r = client.patch(f"/api/boards/{bid}", json={"sub_cols": ["col_link"],
                                                     "sub_only": ["col_link"],
                                                     "user_id": admin_id})
        assert r.status_code == 200, r.text
        parent = _task(client, bid, admin_id, title="אב")
        r = client.post("/api/tasks", json={"parent_id": parent, "title": "תת",
                                            "user_id": admin_id})
        assert r.status_code == 200, r.text
        sub = r.json()["id"]

        r = _write(client, sub, "example.com/sub", admin_id)
        assert r.status_code == 200, r.text
        assert _cell(client, sub, admin_id) == {"url": "https://example.com/sub", "text": ""}

        r = _write(client, sub, {"url": "javascript:alert(1)", "text": "x"}, admin_id)
        assert r.status_code == 400, r.text
        assert r.json().get("detail") == BAD_URL
        assert _cell(client, sub, admin_id) == {"url": "https://example.com/sub", "text": ""}

        r = _write(client, sub, None, admin_id)
        assert r.status_code == 200, r.text
        assert _is_cleared(_cell(client, sub, admin_id))
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


# ── a paged, server-filtered board ──────────────────────────────────────
def test_on_a_server_sorted_board_a_link_cell_without_an_address_sorts_last(client, admin_id):
    """Past FILTER_CLIENT_MAX the board's rows come from /items/query, which
    sorts on the server. A link sorts by what it shows — its text, else its
    address — and a cell with no address comes after every cell that has one,
    whichever way it was emptied. The server filter agrees: "filled" is the
    rows with an address."""
    # AC-13 not-empty filter
    bid = _board(client, admin_id)
    try:
        g = client.get(f"/api/boards/{bid}?user_id={admin_id}").json()["groups"][0]["id"]
        never = _task(client, bid, admin_id, title="never", group_id=g)
        zeta = _task(client, bid, admin_id, title="zeta", group_id=g)
        cleared = _task(client, bid, admin_id, title="cleared", group_id=g)
        alpha = _task(client, bid, admin_id, title="alpha", group_id=g)
        assert _write(client, zeta, {"url": "https://a.org", "text": "Zeta"}, admin_id).status_code == 200
        assert _write(client, alpha, {"url": "https://z.org", "text": "Alpha"}, admin_id).status_code == 200
        assert _write(client, cleared, "https://c.org", admin_id).status_code == 200
        assert _write(client, cleared, None, admin_id).status_code == 200

        r = client.post(f"/api/boards/{bid}/items/query",
                        json={"today": "2026-12-15", "limit": 50, "offset": 0,
                              "col_sort": {"key": "col_link", "dir": "asc"}},
                        headers={"X-CityOS-User": str(admin_id)})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d.get("col_sort"), f"the sort on a link column was dropped: {d.get('col_sort')!r}"
        # a new board arrives with sample items of its own; the order asked
        # about is the order of the four made here
        mine = {never, zeta, cleared, alpha}
        order = [x["id"] for x in d["items"] if x["id"] in mine]
        assert order[:2] == [alpha, zeta], order
        assert set(order[2:]) == {never, cleared}, order

        r = client.post(f"/api/boards/{bid}/items/query",
                        json={"today": "2026-12-15", "limit": 50, "offset": 0,
                              "filter": {"operator": "and", "rules": [
                                  {"field": "col_link", "operator": "filled"}]}},
                        headers={"X-CityOS-User": str(admin_id)})
        assert r.status_code == 200, r.text
        assert {x["id"] for x in r.json()["items"]} & mine == {alpha, zeta}
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


# ── forms ───────────────────────────────────────────────────────────────
def test_a_link_column_cannot_be_asked_about_in_a_form(client, admin_id):
    """A form question is a board field in the form's words, and the form has
    no question type for a link — so neither route lets one in: binding an
    existing link column, nor making a new field of type link from the editor."""
    bid = _board(client, admin_id)
    try:
        H = {"X-CityOS-User": str(admin_id)}
        r = client.post(f"/api/boards/{bid}/forms", json={}, headers=H)
        assert r.status_code == 200, r.text
        fid = r.json()["id"]
        before = client.get(f"/api/forms/{fid}", headers=H).json()["components"]

        r = client.post(f"/api/forms/{fid}/components",
                        json={"kind": "question", "field_key": "col_link", "label": "קישור"},
                        headers=H)
        assert r.status_code == 400, f"{r.status_code} {r.text[:300]}"
        r = client.post(f"/api/forms/{fid}/fields",
                        json={"type": "link", "title": "אתר חדש"}, headers=H)
        assert r.status_code == 400, f"{r.status_code} {r.text[:300]}"

        assert client.get(f"/api/forms/{fid}", headers=H).json()["components"] == before
        assert "אתר חדש" not in {c["title"] for c in _cols(client, bid, admin_id).values()}
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


# ── changing a column's type ────────────────────────────────────────────
def _retype(client, bid, col, to, admin_id):
    return client.post(f"/api/boards/{bid}/columns/{col}/retype",
                       json={"to": to, "user_id": admin_id})


def test_a_text_column_becomes_a_link_column_keeping_the_addresses(client, admin_id):
    bid = _board(client, admin_id, cols=[{"id": "col_t", "type": "text", "title": "כתובת"}])
    try:
        has_url = _task(client, bid, admin_id, title="עם כתובת")
        no_url = _task(client, bid, admin_id, title="בלי כתובת")
        assert _write(client, has_url, "https://x.org/a", admin_id, col="col_t").status_code == 200
        assert _write(client, no_url, "סתם מילים", admin_id, col="col_t").status_code == 200

        r = _retype(client, bid, "col_t", "link", admin_id)
        assert r.status_code == 200, r.text
        assert _cols(client, bid, admin_id)["col_t"]["type"] == "link"
        assert _cell(client, has_url, admin_id, col="col_t") == {"url": "https://x.org/a", "text": ""}
        got = _cell(client, no_url, admin_id, col="col_t")
        assert _is_cleared(got), f"a text cell with no address became {got!r}"
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


@pytest.mark.parametrize("words, url", [
    ("ראו https://a.org/x ועוד http://b.org", "https://a.org/x"),
    ("www.gov.il", "https://www.gov.il"),
    ("שלום", None),
    ("3.5", None),
], ids=["first-explicit-address", "bare-host", "hebrew-word", "decimal"])
def test_retyping_text_to_link_finds_an_address_or_leaves_the_cell_empty(client, admin_id, words, url):
    bid = _board(client, admin_id, cols=[{"id": "col_t", "type": "text", "title": "כתובת"}])
    try:
        tid = _task(client, bid, admin_id)
        assert _write(client, tid, words, admin_id, col="col_t").status_code == 200
        r = _retype(client, bid, "col_t", "link", admin_id)
        assert r.status_code == 200, r.text
        got = _cell(client, tid, admin_id, col="col_t")
        if url is None:
            assert _is_cleared(got), f"{words!r} became the link {got!r}"
        else:
            assert isinstance(got, dict) and got.get("url") == url, f"{words!r} became {got!r}"
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def test_a_link_column_becomes_a_text_column_holding_its_words_and_its_address(client, admin_id):
    bid = _board(client, admin_id)
    try:
        tid = _task(client, bid, admin_id)
        assert _write(client, tid, {"url": "https://x.org/b", "text": "תיק עבודה"},
                      admin_id).status_code == 200
        r = _retype(client, bid, "col_link", "text", admin_id)
        assert r.status_code == 200, r.text
        assert _cols(client, bid, admin_id)["col_link"]["type"] == "text"
        got = _cell(client, tid, admin_id)
        assert isinstance(got, str), f"a text cell holds {got!r}"
        assert "תיק עבודה" in got and "https://x.org/b" in got, got
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


# ── the advanced filter ─────────────────────────────────────────────────
def _matches(cell, op, value=None):
    item = {"custom_fields": {"c": cell} if cell is not None else {}}
    rule = {"field": "c", "operator": op, "value": value}
    # called the way the board's own filters call it: the kind the column is
    # asked as, and beside it the column's own type, which is what tells a
    # link cell's {url, text} apart from a text cell
    return filter_ast.match(item, rule, {"c": filter_ast.KINDS["link"]}, None, 0, None,
                            {"c": "link"})


def test_the_filter_asks_a_link_what_it_asks_a_text():
    assert filter_ast.KINDS.get("link") == "text"


def test_a_link_cell_matches_a_word_of_its_text_and_a_part_of_its_url():
    cell = {"url": "https://docs.example.com/handbook/intro", "text": "Employee Guide"}
    assert _matches(cell, "has", "guide")
    assert _matches(cell, "has", "handbook")
    assert _matches(cell, "has", "docs.example")
    assert not _matches(cell, "has", "nowhere")
    assert _matches(cell, "nhas", "nowhere")
    assert not _matches(cell, "nhas", "handbook")


def test_a_link_cell_is_filled_when_it_has_an_address_and_empty_when_it_has_none():
    # AC-13 not-empty filter
    with_url = {"url": "https://example.com", "text": ""}
    assert _matches(with_url, "filled")
    assert not _matches(with_url, "empty")
    for nothing in (None, "", {}, {"url": "", "text": ""}, {"url": "", "text": "שארית"}):
        assert _matches(nothing, "empty"), f"{nothing!r} is not empty to the filter"
        assert not _matches(nothing, "filled"), f"{nothing!r} is filled to the filter"


# ── automations ─────────────────────────────────────────────────────────
def test_a_link_column_can_trigger_and_condition_a_rule_but_not_be_set_by_one():
    m = automations.FIELD_MATRIX.get("link")
    assert m is not None, "automations.FIELD_MATRIX has no entry for 'link'"
    assert m["trigger"] is True
    assert m["condition"] is True
    assert m["action"] is False
    assert m["kind"] == "text"


def test_a_rule_writing_words_that_hold_no_link_into_a_link_column_writes_nothing():
    """The cross-board coerce: a value a rule built is searched for an address;
    words without one, or an address that is not http(s), are an error and no
    value — never the host https://שלום, never a javascript: cell."""
    import main as cityos_main
    col = {"id": "col_link", "type": "link", "title": "קישור"}
    for value in ("שלום", "javascript:alert(1)", {"url": "javascript:alert(1)", "text": "x"}):
        stored, err = cityos_main._coerce_cell(None, 0, col, value)
        assert stored is None and err, f"{value!r} → stored {stored!r}, error {err!r}"
    stored, err = cityos_main._coerce_cell(None, 0, col, {"url": "https://a.org/x", "text": "א"})
    assert err is None and stored == {"url": "https://a.org/x", "text": "א"}


# ── the monday import ───────────────────────────────────────────────────
def _monday(items, board_name):
    return json.dumps({"data": {"boards": [{"name": board_name, "items_page":
                      {"cursor": None, "items": items}}]}}, ensure_ascii=False).encode()


def _link_cv(url, text):
    return {"id": "lnk", "type": "link", "column": {"title": "אתר"},
            "text": f"{text} - {url}", "value": json.dumps({"url": url, "text": text})}


def test_a_monday_link_column_arrives_as_a_link_column_and_a_bad_address_as_an_empty_cell(client):
    raw = _monday([
        {"id": "1", "name": "טוב", "column_values": [_link_cv("https://monday.com/x", "מאנדיי")]},
        {"id": "2", "name": "רע", "column_values": [_link_cv("javascript:alert(1)", "לחץ")]},
        {"id": "3", "name": "ארוך", "column_values": [_link_cv("https://monday.com/long", "א" * 300)]},
    ], "ייבוא קישורים")
    r = client.post("/api/boards/import",
                    files={"file": ("response.json", raw, "application/json")},
                    data={"name": "ייבוא קישורים"}, headers=H_ADMIN)
    assert r.status_code == 200, r.text
    bid = r.json()["id"]
    try:
        board = client.get(f"/api/boards/{bid}?user_id=1", headers=H_ADMIN).json()
        col = next((c for c in board["columns"] if c.get("title") == "אתר"), None)
        assert col is not None, [c.get("title") for c in board["columns"]]
        assert col["type"] == "link"
        by_name = {t["title"]: t for t in board["tasks"]}
        assert set(by_name) == {"טוב", "רע", "ארוך"}, "an item with a bad address was not imported"
        assert (by_name["טוב"].get("custom_fields") or {}).get(col["id"]) == \
            {"url": "https://monday.com/x", "text": "מאנדיי"}
        bad = (by_name["רע"].get("custom_fields") or {}).get(col["id"])
        assert _is_cleared(bad), f"a javascript: address from monday was stored as {bad!r}"
        refused = r.json()["report"].get("links_refused")
        assert isinstance(refused, list), refused
        bad_refusals = [x for x in refused if x["item"] == "רע"]
        assert len(bad_refusals) == 1, refused
        assert bad_refusals[0]["column"] == "אתר"
        assert bad_refusals[0]["url"] == "javascript:alert(1)"
        assert bad_refusals[0]["reason"]
        long_ = (by_name["ארוך"].get("custom_fields") or {}).get(col["id"])
        assert long_ == {"url": "https://monday.com/long", "text": "א" * 255}, \
            f"a 300-character monday label arrived as {long_!r}; refused: {refused!r}"
    finally:
        client.delete(f"/api/boards/{bid}?user_id=1", headers=H_ADMIN)
