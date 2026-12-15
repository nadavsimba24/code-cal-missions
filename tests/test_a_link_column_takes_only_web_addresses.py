"""A link column takes a web address, and nothing that is not one.

The "קישור" column is the one cell whose value the browser turns into an
href, so its editor is a security boundary: only http(s) with a host, no
whitespace, at most 2048 characters, and a bare "example.com" (or
"localhost:3000") read as https. javascript:, data:, file: and the rest are
refused with "יש להזין כתובת קישור תקינה" — never turned into the user part
of an https address — and a display text over 255 characters is refused
before anything is sent. linkSafeHref, which decides what a stored value may
become as an href, prefixes nothing. Pins AC-02, AC-03, AC-06 and AC-16;
runs the real linkNormalize, linkSafeHref and LinkCell.commit under node.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "a_link_column_takes_only_web_addresses.mjs"


def test_a_link_column_accepts_web_addresses_and_refuses_everything_else():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
