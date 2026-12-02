"""Every group of a big board is asked for its own rows — the last one too.

Reported on the production board "H3": past the paging threshold the rows of a
board arrived fifty at a time in strict board order — group after group — from
POST /api/boards/{id}/items/query with `offset`/`limit`. So the bottom group,
«הסתיים», showed only "עוד N פריטים ממתינים לטעינה" and never a row of its own
until every group above it had been pulled down whole; and each page that the
scroll pulled in landed ABOVE the reader, so the screen jumped and the bottom of
the board could not be reached at all.

The query now has two further ways to cut a page, and this pins them on the API
side (the browser half is tests/frontend/every_group_loads_its_own_rows.mjs):

* `per_group: k` — the first k rows of EVERY group, concatenated in the board's
  group order, under the same filters and sort as before; offset/limit are
  ignored. k is clamped to 1..200; anything that is not an integer is a 400.
* `group_id: <id> | "null"` — that one group's rows only, offset/limit counted
  WITHIN the group. A group the board does not have is a 404, a malformed one a
  400; when both fields are sent, `group_id` wins.
* in either mode the answer adds `group_next` (the in-group offset to ask for
  next) and `group_more` (whether the group has rows still on the server), keyed
  as `group_matched` is — the group id as a string, "null" for the rows with no
  group. `has_more` is whether ANY group has more.
* a request with neither field is answered exactly as before — no new keys —
  because every other caller of this route (the Excel export, the revalidate,
  older open tabs) still pages in board order.
* the per-group pages are cut out of the SAME ordered answer the board-order
  pages are: under a filter and a sort, group G's page is the board-order
  answer's G rows, sliced. Anything else and the two ways of loading would
  draw different boards.
* a reader with no access to the board is still a 403 whichever way they ask.
"""
import pathlib
import shutil
import subprocess

import pytest
from sqlalchemy.orm import Session

import main as cityos_main
from conftest import ADMIN_ID, join_primary_env


ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "every_group_loads_its_own_rows.mjs"


def AS(uid):
    return {"X-CityOS-User": str(uid)}


# A is long enough to fill a board-order first page on its own, so B and C —
# the bottom group, the one "H3" never showed — start beyond it. C is the
# board's LAST group; the groups a new board opens with between B and C stay
# empty, which also pins that an empty group is named in the answer.
SIZES = (40, 30, 12)


def _post(client, bid, uid=ADMIN_ID, **body):
    return client.post(f"/api/boards/{bid}/items/query", headers=AS(uid), json=body)


def _post_raw(client, bid, text, uid=ADMIN_ID):
    """A body sent as written — JSON's Infinity/NaN tokens, which a browser's
    JSON.stringify never makes but a hand-made request can."""
    return client.post(f"/api/boards/{bid}/items/query",
                       headers={**AS(uid), "Content-Type": "application/json"}, content=text)


def _query(client, bid, uid=ADMIN_ID, **body):
    r = _post(client, bid, uid, **body)
    assert r.status_code == 200, r.text
    return r.json()


def _wipe_items(bid):
    with Session(cityos_main.engine) as db:
        db.query(cityos_main.Task).filter(cityos_main.Task.board_id == bid)\
          .delete(synchronize_session=False)
        db.commit()


@pytest.fixture(scope="module")
def board(client):
    """Groups A, B (the first two) and C (the last) holding 40, 30 and 12
    items; any group between B and C is empty.
    Every third item of each group is a «תפוח» and the rest are «בננה», with
    a number that does not follow creation order, so a title sort really
    reorders inside each group."""
    r = client.post("/api/boards", headers=AS(ADMIN_ID), json={"name": "כל קבוצה מקבלת שורות"})
    assert r.status_code == 200, r.text
    bid = r.json()["id"]
    try:
        _wipe_items(bid)        # a new board opens with starter items
        gids = [g["id"] for g in
                client.get(f"/api/boards/{bid}", headers=AS(ADMIN_ID)).json()["groups"]]
        for name in ("ב", "ג")[:max(0, 3 - len(gids))]:
            r = client.post("/api/groups", headers=AS(ADMIN_ID),
                            json={"board_id": bid, "name": name})
            assert r.status_code == 200, r.text
        gids = [g["id"] for g in
                client.get(f"/api/boards/{bid}", headers=AS(ADMIN_ID)).json()["groups"]]
        assert len(gids) >= 3, gids
        abc = [gids[0], gids[1], gids[-1]]
        ids = {}
        for gid, n in zip(abc, SIZES):
            ids[gid] = []
            for i in range(n):
                word = "תפוח" if i % 3 == 0 else "בננה"
                r = client.post("/api/tasks", headers=AS(ADMIN_ID),
                                json={"board_id": bid, "group_id": gid,
                                      "title": f"{word} {(i * 7) % n:02d}-{gid}"})
                assert r.status_code == 200, r.text
                ids[gid].append(r.json()["id"])
        yield {"id": bid, "gids": gids, "abc": abc, "ids": ids}
    finally:
        _wipe_items(bid)
        client.delete(f"/api/boards/{bid}", headers=AS(ADMIN_ID))


