"""A conversation can tag a whole circle at once — «כל מי שבלוח הזה» and its siblings.

monday's tag menu offers "Teams" beside people: everyone on the board, everyone
on the item, the board's guests. Each is a phrase in the text, read the way
"@Name" is (TEAM_TAGS in main.py), and expanded into the people it means when
the message is sent. What comes out is held to the gates a single tag is held
to — invited to the board, able to see this item — so a circle never reaches
anybody a name could not: an assigned_only member blind to the item stays
untold however wide the tag, and nobody outside the board hears of it at all.

An edit that keeps the phrase tells nobody again; one that adds it does.
"""
import pathlib
import shutil
import subprocess

import pytest
from sqlalchemy.orm import Session

import main as cityos_main
from conftest import join_primary_env
from models import Notification, User

ROOT = pathlib.Path(__file__).resolve().parent.parent
BOARD, ITEM, GUESTS = "@כל מי שבלוח הזה", "@כל מי שמשויך לפריט הזה", "@כל האורחים בלוח הזה"


def test_the_tag_menu_offers_the_circles():
    """Driven harness: tests/frontend/mention_a_whole_circle.mjs."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    h = ROOT / "tests" / "frontend" / "mention_a_whole_circle.mjs"
    r = subprocess.run([node, str(h)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr


def test_the_two_lists_spell_the_circles_alike():
    """The menu writes the phrase and the server reads it — one letter apart
    and the tag is drawn, sent, and reaches nobody."""
    src = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    for _, phrase in cityos_main.TEAM_TAGS:
        assert f"name:'{phrase[1:]}'" in src, phrase


def _user(client, admin_id, email, name, role="member"):
    for u in client.get("/api/users").json():
        if u.get("email") == email:
            uid = u["id"]
            break
    else:
        r = client.post("/api/users", json={"name": name, "email": email, "role": role,
                                            "actor_id": admin_id})
        assert r.status_code == 200, r.text
        uid = r.json()["id"]
    with Session(cityos_main.engine) as db:     # the role this test is about, every run
        db.query(User).filter(User.id == uid).update({User.role: role})
        db.commit()
    join_primary_env(client, uid)
    return uid


def _told(uid, tid):
    with Session(cityos_main.engine) as db:
        return (db.query(Notification)
                  .filter(Notification.user_id == uid, Notification.task_id == tid,
                          Notification.type == "mention").count())


@pytest.fixture
def circle(client, admin_id, monkeypatch):
    monkeypatch.setattr(cityos_main, "_send_email", lambda *a, **k: True)
    on_item = _user(client, admin_id, "circle.item@cityos.test", "עדי משויכת")
    other = _user(client, admin_id, "circle.other@cityos.test", "רון חבר")
    guest = _user(client, admin_id, "circle.guest@cityos.test", "גלית אורחת", role="guest")
    blind = _user(client, admin_id, "circle.blind@cityos.test", "נוי משויכת בלבד")
    outsider = _user(client, admin_id, "circle.out@cityos.test", "שי מבחוץ")
    bid = client.post("/api/boards", json={"name": "לוח תיוג מעגלים",
                                           "user_id": admin_id}).json()["id"]
    for uid, role in ((on_item, "editor"), (other, "editor"), (guest, "viewer"),
                      (blind, "assigned_only")):
        r = client.post(f"/api/boards/{bid}/members",
                        json={"user_id": uid, "role": role, "actor_id": admin_id})
        assert r.status_code == 200, r.text
    tid = client.post("/api/tasks", json={"board_id": bid, "title": "פריט לתיוג",
                                          "user_id": admin_id,
                                          "assignee_ids": [on_item]}).json()["id"]
    try:
        yield dict(bid=bid, tid=tid, on_item=on_item, other=other, guest=guest,
                   blind=blind, outsider=outsider)
    finally:
        client.delete(f"/api/boards/{bid}?actor_id={admin_id}")


def _say(client, admin_id, tid, text):
    r = client.post(f"/api/tasks/{tid}/comments", json={"actor_id": admin_id, "content": text})
    assert r.status_code == 200, r.text
    return r.json()


def test_everyone_on_the_board_is_everyone_invited_who_may_see_the_item(client, admin_id, circle):
    c = circle
    _say(client, admin_id, c["tid"], f"{BOARD} עדכון חשוב")
    for k in ("on_item", "other", "guest"):
        assert _told(c[k], c["tid"]) == 1, k
    assert _told(c["blind"], c["tid"]) == 0, "an assigned_only member blind to the item was told"
    assert _told(c["outsider"], c["tid"]) == 0, "somebody not on the board was told"


def test_everyone_on_the_item_is_the_people_on_it(client, admin_id, circle):
    c = circle
    _say(client, admin_id, c["tid"], f"{ITEM} לטיפולכם")
    assert _told(c["on_item"], c["tid"]) == 1
    for k in ("other", "guest", "blind", "outsider"):
        assert _told(c[k], c["tid"]) == 0, k


def test_the_guests_are_the_boards_guests(client, admin_id, circle):
    c = circle
    m = _say(client, admin_id, c["tid"], f"{GUESTS} לידיעתכם")
    assert _told(c["guest"], c["tid"]) == 1
    for k in ("on_item", "other", "blind"):
        assert _told(c[k], c["tid"]) == 0, k
    assert m["mentions"] == [c["guest"]], "the message should name whom it told"


def test_an_edit_tells_only_whom_it_adds(client, admin_id, circle):
    c = circle
    m = _say(client, admin_id, c["tid"], f"{ITEM} שלום")
    assert _told(c["on_item"], c["tid"]) == 1
    r = client.patch(f"/api/comments/{m['id']}",
                     json={"actor_id": admin_id, "content": f"{ITEM} שלום, ו{BOARD}"})
    assert r.status_code == 200, r.text
    assert _told(c["on_item"], c["tid"]) == 1, "an edit that kept the tag told her again"
    assert _told(c["other"], c["tid"]) == 1, "the circle the edit added told nobody"
