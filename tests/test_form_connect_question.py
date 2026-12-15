"""A form question bound to a connect column — a link to items on another board.

The rule pinned here is the one the אחראים question already lives by
(_form_people_options): the list of items is offered only to a respondent who
may see the target board's items. A member gets the target board's live items,
sorted by title; a stranger on a public link, and a signed-in account that
cannot read the target board, get no options at all — "מילוי טופס אינו מעניק
גישה ללוח" would be a lie the moment a public form recited another board's
item titles to whoever held the link.

And the list is a courtesy, never the rule. Every id that arrives is checked
again on the server — an int, a live item, on a target board, visible to THIS
submitter, and only one where the column takes one — because an id in a
request is something anyone can type. What lands on the created item is a real
link, written the way the app writes one: on a two-way column there is an
ItemLink row and the far side points back, and a mirror column over the
connect shows the linked item's value. A cell that merely held the numbers
would look linked on the board and be linked nowhere else.

Finally, the builder: an existing connect column may be bound as a question,
but a NEW connect column cannot be made from the form — choosing which boards
it links to is a board decision, not a form one.
"""
import pathlib
import shutil
import subprocess

import pytest
from sqlalchemy.orm import Session

import main as cityos_main
from models import ItemLink, Task

AS = lambda uid: {"X-CityOS-User": str(uid)}
ANON = {"X-CityOS-User": ""}


# ── building blocks ──────────────────────────────────────────────────

def _board(client, admin_id, name):
    return client.post("/api/boards", json={"name": name, "user_id": admin_id}).json()["id"]


def _item(client, bid, admin_id, title):
    return client.post("/api/tasks", json={"board_id": bid, "title": title,
                                           "user_id": admin_id}).json()["id"]


def _cols(client, bid):
    return client.get(f"/api/boards/{bid}", headers=AS(1)).json()["columns"]


def _add_cols(client, bid, admin_id, *new):
    r = client.patch(f"/api/boards/{bid}",
                     json={"actor_id": admin_id, "columns": _cols(client, bid) + list(new)},
                     headers=AS(admin_id))
    assert r.status_code == 200, r.text[:300]


def _member(client, bid, admin_id, uid, role="editor"):
    r = client.post(f"/api/boards/{bid}/members",
                    json={"actor_id": admin_id, "user_id": uid, "role": role})
    assert r.status_code == 200, r.text[:300]


def _drop(client, admin_id, *bids):
    for bid in bids:
        client.delete(f"/api/boards/{bid}", headers=AS(admin_id))


HARNESS = pathlib.Path(__file__).resolve().parent / "frontend" / "form_connect_question.mjs"


class Setup:
    """A source board with a connect column onto a target board, and a
    published PUBLIC_LINK form on the source asking that one question."""


def _setup(client, admin_id, tag, *, multiple=True, two_way=False, required=False,
           mirror=False):
    s = Setup()
    s.src = _board(client, admin_id, f"טופס מקור {tag}")
    s.dst = _board(client, admin_id, f"טופס יעד {tag}")
    s.other = _board(client, admin_id, f"טופס אחר {tag}")
    s.boards = (s.src, s.dst, s.other)
    _add_cols(client, s.src, admin_id,
              {"type": "connect", "title": "לקוח מקושר",
               "connect": {"board_ids": [s.dst], "multiple": multiple,
                           "two_way": two_way}})
    s.col = next(c for c in _cols(client, s.src)
                 if c["type"] == "connect" and c["title"] == "לקוח מקושר")
    if mirror:
        _add_cols(client, s.src, admin_id,
                  {"type": "mirror", "title": "סטטוס הלקוח",
                   "mirror_of": {"connect": s.col["id"], "field": "status"}})
        s.mirror = next(c for c in _cols(client, s.src) if c["type"] == "mirror")
    f = client.post(f"/api/boards/{s.src}/forms", json={}, headers=AS(admin_id))
    assert f.status_code == 200, f.text[:300]
    s.fid = f.json()["id"]
    q = client.post(f"/api/forms/{s.fid}/components",
                    json={"kind": "question", "field_key": s.col["id"],
                          "label": "איזה לקוח", "required": required},
                    headers=AS(admin_id))
    assert q.status_code == 200, f"an existing connect column could not be bound: {q.text[:300]}"
    s.qid = q.json()["id"]
    client.patch(f"/api/forms/{s.fid}", json={"access": "PUBLIC_LINK"}, headers=AS(admin_id))
    client.patch(f"/api/forms/{s.fid}", json={"status": "PUBLISHED"}, headers=AS(admin_id))
    s.tok = client.get(f"/api/forms/{s.fid}", headers=AS(admin_id)).json()["public_token"]
    return s