@pytest.fixture(scope="module")
def outsider(client):
    """Somebody in the workspace who was never invited to the board."""
    email = "test.every.group.outsider@cityos.test"
    for u in client.get("/api/users", headers=AS(ADMIN_ID)).json():
        if u.get("email") == email:
            uid = u["id"]
            break
    else:
        r = client.post("/api/users", headers=AS(ADMIN_ID),
                        json={"name": "לא מוזמנת", "email": email, "role": "member"})
        assert r.status_code == 200, r.text
        uid = r.json()["id"]
    join_primary_env(client, uid)
    return uid


def _board_order(client, bid, **question):
    """The whole answer in board order, the old way — one page is enough here."""
    res = _query(client, bid, limit=200, offset=0, **question)
    assert res["has_more"] is False, "the fixture board should fit in one 200-row page"
    return res


def _every(board, a, b, c, empty):
    """{key: value} over EVERY group of the board — A, B and C as given, the
    empty ones in between as `empty`."""
    out = {str(g): empty for g in board["gids"]}
    out.update(zip((str(g) for g in board["abc"]), (a, b, c)))
    return out


def _by_group(items):
    out = {}
    for t in items:
        out.setdefault("null" if t.get("group_id") is None else str(t["group_id"]), []).append(t["id"])
    return out


# ── per_group ─────────────────────────────────────────────────────────────

def test_a_per_group_page_holds_the_first_rows_of_every_group_including_the_last(client, board):
    whole = _by_group(_board_order(client, board["id"])["items"])
    a, b, c = (str(g) for g in board["abc"])
    # the regression itself: in board order the bottom group is past page one
    first_50 = _query(client, board["id"], limit=50, offset=0)
    assert not any(t["group_id"] == board["abc"][2] for t in first_50["items"]), \
        "the fixture no longer reproduces H3 — the bottom group fits on page one"

    res = _query(client, board["id"], per_group=5)
    ids = [t["id"] for t in res["items"]]
    assert ids == whole[a][:5] + whole[b][:5] + whole[c][:5], ids
    assert _by_group(res["items"])[c] == whole[c][:5], "the bottom group got none of its rows"


def test_a_per_group_page_says_where_each_group_goes_on_and_whether_it_does(client, board):
    res = _query(client, board["id"], per_group=20)
    assert res["group_next"] == _every(board, 20, 20, 12, 0), res["group_next"]
    assert res["group_more"] == _every(board, True, True, False, False), res["group_more"]
    assert res["has_more"] is True
    # every group the counts name is named here too, so the browser never has
    # to guess what a missing key means
    assert set(res["group_next"]) == set(res["group_matched"]), (res["group_next"], res["group_matched"])
    assert set(res["group_more"]) == set(res["group_matched"])

    done = _query(client, board["id"], per_group=40)
    assert done["group_next"] == _every(board, 40, 30, 12, 0), done["group_next"]
    assert done["group_more"] == _every(board, False, False, False, False), done["group_more"]
    assert done["has_more"] is False, "has_more must be false once no group has more"
    assert len(done["items"]) == sum(SIZES)


def test_a_per_group_page_ignores_offset_and_limit(client, board):
    plain = _query(client, board["id"], per_group=5)
    noisy = _query(client, board["id"], per_group=5, offset=37, limit=1)
    assert [t["id"] for t in noisy["items"]] == [t["id"] for t in plain["items"]]
    assert noisy["group_next"] == plain["group_next"]


def test_per_group_is_clamped_to_one_through_two_hundred(client, board):
    low = _query(client, board["id"], per_group=0)
    assert len(low["items"]) == 3, [t["id"] for t in low["items"]]
    assert low["group_next"] == _every(board, 1, 1, 1, 0), low["group_next"]
    neg = _query(client, board["id"], per_group=-9)
    assert neg["group_next"] == _every(board, 1, 1, 1, 0), neg["group_next"]
    high = _query(client, board["id"], per_group=100000)
    assert len(high["items"]) == sum(SIZES)
    assert high["has_more"] is False


