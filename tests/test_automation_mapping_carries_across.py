"""A rule that creates an item on another board fills it in by the mapping, field by field.

Reported (2026-12-01): "כאשר הסטטוס משתנה בלוח A, צור פריט בלוח B" — the item
appears on B, but "הנתונים לא עוברים לפי המיפוי". Several shapes of this have
been fixed one at a time (a status dict, a dropdown list, a people list, a
status carried by its word); this file pins the WHOLE matrix the mapping dialog
offers, so the next shape that does not carry is found here rather than by the
person whose hand-off arrived empty.

Every rule here is built the way the builder saves it (Automations.save in
frontend/index.html): recipe status_create_in_board, `t_status` a built-in
status key, `a_board` / `a_target_group` as integers, `a_text` the new name,
and `a_map` a list of {from, to} where a side is either a built-in key
(title/status/priority/due/description/assignees — caps.map.builtins) or a
board column's id. The dialog offers a pair whenever the two sides share a
`kind` (automations.FIELD_MATRIX), so status ↔ priority ↔ dropdown are all one
kind and so are text ↔ long_text, date ↔ due — those pairs are offered, and so
they must carry.

Cells are stored the way the board stores them: a status column cell is the
option {id, label, color} (setCell in the status picker), a dropdown cell a
list of words, a people cell a list of ids, a date cell the ISO day.

A value the target field cannot hold — a word it does not offer, several
dropdown words into a one-value field, a non-date into a date, a person who
may not be named on board B — does not cost the item (decided 2026-12-01).
The item is made with every field that fits, the unfit one is left off and
named in the run («השדה ‹<title>› לא הועתק — <why>»), the run is outcome
«ran» with status «partial» («הצליחה חלקית»), and it does not count toward
the failure pause. The second half of this file pins that.

Each case is its own pair of boards and its own rule, so one shape that fails
cannot hide behind another. Boards are moved to the bin in a `finally`.
"""
import pytest
from sqlalchemy.orm import Session

import main as cityos_main
from models import Automation, Board, Task

RECIPE = "status_create_in_board"

SRC_STATUS_OPTS = [{"label": "בטיפול", "color": "#fdab3d"},
                   {"label": "מאושר", "color": "#00c875"},
                   {"label": "תקוע", "color": "#e2445c"}]
# the same words in a different order, as a board built separately would hold them
DST_STATUS_OPTS = [{"label": "תקוע", "color": "#e2445c"},
                   {"label": "מאושר", "color": "#00c875"},
                   {"label": "בטיפול", "color": "#fdab3d"}]
PLACE = "רמת גן - עיריה"

SRC_COLS = [
    {"id": "s_txt", "type": "text", "title": "מספר נוהל"},
    {"id": "s_lt", "type": "long_text", "title": "הערות"},
    {"id": "s_num", "type": "number", "title": "עלות"},
    {"id": "s_st", "type": "status", "title": "שלב", "options": SRC_STATUS_OPTS},
    {"id": "s_dd", "type": "dropdown", "title": "רשות", "options": [PLACE, "אחר"]},
    {"id": "s_date", "type": "date", "title": "תאריך חתימה"},
    {"id": "s_ppl", "type": "people", "title": "רכזת"},
]
DST_COLS = [
    {"id": "d_txt", "type": "text", "title": "מספר נוהל (יעד)"},
    {"id": "d_lt", "type": "long_text", "title": "הערות (יעד)"},
    {"id": "d_num", "type": "number", "title": "עלות (יעד)"},
    {"id": "d_st", "type": "status", "title": "שלב (יעד)", "options": DST_STATUS_OPTS},
    {"id": "d_dd", "type": "dropdown", "title": "רשות (יעד)", "options": ["אחר", PLACE]},
    {"id": "d_date", "type": "date", "title": "תאריך חתימה (יעד)"},
    {"id": "d_ppl", "type": "people", "title": "רכזת (יעד)"},
]

SRC_TITLE = "נוהל 77"
DESCRIPTION = "תיאור הנוהל"
DUE = "2026-12-24"


def _cols(client, bid):
    return client.get(f"/api/boards/{bid}").json()["columns"]


def _board(client, admin_id, name, extra):
    bid = client.post("/api/boards", json={"name": name, "user_id": admin_id}).json()["id"]
    r = client.patch(f"/api/boards/{bid}",
                     json={"actor_id": admin_id, "columns": _cols(client, bid) + extra})
    assert r.status_code == 200, r.text
    return bid