def _q(doc, qid):
    return next((c for c in doc["components"] if c.get("id") == qid), None)


def _public_q(client, s, headers):
    r = client.get(f"/api/public/forms/{s.tok}", headers=headers)
    assert r.status_code == 200, r.text[:300]
    q = _q(r.json(), s.qid)
    assert q is not None, "the connect question was not sent at all"
    return q


def _submit(client, s, answer, headers):
    return client.post(f"/api/public/forms/{s.tok}/submit",
                       json={"answers": {str(s.qid): answer}}, headers=headers)


def _made(s):
    """Items this form has created, newest last."""
    with Session(cityos_main.engine) as db:
        return [t.id for t in db.query(Task)
                .execution_options(include_deleted=True)
                .filter(Task.form_view_id == s.fid).order_by(Task.id).all()]


def _refused_naming_the_question(r, s):
    """400, and the refusal is pinned to THIS question, so the page can put
    it beside the field rather than in a paragraph at the top."""
    assert r.status_code == 400, f"{r.status_code}: {r.text[:300]}"
    d = r.json().get("detail")
    if isinstance(d, dict):
        ids = [e.get("question_id") for e in d.get("errors") or []]
        assert s.qid in ids, f"the refusal did not name the question: {d}"
    else:
        assert "איזה לקוח" in str(d), f"the refusal did not name the question: {d}"


def _cell(client, tid, col_id, uid):
    t = client.get(f"/api/tasks/{tid}", headers=AS(uid)).json()
    return (t.get("custom_fields") or {}).get(col_id) or []


# ── what is offered, and to whom ─────────────────────────────────────

def test_a_member_is_offered_the_target_boards_live_items_sorted_by_title(
        client, admin_id, member_id):
    s = _setup(client, admin_id, "offer")
    try:
        _member(client, s.dst, admin_id, member_id)
        b = _item(client, s.dst, admin_id, "בננה")
        a = _item(client, s.dst, admin_id, "אגס")
        c = _item(client, s.dst, admin_id, "גזר")
        q = _public_q(client, s, AS(member_id))
        assert q["type"] == "connect"
        assert q.get("multiple") is True
        mine = [o for o in q.get("options") or [] if o["value"] in (a, b, c)]
        assert [o["value"] for o in mine] == [a, b, c], \
            f"not the target's items in title order: {q.get('options')}"
        assert [o["label"] for o in mine] == ["אגס", "בננה", "גזר"]
        assert all(isinstance(o["value"], int) for o in q["options"]), \
            "an item id is a number — the server compares it to an integer column"
        labels = [o["label"] for o in q["options"]]
        assert labels == sorted(labels), "the options are not sorted by title"
        assert not q.get("truncated"), "three items reported as a truncated list"
        assert q.get("may_see") is True
    finally:
        _drop(client, admin_id, *s.boards)


