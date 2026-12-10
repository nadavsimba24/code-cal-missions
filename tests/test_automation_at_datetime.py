"""«בתאריך ושעה מסוימים, העבר את כל הפריטים לקבוצה» — a rule on a fixed moment.

Every timed rule before this one hung on a cell: a date column, the built-in
due date, a silence in the item's chat. A board that closes a round on a known
day — "on 15/12 at 14:00 move everything to «סגור»" — had nothing to hang it
on but a date column filled in by hand on every row. The trigger
`at_datetime` carries the moment itself, in `t_at`, as a wall clock in the
board's zone ("YYYY-MM-DDTHH:MM"), and the date ticker fires it.

What is pinned here:

  · a rule is refused (400) a moment that is not one, or one already past;
  · before the moment nothing fires, on a read or a tick;
  · after it, a tick acts on every item that existed at the moment, once each
    — a second tick or a read adds nothing, and an item made after the moment
    is not the rule's business;
  · a "רק אם" condition narrows it the way it narrows any rule;
  · a moment before the rule was switched on never fires (rule 2);
  · more items than the fired-marker list keeps still fire once each;
  · moving t_at to a new future moment re-arms the rule; saving it unchanged
    does not;
  · only someone who may manage the board's automations may create it;
  · a run the ticker fired names no person.

Time is not frozen. A rule is created with a moment an hour ahead — the only
kind the API takes — and then, to reach "after the moment", the moment, the
rule's activated_at and the items' created_at are moved back together in the
database: items at −3h, switched on at −2h, the moment at −1h. That is the
order things happen in on a real board, just compressed.
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

import main as cityos_main
from models import (Automation, AutomationRun, Board, Priority, Task,
                    TaskStatus)

UTC = timezone.utc
TZ_NAME = "Asia/Jerusalem"
IL = ZoneInfo(TZ_NAME)


# ── helpers ─────────────────────────────────────────────────────────────────

def _wall(delta):
    """The board's clock moved by `delta`, the way t_at is written."""
    return (datetime.now(IL) + delta).strftime("%Y-%m-%dT%H:%M")


def _naive_utc(delta):
    return datetime.now(UTC).replace(tzinfo=None) + delta


def _board(client, admin_id, name):
    bid = client.post("/api/boards", json={"name": name, "user_id": admin_id}).json()["id"]
    r = client.patch(f"/api/boards/{bid}?actor_id={admin_id}", json={"timezone": TZ_NAME})
    assert r.status_code == 200, r.text
    groups = client.get(f"/api/boards/{bid}?user_id={admin_id}").json()["groups"]
    assert len(groups) >= 2, groups
    # A new board comes with sample items. A rule on a moment acts on every
    # item on the board, so they would be counted with the test's own —
    # the board starts empty here and holds only what each test puts on it.
    with Session(cityos_main.engine) as db:
        db.query(Task).filter(Task.board_id == bid).delete()
        db.commit()
    return bid, groups[0]["id"], groups[1]["id"]


def _create(client, bid, actor, recipe_id, config):
    return client.post(f"/api/boards/{bid}/automations?user_id={actor}",
                       json={"recipe_id": recipe_id, "config": config})


def _move_rule(client, bid, admin_id, dest, conditions=None):
    cfg = {"t_at": _wall(timedelta(hours=1)), "a_group": dest}
    if conditions:
        cfg["conditions"] = conditions
    r = _create(client, bid, admin_id, "at_datetime_move_group", cfg)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _item(client, bid, admin_id, title, group, **extra):
    r = client.post("/api/tasks", json={"board_id": bid, "title": title,
                                        "user_id": admin_id, "group_id": group, **extra})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _age_items(bid, delta=timedelta(hours=-3)):
    with Session(cityos_main.engine) as db:
        db.query(Task).filter(Task.board_id == bid).update(
            {Task.created_at: _naive_utc(delta)})
        db.commit()


def _set_moment(aid, at_delta, on_delta=timedelta(hours=-2)):
    """Put the rule's moment, and when it was switched on, where the test needs them."""
    with Session(cityos_main.engine) as db:
        a = db.get(Automation, aid)
        a.config = {**(a.config or {}), "t_at": _wall(at_delta)}
        flag_modified(a, "config")
        a.activated_at = _naive_utc(on_delta)
        db.commit()