def _src_cells(admin_id):
    return {"s_txt": "N-2026-77", "s_lt": "שורה ראשונה\nשורה שנייה",
            "s_num": 1250, "s_st": {"id": None, "label": "מאושר", "color": "#00c875"},
            "s_dd": [PLACE], "s_date": "2026-12-15", "s_ppl": [admin_id]}


def _save_rule(client, admin_id, src, dst, tag, mapping):
    """The body Automations.save() posts for a new active rule."""
    grp = client.get(f"/api/boards/{dst}").json()["groups"][0]["id"]
    return client.post(f"/api/boards/{src}/automations?user_id={admin_id}",
                       json={"recipe_id": RECIPE, "name": "", "description": "",
                             "status": "active", "notify_all_members": False,
                             "config": {"t_status": "done", "a_board": int(dst),
                                        "a_target_group": int(grp),
                                        "a_text": f"יעד {tag}", "a_map": mapping}})


def _fire(client, admin_id, src):
    r = client.post("/api/tasks", json={
        "board_id": src, "title": SRC_TITLE, "user_id": admin_id,
        "status": "todo", "priority": "high", "due_date": DUE,
        "description": DESCRIPTION, "assignee_ids": [admin_id],
        "custom_fields": _src_cells(admin_id)})
    assert r.status_code == 200, r.text
    tid = r.json()["id"]
    r = client.patch(f"/api/tasks/{tid}", json={"status": "done", "user_id": admin_id})
    assert r.status_code == 200, r.text
    return tid


def _made(dst, tag):
    with Session(cityos_main.engine) as db:
        return [t.id for t in db.query(Task).filter(
            Task.board_id == dst, Task.title == f"יעד {tag}",
            Task.deleted_at == None).all()]   # noqa: E711


def _runs(client, admin_id, src):
    got = client.get(f"/api/boards/{src}/automations/runs?user_id={admin_id}").json()
    rows = got.get("runs", got) if isinstance(got, dict) else got
    return [(r.get("outcome") or r.get("status"), r.get("reason") or r.get("error") or "")
            for r in rows]


def _cleanup(client, admin_id, *bids):
    for b in bids:
        if b:
            client.delete(f"/api/boards/{b}?user_id={admin_id}")


# ── what each target field holds afterwards ────────────────────────────────
def _label(v):
    return v.get("label") if isinstance(v, dict) else v


def _read(db, task, to):
    board = db.get(Board, task.board_id)
    if to == "title":
        return task.title
    if to == "status":
        return cityos_main._status_label(board, None, cityos_main._task_status_key(task))
    if to == "priority":
        return cityos_main._status_label(board, cityos_main.PRIORITY_AS_STATUS,
                                         cityos_main._task_priority_key(task))
    if to == "due":
        return task.due_date.date().isoformat() if task.due_date else None
    if to == "description":
        return task.description
    if to == "assignees":
        return sorted(u.id for u in task.assignees)
    v = (task.custom_fields or {}).get(to)
    col = next((c for c in (board.settings or {}).get("columns", []) if c.get("id") == to), {})
    if col.get("type") == "dropdown":
        # a lone word and a one-word list are the same cell (_dropdown_cell_words:
        # set_column has always written the former, the grid writes the latter)
        return cityos_main._dropdown_cell_words(v)
    if isinstance(v, dict):
        return _label(v)
    return v


# (from, to, expected value on the new item). `admin` stands in for admin_id.
CASES = [
    # the built-ins, each into itself
    ("status", "status", "בוצע"),
    ("priority", "priority", "גבוהה"),
    ("due", "due", DUE),
    ("assignees", "assignees", ["admin"]),
    ("description", "description", DESCRIPTION),
    # the item's name into a text column (the old pickMap dialog offers title)
    ("title", "d_txt", SRC_TITLE),
    # each column type into a column of the same type
    ("s_txt", "d_txt", "N-2026-77"),
    ("s_lt", "d_lt", "שורה ראשונה\nשורה שנייה"),
    ("s_num", "d_num", 1250),
    ("s_st", "d_st", "מאושר"),
    ("s_dd", "d_dd", [PLACE]),
    ("s_date", "d_date", "2026-12-15"),
    ("s_ppl", "d_ppl", ["admin"]),
    # across types the dialog offers because the kinds match
    ("s_txt", "d_lt", "N-2026-77"),
    ("description", "d_lt", DESCRIPTION),
    ("s_date", "due", "2026-12-15"),
    ("due", "d_date", DUE),
    ("s_ppl", "assignees", ["admin"]),
    ("assignees", "d_ppl", ["admin"]),
    ("status", "d_st", None),          # «בוצע» is not in d_st — see below
    ("s_st", "d_dd", None),            # «מאושר» is not in d_dd — see below
    ("s_dd", "d_st", None),            # PLACE is not in d_st — see below
]
# s_date->due is here because a date column's ISO string was once assigned
# straight to Task.due_date (a DateTime): SQLite refused it, the run failed
# and the new item was taken back.
#
# The three None rows above are pairs whose WORD the target does not offer;
# they are covered by the explicit tests further down with a target that does.
CASES = [c for c in CASES if c[2] is not None]


