"""A date column can carry a time of day, and a date rule fires at that time.

A date column held a day and nothing else, so «כאשר מגיע מועד הפגישה» could
only ever mean "at nine in the morning on that day" (DUE_DEFAULT_HOUR) — a
meeting at 14:30 was announced five and a half hours early, and moving it to
16:00 changed nothing the rule could see. And the sweep ran only when somebody
opened the board, so a rule on a board nobody looked at that afternoon did not
fire at all.

What is pinned here:

  · a date column's config carries `with_time`, saved through the ordinary
    columns PATCH; a column of any other type does not keep it;
  · the cell of a with_time column holds "YYYY-MM-DDTHH:MM", a wall clock in
    the BOARD'S zone (seconds dropped); a day-only column keeps the day even
    when a time is written into it;
  · the rule's moment is that wall clock: not before it, and once after it;
  · a day-only cell on the very same board still fires at DUE_DEFAULT_HOUR;
  · moving only the time is a new schedule, and the rule fires for it again;
  · main._due_tick_once() fires a due rule with no one reading the board, and
    a second tick does not fire it twice;
  · only a board admin may flip with_time, as with any other column edit.

Time is not frozen. Each test gives its board a fixed-offset zone (Etc/GMT±N)
chosen so that it is a known hour THERE right now — noon, or six in the
morning — and every cell is written relative to that local clock. That makes
the difference between "the cell's time" and "nine o'clock" observable on
whatever hour the suite happens to run.
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

import main as cityos_main
from models import (Automation, AutomationRun, Board, Priority, Task,
                    TaskStatus)

UTC = timezone.utc
COL = "col_meet"
DAY_COL = "col_day"


# ── helpers ─────────────────────────────────────────────────────────────────

def _zone_where_it_is(hour):
    """A fixed-offset IANA zone in which it is `hour` o'clock right now.

    Etc/GMT signs are inverted by POSIX convention: Etc/GMT-3 is UTC+3. The
    offsets that exist run from -12 to +14, and every hour of the day is
    reachable within them.
    """
    off = (hour - datetime.now(UTC).hour) % 24
    if off > 14:
        off -= 24
    name = "Etc/GMT" if off == 0 else f"Etc/GMT{'-' if off > 0 else '+'}{abs(off)}"
    return name, ZoneInfo(name)


def _board(client, admin_id, name, tz_name):
    bid = client.post("/api/boards", json={"name": name, "user_id": admin_id}).json()["id"]
    r = client.patch(f"/api/boards/{bid}?actor_id={admin_id}", json={"timezone": tz_name})
    assert r.status_code == 200, r.text
    return bid


def _columns(client, bid, admin_id, extra, actor=None):
    cols = client.get(f"/api/boards/{bid}?user_id={admin_id}").json()["columns"]
    cols = [c for c in cols if c.get("id") not in {e["id"] for e in extra}]
    return client.patch(f"/api/boards/{bid}",
                        json={"actor_id": actor or admin_id, "columns": cols + extra})


def _col(client, bid, admin_id, cid):
    cols = client.get(f"/api/boards/{bid}?user_id={admin_id}").json()["columns"]
    return next((c for c in cols if c.get("id") == cid), None)


def _rule(client, bid, admin_id, col):
    r = client.post(f"/api/boards/{bid}/automations?user_id={admin_id}",
                    json={"recipe_id": "due_notify_assignees",
                          "config": {"t_date_col": col}})
    assert r.status_code == 200, r.text
    # A date rule acts only on moments after it was switched on (rule 2); a
    # cell earlier today must count, so the rule has been on for a while.
    with Session(cityos_main.engine) as db:
        db.query(Automation).filter(Automation.id == r.json()["id"]).update(
            {Automation.activated_at: datetime.now(UTC).replace(tzinfo=None)
             - timedelta(days=60)})
        db.commit()
    return r.json()["id"]


def _item(client, bid, admin_id, title, fields):
    r = client.post("/api/tasks", json={"board_id": bid, "title": title,
                                        "user_id": admin_id, "custom_fields": fields})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _set(client, tid, admin_id, fields):
    r = client.patch(f"/api/tasks/{tid}", json={"user_id": admin_id, "custom_fields": fields})
    assert r.status_code == 200, r.text


def _cell(tid, cid):
    with Session(cityos_main.engine) as db:
        return (db.get(Task, tid).custom_fields or {}).get(cid)


def _sweep(bid, admin_id):
    with Session(cityos_main.engine) as db:
        cityos_main._sweep_due_date_automations(db, bid, admin_id)
        db.commit()


def _fired_for(bid, tid):
    with Session(cityos_main.engine) as db:
        return [r for r in db.query(AutomationRun).filter(
                    AutomationRun.board_id == bid, AutomationRun.task_id == tid).all()
                if (r.event or {}).get("type") == "due_date_arrives"]


def _wall(tz, delta):
    """The board's own clock, moved by `delta`, as a cell writes it."""
    return (datetime.now(tz) + delta).strftime("%Y-%m-%dT%H:%M")


