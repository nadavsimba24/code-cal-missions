"""ציר זמן — תאריך ההתחלה משמאל, ומועד הסיום לא יכול להיות לפני ההתחלה.

Two rules, one per side. In the browser (tests/frontend/timeline_runs_forwards.mjs)
the cell reads as a period, start on the left, and the picker refuses an end
before the start instead of quietly swapping the two dates somebody typed. On
the server a backwards range is refused with a 400, because a script, an
older tab or a paste can still send one, and a range that ends before it
starts sorts, draws and counts its days as nonsense everywhere it is read.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "timeline_runs_forwards.mjs"


def test_the_cell_and_the_picker_run_forwards():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr


def _board_with_timeline(client, admin_id):
    bid = client.post("/api/boards", json={"name": "לוח ציר זמן",
                                           "user_id": admin_id}).json()["id"]
    cols = [c for c in client.get(f"/api/boards/{bid}?user_id={admin_id}").json()["columns"]
            if str(c.get("id", "")).startswith("col_")]
    cols.append({"id": "col_tline", "type": "timeline", "title": "תקופה"})
    r = client.patch(f"/api/boards/{bid}?actor_id={admin_id}", json={"columns": cols})
    assert r.status_code == 200, r.text
    tid = client.post("/api/tasks", json={"board_id": bid, "title": "פריט",
                                          "user_id": admin_id}).json()["id"]
    return bid, tid


def test_the_server_refuses_an_end_before_the_start(client, admin_id):
    _bid, tid = _board_with_timeline(client, admin_id)
    r = client.patch(f"/api/tasks/{tid}", json={
        "custom_fields": {"col_tline": {"from": "2026-03-20", "to": "2026-03-05"}},
        "user_id": admin_id})
    assert r.status_code == 400, r.text
    assert "מועד הסיום" in r.text


def test_a_forward_range_and_a_single_day_are_taken(client, admin_id):
    _bid, tid = _board_with_timeline(client, admin_id)
    for val in ({"from": "2026-03-05", "to": "2026-03-20"},
                {"from": "2026-03-05", "to": "2026-03-05"}):
        r = client.patch(f"/api/tasks/{tid}", json={"custom_fields": {"col_tline": val},
                                                    "user_id": admin_id})
        assert r.status_code == 200, r.text
    r = client.patch(f"/api/tasks/{tid}", json={"custom_fields": {"col_tline": None},
                                                "user_id": admin_id})
    assert r.status_code == 200, r.text
