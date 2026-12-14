"""הרשאות עמודה ופריט מציעות רק את חברי הלוח הנוכחי.

"בהרשאות פר עמודה אני רוצה שיופיע רק המשתמשים שמורשים ללוח הנוכחי". The
column dialog — and the item dialog, which draws from the same permUsers() —
listed every active user in the directory, so a five-person board offered the
whole organisation, and beside each name stood their SYSTEM role rather than
the role on this board that the override is set against.

Pinned here, by running the real permUsers() in node:
  * only the board's members are offered;
  * each is labelled with their role on the board;
  * a deactivated member is not offered a new override (see
    test_inactive_user_pickers) …
  * … but anyone who already holds an override — a deactivated member, or
    someone no longer on the board — stays listed, marked, so it can be cleared.
"""
import json
import pathlib
import re
import shutil
import subprocess

import pytest

SRC = (pathlib.Path(__file__).resolve().parent.parent / "frontend" / "index.html").read_text(encoding="utf-8")


def _fn(name):
    m = re.search(r"^function %s\(" % name, SRC, re.M)
    assert m, name
    depth = 0
    for p in range(SRC.index("{", m.start()), len(SRC)):
        if SRC[p] == "{":
            depth += 1
        elif SRC[p] == "}":
            depth -= 1
            if depth == 0:
                return SRC[m.start():p + 1]
    raise AssertionError(name)


def _run(perms):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    st = {
        "users": [
            {"id": 1, "name": "חברה בלוח", "role": "admin", "is_active": True},
            {"id": 2, "name": "עורך בלוח", "role": "member", "is_active": True},
            {"id": 3, "name": "לא בלוח", "role": "member", "is_active": True},
            {"id": 4, "name": "חבר מושבת", "role": "member", "is_active": False},
            {"id": 5, "name": "עזב את הלוח", "role": "member", "is_active": True},
        ],
        "board": {"members": [{"id": 1, "role": "admin"}, {"id": 2, "role": "editor"},
                              {"id": 4, "role": "viewer"}]},
    }
    brole = re.search(r"const BROLE_HE=\{[^}]*\};", SRC, re.S).group(0)
    script = "const st=%s;\n%s\n%s\nconsole.log(JSON.stringify(permUsers(%s).map(u=>[u.id,u.roleHE])));" % (
        json.dumps(st, ensure_ascii=False), brole, _fn("permUsers"), json.dumps(perms))
    r = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_only_the_boards_members_are_offered():
    ids = [i for i, _ in _run({})]
    assert ids == [1, 2], ids


def test_each_is_labelled_with_their_role_on_the_board():
    assert dict(_run({})) == {1: "מנהל לוח", 2: "עריכה"}


def test_a_held_override_stays_listed_so_it_can_be_cleared():
    got = dict(_run({"4": "edit", "5": "none"}))
    assert got[4] == "צפייה", "a deactivated member who holds one is still on the list"
    assert got[5] == "לא חבר בלוח", "someone who left the board is marked as such"
    assert 3 not in got


def test_both_dialogs_draw_from_it():
    assert SRC.count("${esc(u.roleHE||'')}") == 2
