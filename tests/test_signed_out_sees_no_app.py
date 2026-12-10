"""Somebody signed out sees nothing of the app before the sign-in page.

A user opening a link while signed out saw the sidebar and the board frame for
a second, and then Entra's sign-in replaced them. The shell was being revealed
by the font gate before boot() had asked who is there. The page now stays
hidden until identity is settled, and a 401 on the way to sign-in never
reveals it. The browser half is tests/frontend/signed_out_sees_no_app.mjs.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_the_app_stays_hidden_until_identity_is_settled():
    """Driven harness: tests/frontend/signed_out_sees_no_app.mjs."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    h = ROOT / "tests" / "frontend" / "signed_out_sees_no_app.mjs"
    r = subprocess.run([node, str(h)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