def _group_of(tid):
    # deleted items are hidden from every ordinary query; this one asks for them
    with Session(cityos_main.engine) as db:
        return (db.query(Task.group_id).filter(Task.id == tid)
                .execution_options(include_deleted=True).scalar())


def _runs_for(bid, tid=None):
    with Session(cityos_main.engine) as db:
        q = db.query(AutomationRun).filter(AutomationRun.board_id == bid)
        if tid is not None:
            q = q.filter(AutomationRun.task_id == tid)
        return [r for r in q.all() if (r.trigger_key or "") == "at_datetime"
                or (r.event or {}).get("type") == "at_datetime"]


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


# ── creating it ─────────────────────────────────────────────────────────────

def test_a_rule_on_a_future_moment_is_created(client, admin_id):
    bid, _, dest = _board(client, admin_id, "לוח מועד קבוע")
    try:
        at = _wall(timedelta(days=5))
        r = _create(client, bid, admin_id, "at_datetime_move_group",
                    {"t_at": at, "a_group": dest})
        assert r.status_code == 200, r.text
        assert r.json()["config"]["t_at"] == at, r.json()
    finally:
        _drop(bid)


def test_both_at_datetime_recipes_take_a_future_moment(client, admin_id):
    bid, _, dest = _board(client, admin_id, "לוח שני מתכונים")
    try:
        at = _wall(timedelta(days=2))
        for recipe_id, extra in (("at_datetime_move_group", {"a_group": dest}),
                                 ("at_datetime_set_status", {"a_status": "done"})):
            r = _create(client, bid, admin_id, recipe_id, {"t_at": at, **extra})
            assert r.status_code == 200, (recipe_id, r.text)
    finally:
        _drop(bid)


def test_a_moment_is_not_a_way_to_notify_the_whole_board(client, admin_id, guinea_id):
    """A pass over every item that notifies is one notification per item, all
    at once — a board of two thousand items is two thousand messages at 14:00.
    The two notifying recipes were withdrawn; what is left moves or marks."""
    d = client.get(f"/api/automations/recipes?user_id={admin_id}").json()
    ids = {r["id"] for r in d["recipes"]}
    assert {"at_datetime_move_group", "at_datetime_set_status"} <= ids, sorted(
        x for x in ids if x.startswith("at_"))
    assert "at_datetime_notify_assignees" not in ids
    assert "at_datetime_notify_person" not in ids
    # nothing the builder offers after «כאשר מגיע מועד» notifies anybody
    at_rows = [x for x in d["blueprint"] if x.get("trigger") == "at_datetime"]
    offered = {a["action"]: a["recipe_id"] for x in at_rows for a in x.get("actions") or []}
    assert {"move_to_group", "set_status"} <= set(offered), offered
    assert not [k for k in offered if "notify" in k], offered

    bid, _, _ = _board(client, admin_id, "לוח התראה במועד")
    try:
        client.post(f"/api/boards/{bid}/members",
                    json={"actor_id": admin_id, "user_id": guinea_id, "role": "editor"})
        at = _wall(timedelta(days=2))
        for recipe_id, extra in (("at_datetime_notify_assignees", {}),
                                 ("at_datetime_notify_person", {"a_person": guinea_id})):
            r = _create(client, bid, admin_id, recipe_id, {"t_at": at, **extra})
            assert r.status_code in (400, 404), (recipe_id, r.status_code, r.text)
        with Session(cityos_main.engine) as db:
            assert db.query(Automation).filter(Automation.board_id == bid).count() == 0
    finally:
        _drop(bid)


def test_a_moment_that_is_not_one_is_refused(client, admin_id):
    bid, _, dest = _board(client, admin_id, "לוח מועד שגוי")
    try:
        # year 0 is not a year datetime() can hold, and must be a 400 and not
        # the 500 an unguarded datetime(0, 1, 1) raises
        for bad in ("2026-02-30T10:00", "2099-12-10T25:00", "abc", "",
                    "0000-01-01T10:00"):
            r = _create(client, bid, admin_id, "at_datetime_move_group",
                        {"t_at": bad, "a_group": dest})
            assert r.status_code == 400, (bad, r.status_code, r.text)
    finally:
        _drop(bid)