def _drop(bid):
    """Put the board in the recycle bin, the way deleting it does.

    Not a hard delete: SQLite hands a deleted row's id to the next board made,
    and that board then inherits every row still keyed to the old id — the
    audit trail of its automations among them, which is how a hard delete here
    once failed test_automation_audit.py. A board in the bin keeps its id, and
    the ticker and every board listing pass it by."""
    with Session(cityos_main.engine) as db:
        db.query(Board).filter(Board.id == bid).update(
            {Board.deleted_at: datetime.now(UTC).replace(tzinfo=None)})
        db.commit()


# ── the column ──────────────────────────────────────────────────────────────

def test_a_date_column_keeps_with_time_when_the_columns_are_saved(client, admin_id):
    bid = _board(client, admin_id, "לוח שעה בעמודה", "Asia/Jerusalem")
    try:
        r = _columns(client, bid, admin_id, [
            {"id": COL, "type": "date", "title": "פגישה", "with_time": True},
            {"id": DAY_COL, "type": "date", "title": "יום", "with_time": False}])
        assert r.status_code == 200, r.text
        assert _col(client, bid, admin_id, COL).get("with_time") is True
        assert not _col(client, bid, admin_id, DAY_COL).get("with_time")

        # and it can be switched off again
        r = _columns(client, bid, admin_id, [
            {"id": COL, "type": "date", "title": "פגישה", "with_time": False}])
        assert r.status_code == 200, r.text
        assert not _col(client, bid, admin_id, COL).get("with_time")
    finally:
        _drop(bid)


def test_a_column_that_is_not_a_date_does_not_keep_with_time(client, admin_id):
    bid = _board(client, admin_id, "לוח שעה בטקסט", "Asia/Jerusalem")
    try:
        r = _columns(client, bid, admin_id, [
            {"id": "col_txt", "type": "text", "title": "הערה", "with_time": True}])
        assert r.status_code == 200, r.text
        c = _col(client, bid, admin_id, "col_txt")
        assert c is not None and c.get("with_time") in (None, False), c
    finally:
        _drop(bid)


def test_a_with_time_cell_keeps_the_time_and_a_day_cell_keeps_the_day(client, admin_id):
    bid = _board(client, admin_id, "לוח ערכי שעה", "Asia/Jerusalem")
    try:
        assert _columns(client, bid, admin_id, [
            {"id": COL, "type": "date", "title": "פגישה", "with_time": True},
            {"id": DAY_COL, "type": "date", "title": "יום"}]).status_code == 200
        tid = _item(client, bid, admin_id, "פגישה", {})

        _set(client, tid, admin_id, {COL: "2026-12-10T14:30"})
        assert _cell(tid, COL) == "2026-12-10T14:30"
        # seconds are no part of a wall clock a person picked
        _set(client, tid, admin_id, {COL: "2026-12-10T14:30:59"})
        assert _cell(tid, COL) == "2026-12-10T14:30"
        # a day written into a with_time column is still a day
        _set(client, tid, admin_id, {COL: "2026-12-11"})
        assert _cell(tid, COL) == "2026-12-11"

        # the same time written into a column that holds a day is the day
        _set(client, tid, admin_id, {DAY_COL: "2026-12-10T14:30"})
        assert _cell(tid, DAY_COL) == "2026-12-10"
    finally:
        _drop(bid)