def _norm(expected, admin_id):
    if isinstance(expected, list):
        return sorted(admin_id if x == "admin" else x for x in expected)
    return expected


def _check_pair(client, admin_id, tag, frm, to, expected,
                src_extra=(), dst_extra=()):
    src = dst = None
    try:
        src = _board(client, admin_id, f"מיפוי מקור {tag}", SRC_COLS + list(src_extra))
        dst = _board(client, admin_id, f"מיפוי יעד {tag}", DST_COLS + list(dst_extra))
        mapping = [{"from": frm, "to": to}]
        r = _save_rule(client, admin_id, src, dst, tag, mapping)
        assert r.status_code == 200, f"{frm} → {to} refused at the save: {r.text}"
        rule = r.json()
        # the pairing is stored on the rule, as it was sent
        listed = client.get(f"/api/boards/{src}/automations?user_id={admin_id}").json()
        row = next(a for a in listed["automations"] if a["id"] == rule["id"])
        assert row["config"].get("a_map") == mapping, row["config"]

        _fire(client, admin_id, src)
        made = _made(dst, tag)
        runs = _runs(client, admin_id, src)
        assert len(made) == 1, (f"{frm} → {to}: expected one new item on board B, "
                                f"found {len(made)}; runs: {runs}")
        with Session(cityos_main.engine) as db:
            got = _read(db, db.get(Task, made[0]), to)
        if isinstance(got, list):
            got = sorted(got)
        assert got == _norm(expected, admin_id), \
            f"{frm} → {to}: expected {expected!r}, the new item holds {got!r}; runs: {runs}"
    finally:
        _cleanup(client, admin_id, src, dst)


@pytest.mark.parametrize("frm,to,expected", CASES,
                         ids=[f"{a}->{b}" for a, b, _ in CASES])
def test_a_mapped_field_arrives_on_the_new_item(client, admin_id, frm, to, expected):
    _check_pair(client, admin_id, f"{frm}-{to}", frm, to, expected)


# ── the cross-kind pairs, with a target that offers the word ───────────────
def test_the_built_in_status_lands_in_a_status_column_that_has_its_word(client, admin_id):
    extra = [{"id": "d_st2", "type": "status", "title": "מצב",
              "options": [{"label": "בוצע", "color": "#00c875"},
                          {"label": "תקוע", "color": "#e2445c"}]}]
    _check_pair(client, admin_id, "status-d_st2", "status", "d_st2", "בוצע",
                dst_extra=extra)


def test_a_status_column_lands_in_a_dropdown_that_offers_its_word(client, admin_id):
    """The dialog offers status → dropdown (both kind "status"). A dropdown
    holds a list of words, so «מאושר» should arrive as ["מאושר"]."""
    extra = [{"id": "d_dd2", "type": "dropdown", "title": "שלב כרשימה",
              "options": ["מאושר", "תקוע"]}]
    _check_pair(client, admin_id, "s_st-d_dd2", "s_st", "d_dd2", ["מאושר"],
                dst_extra=extra)


def test_the_built_in_status_lands_in_a_dropdown_that_offers_its_word(client, admin_id):
    """The built-in status is carried as its WORD. It once reached the
    dropdown as its raw key ("done"), which the dropdown refused, and the
    refusal took the new item back: nothing appeared on board B."""
    extra = [{"id": "d_dd3", "type": "dropdown", "title": "סטטוס כרשימה",
              "options": ["בוצע", "תקוע"]}]
    _check_pair(client, admin_id, "status-d_dd3", "status", "d_dd3", ["בוצע"],
                dst_extra=extra)


def test_a_dropdown_word_lands_in_a_status_column_that_has_it(client, admin_id):
    extra = [{"id": "d_st3", "type": "status", "title": "רשות כסטטוס",
              "options": [{"label": PLACE, "color": "#579bfc"},
                          {"label": "אחר", "color": "#c4c4c4"}]}]
    _check_pair(client, admin_id, "s_dd-d_st3", "s_dd", "d_st3", PLACE,
                dst_extra=extra)


