"""A timeline and a files column carry across in «צור פריט בלוח אחר».

Reported 2026-12-03: «לא מתאכלסים כל הערכים שהוגדרו במיפוי האוטומציה». Every
other kind of column arrived; two did not, and neither said so plainly:

  · a TIMELINE is {from, to}, and the mapping wrote it through the one-day
    coercion, which str()ed the range and refused it as "not a date" — the
    run read «הצליחה חלקית» and the new item had no timeline;
  · a FILES column is a "check" to the mapping's kind table, so its list went
    through the yes/no coercion and the new item's cell held `True` — no file
    at all, and a run that said it had succeeded.

Pinned here: a timeline arrives as the same range; a single date into a
timeline is the one-day range; a timeline into a date or the due date gives
its END; files arrive as COPIES (a new upload each, the source's untouched —
two cells naming one upload is one delete away from a broken link, the same
reason the duplicate action does not share them); a file the import only
named comes across as the name; and a value that is not files is refused with
its reason while the item is still made. Each test moves its boards to the bin
in a `finally`.
"""
from sqlalchemy.orm import Session

import main as cityos_main
from models import Task, UploadedFile

RANGE = {"from": "2026-12-01", "to": "2026-12-20"}


def _board(client, admin_id, name, cols):
    bid = client.post("/api/boards", json={"name": name, "user_id": admin_id}).json()["id"]
    have = client.get(f"/api/boards/{bid}").json()["columns"]
    r = client.patch(f"/api/boards/{bid}", json={"actor_id": admin_id, "columns": have + cols})
    assert r.status_code == 200, r.text
    return bid


def _hand_off(client, admin_id, tag, src_cols, dst_cols, mapping, cells, **item):
    """Two boards, the rule Automations.save() posts, one item that reaches
    «בוצע». Returns (src, dst, the new item or None, the newest run)."""
    src = _board(client, admin_id, f"מקור {tag}", src_cols)
    dst = _board(client, admin_id, f"יעד {tag}", dst_cols)
    grp = client.get(f"/api/boards/{dst}").json()["groups"][0]["id"]
    r = client.post(f"/api/boards/{src}/automations?user_id={admin_id}",
                    json={"recipe_id": "status_create_in_board", "status": "active",
                          "name": "", "description": "",
                          "config": {"t_status": "done", "a_board": int(dst),
                                     "a_target_group": int(grp), "a_text": f"יעד {tag}",
                                     "a_map": mapping}})
    assert r.status_code == 200, r.text
    tid = client.post("/api/tasks", json={"board_id": src, "title": f"מקור {tag}",
                                          "user_id": admin_id, **item}).json()["id"]
    # cells written after the item exists, the way the grid writes them
    r = client.patch(f"/api/tasks/{tid}", json={"custom_fields": cells, "user_id": admin_id})
    assert r.status_code == 200, r.text
    client.patch(f"/api/tasks/{tid}", json={"status": "done", "user_id": admin_id})
    runs = client.get(f"/api/boards/{src}/automations/runs?user_id={admin_id}").json()
    rows = runs.get("runs", runs) if isinstance(runs, dict) else runs
    with Session(cityos_main.engine) as db:
        made = db.query(Task).filter(Task.board_id == dst, Task.title == f"יעד {tag}").first()
        made = (made.id, dict(made.custom_fields or {}), made.due_date) if made else None
    return src, dst, made, (rows[0] if rows else {})


def _cleanup(client, admin_id, *bids):
    for b in bids:
        if b:
            client.delete(f"/api/boards/{b}?user_id={admin_id}")


def _upload(token, data=b"hello"):
    with Session(cityos_main.engine) as db:
        if not db.query(UploadedFile).filter(UploadedFile.token == token).first():
            db.add(UploadedFile(token=token, name="נספח.txt", content_type="text/plain",
                                data=data, size=len(data)))
            db.commit()


TL = lambda p: {"id": f"{p}_tl", "type": "timeline", "title": "לוח זמנים"}
DT = lambda p: {"id": f"{p}_dt", "type": "date", "title": "מועד סיום"}
FL = lambda p: {"id": f"{p}_fl", "type": "files", "title": "קבצים"}
CB = lambda p: {"id": f"{p}_cb", "type": "checkbox", "title": "אושר"}


