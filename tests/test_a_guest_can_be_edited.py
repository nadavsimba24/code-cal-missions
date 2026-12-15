"""A system administrator edits a guest's details from the guests tab, from the
⋯ menu at the start of the row — the users tab's way, asked for on 2026-12-15.

The guests tab could invite a guest, resend the invitation and revoke it, and
nothing else: the name an invitation went out with — often the English one Entra
knew the person by — and the unit chosen then were fixed for good. The users tab
has always had "ערוך פרופיל"; this pins its counterpart for guests.

What the dialog may change is pinned as carefully as what it may not:

* name, unit, phone and job title are saved, and the guests list shows them;
* the address is never sent — it is the identity the guest signs in with through
  Entra, so changing it would lock them out; a different address is a new
  invitation;
* role and status are never sent either — a guest stays a guest, and taking
  access away is "ביטול גישה", which also removes them from the Entra group;
* the edit button works without the tenant configured, unlike resend and revoke,
  because nothing in it talks to Entra.

The list must carry phone and title, or the dialog opens blank and saving wipes
whatever the guest had set on their own profile.
"""
import pathlib
import re

import pytest
from sqlalchemy.orm import Session

import main as cityos_main
from conftest import ADMIN_ID, _ensure_user
from models import Department, User, WorkspaceMember

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
EMAIL = "edit.me.guest@partner.test"
AS_ADMIN = {"X-CityOS-User": str(ADMIN_ID)}


@pytest.fixture()
def guest(client):
    """A guest as the invitation leaves one: role guest, an Entra object id,
    an English name, no unit — and a phone they set on their own profile."""
    uid = _ensure_user("Yael Cohen", EMAIL)
    with Session(cityos_main.engine) as db:
        u = db.query(User).get(uid)
        u.role, u.entra_object_id, u.department_id = "guest", "oid-edit-me", None
        u.phone, u.title = "050-1234567", None
        db.commit()
    try:
        yield uid
    finally:
        with Session(cityos_main.engine) as db:
            db.query(WorkspaceMember).filter(WorkspaceMember.user_id == uid).delete()
            u = db.query(User).get(uid)
            if u:
                db.delete(u)
            db.commit()


def _dept_id():
    with Session(cityos_main.engine) as db:
        d = db.query(Department).first()
        if d is None:
            d = Department(name="יחידה לבדיקה")
            db.add(d)
            db.commit()
        return d.id


def _row(client, uid):
    r = client.get("/api/guests", headers=AS_ADMIN)
    assert r.status_code == 200, r.text
    return next(g for g in r.json()["guests"] if g["id"] == uid)


def test_the_guests_list_carries_what_the_edit_dialog_fills_in(client, guest):
    row = _row(client, guest)
    assert row["phone"] == "050-1234567"
    assert "title" in row


def test_an_administrator_renames_a_guest_into_hebrew_and_gives_them_a_unit(client, guest):
    dept = _dept_id()
    # exactly the body saveGuest sends
    r = client.patch(f"/api/users/{guest}", headers=AS_ADMIN,
                     json={"name": "יעל כהן", "department_id": dept,
                           "phone": "050-1234567", "title": "יועצת חיצונית"})
    assert r.status_code == 200, r.text
    row = _row(client, guest)
    assert row["name"] == "יעל כהן"
    assert row["department_id"] == dept and row["department_name"]
    assert row["title"] == "יועצת חיצונית"
    # still a guest, still the same sign-in address, still active
    assert row["email"] == EMAIL and row["role"] == "guest" and row["is_active"] is True


def test_a_guest_does_not_give_themselves_a_unit(client, guest):
    r = client.patch(f"/api/users/{guest}", headers={"X-CityOS-User": str(guest)},
                     json={"name": "יעל", "department_id": _dept_id()})
    assert r.status_code == 403, r.text
    assert _row(client, guest)["department_id"] is None


# ── the screen ─────────────────────────────────────────────────────────

