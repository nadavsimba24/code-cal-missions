"""An action on several ticked items shows that it is working until it is done.

Deleting, copying or moving many ticked items is one request per item, and
the selection bar sat unchanged through all of them — no sign the press was
heard, a second press started it again, and clicks on the board landed on rows
about to go. The import's cover (busyCover) now goes over the page for the
length of the work and counts the items off.

Driven in tests/frontend/bulk_actions_show_a_loader.mjs: the cover is painted
before the first request, counts one-at-a-time work, and comes down even when
a request fails or the redraw throws; an edit across ticked rows covers the
page only once it is slow.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_every_action_on_ticked_items_shows_a_loader_until_it_is_done():
    """Verified to fail: drop the try/finally from bulkDelete and the
    'redraw that throws' case goes red."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    h = ROOT / "tests" / "frontend" / "bulk_actions_show_a_loader.mjs"
    r = subprocess.run([node, str(h)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
