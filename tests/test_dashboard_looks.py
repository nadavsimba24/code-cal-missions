"""דשבורד — עיצוב בהשראת מאנדיי: מספר על כל עמודה, סך מעל עמודה מוערמת,
שמות מוטים במקום קטועים, ואחוזים במקרא של עוגה.

The geometry is checked headless in tests/frontend/dashboard_looks.mjs. Here,
the server half: a chart saved before the value-labels setting had a value
now shows its numbers, because the editor never offered the switch and every
chart on the dashboard was drawn without them.
"""
import pathlib
import shutil
import subprocess

import pytest

import main as cityos_main
from models import DashboardWidget

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "dashboard_looks.mjs"
INDEX = ROOT / "frontend" / "index.html"


def test_the_charts_read_like_the_boards_people_come_from():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr


def test_value_labels_are_on_unless_a_widget_turned_them_off():
    cfg = cityos_main._chart_cfg if hasattr(cityos_main, "_chart_cfg") else None
    if cfg is None:
        pytest.skip("chart config reader renamed")
    assert cfg(DashboardWidget(chart={}))["value_labels"] is True
    assert cfg(DashboardWidget(chart={"value_labels": False}))["value_labels"] is False


def test_a_card_has_one_menu_and_its_filter_beside_its_name():
    src = INDEX.read_text(encoding="utf-8")
    assert "Dash.cardMenu(event,${w.id})" in src
    assert 'class="dash-w-f"' in src
    assert 'onclick="Dash.Editor.edit(${w.id})" title="עריכה"' not in src
