"""An exported board carries its system columns, and importing it does not double them.

The Excel export used to leave out "מספר מזהה", "מועד יצירה" and "יוצר הרשומה",
so a file from QA board 178 was missing three columns the board plainly shows.
It now sends them like any other column (pinned in
tests/frontend/export_subitem_band.mjs).

That opens a round trip this file pins: an imported board is always given those
three system columns of its own (IMPORT_SYSTEM_COLS). Read as ordinary columns
as well, the same three headings arrived twice — a text "מספר מזהה" holding
the old identifiers beside the real one issuing new ones. The importer reads
past them, so each comes back exactly once, as the system column.
"""
import io

from openpyxl import Workbook
from sqlalchemy.orm import Session

import main as cityos_main
from models import Board

SYSTEM = ["מספר מזהה", "מועד יצירה", "יוצר הרשומה"]


def _xlsx(rows):
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _imp(client, admin_id, raw):
    r = client.post(f"/api/boards/import?actor_id={admin_id}",
                    files={"file": ("board.xlsx", raw, "application/octet-stream")},
                    data={"actor_id": admin_id})
    assert r.status_code == 200, r.text
    return r.json()


def _columns(board_id):
    with Session(cityos_main.engine) as db:
        b = db.query(Board).filter(Board.id == board_id).first()
        return [(c["title"], c["type"]) for c in (b.settings or {}).get("columns", [])]


def test_a_sheet_carrying_the_system_columns_gets_each_of_them_once(client, admin_id):
    d = _imp(client, admin_id, _xlsx([
        ["פריט", "מספר מזהה", "מועד יצירה", "יוצר הרשומה", "כתובת"],
        ["גשר הרצל", "1042", "03/11/2026 09:15", "רינה לוי", "הרצל 1"],
        ["מעון יום", "1043", "04/11/2026 10:00", "דנה כהן", "בגין 7"],
    ]))
    cols = _columns(d["id"])
    titles = [t for t, _ in cols]
    for t in SYSTEM:
        assert titles.count(t) == 1, cols
    kinds = dict(cols)
    assert kinds["מספר מזהה"] == "item_id"
    assert kinds["מועד יצירה"] == "created_at"
    assert kinds["יוצר הרשומה"] == "created_by"
    # the board's own column is still read as one
    assert "כתובת" in titles, cols


def test_the_system_headings_are_not_reported_as_columns_left_out(client, admin_id):
    """Skipped on purpose, they are not "empty columns" the report should apologise for."""
    d = _imp(client, admin_id, _xlsx([
        ["פריט", "מספר מזהה", "מועד יצירה", "יוצר הרשומה", "כתובת"],
        ["גשר הרצל", "", "", "", "הרצל 1"],
    ]))
    left_out = d["report"]["columns_empty"]
    assert not set(SYSTEM) & set(left_out), left_out


def test_a_column_merely_resembling_a_system_heading_is_still_imported(client, admin_id):
    """Only the exact headings are read past — "מספר מזהה ישן" is somebody's data."""
    d = _imp(client, admin_id, _xlsx([
        ["פריט", "מספר מזהה ישן", "כתובת"],
        ["גשר הרצל", "A-17", "הרצל 1"],
    ]))
    assert "מספר מזהה ישן" in [t for t, _ in _columns(d["id"])]