def test_only_a_board_admin_may_give_a_date_column_a_time(client, admin_id, guinea_id):
    bid = _board(client, admin_id, "לוח הרשאת שעה", "Asia/Jerusalem")
    try:
        assert _columns(client, bid, admin_id, [
            {"id": COL, "type": "date", "title": "פגישה"}]).status_code == 200
        client.post(f"/api/boards/{bid}/members",
                    json={"actor_id": admin_id, "user_id": guinea_id, "role": "editor"})
        r = _columns(client, bid, admin_id, [
            {"id": COL, "type": "date", "title": "פגישה", "with_time": True}],
            actor=guinea_id)
        assert r.status_code == 403, r.text
        assert not _col(client, bid, admin_id, COL).get("with_time")
    finally:
        _drop(bid)


# ── when the rule fires ─────────────────────────────────────────────────────

def test_a_time_still_ahead_today_does_not_fire_even_after_nine(client, admin_id):
    """Noon on the board, the cell says two hours from now. A day-only reading
    (nine o'clock) would have fired already — this is the time being honoured."""
    tz_name, tz = _zone_where_it_is(12)
    bid = _board(client, admin_id, "לוח שעה עתידית", tz_name)
    try:
        assert _columns(client, bid, admin_id, [
            {"id": COL, "type": "date", "title": "פגישה", "with_time": True}]).status_code == 200
        _rule(client, bid, admin_id, COL)
        tid = _item(client, bid, admin_id, "אחר הצהריים", {COL: _wall(tz, timedelta(hours=2))})
        _sweep(bid, admin_id)
        assert _fired_for(bid, tid) == [], "a meeting two hours away was announced now"
    finally:
        _drop(bid)


def test_a_time_that_has_passed_today_fires_once(client, admin_id):
    tz_name, tz = _zone_where_it_is(12)
    bid = _board(client, admin_id, "לוח שעה שעברה", tz_name)
    try:
        assert _columns(client, bid, admin_id, [
            {"id": COL, "type": "date", "title": "פגישה", "with_time": True}]).status_code == 200
        _rule(client, bid, admin_id, COL)
        tid = _item(client, bid, admin_id, "בוקר", {COL: _wall(tz, timedelta(hours=-2))})
        _sweep(bid, admin_id)
        assert len(_fired_for(bid, tid)) == 1
        _sweep(bid, admin_id)
        assert len(_fired_for(bid, tid)) == 1, "the same moment fired twice"
    finally:
        _drop(bid)


def test_a_time_before_nine_fires_before_nine(client, admin_id):
    """Six in the morning on the board, the cell says five. The day-only rule
    would wait for nine; the time says it is already due."""
    tz_name, tz = _zone_where_it_is(6)
    bid = _board(client, admin_id, "לוח שעה מוקדמת", tz_name)
    try:
        assert _columns(client, bid, admin_id, [
            {"id": COL, "type": "date", "title": "פגישה", "with_time": True}]).status_code == 200
        _rule(client, bid, admin_id, COL)
        tid = _item(client, bid, admin_id, "מוקדם", {COL: _wall(tz, timedelta(hours=-1))})
        _sweep(bid, admin_id)
        assert len(_fired_for(bid, tid)) == 1
    finally:
        _drop(bid)


def test_a_day_only_cell_on_the_same_board_still_waits_for_nine(client, admin_id):
    tz_name, tz = _zone_where_it_is(6)
    bid = _board(client, admin_id, "לוח יום בלבד", tz_name)
    try:
        assert _columns(client, bid, admin_id, [
            {"id": COL, "type": "date", "title": "פגישה", "with_time": True},
            {"id": DAY_COL, "type": "date", "title": "יום"}]).status_code == 200
        _rule(client, bid, admin_id, DAY_COL)
        today = datetime.now(tz).date().isoformat()
        tid = _item(client, bid, admin_id, "היום", {DAY_COL: today})
        _sweep(bid, admin_id)
        assert _fired_for(bid, tid) == [], "a day-only date fired before nine in the board's zone"
    finally:
        _drop(bid)


