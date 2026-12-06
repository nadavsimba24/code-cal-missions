"""An environment manager drags boards inside a folder, and the order stays.

The drag was already allowed and already saved — POST /environments/{id}/reorder
wrote the positions — but the sidebar sorted every board list by name whatever
was saved, so the next draw put the boards straight back into א-ב. Alphabetical
was asked for on purpose (2026-08-18) and stays the default: a list keeps its
dragged order only once somebody has dragged it out of א-ב, and "סדר לוחות לפי
א-ב" in the folder's menu (or dragging it back into א-ב) returns it.

What is pinned: the flag per folder and for the environment's top level, set and
cleared through the reorder route; only a manager may set it; a folder of
another environment is not touched; and the sidebar draws a manual list by
position and every other list by name.
"""
import re
from pathlib import Path

SRC = (Path(__file__).resolve().parents[1] / "frontend" / "index.html").read_text(encoding="utf-8")


def _env(client, admin_id, manager_id, member_id):
    eid = client.post("/api/environments", json={"actor_id": admin_id,
                                                  "name": "סביבת סידור"}).json()["id"]
    client.post(f"/api/environments/{eid}/members",
                json={"actor_id": admin_id, "user_id": manager_id, "role": "manager"})
    client.post(f"/api/environments/{eid}/members",
                json={"actor_id": admin_id, "user_id": member_id, "role": "member"})
    return eid


def _folder(client, uid, fid):
    return next(f for f in client.get(f"/api/folders?user_id={uid}").json()["folders"]
                if f["id"] == fid)


def _envrow(client, uid, eid):
    return next(e for e in client.get(f"/api/environments?user_id={uid}").json()["environments"]
                if e["id"] == eid)


def test_a_folder_dragged_by_its_manager_keeps_its_order(client, admin_id, guinea_id, member_id):
    eid = _env(client, admin_id, guinea_id, member_id)
    try:
        fid = client.post("/api/folders", json={"actor_id": guinea_id, "environment_id": eid,
                                                "name": "חוזים"}).json()["id"]
        assert _folder(client, guinea_id, fid)["boards_manual"] is False
        ids = [client.post("/api/boards", json={"name": n, "user_id": admin_id,
                                                "environment_id": eid}).json()["id"]
               for n in ("א לוח", "ב לוח", "ג לוח")]
        # the manager drags ג to the top of the folder
        order = [ids[2], ids[0], ids[1]]
        r = client.post(f"/api/environments/{eid}/reorder", json={
            "actor_id": guinea_id,
            "boards": [{"id": b, "folder_id": fid, "position": i} for i, b in enumerate(order)],
            "manual": [{"folder_id": fid, "on": True}]})
        assert r.status_code == 200, r.text
        assert _folder(client, guinea_id, fid)["boards_manual"] is True
        pos = {b["id"]: b["position"] for b in client.get(f"/api/boards?user_id={admin_id}").json()
               if b["id"] in ids}
        assert sorted(ids, key=pos.get) == order

        # and back to א-ב from the folder's menu
        r = client.post(f"/api/environments/{eid}/reorder", json={
            "actor_id": guinea_id, "manual": [{"folder_id": fid, "on": False}]})
        assert r.status_code == 200, r.text
        assert _folder(client, guinea_id, fid)["boards_manual"] is False
    finally:
        client.delete(f"/api/environments/{eid}?actor_id={admin_id}")


def test_the_top_level_has_a_flag_of_its_own(client, admin_id, guinea_id, member_id):
    eid = _env(client, admin_id, guinea_id, member_id)
    try:
        assert _envrow(client, guinea_id, eid)["root_boards_manual"] is False
        r = client.post(f"/api/environments/{eid}/reorder", json={
            "actor_id": guinea_id, "manual": [{"folder_id": None, "on": True}]})
        assert r.status_code == 200, r.text
        assert _envrow(client, guinea_id, eid)["root_boards_manual"] is True
    finally:
        client.delete(f"/api/environments/{eid}?actor_id={admin_id}")


def test_a_plain_member_cannot_set_the_order(client, admin_id, guinea_id, member_id):
    eid = _env(client, admin_id, guinea_id, member_id)
    try:
        fid = client.post("/api/folders", json={"actor_id": guinea_id, "environment_id": eid,
                                                "name": "ת"}).json()["id"]
        r = client.post(f"/api/environments/{eid}/reorder", json={
            "actor_id": member_id, "manual": [{"folder_id": fid, "on": True}]})
        assert r.status_code == 403
        assert _folder(client, guinea_id, fid)["boards_manual"] is False
    finally:
        client.delete(f"/api/environments/{eid}?actor_id={admin_id}")


def test_a_folder_of_another_environment_is_not_touched(client, admin_id, guinea_id, member_id):
    mine = _env(client, admin_id, guinea_id, member_id)
    other = client.post("/api/environments", json={"actor_id": admin_id,
                                                    "name": "סביבה אחרת"}).json()["id"]
    try:
        far = client.post("/api/folders", json={"actor_id": admin_id, "environment_id": other,
                                                "name": "זרה"}).json()["id"]
        r = client.post(f"/api/environments/{mine}/reorder", json={
            "actor_id": guinea_id, "manual": [{"folder_id": far, "on": True}]})
        assert r.status_code == 200, r.text
        assert _folder(client, admin_id, far)["boards_manual"] is False
    finally:
        client.delete(f"/api/environments/{mine}?actor_id={admin_id}")
        client.delete(f"/api/environments/{other}?actor_id={admin_id}")


# ── the sidebar ───────────────────────────────────────────────────────────
def test_the_sidebar_draws_a_manual_list_by_position_and_the_rest_by_name():
    body = SRC[SRC.index("const inContainer=fid=>"):][:500]
    assert "Folders.isManual(active,fid)" in body
    assert "(a.position||0)-(b.position||0)" in body
    assert "list.sort(Folders.byName)" in body


