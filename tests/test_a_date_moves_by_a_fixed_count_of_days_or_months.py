"""אוטומציה — "כשתאריך משתנה, עדכן תאריך אחר בעוד X ימים או X חודשים".

A contract that starts on a day ends three years later, and the same three
years for every item, so the count belongs to the rule and not to a number
column: {{date.from.<date col>.<±N><d|m>}}. Today's offset ({{now.date+N}})
was capped at 365 days, which is shorter than the contracts it is used for,
and it learned months as well ({{now.date+36m}}).

What is pinned: the target is the source plus N days, or N calendar months
(the 31st plus a month is the last day of the next month, not the 3rd of the
one after); a minus counts back; an empty source is skipped naming its column;
counts past the ten-year ceiling are refused rather than silently cut down;
and the sentence reads the column name and the count in words.
"""
from datetime import date

from sqlalchemy.orm import Session

import automations as recipes
import main as cityos_main
from models import Task


def _board(client, admin_id):
    return client.post("/api/boards", json={"name": "לוח חוזים",
                                            "user_id": admin_id}).json()["id"]


def _cols(client, bid, admin_id, *specs):
    cols = [c for c in client.get(f"/api/boards/{bid}?user_id={admin_id}").json()["columns"]
            if str(c.get("id", "")).startswith("col_")]
    made = []
    for i, spec in enumerate(specs):
        col = {"id": f"col_f{i}{spec['type'][:3]}", **spec}
        cols.append(col)
        made.append(col)
    r = client.patch(f"/api/boards/{bid}?actor_id={admin_id}", json={"columns": cols})
    assert r.status_code == 200, r.text
    return made


def _cell(tid, cid):
    with Session(cityos_main.engine) as db:
        return (db.query(Task).filter(Task.id == tid).first().custom_fields or {}).get(cid)


def _set(client, tid, admin_id, **cf):
    r = client.patch(f"/api/tasks/{tid}", json={"custom_fields": cf, "user_id": admin_id})
    assert r.status_code == 200, r.text


def _rule(client, bid, admin_id, src, dst, shift):
    r = client.post(f"/api/boards/{bid}/automations?user_id={admin_id}",
                    json={"recipe_id": "column_changed_set_column",
                          "config": {"t_column": src["id"], "a_column": dst["id"],
                                     "a_text": "{{date.from.%s.%s}}" % (src["id"], shift)}})
    return r


def _runs(client, bid, admin_id):
    return client.get(f"/api/boards/{bid}/automations/runs?user_id={admin_id}").json()["runs"]


def _setup(client, admin_id, shift):
    bid = _board(client, admin_id)
    src, dst = _cols(client, bid, admin_id,
                     {"type": "date", "title": "תחילת חוזה"},
                     {"type": "date", "title": "סיום חוזה"})
    r = _rule(client, bid, admin_id, src, dst, shift)
    assert r.status_code == 200, r.text
    tid = client.post("/api/tasks", json={"board_id": bid, "title": "חוזה",
                                          "user_id": admin_id}).json()["id"]
    return bid, src, dst, tid, r.json()


def test_three_years_in_months_lands_on_the_same_day(client, admin_id):
    bid, src, dst, tid, _ = _setup(client, admin_id, "+36m")
    _set(client, tid, admin_id, **{src["id"]: "2026-03-15"})
    assert _cell(tid, dst["id"]) == "2029-03-15", _runs(client, bid, admin_id)

    # the 31st plus three years of months, into a February, is its last day
    _set(client, tid, admin_id, **{src["id"]: "2025-05-31"})
    assert _cell(tid, dst["id"]) == "2028-05-31", _runs(client, bid, admin_id)


def test_more_than_a_year_of_days_is_accepted(client, admin_id):
    bid, src, dst, tid, _ = _setup(client, admin_id, "+1095d")
    _set(client, tid, admin_id, **{src["id"]: "2026-01-01"})
    assert _cell(tid, dst["id"]) == "2028-12-31", _runs(client, bid, admin_id)


def test_a_minus_counts_back(client, admin_id):
    bid, src, dst, tid, _ = _setup(client, admin_id, "-1m")
    _set(client, tid, admin_id, **{src["id"]: "2026-03-31"})
    assert _cell(tid, dst["id"]) == "2026-02-28", _runs(client, bid, admin_id)


def test_an_empty_source_is_skipped_and_says_which_column(client, admin_id):
    bid, src, dst, tid, _ = _setup(client, admin_id, "+10d")
    _set(client, tid, admin_id, **{src["id"]: "2026-03-01"})
    assert _cell(tid, dst["id"]) == "2026-03-11"
    _set(client, tid, admin_id, **{src["id"]: None})
    said = " ".join(str(r) for r in _runs(client, bid, admin_id))
    assert "תחילת חוזה" in said, said


def test_the_rule_reads_as_the_column_and_the_count_in_words(client, admin_id):
    bid, src, dst, tid, made = _setup(client, admin_id, "+36m")
    rows = client.get(f"/api/boards/{bid}/automations?user_id={admin_id}").json()["automations"]
    row = next(x for x in rows if x["id"] == made["id"])
    assert "«תחילת חוזה» ועוד 36 חודשים" in str(row), str(row)


def test_a_count_past_the_ceiling_is_refused_not_cut_down(client, admin_id):
    bid = _board(client, admin_id)
    src, dst = _cols(client, bid, admin_id,
                     {"type": "date", "title": "תחילת חוזה"},
                     {"type": "date", "title": "סיום חוזה"})
    assert _rule(client, bid, admin_id, src, dst, "+121m").status_code == 400
    assert recipes.unknown_tokens("{{now.date+3651}}") == ["now.date+3651"]


def test_today_moves_by_months_and_by_more_than_a_year():
    assert recipes.unknown_tokens("{{now.date+1095}} {{now.date+36m}}") == []
    assert recipes.date_phrase("{{now.date+36m}}") == "בעוד 36 חודשים"
    assert recipes.date_phrase("{{now.date-1m}}") == "לפני חודש"
    assert recipes.date_phrase("{{now.date+1095}}") == "בעוד 1095 ימים"
    # month arithmetic keeps the day, or falls to the month's last one
    assert recipes.shift_day(date(2026, 1, 31), 1, "m") == date(2026, 2, 28)
    assert recipes.shift_day(date(2024, 2, 29), 12, "m") == date(2025, 2, 28)
    assert recipes.shift_day(date(2026, 12, 15), 1, "m") == date(2027, 1, 15)
