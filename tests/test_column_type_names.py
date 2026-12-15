"""Column types are named, and no two of them share a name.

"חשבונות" was first renamed "קישור", which pushed the cross-board type to
"קישור בין לוחות". Then a web-address type (`link`) arrived and is what
"קישור" means to a person, so — as a deliberate requirement change — it took
the name and the accounts type became "חשבון מקושר" (picker, default title,
form builder, and its cell editor's heading). The expectations moved with it;
the rule did not: these read the real COLUMN_TYPES, COL_DEFAULTS and
FORM_FIELD_TYPE_HE out of index.html and check that no two types share a name
or a default title.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "column_type_names.mjs"


def test_the_column_types_are_named_and_none_of_them_collide():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