@pytest.mark.parametrize("bad", ["abc", "5x", [5], {"k": 5}, 2.5, True, False])
def test_a_per_group_that_is_not_a_number_is_refused_with_400(client, board, bad):
    r = _post(client, board["id"], per_group=bad)
    assert r.status_code == 400, (bad, r.status_code, r.text)


# ── group_id ──────────────────────────────────────────────────────────────

def test_a_group_is_paged_within_itself_until_it_has_no_more(client, board):
    whole = _by_group(_board_order(client, board["id"])["items"])
    b = board["abc"][1]
    got, nxt, pages = [], 0, 0
    while True:
        res = _query(client, board["id"], group_id=b, offset=nxt, limit=12)
        pages += 1
        assert all(t["group_id"] == b for t in res["items"]), \
            "a group's page brought rows of another group"
        got += [t["id"] for t in res["items"]]
        assert res["group_next"][str(b)] == nxt + len(res["items"]), res["group_next"]
        assert res["has_more"] is res["group_more"][str(b)], res
        nxt = res["group_next"][str(b)]
        if not res["has_more"]:
            break
        assert pages < 10, "group paging never ends"
    assert pages == 3, pages             # 30 rows, 12 at a time
    assert got == whole[str(b)], got


def test_the_bottom_group_can_be_asked_for_directly(client, board):
    whole = _by_group(_board_order(client, board["id"])["items"])
    c = board["abc"][2]
    res = _query(client, board["id"], group_id=c, offset=0, limit=50)
    assert [t["id"] for t in res["items"]] == whole[str(c)]
    assert res["group_next"][str(c)] == 12
    assert res["group_more"][str(c)] is False
    assert res["has_more"] is False


def test_a_group_id_sent_as_a_string_is_the_same_group(client, board):
    a = board["abc"][0]
    as_int = _query(client, board["id"], group_id=a, offset=10, limit=5)
    as_str = _query(client, board["id"], group_id=str(a), offset=10, limit=5)
    assert [t["id"] for t in as_str["items"]] == [t["id"] for t in as_int["items"]]
    assert len(as_int["items"]) == 5


def test_when_both_are_sent_the_group_wins(client, board):
    b = board["abc"][1]
    only = _query(client, board["id"], group_id=b, offset=0, limit=7)
    both = _query(client, board["id"], group_id=b, per_group=3, offset=0, limit=7)
    assert [t["id"] for t in both["items"]] == [t["id"] for t in only["items"]]
    assert len(both["items"]) == 7


def test_the_rows_with_no_group_are_asked_for_as_null(client, board):
    a = board["abc"][0]
    moved = board["ids"][a][:3]
    with Session(cityos_main.engine) as db:
        for tid in moved:
            db.get(cityos_main.Task, tid).group_id = None
        db.commit()
    try:
        res = _query(client, board["id"], group_id="null", offset=0, limit=50)
        assert sorted(t["id"] for t in res["items"]) == sorted(moved), res["items"]
        assert res["group_next"]["null"] == 3, res["group_next"]
        assert res["group_more"]["null"] is False
        assert res["has_more"] is False

        # and per_group names the bucket like group_matched does, last
        pg = _query(client, board["id"], per_group=2)
        assert "null" in pg["group_next"] and "null" in pg["group_matched"], pg["group_next"]
        assert pg["group_more"]["null"] is True
        tail = [t["id"] for t in pg["items"]][-2:]
        assert all(tid in moved for tid in tail), (tail, moved)
    finally:
        with Session(cityos_main.engine) as db:
            for tid in moved:
                db.get(cityos_main.Task, tid).group_id = a
            db.commit()


def test_a_group_the_board_does_not_have_is_a_404(client, board):
    r = _post(client, board["id"], group_id=987654321, offset=0, limit=50)
    assert r.status_code == 404, (r.status_code, r.text)


def test_a_group_of_another_board_is_a_404_here(client, board):
    other = client.get("/api/boards/1", headers=AS(ADMIN_ID)).json()["groups"][0]["id"]
    assert other not in board["gids"]
    r = _post(client, board["id"], group_id=other, offset=0, limit=50)
    assert r.status_code == 404, (r.status_code, r.text)


@pytest.mark.parametrize("bad", ["abc", "1.5x", [1], {"id": 1}, 1.5, True, False])
def test_a_malformed_group_id_is_refused_with_400(client, board, bad):
    r = _post(client, board["id"], group_id=bad, offset=0, limit=50)
    assert r.status_code == 400, (bad, r.status_code, r.text)