def test_a_moment_already_past_is_refused(client, admin_id):
    """A rule whose moment has gone would never fire — or would fire the moment
    it is saved, on everything. Neither is what anybody meant."""
    bid, _, dest = _board(client, admin_id, "לוח מועד שעבר")
    try:
        r = _create(client, bid, admin_id, "at_datetime_move_group",
                    {"t_at": _wall(timedelta(hours=-1)), "a_group": dest})
        assert r.status_code == 400, r.text
    finally:
        _drop(bid)


def test_a_stranger_to_the_board_cannot_create_it(client, admin_id, guinea_id):
    bid, _, dest = _board(client, admin_id, "לוח זר")
    try:
        r = _create(client, bid, guinea_id, "at_datetime_move_group",
                    {"t_at": _wall(timedelta(days=1)), "a_group": dest})
        assert r.status_code in (403, 404), r.text
        with Session(cityos_main.engine) as db:
            assert db.query(Automation).filter(Automation.board_id == bid).count() == 0
    finally:
        _drop(bid)


def test_an_editor_who_may_not_manage_automations_cannot_create_it(client, admin_id,
                                                                 guinea_id):
    bid, _, dest = _board(client, admin_id, "לוח עורך")
    try:
        client.post(f"/api/boards/{bid}/members",
                    json={"actor_id": admin_id, "user_id": guinea_id, "role": "editor"})
        r = _create(client, bid, guinea_id, "at_datetime_move_group",
                    {"t_at": _wall(timedelta(days=1)), "a_group": dest})
        # whatever an editor may do on an ordinary rule, it may do here and no more
        plain = _create(client, bid, guinea_id, "due_notify_assignees", {})
        assert (r.status_code == 200) == (plain.status_code == 200), (r.text, plain.text)
        if plain.status_code != 200:
            assert r.status_code == 403, r.text
    finally:
        _drop(bid)


# ── before the moment ──────────────────────────────────────────────────────

def test_nothing_fires_before_the_moment(client, admin_id):
    bid, start, dest = _board(client, admin_id, "לוח לפני המועד")
    try:
        _move_rule(client, bid, admin_id, dest)
        tid = _item(client, bid, admin_id, "ממתין", start)
        client.get(f"/api/boards/{bid}?user_id={admin_id}")
        cityos_main._due_tick_once()
        assert _group_of(tid) == start
        assert _runs_for(bid) == []
    finally:
        _drop(bid)


# ── after the moment ───────────────────────────────────────────────────────

def test_after_the_moment_a_tick_moves_every_item_once(client, admin_id):
    bid, start, dest = _board(client, admin_id, "לוח אחרי המועד")
    try:
        aid = _move_rule(client, bid, admin_id, dest)
        items = [_item(client, bid, admin_id, f"פריט {i}", start) for i in range(3)]
        _age_items(bid)
        _set_moment(aid, timedelta(hours=-1))

        cityos_main._due_tick_once()
        assert [_group_of(t) for t in items] == [dest] * 3
        assert sorted(r.task_id for r in _runs_for(bid)) == sorted(items)

        cityos_main._due_tick_once()
        client.get(f"/api/boards/{bid}?user_id={admin_id}")
        assert sorted(r.task_id for r in _runs_for(bid)) == sorted(items), \
            "a second tick or a read fired the moment again"
    finally:
        _drop(bid)


def test_an_archived_item_is_left_where_it_is(client, admin_id):
    bid, start, dest = _board(client, admin_id, "לוח בארכיון")
    try:
        aid = _move_rule(client, bid, admin_id, dest)
        live = _item(client, bid, admin_id, "חי", start)
        gone = _item(client, bid, admin_id, "בארכיון", start)
        _age_items(bid)
        with Session(cityos_main.engine) as db:
            db.get(Task, gone).is_archived = True
            db.commit()
        _set_moment(aid, timedelta(hours=-1))
        cityos_main._due_tick_once()
        assert _group_of(live) == dest
        assert _group_of(gone) == start
    finally:
        _drop(bid)


