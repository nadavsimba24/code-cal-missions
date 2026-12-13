"""כל סוג עמודה שהלוח יכול להחזיק יוצא לאקסל עם הערך שלו.

The Excel export is built in the browser: exportCell turns each cell into the
value the sheet gets, one `case` per column type, and anything without a case
falls through to ''. A phone column and a long-text column had none, so every
phone number on board 342 reached Excel as an empty cell while the board showed
it plainly.

Pinned here:
  * phone and long text carry their value, as text;
  * a phone stays TEXT — 050… keeps its leading zero and +972 its plus, which
    a number would lose (the server writes a string as a string, see
    test_board_export_xlsx);
  * every type a board's columns may be (the backend's own allow-list) has a
    case in exportCell, so the next type added is not silently exported empty.
"""
import json
import pathlib
import re
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
MAIN = (ROOT / "backend" / "main.py").read_text(encoding="utf-8")


def _export_cell():
    i = SRC.index("function exportCell(c,t){")
    depth = 0
    for p in range(SRC.index("{", i), len(SRC)):
        if SRC[p] == "{":
            depth += 1
        elif SRC[p] == "}":
            depth -= 1
            if depth == 0:
                return SRC[i:p + 1]
    raise AssertionError("exportCell")


def _run(col_type, value):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    script = _export_cell() + "\nconsole.log(JSON.stringify(exportCell(%s,%s)));" % (
        json.dumps({"kind": "custom", "col": {"id": "c1", "type": col_type}}),
        json.dumps({"custom_fields": {"c1": value}}))
    r = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_a_phone_number_reaches_the_sheet():
    assert _run("phone", "050-1234567") == "050-1234567"


def test_a_phone_number_stays_text_with_its_leading_zero_and_plus():
    assert _run("phone", "0501234567") == "0501234567"
    assert _run("phone", "+972501234567") == "+972501234567"


def test_an_empty_phone_is_an_empty_cell():
    assert _run("phone", None) == ""


def test_long_text_reaches_the_sheet():
    assert _run("long_text", "שורה ראשונה\nשורה שנייה") == "שורה ראשונה\nשורה שנייה"


def test_every_column_type_a_board_may_hold_has_an_export_case():
    m = re.search(r'allowed = \{("timeline"[^}]*)\}', MAIN)
    assert m, "the column allow-list moved"
    types = set(re.findall(r'"([a-z_]+)"', m.group(1)))
    assert "phone" in types and "long_text" in types
    body = _export_cell()
    missing = sorted(t for t in types if f"case '{t}'" not in body)
    assert not missing, f"exported empty, with no case in exportCell: {missing}"
