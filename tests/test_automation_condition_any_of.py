"""תנאי "אחד מ…" — a status column's condition may name several values at once.

The case that asked for it is a board called "מעקב שימועים": fourteen days
after "מועד שימוע / פגישת בירור", and only if "פרוטוקול" is still empty, and
only if "האם השימוע התקיים במועד?" is כן, or כן, שיחת בירור, or התקיימה שיחה
עם — tell two people. Three answers on one status column all mean "it
happened". With one value per condition the rule could not be written at all:
three conditions on one single-value column are a contradiction (refused, see
tests/test_automation_column_condition.py), and switching the whole group to
OR would let "פרוטוקול ריק" stop narrowing anything.

So a column condition on a status-kind column (status, dropdown) with op "eq"
or "ne" may carry a LIST of labels:

  · eq + list holds when the cell is ANY of them — for a dropdown, when the
    cell and the list share a value;
  · ne + list holds when the cell is NONE of them;
  · a single string means what it always meant;
  · the other conditions are still ANDed with it — the list widens one
    condition, never the rule.

What it must not become is a way in for a condition that cannot be answered:
an empty list, a list on another operator or another kind of column, a
non-string, a label the column does not have, or more than fifty — each is
refused with 400 when it is saved, not discovered when it runs.

The engine is driven through an item-created rule whose action is "set the
priority to high", so whether it fired is read off the item. The date trigger
of the real rule decides WHEN it is asked; what is pinned here is what it
answers.
"""
import pathlib
import shutil
import subprocess

import pytest
from sqlalchemy.orm import Session

import main as cityos_main
from models import Task

ROOT = pathlib.Path(__file__).resolve().parent.parent

HAPPENED = ["כן", "כן, שיחת בירור", "התקיימה שיחה עם"]
NOT_HAPPENED = "לא"


# ── helpers ─────────────────────────────────────────────────────────────────

@pytest.fixture
def board(client, admin_id):
    """The hearing-tracking board in miniature: the status column with its four
    answers, the protocol text column, and the hearing date. Sent to the
    recycle bin afterwards, so a rerun starts from the same place."""
    bid = client.post("/api/boards", json={"name": "מעקב שימועים — בדיקה",
                                           "user_id": admin_id}).json()["id"]
    try:
        r = client.patch(f"/api/boards/{bid}", json={"user_id": admin_id, "columns": [
            {"type": "status", "title": "האם השימוע התקיים במועד?",
             "options": [{"label": x} for x in HAPPENED + [NOT_HAPPENED]]},
            {"type": "text", "title": "פרוטוקול"},
            {"type": "date", "title": "מועד שימוע / פגישת בירור"},
            {"type": "dropdown", "title": "סוג פנייה",
             "options": ["תשתיות", "גינון", "חינוך"]},
            {"type": "number", "title": "תקציב"},
        ]})
        assert r.status_code == 200, r.text
        cols = {c["title"]: c for c in r.json()["columns"]}
        yield {"id": bid,
               "held": cols["האם השימוע התקיים במועד?"],
               "protocol": cols["פרוטוקול"],
               "date": cols["מועד שימוע / פגישת בירור"],
               "kind": cols["סוג פנייה"],
               "budget": cols["תקציב"]}
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def _cond(col, op, value=None):
    v = {"col": col["id"], "type": col["type"], "op": op}
    if value is not None:
        v["value"] = value
    return {"kind": "column_is", "value": v}


def _add(client, bid, admin_id, conds, **extra):
    return client.post(f"/api/boards/{bid}/automations?user_id={admin_id}",
                       json={"recipe_id": "created_set_priority",
                             "config": {"a_priority": "high", "conditions": conds},
                             **extra})


def _saved(client, bid, admin_id, conds):
    r = _add(client, bid, admin_id, conds)
    assert r.status_code == 200, r.text
    return r.json()


def _item(client, bid, admin_id, fields):
    r = client.post("/api/tasks", json={"board_id": bid, "title": "שימוע",
                                        "user_id": admin_id, "custom_fields": fields})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _fired(client, bid, admin_id, fields):
    tid = _item(client, bid, admin_id, fields)
    with Session(cityos_main.engine) as db:
        return cityos_main._task_priority_key(
            db.query(Task).filter(Task.id == tid).first()) == "high"