def test_a_status_column_lands_in_the_built_in_status_by_its_word(client, admin_id):
    """s_st «מאושר» is not a default status word; with the source cell set to
    «תקוע», which is, it should land as the target's own תקוע."""
    src = dst = None
    tag = "s_st-status"
    try:
        src = _board(client, admin_id, f"מיפוי מקור {tag}", SRC_COLS)
        dst = _board(client, admin_id, f"מיפוי יעד {tag}", DST_COLS)
        r = _save_rule(client, admin_id, src, dst, tag, [{"from": "s_st", "to": "status"}])
        assert r.status_code == 200, r.text
        tid = client.post("/api/tasks", json={
            "board_id": src, "title": SRC_TITLE, "user_id": admin_id, "status": "todo",
            "custom_fields": {"s_st": {"id": None, "label": "תקוע", "color": "#e2445c"}}}
        ).json()["id"]
        client.patch(f"/api/tasks/{tid}", json={"status": "done", "user_id": admin_id})
        made = _made(dst, tag)
        assert len(made) == 1, _runs(client, admin_id, src)
        with Session(cityos_main.engine) as db:
            assert _read(db, db.get(Task, made[0]), "status") == "תקוע"
    finally:
        _cleanup(client, admin_id, src, dst)


def test_a_dropdown_word_lands_in_the_built_in_status(client, admin_id):
    """dropdown → סטטוס is offered (same kind). A dropdown holding «תקוע»
    sets the new item's סטטוס to תקוע — the list was once dropped without a
    word while the run read «ran»."""
    extra = [{"id": "s_dd2", "type": "dropdown", "title": "מצב כרשימה",
              "options": ["תקוע", "בוצע"]}]
    src = dst = None
    tag = "s_dd2-status"
    try:
        src = _board(client, admin_id, f"מיפוי מקור {tag}", SRC_COLS + extra)
        dst = _board(client, admin_id, f"מיפוי יעד {tag}", DST_COLS)
        r = _save_rule(client, admin_id, src, dst, tag, [{"from": "s_dd2", "to": "status"}])
        assert r.status_code == 200, r.text
        tid = client.post("/api/tasks", json={
            "board_id": src, "title": SRC_TITLE, "user_id": admin_id, "status": "todo",
            "custom_fields": {"s_dd2": ["תקוע"]}}).json()["id"]
        client.patch(f"/api/tasks/{tid}", json={"status": "done", "user_id": admin_id})
        made = _made(dst, tag)
        assert len(made) == 1, _runs(client, admin_id, src)
        with Session(cityos_main.engine) as db:
            got = _read(db, db.get(Task, made[0]), "status")
        assert got == "תקוע", f"expected תקוע, the new item's status is {got!r}"
    finally:
        _cleanup(client, admin_id, src, dst)


def test_a_dropdown_word_lands_in_the_built_in_priority(client, admin_id):
    """dropdown → עדיפות is offered (same kind); a dropdown holding «גבוהה»
    sets the priority to גבוהה — the value was once dropped without a word
    while the run read «ran»."""
    extra = [{"id": "s_dd3", "type": "dropdown", "title": "דחיפות כרשימה",
              "options": ["גבוהה", "נמוכה"]}]
    src = dst = None
    tag = "s_dd3-priority"
    try:
        src = _board(client, admin_id, f"מיפוי מקור {tag}", SRC_COLS + extra)
        dst = _board(client, admin_id, f"מיפוי יעד {tag}", DST_COLS)
        r = _save_rule(client, admin_id, src, dst, tag, [{"from": "s_dd3", "to": "priority"}])
        assert r.status_code == 200, r.text
        tid = client.post("/api/tasks", json={
            "board_id": src, "title": SRC_TITLE, "user_id": admin_id, "status": "todo",
            "custom_fields": {"s_dd3": ["גבוהה"]}}).json()["id"]
        client.patch(f"/api/tasks/{tid}", json={"status": "done", "user_id": admin_id})
        made = _made(dst, tag)
        assert len(made) == 1, _runs(client, admin_id, src)
        with Session(cityos_main.engine) as db:
            got = _read(db, db.get(Task, made[0]), "priority")
        assert got == "גבוהה", f"expected גבוהה, the new item's priority is {got!r}"
    finally:
        _cleanup(client, admin_id, src, dst)