def test_archived_deleted_and_other_boards_items_are_not_offered(
        client, admin_id, member_id):
    s = _setup(client, admin_id, "filter")
    try:
        _member(client, s.dst, admin_id, member_id)
        live = _item(client, s.dst, admin_id, "חי")
        gone = _item(client, s.dst, admin_id, "נמחק")
        shelved = _item(client, s.dst, admin_id, "בארכיון")
        elsewhere = _item(client, s.other, admin_id, "בלוח אחר")
        own = _item(client, s.src, admin_id, "בלוח המקור")
        assert client.delete(f"/api/tasks/{gone}", headers=AS(admin_id)).status_code == 200
        with Session(cityos_main.engine) as db:
            db.query(Task).filter(Task.id == shelved).update({"is_archived": True})
            db.commit()
        got = [o["value"] for o in _public_q(client, s, AS(member_id)).get("options") or []]
        assert live in got
        assert gone not in got, "an item in the bin was offered"
        assert shelved not in got, "an archived item was offered"
        assert elsewhere not in got, "an item from a board the column does not link to was offered"
        assert own not in got, "an item from the form's own board was offered"
    finally:
        _drop(client, admin_id, *s.boards)


def test_an_item_closed_to_the_reader_is_not_offered_to_them(client, admin_id, member_id):
    s = _setup(client, admin_id, "closed")
    try:
        _member(client, s.dst, admin_id, member_id)
        open_ = _item(client, s.dst, admin_id, "פתוח")
        shut = _item(client, s.dst, admin_id, "סגור")
        r = client.post(f"/api/tasks/{shut}/permissions", headers=AS(admin_id),
                        json={"user_id": member_id, "perm": "none"})
        assert r.status_code == 200, r.text[:200]
        got = [o["value"] for o in _public_q(client, s, AS(member_id)).get("options") or []]
        assert open_ in got
        assert shut not in got, "an item closed to this member was offered to them"
        # …and the admin, who may see it, is still offered it
        got = [o["value"] for o in _public_q(client, s, AS(admin_id)).get("options") or []]
        assert shut in got
    finally:
        _drop(client, admin_id, *s.boards)


def test_a_stranger_on_the_public_link_is_offered_nothing(client, admin_id, guinea_id):
    """The same line אחראים holds. The titles of another board's items are
    exactly what a form must not hand to whoever holds its link."""
    s = _setup(client, admin_id, "stranger")
    try:
        secret = "פריט סודי של לוח היעד"
        _item(client, s.dst, admin_id, secret)
        # guinea is on the SOURCE board — they may fill its form in — but not
        # on the target, so they may not see what it holds
        _member(client, s.src, admin_id, guinea_id)
        for who, headers in (("a stranger", ANON),
                             ("a signed-in account with no access to the target", AS(guinea_id))):
            r = client.get(f"/api/public/forms/{s.tok}", headers=headers)
            assert r.status_code == 200, (who, r.text[:200])
            q = _q(r.json(), s.qid)
            assert q is not None and q["type"] == "connect", who
            assert not q.get("options"), f"{who} was offered items: {q.get('options')}"
            assert q.get("may_see") is False, \
                f"{who} was told they may see the linked board: {q.get('may_see')!r}"
            assert secret not in r.text, f"{who} was told an item's title"
    finally:
        _drop(client, admin_id, *s.boards)


def test_a_member_of_an_empty_target_board_is_told_they_may_see_it(
        client, admin_id, member_id):
    """No items is not no access. The page says "nothing to choose yet" to
    the one and "open only to people with access" to the other, and it can
    only tell them apart if the server does."""
    s = _setup(client, admin_id, "empty")
    try:
        _member(client, s.dst, admin_id, member_id)
        # a new board arrives with starter items; empty it
        for t in client.get(f"/api/boards/{s.dst}", headers=AS(admin_id)).json()["tasks"]:
            client.delete(f"/api/tasks/{t['id']}", headers=AS(admin_id))
        q = _public_q(client, s, AS(member_id))
        assert not q.get("options"), q.get("options")
        assert q.get("may_see") is True, q
        assert not q.get("truncated") and "limit" not in q
    finally:
        _drop(client, admin_id, *s.boards)