def test_a_day_only_cell_fires_once_nine_has_passed(client, admin_id):
    tz_name, tz = _zone_where_it_is(12)
    bid = _board(client, admin_id, "לוח יום אחרי תשע", tz_name)
    try:
        assert _columns(client, bid, admin_id, [
            {"id": COL, "type": "date", "title": "פגישה", "with_time": True},
            {"id": DAY_COL, "type": "date", "title": "יום"}]).status_code == 200
        _rule(client, bid, admin_id, DAY_COL)
        tid = _item(client, bid, admin_id, "היום", {DAY_COL: datetime.now(tz).date().isoformat()})
        _sweep(bid, admin_id)
        assert len(_fired_for(bid, tid)) == 1
    finally:
        _drop(bid)


def test_moving_only_the_time_is_a_new_schedule(client, admin_id):
    """Same day, a later hour — still in the past, so the new moment is due.
    The schedule belongs to the moment, not to the day, and it fires again."""
    tz_name, tz = _zone_where_it_is(12)
    bid = _board(client, admin_id, "לוח הזזת שעה", tz_name)
    try:
        assert _columns(client, bid, admin_id, [
            {"id": COL, "type": "date", "title": "פגישה", "with_time": True}]).status_code == 200
        _rule(client, bid, admin_id, COL)
        tid = _item(client, bid, admin_id, "פגישה", {COL: _wall(tz, timedelta(hours=-3))})
        _sweep(bid, admin_id)
        assert len(_fired_for(bid, tid)) == 1

        # later, but out of reach: nothing yet
        _set(client, tid, admin_id, {COL: _wall(tz, timedelta(hours=2))})
        _sweep(bid, admin_id)
        assert len(_fired_for(bid, tid)) == 1

        # later than the first, and come: it fires for the new moment
        _set(client, tid, admin_id, {COL: _wall(tz, timedelta(hours=-1))})
        _sweep(bid, admin_id)
        assert len(_fired_for(bid, tid)) == 2, "moving the time did not re-arm the rule"
    finally:
        _drop(bid)


# ── nobody has to open the board ───────────────────────────────────────────

def test_the_tick_fires_a_due_rule_with_no_one_reading_the_board(client, admin_id):
    tz_name, tz = _zone_where_it_is(12)
    bid = _board(client, admin_id, "לוח טיק", tz_name)
    try:
        assert _columns(client, bid, admin_id, [
            {"id": COL, "type": "date", "title": "פגישה", "with_time": True}]).status_code == 200
        _rule(client, bid, admin_id, COL)
        # created through the API, which is a write and not a read of the board
        tid = _item(client, bid, admin_id, "טיק", {COL: _wall(tz, timedelta(hours=-1))})
        assert _fired_for(bid, tid) == [], "something swept the board before the tick did"

        n = cityos_main._due_tick_once()
        assert isinstance(n, int) and n >= 1, n
        assert len(_fired_for(bid, tid)) == 1

        cityos_main._due_tick_once()
        assert len(_fired_for(bid, tid)) == 1, "a second tick fired the same moment again"
    finally:
        _drop(bid)


def test_the_tick_leaves_a_moment_that_has_not_come(client, admin_id):
    tz_name, tz = _zone_where_it_is(12)
    bid = _board(client, admin_id, "לוח טיק עתידי", tz_name)
    try:
        assert _columns(client, bid, admin_id, [
            {"id": COL, "type": "date", "title": "פגישה", "with_time": True}]).status_code == 200
        _rule(client, bid, admin_id, COL)
        tid = _item(client, bid, admin_id, "עוד לא", {COL: _wall(tz, timedelta(hours=2))})
        cityos_main._due_tick_once()
        assert _fired_for(bid, tid) == []
    finally:
        _drop(bid)


def test_the_suite_runs_with_the_ticker_off():
    """conftest sets CITYOS_DUE_TICK_SECONDS=0; a thread sweeping on its own
    minute would make every run-count in this suite depend on the clock."""
    import os
    assert os.environ.get("CITYOS_DUE_TICK_SECONDS") == "0"


# ── what a write may put in the cell (code review, round two) ──────────────

IL = ZoneInfo("Asia/Jerusalem")


def _timed_board(client, admin_id, name, tz_name="Asia/Jerusalem"):
    bid = _board(client, admin_id, name, tz_name)
    assert _columns(client, bid, admin_id, [
        {"id": COL, "type": "date", "title": "פגישה", "with_time": True}]).status_code == 200
    return bid