def test_a_drop_tells_the_server_whether_its_list_is_still_alphabetical():
    # only a reorder WITHIN one list says anything about that list's order: a
    # board dragged into another folder takes its place there by name
    assert "Folders.persist(ev&&ev.from===ev.to?ev.to:null,ev)" in SRC
    persist = SRC[SRC.index("  persist(to,ev){"):][:2500]
    assert "manual.push({folder_id:fid,on:" in persist
    assert "Folders.byName" in persist
    # the way back sits in the folder's own menu, inside its template
    menu = SRC[SRC.index("  menu(e,fid){ e.stopPropagation();"):SRC.index("  async moveFolder(fid,pid){")]
    assert "Folders.alphabetize(${fid})" in menu
    assert "סדר לוחות לפי א-ב" in menu


def test_boards_the_manager_cannot_see_are_renumbered_after_the_ones_dragged(
        client, admin_id, guinea_id, member_id):
    """The manager's drag sends only the boards they see; a board hidden from
    them must not end up tied with one of those positions."""
    eid = _env(client, admin_id, guinea_id, member_id)
    try:
        fid = client.post("/api/folders", json={"actor_id": guinea_id, "environment_id": eid,
                                                "name": "חוזים"}).json()["id"]
        a, b, hidden = [client.post("/api/boards", json={"name": n, "user_id": admin_id,
                                                         "environment_id": eid}).json()["id"]
                        for n in ("א", "ב", "נסתר")]
        # everything into the folder, hidden in the middle
        client.post(f"/api/environments/{eid}/reorder", json={
            "actor_id": admin_id,
            "boards": [{"id": x, "folder_id": fid, "position": i} for i, x in enumerate((a, hidden, b))]})
        # the manager's drag names only a and b
        r = client.post(f"/api/environments/{eid}/reorder", json={
            "actor_id": guinea_id,
            "boards": [{"id": b, "folder_id": fid, "position": 0}, {"id": a, "folder_id": fid, "position": 1}],
            "manual": [{"folder_id": fid, "on": True}]})
        assert r.status_code == 200, r.text
        pos = {x["id"]: x["position"] for x in client.get(f"/api/boards?user_id={admin_id}").json()
               if x["id"] in (a, b, hidden)}
        assert pos == {b: 0, a: 1, hidden: 2}, pos
    finally:
        client.delete(f"/api/environments/{eid}?actor_id={admin_id}")


# ── what a person sees while dragging (2026-12-06) ────────────────────────
# The drag worked and nothing said so. Pinned: a grip on the row for the people
# who may drag, a marked landing slot, the receiving folder lit, a closed folder
# opening under a held board, and words after the drop — and none of it in
# purple, the palette rule.
def test_the_drag_is_visible_while_it_happens():
    row = SRC[SRC.index("const boardItem=b=>"):][:600]
    assert "${canManage?'<span class=\"sb-grip\"" in row
    css = SRC[SRC.index("/* ── dragging a board in the sidebar ──"):][:2400]
    for rule in (".sb-item.sortable-ghost{", ".sb-item.sortable-drag{",
                 ".sb-folder.sb-drop-target>.sb-folder-head{", "#sb-root.sb-drop-target{"):
        assert rule in css, rule
    assert "var(--primary)" in css
    assert not re.search(r"#(6366f1|8b5cf6|a855f7|7c3aed|9333ea)|purple|violet", css, re.I)
    sort = SRC[SRC.index("  initSort(){"):][:1600]
    assert "onStart:()=>Folders.dragStart()" in sort
    assert "Folders.markTarget(ev&&ev.to)" in sort
    assert "Folders.dragEnd()" in sort


def test_a_closed_folder_opens_under_a_held_board_and_the_drop_is_announced():
    folders = SRC[SRC.index("  dragStart(){"):][:5000]
    assert "openWhileDragging(fid),550" in folders
    assert "'סדר הלוחות נשמר'" in folders
    assert "'הלוח הועבר לתיקייה «'" in folders


def test_dragging_a_board_does_not_select_its_name_like_text():
    """Pressing a row and moving used to paint a text selection across the
    sidebar before the drag began — the first thing anyone noticed."""
    css = SRC[SRC.index("/* ── dragging a board in the sidebar ──"):][:3200]
    assert ".sb-item,.sb-folder-head{-webkit-user-select:none;user-select:none}" in css
    assert "body.sb-dragging *{-webkit-user-select:none!important;user-select:none!important}" in css
    start = SRC[SRC.index("  dragStart(){"):][:400]
    assert "removeAllRanges()" in start


def test_a_board_can_be_dragged_out_of_a_folder_when_none_is_outside_one():
    """With every board in a folder, the list outside them was a 2px strip and
    a board could not be dropped out of its folder. While dragging it is a
    visible zone that says what it is for."""
    css = SRC[SRC.index("/* ── dragging a board in the sidebar ──"):][:4500]
    assert "body.sb-dragging #sb-root{min-height:40px" in css
    assert "content:'גררו לכאן כדי להוציא מהתיקייה'" in css
    assert "pointer-events:none" in css


def test_the_floating_copy_of_a_dragged_board_is_not_saved_back_into_its_folder():
    """The row under the pointer is a copy with the same data-bid. Read from the
    folder it was picked up from, it put the board straight back there — a drop
    on «גררו לכאן» was saved and the board never left its folder."""
    sort = SRC[SRC.index("  initSort(){"):][:1600]
    assert "fallbackOnBody:true" in sort
    persist = SRC[SRC.index("  persist(to,ev){"):][:2500]
    assert "!el.classList.contains('sortable-drag')" in persist
