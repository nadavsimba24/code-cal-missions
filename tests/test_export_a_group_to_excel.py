"""ייצוא קבוצה לאקסל — from the group's own ⋯ menu.

The board could be exported only whole. The group menu now offers "ייצוא
קבוצה לאקסל": the browser builds the sheet of that one group (exportGrid with
the group's id, as the board shows it) and names the group to the server,
because the two sheets the SERVER reads from the board — the conversation and
the files — would otherwise carry every other group's items too.

What this pins:
  · a group export holds that group's conversation, sub-items included, and
    none from the board's other groups;
  · the file is named "<board> - <group>_<board id>.xlsx";
  · a group of another board, a group in the bin, and an id that is not a
    number are refused (404, 404, 400) — not answered with the whole board;
  · without a group the board export is what it was;
  · the menu offers the item only to who may export, and it exports THAT
    group (tests/frontend/export_a_group_to_excel.mjs).
"""
import io
import pathlib
import shutil
import subprocess
import urllib.parse

import pytest

openpyxl = pytest.importorskip("openpyxl")
from openpyxl import load_workbook  # noqa: E402

TALK = "שיחות"
ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "export_a_group_to_excel.mjs"
GRID = {"columns": ["פריט"], "rows": []}


@pytest.fixture
def two_groups(client, admin_id):
    bid = client.post("/api/boards", json={"name": "לוח חוזים", "user_id": admin_id}).json()["id"]
    a = client.post("/api/groups", json={"user_id": admin_id, "board_id": bid,
                                         "name": "נוהל הצעת מחיר"}).json()["id"]
    b = client.post("/api/groups", json={"user_id": admin_id, "board_id": bid,
                                         "name": "ארכיון"}).json()["id"]

    def item(gid, title, said, parent=None):
        body = {"board_id": bid, "group_id": gid, "title": title, "user_id": admin_id}
        if parent:
            body["parent_id"] = parent
        t = client.post("/api/tasks", json=body).json()
        client.post(f"/api/tasks/{t['id']}/comments", json={"content": said, "user_id": admin_id})
        return t["id"]

    top = item(a, "חוזה מטה יהודה", "בתוך הקבוצה")
    item(a, "תת חוזה", "בתת־פריט של הקבוצה", parent=top)
    item(b, "חוזה ישן", "בקבוצה אחרת")
    try:
        yield bid, a, b
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def _export(client, admin_id, bid, **extra):
    return client.post(f"/api/boards/{bid}/export/xlsx",
                       json={"user_id": admin_id, **GRID, **extra})


def _said(resp):
    ws = load_workbook(io.BytesIO(resp.content))[TALK]
    return {row[5].value for row in ws.iter_rows(min_row=2)}


def test_a_group_export_holds_that_groups_conversation_only(client, admin_id, two_groups):
    bid, a, _ = two_groups
    r = _export(client, admin_id, bid, group_id=a)
    assert r.status_code == 200, r.text
    assert _said(r) == {"בתוך הקבוצה", "בתת־פריט של הקבוצה"}


def test_the_file_is_named_after_the_board_and_the_group(client, admin_id, two_groups):
    bid, a, _ = two_groups
    cd = _export(client, admin_id, bid, group_id=a).headers["content-disposition"]
    assert urllib.parse.quote(f"לוח חוזים - נוהל הצעת מחיר_{bid}.xlsx") in cd, cd


def test_without_a_group_the_whole_board_is_exported_as_before(client, admin_id, two_groups):
    bid, _, _ = two_groups
    r = _export(client, admin_id, bid)
    assert r.status_code == 200, r.text
    assert {"בתוך הקבוצה", "בתת־פריט של הקבוצה", "בקבוצה אחרת"} <= _said(r)
    assert urllib.parse.quote(f"לוח חוזים_{bid}.xlsx") in r.headers["content-disposition"]


def test_a_group_that_is_not_this_boards_is_refused(client, admin_id, two_groups):
    bid, a, b = two_groups
    other = client.post("/api/boards", json={"name": "לוח אחר", "user_id": admin_id}).json()["id"]
    try:
        assert _export(client, admin_id, other, group_id=a).status_code == 404
    finally:
        client.delete(f"/api/boards/{other}?user_id={admin_id}")
    assert _export(client, admin_id, bid, group_id="abc").status_code == 400
    assert _export(client, admin_id, bid, group_id=999999).status_code == 404


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_the_group_menu_offers_the_export_to_who_may_export():
    r = subprocess.run(["node", str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr


def test_a_group_export_keeps_the_system_columns_the_browser_sends(client, admin_id, two_groups):
    """QA board 178: a group's file came without "מספר מזהה", "מועד יצירה" and
    "יוצר הרשומה". The browser now sends them (export_subitem_band.mjs); the
    server must write them as headings and values, group export included."""
    bid, a, _ = two_groups
    head = ["פריט", "מספר מזהה", "מועד יצירה", "יוצר הרשומה"]
    row = ["חוזה מטה יהודה", "40000000017", "03/11/2026 09:15", "רינה לוי"]
    r = client.post(f"/api/boards/{bid}/export/xlsx",
                    json={"user_id": admin_id, "group_id": a, "columns": head,
                          "rows": [{"group": True, "level": 0, "cells": ["נוהל הצעת מחיר", "", "", ""]},
                                   {"level": 1, "cells": row}]})
    assert r.status_code == 200, r.text
    ws = load_workbook(io.BytesIO(r.content)).worksheets[0]
    assert [c.value for c in ws[1]] == head
    assert [str(c.value) for c in ws[3]] == row
