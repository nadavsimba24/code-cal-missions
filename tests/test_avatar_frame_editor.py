"""Choosing a profile photo opens a frame editor that starts on the whole
picture — nothing is cut unless the person zooms in to cut it.

The photo used to be cropped to its largest centred square without asking.
The editor, its default, its limits and the upload being exactly what the
frame shows are pinned by tests/frontend/avatar_frame_editor.mjs.
"""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HARNESS = ROOT / "tests" / "frontend" / "avatar_frame_editor.mjs"


def test_a_profile_photo_is_framed_by_the_person_and_not_cropped_by_default():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