def _held(b, label, protocol=None):
    """The cells of one hearing: its answer, and the protocol if written."""
    out = {b["held"]["id"]: {"label": label}} if label is not None else {}
    if protocol is not None:
        out[b["protocol"]["id"]] = protocol
    return out


def _hearing_rule(b):
    """The real rule's two conditions: the protocol is empty, and the hearing
    took place in any of its three ways."""
    return [_cond(b["protocol"], "empty"), _cond(b["held"], "eq", list(HAPPENED))]


# ── eq + list: any of them ──────────────────────────────────────────────────

@pytest.mark.parametrize("label", HAPPENED)
def test_the_rule_fires_for_each_of_the_listed_answers_while_the_protocol_is_empty(
        client, admin_id, board, label):
    _saved(client, board["id"], admin_id, _hearing_rule(board))
    assert _fired(client, board["id"], admin_id, _held(board, label)), label


def test_the_rule_does_not_fire_for_an_answer_outside_the_list(client, admin_id, board):
    _saved(client, board["id"], admin_id, _hearing_rule(board))
    assert not _fired(client, board["id"], admin_id, _held(board, NOT_HAPPENED))


def test_the_rule_does_not_fire_when_nothing_was_answered(client, admin_id, board):
    """An empty cell is none of the three — it is not a fourth way of having
    happened."""
    _saved(client, board["id"], admin_id, _hearing_rule(board))
    assert not _fired(client, board["id"], admin_id, _held(board, None))


@pytest.mark.parametrize("label", HAPPENED)
def test_a_written_protocol_still_stops_it_because_the_conditions_are_anded(
        client, admin_id, board, label):
    """The list widens ONE condition. Read as an OR over the whole rule it
    would remind people about hearings whose protocol is already in."""
    _saved(client, board["id"], admin_id, _hearing_rule(board))
    assert not _fired(client, board["id"], admin_id,
                      _held(board, label, protocol="פרוטוקול נכתב"))


def test_the_list_is_stored_as_the_list_it_was_given(client, admin_id, board):
    a = _saved(client, board["id"], admin_id, _hearing_rule(board))
    held = next(c for c in a["conditions"] if c["value"]["col"] == board["held"]["id"])
    assert held["value"]["op"] == "eq"
    assert sorted(held["value"]["value"]) == sorted(HAPPENED), held


def test_on_a_dropdown_any_of_means_the_cell_and_the_list_share_a_value(
        client, admin_id, board):
    _saved(client, board["id"], admin_id,
           [_cond(board["kind"], "eq", ["תשתיות", "חינוך"])])
    k = board["kind"]["id"]
    assert _fired(client, board["id"], admin_id, {k: ["גינון", "תשתיות"]})
    assert _fired(client, board["id"], admin_id, {k: ["חינוך"]})
    assert not _fired(client, board["id"], admin_id, {k: ["גינון"]})
    assert not _fired(client, board["id"], admin_id, {})


# ── ne + list: none of them ─────────────────────────────────────────────────

def test_not_one_of_fires_only_for_values_outside_the_list(client, admin_id, board):
    _saved(client, board["id"], admin_id,
           [_cond(board["held"], "ne", ["כן", "כן, שיחת בירור"])])
    assert _fired(client, board["id"], admin_id, _held(board, "התקיימה שיחה עם"))
    assert _fired(client, board["id"], admin_id, _held(board, NOT_HAPPENED))
    assert not _fired(client, board["id"], admin_id, _held(board, "כן"))
    assert not _fired(client, board["id"], admin_id, _held(board, "כן, שיחת בירור"))


def test_not_one_of_holds_over_an_empty_cell(client, admin_id, board):
    """An item with nothing chosen holds none of the values — the same reading
    the single-value "אינו" has always had over an empty cell."""
    _saved(client, board["id"], admin_id,
           [_cond(board["held"], "ne", ["כן", "כן, שיחת בירור"])])
    assert _fired(client, board["id"], admin_id, _held(board, None))


def test_on_a_dropdown_not_one_of_means_they_share_nothing(client, admin_id, board):
    _saved(client, board["id"], admin_id,
           [_cond(board["kind"], "ne", ["תשתיות", "חינוך"])])
    k = board["kind"]["id"]
    assert _fired(client, board["id"], admin_id, {k: ["גינון"]})
    assert not _fired(client, board["id"], admin_id, {k: ["גינון", "תשתיות"]})


# ── a single value is what it was ───────────────────────────────────────────

