"""תצוגת ברירת מחדל ללוח, וסדר התצוגות בגרירה — של מנהל הלוח.

The request: a filtered view can be made the board's default — drawn first,
at the right-most end of the strip — and the views can be dragged into the
order wanted, beyond pinning; both for the board's admin only.

A pin orders the strip and deliberately does not decide where anybody lands.
The default is exactly that decision, so it is its own setting. What this pins:
  · only the board admin may set it (403 for an editor), and only a live saved
    cut of this board may be it — not a form, not a dashboard, not another
    board's view (404), not garbage (400);
  · somebody with no view of their own to come back to lands on it, and
    somebody who left the board on another view still lands on theirs;
  · a default since deleted is nobody's default any more;
  · the admin's drag sets the board's order for everyone; an editor's is 403;
  · the strip draws it (tests/frontend/views_default_and_drag.mjs).
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "views_default_and_drag.mjs"
CUT = {"view": "table", "priority": "high"}


def _board(client, admin_id, editor_id=None):
    bid = client.post("/api/boards", json={"name": "לוח ברירת מחדל",
                                           "user_id": admin_id}).json()["id"]
    if editor_id:
        client.post(f"/api/boards/{bid}/members",
                    json={"actor_id": admin_id, "user_id": editor_id, "role": "editor"})
    return bid


def _view(client, bid, uid, name):
    r = client.post(f"/api/boards/{bid}/views",
                    json={"user_id": uid, "name": name, "visibility": "public", "filters": CUT},
                    headers={"X-CityOS-User": str(uid)})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _strip(client, bid, uid):
    r = client.get(f"/api/boards/{bid}/views?user_id={uid}", headers={"X-CityOS-User": str(uid)})
    assert r.status_code == 200, r.text
    return r.json()


def _default(client, bid, uid, vid):
    return client.put(f"/api/boards/{bid}/views/default?user_id={uid}",
                      json={"view_id": vid}, headers={"X-CityOS-User": str(uid)})


def test_the_admin_sets_a_default_and_everybody_lands_on_it(client, admin_id, guinea_id):
    bid = _board(client, admin_id, guinea_id)
    try:
        vid = _view(client, bid, admin_id, "חוזים פעילים")
        r = _default(client, bid, admin_id, vid)
        assert r.status_code == 200, r.text
        for uid in (admin_id, guinea_id):
            s = _strip(client, bid, uid)
            assert s["default_view_id"] == vid
            assert s["last_view_id"] == vid          # nothing of their own → the default
        assert _strip(client, bid, admin_id)["can_arrange"] is True
        assert _strip(client, bid, guinea_id)["can_arrange"] is False
        # and it can be taken off again
        assert _default(client, bid, admin_id, None).status_code == 200
        assert _strip(client, bid, guinea_id)["default_view_id"] is None
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def test_somebody_who_left_on_another_view_still_lands_on_theirs(client, admin_id, guinea_id):
    bid = _board(client, admin_id, guinea_id)
    try:
        dflt = _view(client, bid, admin_id, "ברירת מחדל")
        mine = _view(client, bid, admin_id, "שלי")
        _default(client, bid, admin_id, dflt)
        client.put(f"/api/boards/{bid}/views/last?user_id={guinea_id}",
                   json={"view_id": mine}, headers={"X-CityOS-User": str(guinea_id)})
        assert _strip(client, bid, guinea_id)["last_view_id"] == mine
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def test_only_the_board_admin_sets_it_and_only_to_a_live_cut_of_this_board(client, admin_id, guinea_id):
    bid = _board(client, admin_id, guinea_id)
    other = _board(client, admin_id)
    try:
        vid = _view(client, bid, admin_id, "תצוגה")
        assert _default(client, bid, guinea_id, vid).status_code == 403
        assert _default(client, bid, admin_id, "x").status_code == 400
        assert _default(client, bid, admin_id, 999999).status_code == 404
        foreign = _view(client, other, admin_id, "של לוח אחר")
        assert _default(client, bid, admin_id, foreign).status_code == 404
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")
        client.delete(f"/api/boards/{other}?user_id={admin_id}")


def test_a_deleted_default_is_nobodys_default(client, admin_id):
    bid = _board(client, admin_id)
    try:
        vid = _view(client, bid, admin_id, "תימחק")
        _default(client, bid, admin_id, vid)
        client.delete(f"/api/views/{vid}?user_id={admin_id}", headers={"X-CityOS-User": str(admin_id)})
        s = _strip(client, bid, admin_id)
        assert s["default_view_id"] is None and s["last_view_id"] is None
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def test_the_admins_drag_orders_the_strip_for_everyone(client, admin_id, guinea_id):
    bid = _board(client, admin_id, guinea_id)
    try:
        a, b, c = (_view(client, bid, admin_id, n) for n in ("א", "ב", "ג"))
        r = client.put(f"/api/boards/{bid}/views/positions?user_id={admin_id}",
                       json={"order": [c, a, b]}, headers={"X-CityOS-User": str(admin_id)})
        assert r.status_code == 200, r.text
        ids = [v["id"] for v in _strip(client, bid, guinea_id)["views"] if v["id"] in (a, b, c)]
        assert ids == [c, a, b]
        r = client.put(f"/api/boards/{bid}/views/positions?user_id={guinea_id}",
                       json={"order": [a, b, c]}, headers={"X-CityOS-User": str(guinea_id)})
        assert r.status_code == 403
        r = client.put(f"/api/boards/{bid}/views/positions?user_id={admin_id}",
                       json={"order": "nope"}, headers={"X-CityOS-User": str(admin_id)})
        assert r.status_code == 400
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def test_choosing_the_main_table_is_kept_over_the_default(client, admin_id, guinea_id):
    """Back to «טבלה ראשית» on purpose is a choice, and stays one — the default
    is for somebody with no choice of their own. Without telling the two
    apart, a board with a default never let anybody come back to the main
    table: every entry put them on the default again."""
    bid = _board(client, admin_id, guinea_id)
    try:
        dflt = _view(client, bid, admin_id, "ברירת מחדל")
        _default(client, bid, admin_id, dflt)
        assert _strip(client, bid, guinea_id)["last_view_id"] == dflt
        client.put(f"/api/boards/{bid}/views/last?user_id={guinea_id}",
                   json={"view_id": None}, headers={"X-CityOS-User": str(guinea_id)})
        assert _strip(client, bid, guinea_id)["last_view_id"] is None
        # …and choosing a view again ends the choice of the main table
        client.put(f"/api/boards/{bid}/views/last?user_id={guinea_id}",
                   json={"view_id": dflt}, headers={"X-CityOS-User": str(guinea_id)})
        assert _strip(client, bid, guinea_id)["last_view_id"] == dflt
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


def test_a_form_is_not_a_default_and_a_stranger_cannot_order_the_strip(client, admin_id):
    import main as cityos_main
    from sqlalchemy.orm import Session
    from models import SavedView
    bid = _board(client, admin_id)
    stranger = client.post("/api/users", json={"name": "זר", "email": "stranger-dv@example.test",
                                               "user_id": admin_id}).json().get("id")
    try:
        with Session(cityos_main.engine) as db:
            f = SavedView(board_id=bid, owner_id=admin_id, name="טופס", kind="form",
                          visibility="public", filters={})
            db.add(f); db.commit(); fid = f.id
        assert _default(client, bid, admin_id, fid).status_code == 400
        if stranger:
            r = client.put(f"/api/boards/{bid}/views/positions?user_id={stranger}",
                           json={"order": []}, headers={"X-CityOS-User": str(stranger)})
            assert r.status_code == 403
    finally:
        client.delete(f"/api/boards/{bid}?user_id={admin_id}")


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_the_strip_draws_the_default_first_and_lets_the_admin_drag():
    r = subprocess.run(["node", str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