def test_a_status_column_lands_in_the_built_in_priority_by_its_word(client, admin_id):
    extra = [{"id": "s_urg", "type": "status", "title": "דחיפות",
              "options": [{"label": "גבוהה", "color": "#fdab3d"},
                          {"label": "נמוכה", "color": "#579bfc"}]}]
    src = dst = None
    tag = "s_urg-priority"
    try:
        src = _board(client, admin_id, f"מיפוי מקור {tag}", SRC_COLS + extra)
        dst = _board(client, admin_id, f"מיפוי יעד {tag}", DST_COLS)
        r = _save_rule(client, admin_id, src, dst, tag, [{"from": "s_urg", "to": "priority"}])
        assert r.status_code == 200, r.text
        tid = client.post("/api/tasks", json={
            "board_id": src, "title": SRC_TITLE, "user_id": admin_id, "status": "todo",
            "custom_fields": {"s_urg": {"id": None, "label": "גבוהה", "color": "#fdab3d"}}}
        ).json()["id"]
        client.patch(f"/api/tasks/{tid}", json={"status": "done", "user_id": admin_id})
        made = _made(dst, tag)
        assert len(made) == 1, _runs(client, admin_id, src)
        with Session(cityos_main.engine) as db:
            assert _read(db, db.get(Task, made[0]), "priority") == "גבוהה"
    finally:
        _cleanup(client, admin_id, src, dst)


# ── the whole mapping at once, as the item form saves it ───────────────────
FULL_MAP = [("status", "status"), ("priority", "priority"), ("due", "due"),
            ("assignees", "assignees"), ("description", "description"),
            ("s_txt", "d_txt"), ("s_lt", "d_lt"), ("s_num", "d_num"),
            ("s_st", "d_st"), ("s_dd", "d_dd"), ("s_date", "d_date"),
            ("s_ppl", "d_ppl")]


def test_a_full_mapping_carries_every_field_in_one_firing(client, admin_id):
    """The way somebody actually fills in «הפריט שייווצר»: every field paired.
    One pair that cannot be written must not cost the other eleven."""
    src = dst = None
    tag = "full"
    try:
        src = _board(client, admin_id, f"מיפוי מקור {tag}", SRC_COLS)
        dst = _board(client, admin_id, f"מיפוי יעד {tag}", DST_COLS)
        mapping = [{"from": a, "to": b} for a, b in FULL_MAP]
        r = _save_rule(client, admin_id, src, dst, tag, mapping)
        assert r.status_code == 200, r.text
        _fire(client, admin_id, src)
        made = _made(dst, tag)
        runs = _runs(client, admin_id, src)
        assert len(made) == 1, f"no item on board B; runs: {runs}"
        want = {"status": "בוצע", "priority": "גבוהה", "due": DUE,
                "assignees": [admin_id], "description": DESCRIPTION,
                "d_txt": "N-2026-77", "d_lt": "שורה ראשונה\nשורה שנייה",
                "d_num": 1250, "d_st": "מאושר", "d_dd": [PLACE],
                "d_date": "2026-12-15", "d_ppl": [admin_id]}
        with Session(cityos_main.engine) as db:
            t = db.get(Task, made[0])
            got = {k: _read(db, t, k) for k in want}
        wrong = {k: (want[k], got[k]) for k in want if got[k] != want[k]}
        assert not wrong, f"expected → got: {wrong}; runs: {runs}"
    finally:
        _cleanup(client, admin_id, src, dst)


# ── the mapping survives the save, the list and an edit ────────────────────
def test_the_mapping_is_kept_through_an_edit_and_its_publish(client, admin_id):
    """Editing an ACTIVE rule writes a draft version (update_automation) and
    the live rule keeps the old pairing until it is published. Pinned here:
    after the publish the new pairing is what is stored and what runs."""
    src = dst = None
    tag = "edit"
    try:
        src = _board(client, admin_id, f"מיפוי מקור {tag}", SRC_COLS)
        dst = _board(client, admin_id, f"מיפוי יעד {tag}", DST_COLS)
        first = [{"from": "s_txt", "to": "d_txt"}]
        r = _save_rule(client, admin_id, src, dst, tag, first)
        assert r.status_code == 200, r.text
        rule = r.json()
        # the builder's edit: the stored config, with the blanks it owns rewritten
        cfg = dict(rule["config"])
        second = first + [{"from": "s_num", "to": "d_num"}]
        cfg["a_map"] = second
        r = client.patch(f"/api/automations/{rule['id']}?user_id={admin_id}",
                         json={"config": cfg, "name": "", "description": "",
                               "etag": rule.get("etag")})
        assert r.status_code == 200, r.text
        listed = client.get(f"/api/boards/{src}/automations?user_id={admin_id}").json()
        row = next(a for a in listed["automations"] if a["id"] == rule["id"])
        assert row["config"]["a_map"] == first, \
            "an edit to an active rule must not change what is running before its publish"
        r = client.post(f"/api/automations/{rule['id']}/publish?user_id={admin_id}",
                        json={"etag": row.get("etag")})
        assert r.status_code == 200, r.text
        listed = client.get(f"/api/boards/{src}/automations?user_id={admin_id}").json()
        row = next(a for a in listed["automations"] if a["id"] == rule["id"])
        assert row["config"]["a_map"] == second, row["config"]

        _fire(client, admin_id, src)
        made = _made(dst, tag)
        assert len(made) == 1, _runs(client, admin_id, src)
        with Session(cityos_main.engine) as db:
            cf = db.get(Task, made[0]).custom_fields or {}
        assert cf.get("d_txt") == "N-2026-77" and cf.get("d_num") == 1250, cf
    finally:
        _cleanup(client, admin_id, src, dst)


