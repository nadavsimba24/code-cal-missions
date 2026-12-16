"""קבוצות מקופלות בתצוגה שמורה — נזכרות לכל אדם ולכל תצוגה, ולא בטבלה הראשית.

Somebody who keeps a tab "לטיפול השבוע" with "הושלם" folded away should find
it folded the next time they open that tab, on any machine — so the fold is
kept on the server, beside the personal view order and the last view
(tests/test_view_navigation.py). What is pinned here, and why each matters:

  only in saved views. The main table remembers nothing: it is the board
    itself, and opening it should show the whole board. GET /api/boards/{id}
    carries no collapsed_groups at all.
  per view. Two tabs on the same board are two ways of reading it; folding a
    group in one must not fold it in the other.
  per person. A fold is how ONE reader reads a tab. A public view is shared;
    if its author's folds travelled with it, everybody who opened it would
    find groups hidden by somebody else's habit. That is also why the fold is
    NOT view configuration (VIEW_CONFIG_KEYS in main.py): nothing about it may
    land in the view's filters.
  only this board's live groups. The ids come from the client; a group of
    another board, or one deleted since, is not a fold of this tab and is
    neither stored nor handed back. "none" — the no-group bucket — is kept.

Writing it takes only the right to look (a viewer folds too). A board you
cannot open is 403; a view that is not a live saved view of this board — a
form, a binned view, another board's view — is 404.
"""
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from test_saved_views import CUT, _mk  # noqa: E402


def _h(uid):
    return {"X-CityOS-User": str(uid)}


def _new_board(client, admin_id, invite=(), role="editor", name="לוח קיפולים"):
    r = client.post("/api/boards", json={"name": name, "user_id": admin_id},
                    headers=_h(admin_id))
    assert r.status_code == 200, r.text
    bid = r.json()["id"]
    for uid in invite:
        r = client.post(f"/api/boards/{bid}/members",
                        json={"actor_id": admin_id, "user_id": uid, "role": role},
                        headers=_h(admin_id))
        assert r.status_code == 200, r.text
    return bid


def _drop_board(client, admin_id, bid):
    client.delete(f"/api/boards/{bid}", headers=_h(admin_id))


def _group(client, admin_id, bid, name):
    r = client.post("/api/groups", json={"board_id": bid, "name": name},
                    headers=_h(admin_id))
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _view(client, bid, uid, name, vis="public", filters=None):
    r = _mk(client, bid, uid, name, vis=vis, filters=filters)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _collapse(client, bid, vid, uid, collapsed):
    return client.put(f"/api/boards/{bid}/views/{vid}/collapsed",
                      json={"collapsed": collapsed}, headers=_h(uid))


def _entry(client, bid, vid, uid):
    r = client.get(f"/api/boards/{bid}/views", headers=_h(uid))
    assert r.status_code == 200, r.text
    hit = [v for v in r.json()["views"] if v.get("id") == vid]
    assert hit, f"view {vid} is not on {uid}'s strip"
    return hit[0]


def _folded(client, bid, vid, uid):
    v = _entry(client, bid, vid, uid)
    assert "collapsed_groups" in v, "the view entry carries no collapsed_groups"
    return v["collapsed_groups"]


@pytest.fixture
def board(client, admin_id, member_id, guinea_id):
    """A fresh board: two groups, two public views, guinea an editor and
    member a viewer. Binned in a finally so repeated runs over the same temp
    DB do not pile these up in anybody's board list."""
    bid = _new_board(client, admin_id, invite=[guinea_id])
    client.post(f"/api/boards/{bid}/members",
                json={"actor_id": admin_id, "user_id": member_id, "role": "viewer"},
                headers=_h(admin_id))
    try:
        g1 = _group(client, admin_id, bid, "פתוחים")
        g2 = _group(client, admin_id, bid, "הושלם")
        v1 = _view(client, bid, admin_id, "לטיפול השבוע")
        v2 = _view(client, bid, admin_id, "הכל")
        yield bid, g1, g2, v1, v2
    finally:
        _drop_board(client, admin_id, bid)


# ── the main table remembers nothing ────────────────────────────────────────
def test_the_main_table_carries_no_folds(client, admin_id, board):
    bid, g1, _, v1, _ = board
    _collapse(client, bid, v1, admin_id, [str(g1)])
    r = client.get(f"/api/boards/{bid}", headers=_h(admin_id))
    assert r.status_code == 200, r.text
    assert "collapsed_groups" not in r.json(), \
        "the main table is the whole board and persists no fold"


def test_the_main_table_has_no_address_to_fold_in(client, admin_id, board):
    """The old per-board route is gone; the board's own table is not a view
    a fold can be written against."""
    bid, g1, _, _, _ = board
    r = client.put(f"/api/boards/{bid}/groups/collapsed",
                   json={"collapsed": [str(g1)]}, headers=_h(admin_id))
    assert r.status_code in (404, 405), r.status_code
    strip = client.get(f"/api/boards/{bid}/views", headers=_h(admin_id)).json()["views"]
    main = [v for v in strip if v.get("kind") == "main"]
    if main and isinstance(main[0].get("id"), int):
        assert _collapse(client, bid, main[0]["id"], admin_id, [str(g1)]).status_code == 404