def test_a_single_value_still_means_exactly_that_value(client, admin_id, board):
    a = _saved(client, board["id"], admin_id, [_cond(board["held"], "eq", "כן")])
    assert a["conditions"][0]["value"]["value"] == "כן", a["conditions"]
    assert _fired(client, board["id"], admin_id, _held(board, "כן"))
    assert not _fired(client, board["id"], admin_id, _held(board, "כן, שיחת בירור"))


def test_a_single_negative_value_still_means_everything_else(client, admin_id, board):
    _saved(client, board["id"], admin_id, [_cond(board["held"], "ne", NOT_HAPPENED)])
    assert _fired(client, board["id"], admin_id, _held(board, "כן"))
    assert not _fired(client, board["id"], admin_id, _held(board, NOT_HAPPENED))


# ── what is refused ─────────────────────────────────────────────────────────

def test_an_empty_list_is_refused(client, admin_id, board):
    """No value chosen is the rule without the condition — refused, the same as
    an empty single value."""
    r = _add(client, board["id"], admin_id, [_cond(board["held"], "eq", [])])
    assert r.status_code == 400, r.text


def test_an_empty_list_is_refused_even_in_a_draft(client, admin_id, board):
    r = _add(client, board["id"], admin_id, [_cond(board["held"], "eq", [])],
             status="draft")
    assert r.status_code == 400, r.text


def test_a_list_on_an_operator_other_than_eq_or_ne_is_refused(client, admin_id, board):
    r = _add(client, board["id"], admin_id, [_cond(board["budget"], "gt", [1, 2])])
    assert r.status_code == 400, r.text


def test_a_list_on_a_status_operator_that_takes_no_value_is_refused(
        client, admin_id, board):
    """"ריק" with three labels attached is not a question anybody asked: the
    list is either a mistake or a condition that would be silently dropped."""
    r = _add(client, board["id"], admin_id, [_cond(board["held"], "empty", ["כן"])])
    assert r.status_code == 400, r.text


def test_a_list_on_a_text_column_is_refused(client, admin_id, board):
    r = _add(client, board["id"], admin_id,
             [_cond(board["protocol"], "eq", ["א", "ב"])])
    assert r.status_code == 400, r.text


def test_a_list_on_a_number_column_is_refused(client, admin_id, board):
    r = _add(client, board["id"], admin_id, [_cond(board["budget"], "eq", [1, 2])])
    assert r.status_code == 400, r.text


def test_a_list_holding_something_other_than_a_label_is_refused(client, admin_id, board):
    for bad in (["כן", 3], ["כן", None], ["כן", {"label": "לא"}], ["כן", ["לא"]]):
        r = _add(client, board["id"], admin_id, [_cond(board["held"], "eq", bad)])
        assert r.status_code == 400, (bad, r.text)


def test_a_label_the_column_does_not_have_is_refused(client, admin_id, board):
    """A label outside the vocabulary can never match, so the condition would
    quietly narrow the rule to fewer answers than it says it accepts."""
    r = _add(client, board["id"], admin_id,
             [_cond(board["held"], "eq", ["כן", "אולי"])])
    assert r.status_code == 400, r.text
    assert "אולי" in r.json()["detail"], r.text


def test_more_than_fifty_values_are_refused_and_fifty_are_not(client, admin_id):
    """Built on a dropdown: a status column holds at most thirty labels, so
    fifty-one of them could only be refused there as unknown words — which
    would pass this test for the wrong reason. The 51 case has to be refused
    for its COUNT, so the message is checked to name the cap."""
    bid = client.post("/api/boards", json={"name": "לוח חמישים ואחד",
                                           "user_id": admin_id}).json()["id"]
    try:
        labels = [f"ערך {i}" for i in range(51)]
        r = client.patch(f"/api/boards/{bid}", json={"user_id": admin_id, "columns": [
            {"type": "dropdown", "title": "שלב", "options": labels}]})
        assert r.status_code == 200, r.text
        col = r.json()["columns"][0]
        assert len(col["options"]) == 51, col
        too_many = _add(client, bid, admin_id, [_cond(col, "eq", labels)])
        assert too_many.status_code == 400, too_many.text
        assert "50" in too_many.json()["detail"], too_many.text
        fifty = _add(client, bid, admin_id, [_cond(col, "eq", labels[:50])])
        assert fifty.status_code == 200, fifty.text
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def test_somebody_who_is_not_on_the_board_cannot_save_one(client, admin_id, member_id,
                                                          board):
    r = client.post(f"/api/boards/{board['id']}/automations",
                    headers={"X-CityOS-User": str(member_id)},
                    json={"recipe_id": "created_set_priority",
                          "config": {"a_priority": "high",
                                     "conditions": _hearing_rule(board)}})
    assert r.status_code in (403, 404), r.text