def test_a_timeline_arrives_as_the_same_range(client, admin_id):
    src = dst = None
    try:
        src, dst, made, run = _hand_off(client, admin_id, "ציר 1", [TL("s")], [TL("d")],
                                        [{"from": "s_tl", "to": "d_tl"}], {"s_tl": RANGE})
        assert made is not None, run
        assert made[1].get("d_tl") == RANGE, (made[1], run)
        assert run.get("status") == "succeeded", run
    finally:
        _cleanup(client, admin_id, src, dst)


def test_a_date_into_a_timeline_is_the_one_day_range(client, admin_id):
    src = dst = None
    try:
        src, dst, made, run = _hand_off(client, admin_id, "ציר 2", [DT("s")], [TL("d")],
                                        [{"from": "s_dt", "to": "d_tl"}], {"s_dt": "2026-12-15"})
        assert made and made[1].get("d_tl") == {"from": "2026-12-15", "to": "2026-12-15"}, (made, run)
    finally:
        _cleanup(client, admin_id, src, dst)


def test_a_timeline_into_a_date_and_the_due_date_gives_its_end(client, admin_id):
    src = dst = None
    try:
        src, dst, made, run = _hand_off(
            client, admin_id, "ציר 3", [TL("s")], [DT("d")],
            [{"from": "s_tl", "to": "d_dt"}, {"from": "s_tl", "to": "due"}], {"s_tl": RANGE})
        assert made is not None, run
        assert made[1].get("d_dt") == "2026-12-20", (made[1], run)
        assert made[2] is not None and made[2].date().isoformat() == "2026-12-20", (made, run)
    finally:
        _cleanup(client, admin_id, src, dst)


def test_files_arrive_as_copies_of_their_own(client, admin_id):
    """Same name, same bytes, a new address — and the source's file still there."""
    src = dst = None
    _upload("maptok_files_1", b"bytes of the attachment")
    try:
        src, dst, made, run = _hand_off(
            client, admin_id, "קבצים 1", [FL("s")], [FL("d")], [{"from": "s_fl", "to": "d_fl"}],
            {"s_fl": [{"name": "נספח.txt", "url": "/api/files/maptok_files_1"}]})
        assert made is not None, run
        cell = made[1].get("d_fl")
        assert isinstance(cell, list) and len(cell) == 1, (cell, run)
        assert cell[0]["name"] == "נספח.txt"
        tok = cell[0]["url"].rsplit("/", 1)[1]
        assert tok != "maptok_files_1", "the new item names the source's own upload"
        with Session(cityos_main.engine) as db:
            copy = db.query(UploadedFile).filter(UploadedFile.token == tok).first()
            orig = db.query(UploadedFile).filter(UploadedFile.token == "maptok_files_1").first()
            assert copy is not None and copy.data == b"bytes of the attachment"
            assert orig is not None, "copying took the source's file away"
        assert run.get("status") == "succeeded", run
    finally:
        _cleanup(client, admin_id, src, dst)


def test_a_file_the_import_only_named_comes_across_as_its_name(client, admin_id):
    src = dst = None
    try:
        src, dst, made, run = _hand_off(
            client, admin_id, "קבצים 2", [FL("s")], [FL("d")], [{"from": "s_fl", "to": "d_fl"}],
            {"s_fl": [{"name": "spec.pdf"}]})
        assert made and made[1].get("d_fl") == [{"name": "spec.pdf"}], (made, run)
    finally:
        _cleanup(client, admin_id, src, dst)


def test_a_tick_into_a_files_column_is_named_and_the_item_is_made(client, admin_id):
    """The kinds match (both are "check"), so the save allows it; the value
    is not a file, and the run says so instead of writing `True`."""
    src = dst = None
    try:
        src, dst, made, run = _hand_off(
            client, admin_id, "קבצים 3", [CB("s")], [FL("d")], [{"from": "s_cb", "to": "d_fl"}],
            {"s_cb": True})
        assert made is not None, run
        assert "d_fl" not in made[1], made[1]
        assert run.get("status") == "partial" and "קבצים" in (run.get("reason") or ""), run
    finally:
        _cleanup(client, admin_id, src, dst)
