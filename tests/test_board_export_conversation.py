"""ייצוא: תתי-פריטים עם העמודות שלהם, ובלי גיליון שיחות.

Sub-items have a column structure of their own, and it is not a subset of the
item's — a board can give them columns that exist nowhere else. Laid out under
the item's headers, exactly those values had no heading to sit under and were
dropped. Each run of sub-items now opens with a header naming its own columns.
That part is built by the client, which is where the board's column structure
lives; what is asserted here is that the server writes the band it is sent,
marks it, and folds it into its item.

The file used to carry a second sheet, "שיחות", one row per comment. It was
taken out on request (board 90): someone exporting a board expects the board,
and the extra tab and its columns read as noise in their file. These tests pin
that it stays out — the importer still reads the sheet from older files, and
that is covered by tests/test_import_conversation.py.

The board sheet's header names the board's columns and nothing past them. When
the sub-item band ran wider, the header used to be padded with blank headings
that each carried a filter arrow — columns the file seemed to have invented.
"""
import io

import pytest

openpyxl = pytest.importorskip("openpyxl")
from openpyxl import load_workbook  # noqa: E402

TALK = "שיחות"


def _wb(client, bid, uid, grid=None):
    r = client.post(f"/api/boards/{bid}/export/xlsx",
                    json={"user_id": uid, **(grid or {"columns": ["פריט"], "rows": []})})
    assert r.status_code == 200, r.text
    return load_workbook(io.BytesIO(r.content))


def _board(client, uid, name="לוח שיחות"):
    bid = client.post("/api/boards", json={"name": name, "user_id": uid}).json()["id"]
    gid = client.get(f"/api/boards/{bid}?user_id={uid}").json()["groups"][0]["id"]
    return bid, gid


# ── no conversation sheet ──────────────────────────────────────────────────
def test_the_file_carries_no_conversation_sheet_even_when_items_were_discussed(client, admin_id):
    bid, gid = _board(client, admin_id, "לוח מדבר")
    try:
        t = client.post("/api/tasks", json={"board_id": bid, "group_id": gid,
                                            "title": "גשר הרצל", "user_id": admin_id}).json()
        c = client.post(f"/api/tasks/{t['id']}/comments",
                        json={"content": "התחלנו במדידות", "user_id": admin_id}).json()
        client.post(f"/api/tasks/{t['id']}/comments",
                    json={"content": "תשובה", "parent_id": c["id"], "user_id": admin_id})
        wb = _wb(client, bid, admin_id)
        assert TALK not in wb.sheetnames
        assert wb.sheetnames == ["לוח מדבר"]
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def test_no_sheet_of_the_file_holds_a_comment(client, admin_id):
    bid, gid = _board(client, admin_id, "לוח הערות")
    try:
        t = client.post("/api/tasks", json={"board_id": bid, "group_id": gid,
                                            "title": "פריט", "user_id": admin_id}).json()
        client.post(f"/api/tasks/{t['id']}/comments",
                    json={"content": "הערה שלא תצא", "user_id": admin_id})
        wb = _wb(client, bid, admin_id, {"columns": ["פריט"], "rows": [
            {"level": 1, "cells": ["פריט"]}]})
        values = {c.value for ws in wb.worksheets for row in ws.iter_rows() for c in row}
        assert "הערה שלא תצא" not in values
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def test_a_non_member_gets_no_file(client, admin_id, guinea_id):
    bid, gid = _board(client, admin_id, "לוח סגור")
    t = client.post("/api/tasks", json={"board_id": bid, "group_id": gid,
                                        "title": "פריט", "user_id": admin_id}).json()
    client.post(f"/api/tasks/{t['id']}/comments", json={"content": "סודי", "user_id": admin_id})
    r = client.post(f"/api/boards/{bid}/export/xlsx",
                    json={"user_id": guinea_id, "columns": ["פריט"], "rows": []})
    assert r.status_code == 403


# ── the sub-item band on the board sheet ───────────────────────────────────
def _band_grid():
    """What the client sends for one item with two sub-items of its own shape."""
    return {"columns": ["פריט", "סטטוס", "", ""], "rows": [
        {"group": True, "level": 0, "cells": ["בביצוע", "", "", ""]},
        {"level": 1, "cells": ["גשר הרצל", "בתהליך", "", ""]},
        {"subhead": True, "level": 2, "cells": ["", "שם", "אחראי", "שעות"]},
        {"level": 2, "cells": ["", "מדידות", "דנה", 12]},
        {"level": 2, "cells": ["", "מכרז", "רון", 40]},
    ]}


def test_the_subitem_band_names_its_own_columns(client, admin_id):
    ws = _wb(client, 1, admin_id, _band_grid()).worksheets[0]
    assert [c.value for c in ws[4]] == [None, "שם", "אחראי", "שעות"]
    assert [c.value for c in ws[5]] == [None, "מדידות", "דנה", 12]


def test_the_band_is_marked_as_a_header_not_left_as_a_row(client, admin_id):
    ws = _wb(client, 1, admin_id, _band_grid()).worksheets[0]
    filled = ws.cell(row=4, column=2)
    assert filled.fill.fgColor.rgb == "FFEDEFF5"
    plain = ws.cell(row=5, column=2)                  # a sub-item row is not filled
    assert plain.fill.fgColor.rgb != "FFEDEFF5"


def test_the_band_folds_into_its_item_with_the_sub_items(client, admin_id):
    """The header belongs to the block, so it collapses with it."""
    ws = _wb(client, 1, admin_id, _band_grid()).worksheets[0]
    assert ws.row_dimensions[3].outlineLevel == 1     # the item, folding into its group
    assert [ws.row_dimensions[r].outlineLevel for r in (4, 5, 6)] == [2, 2, 2]


def test_a_sheet_is_as_wide_as_the_wider_of_the_two_structures(client, admin_id):
    """Sub-item columns can outnumber the item's; the header simply runs out of
    names, and the values still land."""
    ws = _wb(client, 1, admin_id, _band_grid()).worksheets[0]
    assert ws.max_column == 4
    assert [c.value for c in ws[1]] == ["פריט", "סטטוס", None, None]


def test_the_header_names_only_the_boards_columns_and_filters_only_them(client, admin_id):
    """Board 90: the blank headings past the board's last column each carried a
    filter arrow, and read as columns the export had added. A client that still
    pads the header is trimmed; the filter covers the named columns alone."""
    ws = _wb(client, 1, admin_id, _band_grid()).worksheets[0]
    assert ws.auto_filter.ref == "A1:B1"


def test_an_unpadded_header_still_leaves_room_for_a_wider_band(client, admin_id):
    """The browser now sends the board's headings only; the sub-item rows are
    wider than them, and their values must still reach the file."""
    grid = _band_grid()
    grid["columns"], grid["width"] = ["פריט", "סטטוס"], 4
    ws = _wb(client, 1, admin_id, grid).worksheets[0]
    assert [c.value for c in ws[1]] == ["פריט", "סטטוס", None, None]
    assert [c.value for c in ws[4]] == [None, "שם", "אחראי", "שעות"]
    assert [c.value for c in ws[5]] == [None, "מדידות", "דנה", 12]
    assert ws.auto_filter.ref == "A1:B1"