@pytest.mark.parametrize("field", ["per_group", "group_id"])
@pytest.mark.parametrize("token", ["Infinity", "-Infinity", "NaN"])
def test_infinity_or_nan_as_a_group_field_is_a_400_not_a_500(client, board, field, token):
    # int(float("inf")) raises OverflowError, not ValueError — the kind of
    # thing that turns a bad argument into a 500
    r = _post_raw(client, board["id"], '{"%s": %s, "offset": 0, "limit": 50}' % (field, token))
    assert r.status_code == 400, (field, token, r.status_code, r.text)


@pytest.mark.parametrize("token", ["Infinity", "-Infinity", "NaN"])
def test_infinity_as_offset_or_limit_falls_back_to_the_defaults(client, board, token):
    r = _post_raw(client, board["id"], '{"offset": %s, "limit": %s}' % (token, token))
    assert r.status_code == 200, (token, r.status_code, r.text)
    j = r.json()
    assert j["offset"] == 0 and j["limit"] == cityos_main.QUERY_PAGE, (j["offset"], j["limit"])
    assert len(j["items"]) == cityos_main.QUERY_PAGE
    # …and inside a group too
    a = board["abc"][0]
    r = _post_raw(client, board["id"], '{"group_id": %d, "offset": %s, "limit": %s}' % (a, token, token))
    assert r.status_code == 200, (token, r.status_code, r.text)
    assert r.json()["group_next"][str(a)] == min(SIZES[0], cityos_main.QUERY_PAGE), r.json()["group_next"]


# ── under a filter and a sort ─────────────────────────────────────────────

@pytest.mark.parametrize("question", [
    {"q": "תפוח"},
    {"sort": "title"},
    {"q": "בננה", "sort": "title"},
    {"col_sort": {"key": "item", "dir": "desc"}},
], ids=["search", "title-sort", "search-and-sort", "column-sort"])
def test_per_group_pages_are_the_board_order_answer_sliced_per_group(client, board, question):
    ordered = _board_order(client, board["id"], **question)
    whole = _by_group(ordered["items"])
    gm = ordered["group_matched"]
    keys = [str(g) for g in board["gids"]]

    res = _query(client, board["id"], per_group=4, **question)
    expect = [tid for k in keys for tid in whole.get(k, [])[:4]]
    assert [t["id"] for t in res["items"]] == expect, question
    assert res["group_matched"] == gm
    for k in keys:
        assert res["group_next"][k] == min(4, gm[k]), (k, res["group_next"], gm)
        assert res["group_more"][k] is (gm[k] > 4), (k, res["group_more"], gm)

    # and paging one group under the same question walks the same rows
    b = keys[1]
    got, nxt = [], 0
    for _ in range(10):
        page = _query(client, board["id"], group_id=int(b), offset=nxt, limit=4, **question)
        got += [t["id"] for t in page["items"]]
        nxt = page["group_next"][b]
        if not page["group_more"][b]:
            break
    assert got == whole.get(b, []), question


# ── nothing new asked, nothing new answered ───────────────────────────────

def test_a_question_without_the_new_fields_is_answered_exactly_as_before(client, board):
    res = _query(client, board["id"], limit=50, offset=0)
    assert "group_next" not in res and "group_more" not in res, sorted(res)
    for key in ("items", "item_ids", "offset", "limit", "has_more", "next_offset",
                "matched", "total", "group_matched"):
        assert key in res, key
    assert len(res["items"]) == 50
    assert res["offset"] == 0 and res["limit"] == 50
    assert res["next_offset"] == 50 and res["has_more"] is True
    # board order: the whole of A, then the start of B — and none of C
    assert [t["group_id"] for t in res["items"]] == \
        [board["abc"][0]] * 40 + [board["abc"][1]] * 10


# ── who may ask ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("how", ["per_group", "group_id", "unknown_group"])
def test_a_reader_without_access_to_the_board_is_still_refused(client, board, outsider, how):
    body = {"per_group": {"per_group": 5},
            "group_id": {"group_id": board["abc"][2], "offset": 0, "limit": 50},
            # not a 404: telling an outsider which groups exist is a leak too
            "unknown_group": {"group_id": 987654321, "offset": 0, "limit": 50}}[how]
    r = _post(client, board["id"], outsider, **body)
    assert r.status_code == 403, (how, r.status_code, r.text)
    assert "items" not in r.text


# ── the browser's half ────────────────────────────────────────────────────

def test_the_browser_asks_each_group_for_its_own_rows_and_holds_the_reader_still():
    """Paged out of index.html over a stub server: the fresh load asks
    per_group, the bottom group's footer asks group_id at its own offset,
    every incomplete group has a button and no waiting line, the scroll never
    fills a group whose footer is above the view, and a page arriving keeps the
    row at the top of the screen where it stood. See the harness."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