# ── kept, and comes back ────────────────────────────────────────────────────
def test_nothing_is_folded_in_a_view_nobody_has_folded_yet(client, admin_id, board):
    bid, _, _, v1, _ = board
    assert _folded(client, bid, v1, admin_id) == []


def test_a_fold_is_kept_and_comes_back_with_the_view(client, admin_id, board):
    bid, g1, _, v1, _ = board
    r = _collapse(client, bid, v1, admin_id, [str(g1), "none"])
    assert r.status_code == 200, r.text
    assert sorted(r.json()["collapsed_groups"]) == sorted([str(g1), "none"])
    assert sorted(_folded(client, bid, v1, admin_id)) == sorted([str(g1), "none"])


def test_ids_come_back_as_strings_and_once(client, admin_id, board):
    bid, g1, g2, v1, _ = board
    r = _collapse(client, bid, v1, admin_id, [g1, str(g2), g1, str(g1)])
    assert r.status_code == 200, r.text
    out = r.json()["collapsed_groups"]
    assert all(isinstance(x, str) for x in out), out
    assert sorted(out) == sorted([str(g1), str(g2)]), "duplicates were kept"
    assert sorted(_folded(client, bid, v1, admin_id)) == sorted([str(g1), str(g2)])


def test_an_empty_list_unfolds_everything(client, admin_id, board):
    bid, g1, g2, v1, _ = board
    _collapse(client, bid, v1, admin_id, [str(g1), str(g2)])
    r = _collapse(client, bid, v1, admin_id, [])
    assert r.status_code == 200, r.text
    assert r.json()["collapsed_groups"] == []
    assert _folded(client, bid, v1, admin_id) == []


# ── per view ────────────────────────────────────────────────────────────────
def test_two_views_on_one_board_keep_separate_folds(client, admin_id, board):
    bid, g1, g2, v1, v2 = board
    _collapse(client, bid, v1, admin_id, [str(g1)])
    assert _folded(client, bid, v2, admin_id) == [], "a fold in one tab folded another"
    _collapse(client, bid, v2, admin_id, [str(g2), "none"])
    assert _folded(client, bid, v1, admin_id) == [str(g1)]
    assert sorted(_folded(client, bid, v2, admin_id)) == sorted([str(g2), "none"])
    _collapse(client, bid, v2, admin_id, [])
    assert _folded(client, bid, v1, admin_id) == [str(g1)], \
        "clearing one tab cleared another"


# ── per person ──────────────────────────────────────────────────────────────
def test_one_persons_folds_are_invisible_to_another_in_the_same_view(
        client, admin_id, guinea_id, board):
    bid, g1, _, v1, _ = board
    assert _collapse(client, bid, v1, admin_id, [str(g1)]).status_code == 200
    assert _folded(client, bid, v1, guinea_id) == [], \
        "the author's fold hid a group from everybody who opened the shared tab"


def test_another_persons_write_does_not_change_your_folds(
        client, admin_id, guinea_id, board):
    bid, g1, g2, v1, _ = board
    _collapse(client, bid, v1, admin_id, [str(g1)])
    assert _collapse(client, bid, v1, guinea_id, [str(g2), "none"]).status_code == 200
    assert _folded(client, bid, v1, admin_id) == [str(g1)]
    assert sorted(_folded(client, bid, v1, guinea_id)) == sorted([str(g2), "none"])
    _collapse(client, bid, v1, guinea_id, [])
    assert _folded(client, bid, v1, admin_id) == [str(g1)]


def test_the_actor_is_who_signed_the_request_not_a_parameter(
        client, admin_id, guinea_id, board):
    bid, g1, _, v1, _ = board
    r = client.put(f"/api/boards/{bid}/views/{v1}/collapsed",
                   json={"collapsed": [str(g1)], "user_id": admin_id},
                   headers=_h(guinea_id))
    assert r.status_code == 200, r.text
    assert _folded(client, bid, v1, guinea_id) == [str(g1)]
    assert _folded(client, bid, v1, admin_id) == []


def test_the_fold_does_not_leak_into_the_shared_view(client, admin_id, guinea_id, board):
    """Not into the view's config — even when a client smuggles it into the
    cut — and so not to the next person who opens the same public tab."""
    bid, g1, _, _, _ = board
    smuggled = dict(CUT, collapsed=[str(g1)], collapsedGroups=[str(g1)],
                    collapsed_groups=[str(g1)])
    r = _mk(client, bid, admin_id, "עם הברחה", vis="public", filters=smuggled)
    assert r.status_code == 200, r.text
    vid = r.json()["id"]
    _collapse(client, bid, vid, admin_id, [str(g1), "none"])

    for who in (admin_id, guinea_id):
        cfg = _entry(client, bid, vid, who).get("filters") or {}
        assert "collapse" not in json.dumps(cfg).lower(), cfg
    assert "collapse" not in json.dumps(r.json().get("filters") or {}).lower()
    assert _folded(client, bid, vid, guinea_id) == []
    assert sorted(_folded(client, bid, vid, admin_id)) == sorted([str(g1), "none"])


