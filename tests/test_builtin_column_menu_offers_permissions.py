"""«הרשאות עמודה» is offered on the built-in columns' menu, and works there.

The server now enforces a per-user permission on אחראים, סטטוס, עדיפות and
תאריך יעד (see test_builtin_column_permissions.py). A permission nobody can set
is not a feature, so the menu of those four headers — builtinColMenu — has to
offer it, under exactly the gate the custom-column menu uses: a board admin,
inside a saved table view. Not on "item", whose name cannot be withheld. And
ColPerms, which used to look the key up among the custom columns and return
in silence when it found nothing, has to open for a built-in key and send the
change to that key's endpoint.

The harness runs the functions out of index.html under node; this file also
checks, on the source text, the one thing it cannot reach — that the header
of a built-in column still opens builtinColMenu at all.
"""
import pathlib
import re
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "builtin_column_menu_offers_permissions.mjs"
INDEX = ROOT / "frontend" / "index.html"


def test_the_built_in_column_menu_offers_column_permissions_to_a_board_admin_in_a_view():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr


def test_a_built_in_header_still_opens_its_own_menu():
    src = INDEX.read_text(encoding="utf-8")
    assert re.search(r"onclick=\"builtinColMenu\(event,'\$\{c\.key\}'\)\"", src), \
        "the built-in header no longer opens builtinColMenu"
