"""מועדפים בסרגל הצד — the browser half of personal favorites.

The behaviour is pinned by tests/frontend/favorites_sidebar.mjs, which lifts
the `Favorites` object out of frontend/index.html and runs it against stubs:
names render inert, a failed load is an error with a retry and never the empty
state, search and the kind chips are a view that sends nothing and gives back
the folders she had collapsed, the layout PUT body is the shape the server
takes, a refused change rolls back with „השינוי לא נשמר. אפשר לנסות שוב”,
removal offers an undo that re-POSTs folder_id + position, the star tells its
state to a screen reader, the context line appears only between namesakes, and
the drag is built with forceFallback and never while filtering.

What the harness cannot reach — that the section exists in the sidebar and the
stars are actually wired into the board header and the dashboard header — is
asserted here against the source text.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "favorites_sidebar.mjs"
HTML = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")


def test_the_favorites_sidebar_behaves():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr


def test_the_sidebar_holds_a_labelled_favorites_section():
    assert '<section id="fav-section"' in HTML
    assert 'aria-label="מועדפים"' in HTML


def test_the_list_is_loaded_and_follows_the_sidebar():
    assert "Favorites.load()" in HTML
    assert "Favorites.onSidebar()" in HTML


def test_a_board_and_a_standalone_dashboard_each_offer_a_star():
    assert "Favorites.starHTML('board'" in HTML
    assert "Favorites.starHTML('dashboard'" in HTML


def test_the_sidebar_board_menu_offers_add_or_remove():
    assert "Favorites.menuItemHTML('board'" in HTML