def test_a_condition_narrows_which_items_move(client, admin_id):
    bid, start, dest = _board(client, admin_id, "לוח מועד ותנאי")
    try:
        aid = _move_rule(client, bid, admin_id, dest,
                         conditions=[{"kind": "priority_is", "value": "critical"}])
        hot = _item(client, bid, admin_id, "דחוף", start, priority="critical")
        cold = _item(client, bid, admin_id, "רגיל", start, priority="low")
        with Session(cityos_main.engine) as db:
            assert cityos_main._task_priority_key(db.get(Task, hot)) == "critical", \
                "setup: the item's priority was not set"
        _age_items(bid)
        _set_moment(aid, timedelta(hours=-1))
        cityos_main._due_tick_once()
        assert _group_of(hot) == dest
        assert _group_of(cold) == start, "an item the condition rules out was moved"
    finally:
        _drop(bid)


def test_an_item_made_after_the_moment_is_not_touched(client, admin_id):
    bid, start, dest = _board(client, admin_id, "לוח פריט מאוחר")
    try:
        aid = _move_rule(client, bid, admin_id, dest)
        early = _item(client, bid, admin_id, "מוקדם", start)
        _age_items(bid)
        _set_moment(aid, timedelta(hours=-1))
        late = _item(client, bid, admin_id, "מאוחר", start)       # created now: after it
        cityos_main._due_tick_once()
        assert _group_of(early) == dest
        assert _group_of(late) == start, "an item that did not exist at the moment moved"
        assert _runs_for(bid, late) == []
    finally:
        _drop(bid)


def test_a_moment_before_the_rule_was_switched_on_never_fires(client, admin_id):
    bid, start, dest = _board(client, admin_id, "לוח לפני הפעלה")
    try:
        aid = _move_rule(client, bid, admin_id, dest)
        tid = _item(client, bid, admin_id, "פריט", start)
        _age_items(bid)
        _set_moment(aid, timedelta(hours=-2), on_delta=timedelta(hours=-1))
        cityos_main._due_tick_once()
        client.get(f"/api/boards/{bid}?user_id={admin_id}")
        assert _group_of(tid) == start
        assert _runs_for(bid) == []
    finally:
        _drop(bid)


def test_more_items_than_the_marker_list_keeps_each_fire_once(client, admin_id,
                                                              monkeypatch):
    """The date sweep's fired-markers were once trimmed to 500, and item 501
    onwards fired again on every tick. The action is replaced by a counter for
    this board: what is pinned is which items the pass decides to act on."""
    bid, start, dest = _board(client, admin_id, "לוח 520 מועד")
    try:
        aid = _move_rule(client, bid, admin_id, dest)
        with Session(cityos_main.engine) as db:
            db.add_all([Task(board_id=bid, group_id=start, title=f"פריט {i}", position=i,
                             status=TaskStatus.BACKLOG, priority=Priority.MEDIUM)
                        for i in range(520)])
            db.commit()
        _age_items(bid)
        _set_moment(aid, timedelta(hours=-1))

        calls = []
        real = cityos_main._fire_rule

        def counted(db, a, task, *args, **kw):
            if a.board_id == bid:
                calls.append(task.id)
                return None
            return real(db, a, task, *args, **kw)
        # the pass calls the engine's _fire_rule for each item; the date
        # sweep's _run_one_automation is the same thing by another door
        monkeypatch.setattr(cityos_main, "_fire_rule", counted)

        per_tick = []
        for _ in range(3):
            cityos_main._due_tick_once()
            per_tick.append(len(calls))
        assert per_tick == [520, 520, 520], per_tick
        assert len(set(calls)) == 520
    finally:
        monkeypatch.undo()
        _drop(bid)


def test_a_ticked_run_names_no_person(client, admin_id):
    bid, start, dest = _board(client, admin_id, "לוח מועד מי")
    try:
        aid = _move_rule(client, bid, admin_id, dest)
        tid = _item(client, bid, admin_id, "פריט", start)
        _age_items(bid)
        _set_moment(aid, timedelta(hours=-1))
        cityos_main._due_tick_once()
        runs = _runs_for(bid, tid)
        assert len(runs) == 1 and runs[0].actor_id is None, \
            [(r.actor_id, r.task_id) for r in runs]
    finally:
        _drop(bid)


# ── moving the moment ──────────────────────────────────────────────────────