def test_no_compatible_pair_is_skipped_as_an_invalid_mapping(client, admin_id):
    """Every pair the dialog offers (kinds equal) passes _map_problems — none
    of them turns the firing into «מיפוי שדות אינו תקין»."""
    src = dst = None
    tag = "problems"
    try:
        src = _board(client, admin_id, f"מיפוי מקור {tag}", SRC_COLS)
        dst = _board(client, admin_id, f"מיפוי יעד {tag}", DST_COLS)
        pairs = [(a, b) for a, b, _ in CASES] + [
            ("status", "d_st"), ("s_st", "d_dd"), ("s_dd", "d_st"),
            ("s_dd", "status"), ("s_st", "priority"), ("priority", "d_dd")]
        with Session(cityos_main.engine) as db:
            bad = {f"{a}->{b}": cityos_main._map_problems(db, src, dst, [{"from": a, "to": b}])
                   for a, b in pairs}
        bad = {k: v for k, v in bad.items() if v}
        assert not bad, bad
    finally:
        _cleanup(client, admin_id, src, dst)


# ── a value that does not fit: the item is still made, the field is named ──
def _run_rows(client, admin_id, src, rule_id):
    got = client.get(f"/api/boards/{src}/automations/runs?user_id={admin_id}").json()
    rows = got.get("runs", got) if isinstance(got, dict) else got
    return [r for r in rows if r.get("automation_id") == rule_id]


def _strikes(rule_id):
    with Session(cityos_main.engine) as db:
        a = db.get(Automation, rule_id)
        return (a.consecutive_failures or 0), a.status


def _invite(client, admin_id, bid, uid):
    r = client.post(f"/api/boards/{bid}/members",
                    json={"actor_id": admin_id, "user_id": uid, "role": "editor"})
    assert r.status_code == 200, r.text


def _not_on(bid, uid):
    with Session(cityos_main.engine) as db:
        assert not cityos_main._can_be_assigned(db, bid, uid), \
            f"precondition: user {uid} must not be taggable on board {bid}"


def _name(uid):
    with Session(cityos_main.engine) as db:
        return db.get(cityos_main.User, uid).name


def _fire_with(client, admin_id, src, cells, title=SRC_TITLE, **kw):
    r = client.post("/api/tasks", json={
        "board_id": src, "title": title, "user_id": admin_id, "status": "todo",
        "custom_fields": cells, **kw})
    assert r.status_code == 200, r.text
    tid = r.json()["id"]
    r = client.patch(f"/api/tasks/{tid}", json={"status": "done", "user_id": admin_id})
    assert r.status_code == 200, r.text
    return tid