def test_a_time_that_is_not_a_time_is_refused_and_the_cell_kept(client, admin_id):
    """25:00 is a bad argument, not a value to store or to drop silently."""
    bid = _timed_board(client, admin_id, "לוח שעה שגויה")
    try:
        tid = _item(client, bid, admin_id, "פגישה", {COL: "2026-12-10T14:30"})
        for bad in ("2026-12-10T25:00", "2026-12-10T14:75"):
            r = client.patch(f"/api/tasks/{tid}",
                             json={"user_id": admin_id, "custom_fields": {COL: bad}})
            assert r.status_code == 400, (bad, r.status_code, r.text)
            assert _cell(tid, COL) == "2026-12-10T14:30", bad
    finally:
        _drop(bid)


def test_a_day_that_is_not_a_day_is_refused_and_the_cell_kept(client, admin_id):
    bid = _timed_board(client, admin_id, "לוח יום שגוי")
    try:
        tid = _item(client, bid, admin_id, "פגישה", {COL: "2026-12-10T14:30"})
        r = client.patch(f"/api/tasks/{tid}",
                         json={"user_id": admin_id, "custom_fields": {COL: "2026-02-30T10:00"}})
        assert r.status_code == 400, r.text
        assert _cell(tid, COL) == "2026-12-10T14:30"
    finally:
        _drop(bid)


def test_a_value_that_names_its_own_zone_lands_on_the_board_s_clock(client, admin_id):
    """12:00Z is two in the afternoon in Jerusalem in December, and the cell
    holds the board's wall clock — so 14:00, not 12:00."""
    bid = _timed_board(client, admin_id, "לוח ערך עם אזור")
    try:
        tid = _item(client, bid, admin_id, "פגישה", {})
        _set(client, tid, admin_id, {COL: "2026-12-10T12:00Z"})
        assert _cell(tid, COL) == "2026-12-10T14:00"
    finally:
        _drop(bid)


# ── the clocks changing ────────────────────────────────────────────────────

def _fired_marker(aid, tid):
    """The moment the sweep recorded firing for, as the UTC minute in _due_key."""
    with Session(cityos_main.engine) as db:
        fired = (db.get(Automation, aid).state or {}).get("fired") or []
    hits = [k.split("@", 1)[1] for k in fired if k.startswith(f"{tid}@")]
    assert len(hits) == 1, fired
    return hits[0]


def _dst_case(client, admin_id, name, wall):
    bid = _timed_board(client, admin_id, name)
    aid = _rule(client, bid, admin_id, COL)
    # these days are behind us; the rule must have been on before them
    with Session(cityos_main.engine) as db:
        db.query(Automation).filter(Automation.id == aid).update(
            {Automation.activated_at: datetime(2025, 12, 1)})
        db.commit()
    tid = _item(client, bid, admin_id, "שעון", {COL: wall})
    assert _cell(tid, COL) == wall, "the wall clock was not stored as written"
    _sweep(bid, admin_id)
    return bid, _fired_marker(aid, tid)


def test_a_time_the_clocks_skipped_resolves_on_the_hour_before_the_jump(client, admin_id):
    """27/03/2026 in Israel: 02:00 becomes 03:00, so 02:30 is on no clock.
    fold=0 reads it with the offset before the jump (+02:00) — 00:30 UTC,
    which is 03:30 on the clock that was actually showing. The same choice
    _due_moment makes for the built-in date."""
    bid, at = _dst_case(client, admin_id, "לוח שעון קיץ", "2026-03-27T02:30")
    try:
        assert at == "2026-03-27T00:30", at
    finally:
        _drop(bid)


def test_a_time_the_clocks_repeat_resolves_on_its_first_occurrence(client, admin_id):
    """25/10/2026 in Israel: 02:00 goes back to 01:00, so 01:30 happens twice.
    The first is still summer time (+03:00) — 22:30 UTC the evening before."""
    bid, at = _dst_case(client, admin_id, "לוח שעון חורף", "2026-10-25T01:30")
    try:
        assert at == "2026-10-24T22:30", at
    finally:
        _drop(bid)


# ── the filter reads the same day ──────────────────────────────────────────