class _Clock:
    """main's clock moved forward by `shift` for the length of a sweep.

    Re-arming has to go through the API — PATCH the config, publish the draft
    — and the API rightly refuses a moment that has gone. So here the moments
    stay in the future by the real clock, and the sweep is run as if it were
    later, on this board only."""
    def __init__(self, shift):
        real = cityos_main.datetime

        class Later(real):
            @classmethod
            def now(cls, tz=None):
                return real.now(tz) + shift
        self.real, self.later = real, Later

    def __enter__(self):
        cityos_main.datetime = self.later

    def __exit__(self, *exc):
        cityos_main.datetime = self.real


def _sweep_at(bid, shift):
    with _Clock(shift):
        with Session(cityos_main.engine) as db:
            cityos_main._sweep_at_datetime_automations(db, bid, None)
            db.commit()


def test_moving_the_moment_re_arms_the_rule_and_saving_it_unchanged_does_not(client,
                                                                             admin_id):
    bid, start, dest = _board(client, admin_id, "לוח הזזת מועד")
    try:
        first_at = _wall(timedelta(hours=1))
        r = _create(client, bid, admin_id, "at_datetime_move_group",
                    {"t_at": first_at, "a_group": dest})
        assert r.status_code == 200, r.text
        aid = r.json()["id"]
        tid = _item(client, bid, admin_id, "פריט", start)
        _age_items(bid)

        _sweep_at(bid, timedelta(hours=2))
        assert len(_runs_for(bid, tid)) == 1

        def save(at):
            r = client.patch(f"/api/automations/{aid}",
                             json={"user_id": admin_id,
                                   "config": {"t_at": at, "a_group": dest}})
            assert r.status_code == 200, r.text
            with Session(cityos_main.engine) as db:
                drafted = db.get(Automation, aid).draft_version
            if drafted:
                r = client.post(f"/api/automations/{aid}/publish?user_id={admin_id}",
                                json={"user_id": admin_id})
                assert r.status_code == 200, r.text
            with Session(cityos_main.engine) as db:
                assert (db.get(Automation, aid).config or {}).get("t_at") == at

        # a new moment, three hours on: not come at +2h, come at +4h
        new_at = _wall(timedelta(hours=3))
        save(new_at)
        _sweep_at(bid, timedelta(hours=2))
        assert len(_runs_for(bid, tid)) == 1, "the new moment fired before it came"
        _sweep_at(bid, timedelta(hours=4))
        assert len(_runs_for(bid, tid)) == 2, "moving the moment did not re-arm the rule"

        # the same moment saved again is the same schedule, already spent
        save(new_at)
        _sweep_at(bid, timedelta(hours=4))
        assert len(_runs_for(bid, tid)) == 2, "re-saving the same moment fired it again"
    finally:
        _drop(bid)


# ── code review, round two ─────────────────────────────────────────────────

def _rule_payload(client, bid, admin_id, aid):
    rows = client.get(f"/api/boards/{bid}/automations?user_id={admin_id}").json()["automations"]
    return next(r for r in rows if r["id"] == aid)


def _rule_runs(aid):
    with Session(cityos_main.engine) as db:
        return db.query(AutomationRun).filter(AutomationRun.automation_id == aid).all()


def test_an_item_the_condition_rules_out_leaves_no_run_row(client, admin_id):
    """A skip row per item is right for an event that happened to one item and
    a flood for a pass: "only if critical" over twenty thousand items was
    twenty thousand rows saying nothing happened."""
    bid, start, dest = _board(client, admin_id, "לוח בלי שורות דילוג")
    try:
        aid = _move_rule(client, bid, admin_id, dest,
                         conditions=[{"kind": "priority_is", "value": "critical"}])
        hot = _item(client, bid, admin_id, "דחוף", start, priority="critical")
        for i in range(3):
            _item(client, bid, admin_id, f"רגיל {i}", start, priority="low")
        _age_items(bid)
        _set_moment(aid, timedelta(hours=-1))
        cityos_main._due_tick_once()
        runs = _rule_runs(aid)
        assert [r.task_id for r in runs] == [hot], [(r.task_id, r.outcome) for r in runs]
    finally:
        _drop(bid)