def test_the_builders_preview_shows_the_list_the_builder_would_get(client, admin_id):
    s = _setup(client, admin_id, "preview", multiple=False)
    try:
        x = _item(client, s.dst, admin_id, "בתצוגה")
        doc = client.get(f"/api/forms/{s.fid}/preview", headers=AS(admin_id)).json()
        q = _q(doc, s.qid)
        assert q["type"] == "connect" and q.get("multiple") is False
        assert x in [o["value"] for o in q.get("options") or []]
    finally:
        _drop(client, admin_id, *s.boards)


# ── what is written ──────────────────────────────────────────────────

def test_a_members_answer_creates_the_item_really_linked(client, admin_id, member_id):
    """Two-way, so the link has a row of its own — and a mirror over the
    connect reads through it. A cell that only held the numbers would pass
    the first assertion and fail the other three."""
    s = _setup(client, admin_id, "link", two_way=True, mirror=True)
    try:
        _member(client, s.dst, admin_id, member_id)
        x = _item(client, s.dst, admin_id, "לקוח א")
        y = _item(client, s.dst, admin_id, "לקוח ב")
        client.patch(f"/api/tasks/{x}?user_id={admin_id}", json={"status": "done"})
        before = _made(s)
        r = _submit(client, s, [x, y, x], AS(member_id))
        assert r.status_code == 200, r.text[:300]
        made = [t for t in _made(s) if t not in before]
        assert len(made) == 1, f"expected one item, got {made}"
        t = made[0]
        assert sorted(_cell(client, t, s.col["id"], admin_id)) == sorted([x, y]), \
            "the cell does not hold the chosen items (or the duplicate did not collapse)"
        with Session(cityos_main.engine) as db:
            rows = db.query(ItemLink).filter(
                (ItemLink.a_task_id == t) | (ItemLink.b_task_id == t)).all()
            pairs = {frozenset((r.a_task_id, r.b_task_id)) for r in rows}
        assert pairs == {frozenset((t, x)), frozenset((t, y))}, \
            f"the link has no ItemLink rows, or the wrong ones: {pairs}"
        back = s.col["connect"]["mirror"][str(s.dst)]
        assert _cell(client, x, back, admin_id) == [t], "the far side does not point back"
        texts = [e.get("text") for e in _cell(client, t, s.mirror["id"], admin_id)]
        assert "בוצע" in texts, f"a mirror over the connect does not read through it: {texts}"
    finally:
        _drop(client, admin_id, *s.boards)


def test_a_one_way_link_from_a_form_holds_the_ids_and_feeds_a_mirror(
        client, admin_id, member_id):
    s = _setup(client, admin_id, "oneway", multiple=False, mirror=True)
    try:
        _member(client, s.dst, admin_id, member_id)
        x = _item(client, s.dst, admin_id, "יחיד")
        client.patch(f"/api/tasks/{x}?user_id={admin_id}", json={"status": "done"})
        before = _made(s)
        # a single id, not a list, is accepted too
        r = _submit(client, s, x, AS(member_id))
        assert r.status_code == 200, r.text[:300]
        (t,) = [i for i in _made(s) if i not in before]
        assert _cell(client, t, s.col["id"], admin_id) == [x]
        texts = [e.get("text") for e in _cell(client, t, s.mirror["id"], admin_id)]
        assert texts == ["בוצע"], texts
    finally:
        _drop(client, admin_id, *s.boards)


# ── what is refused ──────────────────────────────────────────────────