def _check_partial(client, admin_id, tag, frm, to, cells, field_title,
                   src_extra=(), dst_extra=(), member=None, written=None,
                   refused=None, fire_kw=None, phrases=("לא הועתק",), names=()):
    """One unfit pair beside one that fits (s_txt → d_txt). The item is made,
    the fitting field arrives, the unfit one does not (`refused` says what it
    must not hold, `written` what it must), the run is «ran» / «partial» and
    names ‹field_title› with «לא הועתק», and the pause counter stays at 0.

    When the field was half written (two people, one of whom fits) the field
    WAS copied, so the note may say «הועתק חלקית» instead — `phrases` lists
    what is accepted — and must then name the person left off (`names`)."""
    src = dst = None
    try:
        src = _board(client, admin_id, f"מיפוי מקור {tag}", SRC_COLS + list(src_extra))
        dst = _board(client, admin_id, f"מיפוי יעד {tag}", DST_COLS + list(dst_extra))
        if member is not None:
            _invite(client, admin_id, src, member)
            _not_on(dst, member)
        mapping = [{"from": "s_txt", "to": "d_txt"}, {"from": frm, "to": to}]
        r = _save_rule(client, admin_id, src, dst, tag, mapping)
        assert r.status_code == 200, f"{frm} → {to} refused at the save: {r.text}"
        rule_id = r.json()["id"]
        _fire_with(client, admin_id, src, {"s_txt": "N-2026-77", **cells},
                   **(fire_kw or {}))
        made = _made(dst, tag)
        runs = _run_rows(client, admin_id, src, rule_id)
        brief = [(x.get("outcome"), x.get("status"), x.get("reason")) for x in runs]
        assert len(made) == 1, (f"{frm} → {to}: the item was not made on board B "
                                f"(found {len(made)}); runs: {brief}")
        with Session(cityos_main.engine) as db:
            t = db.get(Task, made[0])
            assert _read(db, t, "d_txt") == "N-2026-77", \
                f"the field that fits did not travel; runs: {brief}"
            got = _read(db, t, to)
        if isinstance(got, list):
            got = sorted(got)
        if written is not None:
            assert got == sorted(written) if isinstance(written, list) else got == written, \
                f"{frm} → {to}: expected {written!r}, the new item holds {got!r}; runs: {brief}"
        for bad in (refused or []):
            held = got if isinstance(got, list) else [got]
            assert bad not in held, \
                f"{frm} → {to}: {bad!r} was written though it does not fit; runs: {brief}"
        assert runs, "no run was recorded"
        assert runs[0]["outcome"] == "ran", brief
        assert runs[0]["status"] == "partial", brief
        reason = runs[0].get("reason") or ""
        assert f"‹{field_title}›" in reason and any(w in reason for w in phrases), \
            f"the run does not name ‹{field_title}› with {phrases}: {reason!r}"
        for who in names:
            assert who in reason, f"the run does not name {who!r}, who was left off: {reason!r}"
        strikes, status = _strikes(rule_id)
        assert strikes == 0 and status == "active", (strikes, status)
    finally:
        _cleanup(client, admin_id, src, dst)


def test_a_word_the_built_in_status_does_not_offer_is_named_and_the_item_is_made(
        client, admin_id):
    """«מאושר» is not one of the default status words on board B."""
    _check_partial(client, admin_id, "unfit-status", "s_st", "status",
                   {"s_st": {"id": None, "label": "מאושר", "color": "#00c875"}},
                   "סטטוס", refused=["מאושר"])


def test_a_word_the_built_in_priority_does_not_offer_is_named_and_the_item_is_made(
        client, admin_id):
    _check_partial(client, admin_id, "unfit-priority", "s_st", "priority",
                   {"s_st": {"id": None, "label": "מאושר", "color": "#00c875"}},
                   "עדיפות", refused=["מאושר"])


def test_several_dropdown_words_into_the_built_in_status_are_named_and_the_item_is_made(
        client, admin_id):
    """A status holds one word; a dropdown holding two is not one status, and
    picking one of them would be a guess."""
    extra = [{"id": "s_dd4", "type": "dropdown", "title": "מצבים",
              "options": ["תקוע", "בוצע"]}]
    _check_partial(client, admin_id, "unfit-dd-many", "s_dd4", "status",
                   {"s_dd4": ["תקוע", "בוצע"]}, "סטטוס", src_extra=extra)