def test_a_rule_stopped_during_its_pass_stops_and_is_not_spent(client, admin_id,
                                                               monkeypatch):
    """Paused by somebody — or suspended by the engine — while the pass is
    running, the rule must stop where it is. Marked done, switching it back
    on would leave the rest of the board never reached."""
    bid, start, dest = _board(client, admin_id, "לוח עצירה באמצע")
    try:
        aid = _move_rule(client, bid, admin_id, dest)
        items = [_item(client, bid, admin_id, f"פריט {i}", start) for i in range(4)]
        _age_items(bid)
        _set_moment(aid, timedelta(hours=-1))

        real = cityos_main._fire_rule
        fired = []

        def pause_after_second(db, a, task, *args, **kw):
            out = real(db, a, task, *args, **kw)
            if a.board_id == bid:
                fired.append(task.id)
                if len(fired) == 2:
                    db.query(Automation).filter(Automation.id == aid).update(
                        {Automation.status: "paused", Automation.is_active: False})
            return out
        monkeypatch.setattr(cityos_main, "_fire_rule", pause_after_second)
        cityos_main._due_tick_once()
        monkeypatch.undo()

        assert fired == items[:2], fired
        assert [_group_of(t) for t in items] == [dest, dest, start, start]
        assert _rule_payload(client, bid, admin_id, aid)["at_done"] is False
        with Session(cityos_main.engine) as db:
            prog = (db.get(Automation, aid).state or {}).get("at_items") or {}
        assert prog.get("last_id") == items[1], prog
    finally:
        monkeypatch.undo()
        _drop(bid)


def test_a_stopped_pass_carries_on_after_the_last_item_it_reached(client, admin_id):
    bid, start, dest = _board(client, admin_id, "לוח המשך מעבר")
    try:
        aid = _move_rule(client, bid, admin_id, dest)
        items = [_item(client, bid, admin_id, f"פריט {i}", start) for i in range(4)]
        _age_items(bid)
        _set_moment(aid, timedelta(hours=-1))
        with Session(cityos_main.engine) as db:
            a = db.get(Automation, aid)
            a.state = {**(a.state or {}),
                       "at_items": {"at": a.config["t_at"], "last_id": items[1]}}
            flag_modified(a, "state")
            db.commit()
        cityos_main._due_tick_once()
        assert sorted(r.task_id for r in _rule_runs(aid)) == items[2:]
        assert [_group_of(t) for t in items] == [start, start, dest, dest]
        assert _rule_payload(client, bid, admin_id, aid)["at_done"] is True
    finally:
        _drop(bid)


def test_with_no_ticker_a_board_read_makes_the_pass_and_names_no_one(client, admin_id):
    """Where the ticker is off (as under the suite) a read is the only thing
    that can make the pass — and the reader still did not set it off: the
    schedule did."""
    assert cityos_main._due_tick_seconds() == 0
    bid, start, dest = _board(client, admin_id, "לוח קריאה בלי טיק")
    try:
        aid = _move_rule(client, bid, admin_id, dest)
        tid = _item(client, bid, admin_id, "פריט", start)
        _age_items(bid)
        _set_moment(aid, timedelta(hours=-1))
        assert client.get(f"/api/boards/{bid}?user_id={admin_id}").status_code == 200
        assert _group_of(tid) == dest
        runs = _rule_runs(aid)
        assert len(runs) == 1 and runs[0].actor_id is None, \
            [(r.actor_id, r.task_id) for r in runs]
    finally:
        _drop(bid)