def test_ids_the_submitter_may_not_link_are_refused_and_nothing_is_created(
        client, admin_id, member_id):
    s = _setup(client, admin_id, "refuse")
    try:
        _member(client, s.dst, admin_id, member_id)
        ok = _item(client, s.dst, admin_id, "מותר")
        gone = _item(client, s.dst, admin_id, "נמחק")
        shelved = _item(client, s.dst, admin_id, "בארכיון")
        shut = _item(client, s.dst, admin_id, "סגור לחבר")
        elsewhere = _item(client, s.other, admin_id, "בלוח אחר")
        client.delete(f"/api/tasks/{gone}", headers=AS(admin_id))
        with Session(cityos_main.engine) as db:
            db.query(Task).filter(Task.id == shelved).update({"is_archived": True})
            db.commit()
        client.post(f"/api/tasks/{shut}/permissions", headers=AS(admin_id),
                    json={"user_id": member_id, "perm": "none"})
        before = _made(s)
        for why, answer in (("an item from another board", [elsewhere]),
                            ("a deleted item", [gone]),
                            ("an archived item", [shelved]),
                            ("an item the submitter cannot see", [shut]),
                            ("a good id beside a bad one", [ok, elsewhere]),
                            ("an id that does not exist", [10 ** 9]),
                            ("a word", ["abc"]),
                            ("a number too big for any id", [10 ** 30]),
                            ("zero", [0]),
                            ("a negative id", [-ok]),
                            ("a fraction", [ok + 0.5]),
                            ("true", [True]),
                            ("an object", [{"id": ok}])):
            r = _submit(client, s, answer, AS(member_id))
            assert r.status_code == 400, f"{why} was accepted: {r.status_code} {r.text[:200]}"
            _refused_naming_the_question(r, s)
        assert _made(s) == before, "a refused submission still created an item"
    finally:
        _drop(client, admin_id, *s.boards)


def test_an_infinite_id_is_refused_not_a_server_error(client, admin_id, member_id):
    """Python's JSON reader takes Infinity and NaN, and int(inf) raises
    OverflowError — which used to escape as a 500. Sent as raw bytes, because
    a JSON encoder that refused them would make this test prove nothing."""
    s = _setup(client, admin_id, "inf")
    try:
        _member(client, s.dst, admin_id, member_id)
        before = _made(s)
        for lit in ("Infinity", "-Infinity", "NaN", "1e400"):
            r = client.post(f"/api/public/forms/{s.tok}/submit",
                            content=f'{{"answers": {{"{s.qid}": [{lit}]}}}}'.encode(),
                            headers={**AS(member_id), "content-type": "application/json"})
            assert r.status_code == 400, f"{lit}: {r.status_code} {r.text[:200]}"
            _refused_naming_the_question(r, s)
        assert _made(s) == before
    finally:
        _drop(client, admin_id, *s.boards)


def test_two_ids_on_a_single_link_column_are_refused(client, admin_id, member_id):
    s = _setup(client, admin_id, "single", multiple=False)
    try:
        _member(client, s.dst, admin_id, member_id)
        x = _item(client, s.dst, admin_id, "ראשון")
        y = _item(client, s.dst, admin_id, "שני")
        before = _made(s)
        r = _submit(client, s, [x, y], AS(member_id))
        _refused_naming_the_question(r, s)
        assert _made(s) == before
        # the same id twice is one id, and one is what the column takes
        r = _submit(client, s, [x, x], AS(member_id))
        assert r.status_code == 200, f"a duplicate did not collapse: {r.text[:200]}"
    finally:
        _drop(client, admin_id, *s.boards)


def test_an_anonymous_answer_is_refused(client, admin_id):
    """Nobody to check visibility against, so there is nothing an anonymous
    respondent may link — even to an item that exists and is live."""
    s = _setup(client, admin_id, "anon")
    try:
        x = _item(client, s.dst, admin_id, "קיים")
        before = _made(s)
        r = _submit(client, s, [x], ANON)
        _refused_naming_the_question(r, s)
        assert _made(s) == before
    finally:
        _drop(client, admin_id, *s.boards)