def test_a_value_that_is_not_a_date_into_the_due_date_is_named_and_the_item_is_made(
        client, admin_id):
    """A date column holding something that is not a day — an imported board
    keeps whatever its source kept. The cell is planted directly, since the
    board's own write would refuse it."""
    src = dst = None
    tag = "unfit-due"
    try:
        src = _board(client, admin_id, f"מיפוי מקור {tag}", SRC_COLS)
        dst = _board(client, admin_id, f"מיפוי יעד {tag}", DST_COLS)
        mapping = [{"from": "s_txt", "to": "d_txt"}, {"from": "s_date", "to": "due"}]
        r = _save_rule(client, admin_id, src, dst, tag, mapping)
        assert r.status_code == 200, r.text
        rule_id = r.json()["id"]
        tid = client.post("/api/tasks", json={
            "board_id": src, "title": SRC_TITLE, "user_id": admin_id, "status": "todo",
            "custom_fields": {"s_txt": "N-2026-77"}}).json()["id"]
        with Session(cityos_main.engine) as db:
            t = db.get(Task, tid)
            t.custom_fields = {**(t.custom_fields or {}), "s_date": "בקרוב"}
            db.commit()
        r = client.patch(f"/api/tasks/{tid}", json={"status": "done", "user_id": admin_id})
        assert r.status_code == 200, r.text
        made = _made(dst, tag)
        runs = _run_rows(client, admin_id, src, rule_id)
        brief = [(x.get("outcome"), x.get("status"), x.get("reason")) for x in runs]
        assert len(made) == 1, f"the item was not made on board B; runs: {brief}"
        with Session(cityos_main.engine) as db:
            t = db.get(Task, made[0])
            assert _read(db, t, "d_txt") == "N-2026-77", brief
            assert t.due_date is None, t.due_date
        assert runs and runs[0]["outcome"] == "ran" and runs[0]["status"] == "partial", brief
        reason = runs[0].get("reason") or ""
        assert "לא הועתק" in reason and "‹תאריך יעד›" in reason, reason
        assert _strikes(rule_id) == (0, "active"), _strikes(rule_id)
    finally:
        _cleanup(client, admin_id, src, dst)


def test_a_person_not_on_board_b_mapped_into_assignees_is_named_and_the_item_is_made(
        client, admin_id, member_id):
    """Left off silently, the person who expected to be handed the work never
    learns why they were not. Named, somebody can invite them."""
    _check_partial(client, admin_id, "unfit-assignee", "s_ppl", "assignees",
                   {"s_ppl": [member_id]}, "אחראים", member=member_id,
                   refused=[member_id])


def test_a_person_not_on_board_b_mapped_into_a_people_column_is_named_and_the_item_is_made(
        client, admin_id, member_id):
    _check_partial(client, admin_id, "unfit-ppl", "s_ppl", "d_ppl",
                   {"s_ppl": [member_id]}, "רכזת (יעד)", member=member_id,
                   refused=[member_id])


def test_of_two_people_into_assignees_the_one_who_fits_is_written_and_the_other_named(
        client, admin_id, member_id):
    _check_partial(client, admin_id, "mix-assignee", "s_ppl", "assignees",
                   {"s_ppl": [admin_id, member_id]}, "אחראים", member=member_id,
                   written=[admin_id], refused=[member_id],
                   phrases=("לא הועתק", "הועתק חלקית"), names=(_name(member_id),))


def test_of_two_people_into_a_people_column_the_one_who_fits_is_written_and_the_other_named(
        client, admin_id, member_id):
    _check_partial(client, admin_id, "mix-ppl", "s_ppl", "d_ppl",
                   {"s_ppl": [admin_id, member_id]}, "רכזת (יעד)", member=member_id,
                   written=[admin_id], refused=[member_id],
                   phrases=("לא הועתק", "הועתק חלקית"), names=(_name(member_id),))


def test_five_partial_runs_in_a_row_do_not_pause_the_rule(client, admin_id):
    """AUTOMATION_FAIL_CUTOFF is five failures in a row. A field left off is
    not a failure — the item was made — so five of them, from five different
    source items, leave the rule running and its strike count at zero."""
    src = dst = None
    tag = "five-partial"
    try:
        src = _board(client, admin_id, f"מיפוי מקור {tag}", SRC_COLS)
        dst = _board(client, admin_id, f"מיפוי יעד {tag}", DST_COLS)
        mapping = [{"from": "s_txt", "to": "d_txt"}, {"from": "s_st", "to": "status"}]
        r = _save_rule(client, admin_id, src, dst, tag, mapping)
        assert r.status_code == 200, r.text
        rule_id = r.json()["id"]
        for i in range(cityos_main.AUTOMATION_FAIL_CUTOFF):
            _fire_with(client, admin_id, src,
                       {"s_txt": f"N-{i}",
                        "s_st": {"id": None, "label": "מאושר", "color": "#00c875"}},
                       title=f"{SRC_TITLE} {i}")
        runs = _run_rows(client, admin_id, src, rule_id)
        brief = [(x.get("outcome"), x.get("status"), x.get("reason")) for x in runs]
        assert len(_made(dst, tag)) == cityos_main.AUTOMATION_FAIL_CUTOFF, brief
        assert len(runs) == cityos_main.AUTOMATION_FAIL_CUTOFF, brief
        assert all(x["outcome"] == "ran" and x["status"] == "partial" for x in runs), brief
        assert _strikes(rule_id) == (0, "active"), (_strikes(rule_id), brief)
    finally:
        _cleanup(client, admin_id, src, dst)