# ── only this board's live groups ───────────────────────────────────────────
def test_a_group_of_another_board_is_not_stored(client, admin_id, board):
    bid, g1, _, v1, _ = board
    other = _new_board(client, admin_id, name="לוח אחר")
    try:
        foreign = _group(client, admin_id, other, "של לוח אחר")
        r = _collapse(client, bid, v1, admin_id, [str(g1), str(foreign), foreign])
        assert r.status_code == 200, r.text
        assert r.json()["collapsed_groups"] == [str(g1)]
        assert _folded(client, bid, v1, admin_id) == [str(g1)]
    finally:
        _drop_board(client, admin_id, other)


def test_ids_that_are_no_group_at_all_are_dropped_silently(client, admin_id, board):
    bid, g1, _, v1, _ = board
    r = _collapse(client, bid, v1, admin_id, [str(g1), "999999999", "banana", "", None])
    assert r.status_code == 200, r.text
    assert r.json()["collapsed_groups"] == [str(g1)]
    assert _folded(client, bid, v1, admin_id) == [str(g1)]


def test_the_no_group_bucket_is_kept(client, admin_id, board):
    bid, _, _, v1, _ = board
    r = _collapse(client, bid, v1, admin_id, ["none"])
    assert r.status_code == 200, r.text
    assert r.json()["collapsed_groups"] == ["none"]
    assert _folded(client, bid, v1, admin_id) == ["none"]


def test_a_group_deleted_after_folding_is_no_longer_reported(client, admin_id, board):
    bid, g1, g2, v1, _ = board
    _collapse(client, bid, v1, admin_id, [str(g1), str(g2)])
    r = client.delete(f"/api/groups/{g2}", headers=_h(admin_id))
    assert r.status_code == 200, r.text
    assert _folded(client, bid, v1, admin_id) == [str(g1)]


# ── who may write it, and against what ─────────────────────────────────────
def test_a_viewer_may_fold_groups_too(client, member_id, board):
    """Folding is reading, not editing: it takes only the right to look."""
    bid, g1, _, v1, _ = board
    r = _collapse(client, bid, v1, member_id, [str(g1)])
    assert r.status_code == 200, r.text
    assert _folded(client, bid, v1, member_id) == [str(g1)]


def test_it_is_not_a_way_into_a_board_you_cannot_open(client, admin_id, guinea_id):
    bid = _new_board(client, admin_id, name="לוח סגור")
    try:
        g = _group(client, admin_id, bid, "סודי")
        vid = _view(client, bid, admin_id, "סגורה")
        assert _collapse(client, bid, vid, guinea_id, [str(g)]).status_code == 403
        assert _folded(client, bid, vid, admin_id) == []
    finally:
        _drop_board(client, admin_id, bid)


def test_an_unknown_board_is_404(client, admin_id, board):
    _, _, _, v1, _ = board
    assert _collapse(client, 999999999, v1, admin_id, []).status_code == 404


def test_a_view_that_does_not_exist_is_404(client, admin_id, board):
    bid, _, _, _, _ = board
    assert _collapse(client, bid, 999999999, admin_id, []).status_code == 404


def test_a_view_of_another_board_is_404(client, admin_id, board):
    bid, g1, _, _, _ = board
    other = _new_board(client, admin_id, name="לוח שכן")
    try:
        elsewhere = _view(client, other, admin_id, "של השכן")
        assert _collapse(client, bid, elsewhere, admin_id, [str(g1)]).status_code == 404
        assert _folded(client, other, elsewhere, admin_id) == []
    finally:
        _drop_board(client, admin_id, other)


def test_a_deleted_view_is_404(client, admin_id, board):
    bid, g1, _, _, _ = board
    vid = _view(client, bid, admin_id, "תימחק")
    assert client.delete(f"/api/views/{vid}", headers=_h(admin_id)).status_code == 200
    assert _collapse(client, bid, vid, admin_id, [str(g1)]).status_code == 404


def test_a_form_view_is_404(client, admin_id, board):
    """A form has no groups on screen to fold."""
    bid, g1, _, _, _ = board
    r = client.post(f"/api/boards/{bid}/forms", json={"name": "פנייה"}, headers=_h(admin_id))
    assert r.status_code == 200, r.text
    form_view = r.json()["view_id"]
    assert _collapse(client, bid, form_view, admin_id, [str(g1)]).status_code == 404


@pytest.mark.parametrize("body", [
    {},
    {"collapsed": "1,2"},
    {"collapsed": {"1": True}},
    {"collapsed": None},
    {"collapsed": 5},
])
def test_a_body_without_a_list_of_folds_is_refused(client, admin_id, board, body):
    bid, g1, _, v1, _ = board
    _collapse(client, bid, v1, admin_id, [str(g1)])
    r = client.put(f"/api/boards/{bid}/views/{v1}/collapsed", json=body,
                   headers=_h(admin_id))
    assert r.status_code == 400, f"{body!r} -> {r.status_code} {r.text}"
    assert _folded(client, bid, v1, admin_id) == [str(g1)], \
        "a refused write changed the folds"