def test_a_signed_in_respondent_without_access_to_the_target_is_refused(
        client, admin_id, guinea_id):
    s = _setup(client, admin_id, "noaccess")
    try:
        _member(client, s.src, admin_id, guinea_id)
        x = _item(client, s.dst, admin_id, "לא בשבילך")
        before = _made(s)
        r = _submit(client, s, [x], AS(guinea_id))
        _refused_naming_the_question(r, s)
        assert _made(s) == before
    finally:
        _drop(client, admin_id, *s.boards)


def test_a_required_connect_question_left_blank_is_refused(client, admin_id, member_id):
    s = _setup(client, admin_id, "required", required=True)
    try:
        _member(client, s.dst, admin_id, member_id)
        _item(client, s.dst, admin_id, "אפשרות")
        before = _made(s)
        for blank in ([], None):
            r = _submit(client, s, blank, AS(member_id))
            _refused_naming_the_question(r, s)
        r = client.post(f"/api/public/forms/{s.tok}/submit", json={"answers": {}},
                        headers=AS(member_id))
        _refused_naming_the_question(r, s)
        assert _made(s) == before
    finally:
        _drop(client, admin_id, *s.boards)


def test_an_optional_connect_question_left_blank_is_fine(client, admin_id, member_id):
    s = _setup(client, admin_id, "optional")
    try:
        _member(client, s.dst, admin_id, member_id)
        before = _made(s)
        r = client.post(f"/api/public/forms/{s.tok}/submit", json={"answers": {}},
                        headers=AS(member_id))
        assert r.status_code == 200, r.text[:300]
        (t,) = [i for i in _made(s) if i not in before]
        assert _cell(client, t, s.col["id"], admin_id) == []
    finally:
        _drop(client, admin_id, *s.boards)


# ── the cap ──────────────────────────────────────────────────────────

def test_the_list_stops_at_a_thousand_and_says_so(client, admin_id):
    """Inserted straight into the table — a thousand POSTs would make this
    the slowest test in the file for a fact about one LIMIT clause."""
    s = _setup(client, admin_id, "cap")
    try:
        with Session(cityos_main.engine) as db:
            from models import Group
            g = db.query(Group).filter(Group.board_id == s.dst).first()
            db.add_all([Task(board_id=s.dst, group_id=g.id if g else None,
                             title=f"פריט {i:04d}", position=i) for i in range(1001)])
            db.commit()
        doc = client.get(f"/api/forms/{s.fid}/preview", headers=AS(admin_id)).json()
        q = _q(doc, s.qid)
        assert len(q.get("options") or []) == 1000, len(q.get("options") or [])
        assert q.get("truncated") is True
        assert q.get("limit") == cityos_main.FORM_CONNECT_OPTIONS_MAX == 1000, q.get("limit")
        labels = [o["label"] for o in q["options"]]
        assert labels[0] == "פריט 0000" and labels[-1] == "פריט 0999", \
            "the thousand kept are not the first thousand by title"
    finally:
        _drop(client, admin_id, *s.boards)


# ── the builder ──────────────────────────────────────────────────────

def test_the_builder_does_not_make_a_new_connect_column(client, admin_id):
    s = _setup(client, admin_id, "builder")
    try:
        n = len(_cols(client, s.src))
        r = client.post(f"/api/forms/{s.fid}/fields",
                        json={"type": "connect", "title": "קישור חדש"},
                        headers=AS(admin_id))
        assert r.status_code == 400, f"{r.status_code}: {r.text[:200]}"
        assert len(_cols(client, s.src)) == n, "a refused field still left a column behind"
    finally:
        _drop(client, admin_id, *s.boards)


# ── the page ─────────────────────────────────────────────────────────

def test_the_renderer_draws_the_question_and_gives_back_ids():
    """Radio or tick per item, escaped titles, a search box that narrows,
    the cap said out loud, the no-access sentence focusable and carrying the
    question id, numbers out of collect(), and a required blank reported
    beside the field. See the harness for each."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