# ── how it reads ────────────────────────────────────────────────────────────

def _phrase_for(rule, title):
    hits = [p for p in rule["condition_phrases"] if title in p]
    assert len(hits) == 1, rule["condition_phrases"]
    return hits[0]


def test_the_sentence_joins_the_values_with_or(client, admin_id, board):
    a = _saved(client, board["id"], admin_id, _hearing_rule(board))
    p = _phrase_for(a, "האם השימוע התקיים במועד?")
    for label in HAPPENED:
        assert label in p, p
    assert p.count(" או ") == len(HAPPENED) - 1, p
    for label in HAPPENED:
        assert label in a["sentence"], a["sentence"]
    # the group is still AND — the "או" is inside the one condition
    assert " וגם " in a["sentence"], a["sentence"]


def test_not_one_of_reads_as_not_one_of(client, admin_id, board):
    a = _saved(client, board["id"], admin_id,
               [_cond(board["held"], "ne", ["כן", "כן, שיחת בירור"])])
    p = _phrase_for(a, "האם השימוע התקיים במועד?")
    assert "אינו אחד מ" in p, p
    assert "כן, שיחת בירור" in p and " או " in p, p


def test_a_single_value_reads_without_an_or(client, admin_id, board):
    a = _saved(client, board["id"], admin_id, [_cond(board["held"], "eq", "כן")])
    p = _phrase_for(a, "האם השימוע התקיים במועד?")
    assert " או " not in p and "אחד מ" not in p, p


# ── the screens around it do not trip on a list ─────────────────────────────

def test_the_capabilities_say_which_operators_take_many_values(client, admin_id):
    d = client.get(f"/api/automation-capabilities?user_id={admin_id}")
    assert d.status_code == 200, d.text
    assert d.json()["operators_with_many_values"] == ["eq", "ne"], d.json().get(
        "operators_with_many_values")


def test_the_rule_list_shows_a_list_condition(client, admin_id, board):
    a = _saved(client, board["id"], admin_id, _hearing_rule(board))
    r = client.get(f"/api/boards/{board['id']}/automations?user_id={admin_id}")
    assert r.status_code == 200, r.text
    body = r.json()
    rules = body.get("automations", body) if isinstance(body, dict) else body
    assert any(x["id"] == a["id"] for x in rules), body


@pytest.mark.parametrize("label,verdict_ok", [("כן, שיחת בירור", True),
                                               (NOT_HAPPENED, False)])
def test_the_dry_run_answers_a_list_condition(client, admin_id, board, label, verdict_ok):
    a = _saved(client, board["id"], admin_id, _hearing_rule(board))
    tid = _item(client, board["id"], admin_id, _held(board, label))
    r = client.post(f"/api/automations/{a['id']}/test?user_id={admin_id}",
                    json={"task_id": tid})
    assert r.status_code == 200, r.text
    d = r.json()
    row = next(c for c in d["conditions"] if "האם השימוע התקיים במועד?" in c["label"])
    assert row["ok"] is verdict_ok, row
    if not verdict_ok:
        assert d["verdict"] == "would_skip", d["summary"]


def test_the_history_records_a_list_condition_that_held_the_rule(client, admin_id, board):
    _saved(client, board["id"], admin_id, _hearing_rule(board))
    _item(client, board["id"], admin_id, _held(board, NOT_HAPPENED))
    r = client.get(f"/api/boards/{board['id']}/automations/runs?user_id={admin_id}")
    assert r.status_code == 200, r.text
    runs = r.json()["runs"]
    assert runs and runs[0]["outcome"] == "skipped", runs[:1]
    assert "האם השימוע התקיים במועד?" in (runs[0]["reason"] or ""), runs[0]["reason"]


# ── the builder ─────────────────────────────────────────────────────────────

def test_the_builder_ticks_several_values_and_posts_them_as_a_list():
    """Driven harness: tests/frontend/automation_condition_any_of.mjs."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    h = ROOT / "tests" / "frontend" / "automation_condition_any_of.mjs"
    r = subprocess.run([node, str(h)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