def _method(name):
    """The body of a SysAdmin method, from its name to the next method."""
    m = re.search(r"^  (?:async )?" + name + r"\(uid\)\{\n(.*?)^  \},?\n", SRC, re.S | re.M)
    assert m, f"SysAdmin.{name} not found"
    return m.group(1)


def _menu():
    m = re.search(r"^  guestMenu\(e,uid\)\{\n(.*?)^  \},\n", SRC, re.S | re.M)
    assert m, "SysAdmin.guestMenu not found"
    return m.group(1)


def test_a_guest_row_opens_its_actions_from_three_dots_at_its_start_like_a_user_row():
    # asked for on 2026-12-15: the guests tab works the way the users tab does
    rows = re.search(r"guestRowsHTML\(\)\{(.*?)\n  \},", SRC, re.S).group(1)
    tds = re.findall(r"<td\b[^>]*>(.*?)</td>", rows, re.S)
    assert 'onclick="SysAdmin.guestMenu(event,${+g.id})"' in tds[0], tds[0]
    assert "fa-ellipsis-vertical" in tds[0]
    # the loose icons at the end of the row are gone — every action is in the menu
    for gone in ("SysAdmin.editGuest(", "SysAdmin.inviteGuest(", "SysAdmin.revokeGuest("):
        assert gone not in rows, gone
    cols = re.search(r"    guests:\[\n(.*?)\n    \],", SRC, re.S).group(1)
    assert cols.lstrip().startswith("{th:'style=\"width:34px\"'}"), "the ⋯ column must be declared first"


def test_the_menu_edits_and_sets_the_unit_without_waiting_for_entra_but_resend_and_revoke_do():
    menu = _menu()
    edit = re.search(r'<button[^>]*onclick="SysAdmin\.editGuest\(\$\{\+uid\}\)"[^>]*>', menu)
    assert edit and "can?" not in edit.group(0) and "disabled" not in edit.group(0)
    assert 'onchange="SysAdmin.setGuestDept(${+uid},this.value)"' in menu
    for action in ("SysAdmin.inviteGuest(${+uid})", "SysAdmin.revokeGuest(${+uid})"):
        i = menu.index(action)
        assert "can?" in menu[menu.rfind("<button", 0, i):i], f"{action} must wait for a configured tenant"


def test_changing_the_unit_from_the_menu_sends_only_the_unit():
    m = re.search(r"^  async setGuestDept\(uid,val\)\{\n(.*?)^  \},\n", SRC, re.S | re.M)
    assert m
    sent = re.search(r"JSON\.stringify\((\{.*?\})\)", m.group(1)).group(1)
    assert sent == "{department_id:val?+val:null}", sent


def test_an_administrator_changes_a_guests_unit_from_the_menu(client, guest):
    dept = _dept_id()
    r = client.patch(f"/api/users/{guest}", headers=AS_ADMIN, json={"department_id": dept})
    assert r.status_code == 200, r.text
    row = _row(client, guest)
    assert row["department_id"] == dept and row["name"] == "Yael Cohen"


def test_the_dialog_saves_name_unit_phone_and_title_and_never_the_address_role_or_status():
    save = _method("saveGuest")
    body = re.search(r"const body=\{(.*?)\};", save, re.S).group(1)
    for f in ("name", "department_id", "phone", "title"):
        assert re.search(r"\b" + f + r"\b", body), f
    for f in ("email", "role", "is_active"):
        assert not re.search(r"\b" + f + r"\b", body), f"{f} must not be sent"
    edit = _method("editGuest")
    # the address is shown, read-only, and has no id saveGuest could read
    assert re.search(r'<input value="\$\{esc\(g\.email\|\|\'\'\)\}" readonly', edit)
    # every value put into the dialog is escaped
    for raw in re.findall(r"\$\{([^}]*g\.(?:name|email|phone|title)[^}]*)\}", edit):
        assert raw.startswith("esc("), raw
