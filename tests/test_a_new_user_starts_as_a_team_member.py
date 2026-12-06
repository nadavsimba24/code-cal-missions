"""A user added from ניהול מערכת starts as "חבר צוות", not as a system admin.

The "הוספת משתמש" dialog preselected "מנהל מערכת", so filling in a name and an
e-mail and pressing "צור משתמש" made the new person an admin of everything.
The strongest role has to be chosen, never fallen into. The server has always
answered a missing role with "member"; this pins the dialog to the same
default, and the server's fallback alongside it.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")


def _add_user_dialog():
    m = re.search(r"^\s*addUser\(\)\{.*?^\s*\},", SRC, re.S | re.M)
    assert m, "SysAdmin.addUser not found"
    return m.group(0)


def test_the_add_user_dialog_preselects_team_member():
    body = _add_user_dialog()
    assert "r==='member'?'selected'" in body, body
    assert "r==='admin'?'selected'" not in body, \
        "the dialog preselects מנהל מערכת again"


def test_a_user_created_without_a_role_is_a_team_member(client, admin_id):
    email = "default-role-check@example.test"
    r = client.post("/api/users", json={"actor_id": admin_id, "name": "בדיקת ברירת מחדל",
                                        "email": email})
    assert r.status_code == 200, r.text
    uid = r.json()["id"]
    try:
        assert r.json()["role"] == "member"
    finally:
        client.delete(f"/api/users/{uid}?actor_id={admin_id}")