def test_a_spent_rule_can_be_saved_unchanged_and_does_not_run_again(client, admin_id):
    """A rule that made its pass holds a moment in the past. Refusing every
    save of it for that would leave a finished rule nobody can rename; letting
    the save re-arm it would run it twice. Neither."""
    bid, start, dest = _board(client, admin_id, "לוח כלל שמוצה")
    try:
        aid = _move_rule(client, bid, admin_id, dest)
        tid = _item(client, bid, admin_id, "פריט", start)
        _age_items(bid)
        _set_moment(aid, timedelta(hours=-1))
        cityos_main._due_tick_once()
        assert len(_rule_runs(aid)) == 1
        assert _rule_payload(client, bid, admin_id, aid)["at_done"] is True
        with Session(cityos_main.engine) as db:
            spent_at = db.get(Automation, aid).config["t_at"]

        v = client.post(f"/api/boards/{bid}/automations/validate?user_id={admin_id}",
                        json={"automation_id": aid})
        assert v.status_code == 200, v.text
        assert not any("כבר עבר" in e for e in v.json()["errors"]), v.json()

        r = client.patch(f"/api/automations/{aid}",
                         json={"user_id": admin_id,
                               "config": {"t_at": spent_at, "a_group": dest}})
        assert r.status_code == 200, r.text
        with Session(cityos_main.engine) as db:
            drafted = db.get(Automation, aid).draft_version
        if drafted:
            p = client.post(f"/api/automations/{aid}/publish?user_id={admin_id}",
                            json={"user_id": admin_id})
            assert p.status_code == 200, p.text
        cityos_main._due_tick_once()
        client.get(f"/api/boards/{bid}?user_id={admin_id}")
        assert len(_rule_runs(aid)) == 1, "saving a spent rule unchanged ran it again"

        # a different moment that has also gone is refused, at save or at publish
        other_past = _wall(timedelta(hours=-5))
        r = client.patch(f"/api/automations/{aid}",
                         json={"user_id": admin_id,
                               "config": {"t_at": other_past, "a_group": dest}})
        if r.status_code == 200:
            with Session(cityos_main.engine) as db:
                drafted = db.get(Automation, aid).draft_version
            assert drafted, "a past moment was put straight into force"
            r = client.post(f"/api/automations/{aid}/publish?user_id={admin_id}",
                            json={"user_id": admin_id})
        assert r.status_code == 400, r.text
        with Session(cityos_main.engine) as db:
            assert db.get(Automation, aid).config["t_at"] == spent_at
            left = db.get(Automation, aid).draft_version
        if left:                 # no refused draft left for the next save to trip on
            client.post(f"/api/automations/{aid}/discard-draft?user_id={admin_id}",
                        json={"user_id": admin_id})

        # and a future one re-arms it
        r = client.patch(f"/api/automations/{aid}",
                         json={"user_id": admin_id,
                               "config": {"t_at": _wall(timedelta(hours=2)), "a_group": dest}})
        assert r.status_code == 200, r.text
        with Session(cityos_main.engine) as db:
            drafted = db.get(Automation, aid).draft_version
        if drafted:
            p = client.post(f"/api/automations/{aid}/publish?user_id={admin_id}",
                            json={"user_id": admin_id})
            assert p.status_code == 200, p.text
        assert _rule_payload(client, bid, admin_id, aid)["at_done"] is False
        assert _group_of(tid) == dest
    finally:
        _drop(bid)


def test_sub_items_and_deleted_items_are_not_the_pass_s_business(client, admin_id):
    bid, start, dest = _board(client, admin_id, "לוח תתי פריטים")
    try:
        aid = _move_rule(client, bid, admin_id, dest)
        parent = _item(client, bid, admin_id, "הורה", start)
        gone = _item(client, bid, admin_id, "נמחק", start)
        with Session(cityos_main.engine) as db:
            sub = Task(board_id=bid, group_id=start, title="תת פריט", parent_id=parent,
                       status=TaskStatus.BACKLOG, priority=Priority.MEDIUM)
            db.add(sub)
            db.get(Task, gone).deleted_at = _naive_utc(timedelta(minutes=-1))
            db.commit()
            sub = sub.id
        _age_items(bid)
        _set_moment(aid, timedelta(hours=-1))
        cityos_main._due_tick_once()
        assert _group_of(parent) == dest
        assert _group_of(sub) == start, "a sub-item was moved by the pass"
        assert _group_of(gone) == start, "a deleted item was moved by the pass"
        assert sorted(r.task_id for r in _rule_runs(aid)) == [parent]
    finally:
        _drop(bid)


def test_the_status_recipe_marks_every_item(client, admin_id):
    bid, start, _ = _board(client, admin_id, "לוח סטטוס במועד")
    try:
        r = _create(client, bid, admin_id, "at_datetime_set_status",
                    {"t_at": _wall(timedelta(hours=1)), "a_status": "done"})
        assert r.status_code == 200, r.text
        aid = r.json()["id"]
        items = [_item(client, bid, admin_id, f"פריט {i}", start) for i in range(2)]
        _age_items(bid)
        _set_moment(aid, timedelta(hours=-1))
        cityos_main._due_tick_once()
        with Session(cityos_main.engine) as db:
            assert [cityos_main._st_of(db.get(Task, t)) for t in items] == ["done", "done"]
    finally:
        _drop(bid)