def test_a_late_evening_time_is_that_day_to_the_filter_wherever_the_viewer_is():
    """A wall clock on the board is not UTC. Read as UTC, 23:30 is tomorrow in
    Jerusalem and the "today" filter loses the evening's meeting."""
    import filter_ast
    for off in (120, 180, 0, -300, 600):
        assert filter_ast.day_in_zone("2026-12-10T23:30", off) == "2026-12-10", off
        assert filter_ast._cell({"custom_fields": {COL: "2026-12-10T23:30"}},
                                COL, "date", off) == "2026-12-10", off
    assert filter_ast.day_in_zone("2026-12-10T00:15", 120) == "2026-12-10"


# ── what the ticker walks ──────────────────────────────────────────────────

def _runs_on(bid):
    with Session(cityos_main.engine) as db:
        return db.query(AutomationRun).filter(AutomationRun.board_id == bid).all()


def _aged_rule(client, bid, admin_id, recipe_id, config):
    r = client.post(f"/api/boards/{bid}/automations?user_id={admin_id}",
                    json={"recipe_id": recipe_id, "config": config})
    assert r.status_code == 200, r.text
    with Session(cityos_main.engine) as db:
        db.query(Automation).filter(Automation.id == r.json()["id"]).update(
            {Automation.activated_at: datetime.now(UTC).replace(tzinfo=None)
             - timedelta(days=60)})
        db.commit()
    return r.json()["id"]


def _aged_item(client, bid, admin_id, title):
    tid = _item(client, bid, admin_id, title, {})
    with Session(cityos_main.engine) as db:
        db.query(Task).filter(Task.id == tid).update(
            {Task.created_at: datetime.now(UTC).replace(tzinfo=None) - timedelta(days=60)})
        db.commit()
    return tid


def test_the_tick_does_not_sweep_a_board_with_only_a_recurring_rule(client, admin_id):
    bid = _board(client, admin_id, "לוח חוזר בלבד", "Asia/Jerusalem")
    try:
        _aged_rule(client, bid, admin_id, "every_days_notify_assignees", {"t_days": 7})
        _aged_item(client, bid, admin_id, "חוזר")
        cityos_main._due_tick_once()
        assert _runs_on(bid) == [], "a tick swept a board that has no date rule"
        # and the board WOULD have fired, had it been swept — a read proves it
        client.get(f"/api/boards/{bid}?user_id={admin_id}")
        assert _runs_on(bid), "setup: the recurring rule does not fire on a read either"
    finally:
        _drop(bid)


def test_the_tick_does_not_sweep_a_board_with_only_a_chat_idle_rule(client, admin_id):
    bid = _board(client, admin_id, "לוח שיחה שקטה", "Asia/Jerusalem")
    try:
        _aged_rule(client, bid, admin_id, "chat_idle_notify_assignees", {"t_days": 3})
        _aged_item(client, bid, admin_id, "שקט")
        cityos_main._due_tick_once()
        assert _runs_on(bid) == [], "a tick swept a board that has no date rule"
        client.get(f"/api/boards/{bid}?user_id={admin_id}")
        assert _runs_on(bid), "setup: the chat-idle rule does not fire on a read either"
    finally:
        _drop(bid)


def test_a_rule_over_more_items_than_it_remembers_fires_each_once(client, admin_id,
                                                                   monkeypatch):
    """The fired-marker list was trimmed to its last 500. With 520 items due,
    the first twenty fell out of the list after the first pass and fired again
    on every tick after it — twenty duplicate notifications a minute.

    The action itself is replaced by a counter: what is pinned is which items
    the sweep decides to fire for, and 520 real runs would only be slow."""
    tz_name, tz = _zone_where_it_is(12)
    bid = _timed_board(client, admin_id, "לוח 520", tz_name)
    try:
        _rule(client, bid, admin_id, COL)
        gid = client.get(f"/api/boards/{bid}?user_id={admin_id}").json()["groups"][0]["id"]
        wall = _wall(tz, timedelta(hours=-1))
        with Session(cityos_main.engine) as db:
            db.add_all([Task(
                board_id=bid, group_id=gid, title=f"פריט {i}", position=i,
                status=TaskStatus.BACKLOG,
                priority=Priority.MEDIUM,
                custom_fields={COL: wall}) for i in range(520)])
            db.commit()

        calls = []
        real = cityos_main._run_one_automation

        def counted(db, a, task, *args, **kw):
            if a.board_id == bid:
                calls.append(task.id)
                return None
            return real(db, a, task, *args, **kw)
        monkeypatch.setattr(cityos_main, "_run_one_automation", counted)

        per_tick = []
        for _ in range(3):
            cityos_main._due_tick_once()
            per_tick.append(len(calls))
        assert per_tick == [520, 520, 520], per_tick
        assert len(set(calls)) == 520
    finally:
        monkeypatch.undo()
        _drop(bid)


