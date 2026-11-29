"""A web address in a text cell can be opened and copied.

monday's "link" column is imported as a text column ("label — https://…"),
and a text cell is an <input>: on board 262 the address could not be clicked,
and copying it meant selecting it exactly out of the label around it. The cell
now shows an "open" link and a "copy" button beside the input whenever its
value holds an http(s) address, and never makes an href out of anything else.
Runs the real cell builders out of index.html under node; the harness names
the failing case.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "a_link_in_a_text_cell_opens_and_copies.mjs"


def test_a_text_cell_holding_an_address_offers_to_open_and_copy_it():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