# ── who set it off ─────────────────────────────────────────────────────────

def test_a_ticked_run_names_no_person_and_a_read_names_the_reader(client, admin_id,
                                                                  guinea_id):
    """Nobody was reading the board when the tick fired, so nobody is recorded
    as having done it. A read is somebody, and it is the reader."""
    tz_name, tz = _zone_where_it_is(12)
    bid = _timed_board(client, admin_id, "לוח מי הפעיל", tz_name)
    try:
        client.post(f"/api/boards/{bid}/members",
                    json={"actor_id": admin_id, "user_id": guinea_id, "role": "editor"})
        _rule(client, bid, admin_id, COL)
        ticked = _item(client, bid, admin_id, "בטיק", {COL: _wall(tz, timedelta(hours=-1))})
        cityos_main._due_tick_once()
        runs = _fired_for(bid, ticked)
        assert len(runs) == 1 and runs[0].actor_id is None, \
            [(r.actor_id, r.task_id) for r in runs]

        read = _item(client, bid, admin_id, "בקריאה", {COL: _wall(tz, timedelta(hours=-1))})
        assert client.get(f"/api/boards/{bid}?user_id={guinea_id}").status_code == 200
        runs = _fired_for(bid, read)
        assert len(runs) == 1 and runs[0].actor_id == guinea_id, \
            [(r.actor_id, r.task_id) for r in runs]
    finally:
        _drop(bid)


def test_a_tick_and_a_read_one_after_the_other_fire_once(client, admin_id):
    tz_name, tz = _zone_where_it_is(12)
    bid = _timed_board(client, admin_id, "לוח טיק וקריאה", tz_name)
    try:
        _rule(client, bid, admin_id, COL)
        first = _item(client, bid, admin_id, "טיק ואז קריאה", {COL: _wall(tz, timedelta(hours=-1))})
        cityos_main._due_tick_once()
        client.get(f"/api/boards/{bid}?user_id={admin_id}")
        assert len(_fired_for(bid, first)) == 1

        second = _item(client, bid, admin_id, "קריאה ואז טיק", {COL: _wall(tz, timedelta(hours=-1))})
        client.get(f"/api/boards/{bid}?user_id={admin_id}")
        cityos_main._due_tick_once()
        assert len(_fired_for(bid, second)) == 1
        assert len(_fired_for(bid, first)) == 1
    finally:
        _drop(bid)


# ── switching the time off ─────────────────────────────────────────────────

def test_a_cell_that_kept_its_time_does_not_fire_again_at_nine(client, admin_id):
    """with_time switched off leaves "…T14:00" in the cells. Read as a day,
    that is a new moment (nine o'clock) and the rule would fire a second time
    for a meeting it already announced. The time in the cell still decides."""
    tz_name, tz = _zone_where_it_is(15)
    bid = _timed_board(client, admin_id, "לוח כיבוי שעה", tz_name)
    try:
        _rule(client, bid, admin_id, COL)
        tid = _item(client, bid, admin_id, "פגישה", {COL: _wall(tz, timedelta(hours=-1))})
        _sweep(bid, admin_id)
        assert len(_fired_for(bid, tid)) == 1

        assert _columns(client, bid, admin_id, [
            {"id": COL, "type": "date", "title": "פגישה", "with_time": False}]).status_code == 200
        _sweep(bid, admin_id)
        assert len(_fired_for(bid, tid)) == 1, "switching the time off fired the rule again at nine"
    finally:
        _drop(bid)


def test_the_automations_page_says_how_often_the_clock_ticks(client, admin_id):
    bid = _board(client, admin_id, "לוח קצב טיק", "Asia/Jerusalem")
    try:
        d = client.get(f"/api/boards/{bid}/automations?user_id={admin_id}").json()
        assert "due_tick_seconds" in d, sorted(d)
        assert d["due_tick_seconds"] == 0
    finally:
        _drop(bid)
