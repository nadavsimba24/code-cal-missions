"""ערך ברירת מחדל לשאלה בטופס — the answer a question opens with.

A question may carry a default in its settings: the page opens with it
already in the control, and the respondent may change it or clear it. What
is pinned here:

- the default is stored on the question and reaches the PUBLIC page, which is
  the only place it does anything — a default the editor kept to itself would
  be a setting with no effect;
- its shape is closed: a line of text, a tick, or a list of words, each with
  a cap — settings are read by the renderer on a stranger's page, so a key
  nothing validates is a key somebody can put anything in;
- an empty default is no default, rather than a stored "";
- a default is not an answer: a submission that leaves the question blank is
  blank, and nothing server-side fills it in behind the respondent's back.

The renderer's half — that the default is put INTO each kind of control — is
tests/frontend/form_default_value.mjs, driven at the bottom.
"""
import shutil
import subprocess
from pathlib import Path

import pytest

AS = lambda uid: {"X-CityOS-User": str(uid)}
ANON = {"X-CityOS-User": ""}


def _board(client, admin_id, name):
    return client.post("/api/boards",
                       json={"name": name, "user_id": admin_id}).json()["id"]


def _add_col(client, bid, admin_id, title, ctype, options=None):
    cols = [dict(c) for c in client.get(f"/api/boards/{bid}").json()["columns"]]
    col = {"type": ctype, "title": title}
    if options is not None:
        col["options"] = options
    cols.append(col)
    assert client.patch(f"/api/boards/{bid}",
                        json={"actor_id": admin_id, "columns": cols}).status_code == 200
    return [c["id"] for c in client.get(f"/api/boards/{bid}").json()["columns"]
            if c["title"] == title][0]


def _form(client, bid, admin_id):
    return client.post(f"/api/boards/{bid}/forms", json={}, headers=AS(admin_id)).json()


def _ask(client, fid, admin_id, key, settings):
    return client.post(f"/api/forms/{fid}/components",
                       json={"kind": "question", "field_key": key, "label": key,
                             "settings": settings}, headers=AS(admin_id))


def _publish(client, fid, admin_id):
    client.patch(f"/api/forms/{fid}", json={"access": "PUBLIC_LINK"}, headers=AS(admin_id))
    client.patch(f"/api/forms/{fid}", json={"status": "PUBLISHED"}, headers=AS(admin_id))
    return client.get(f"/api/forms/{fid}", headers=AS(admin_id)).json()["public_token"]


def test_a_default_reaches_the_page_a_stranger_opens(client, admin_id):
    bid = _board(client, admin_id, "ברירת מחדל ציבורית")
    city = _add_col(client, bid, admin_id, "עיר", "text")
    ok = _add_col(client, bid, admin_id, "אישור", "checkbox")
    tags = _add_col(client, bid, admin_id, "תגיות", "dropdown", ["א", "ב", "ג"])
    when = _add_col(client, bid, admin_id, "מועד", "date")
    f = _form(client, bid, admin_id)
    for key, default in ((city, "חיפה"), (ok, True), (tags, ["א", "ג"]), (when, "today")):
        r = _ask(client, f["id"], admin_id, key, {"default": default})
        assert r.status_code == 200, r.text
        assert r.json()["settings"]["default"] == default
    tok = _publish(client, f["id"], admin_id)
    pub = client.get(f"/api/public/forms/{tok}", headers=ANON).json()
    got = {c["field_key"] if "field_key" in c else c["label"]: (c.get("settings") or {}).get("default")
           for c in pub["components"] if c["kind"] == "question"}
    assert sorted(got.values(), key=str) == sorted(["חיפה", True, ["א", "ג"], "today"], key=str)


def test_a_default_can_be_changed_and_taken_away(client, admin_id):
    bid = _board(client, admin_id, "שינוי ברירת מחדל")
    city = _add_col(client, bid, admin_id, "עיר", "text")
    f = _form(client, bid, admin_id)
    q = _ask(client, f["id"], admin_id, city, {"default": "חיפה"}).json()
    r = client.patch(f"/api/forms/{f['id']}/components/{q['id']}",
                     json={"settings": {"default": "עכו"}}, headers=AS(admin_id))
    assert r.status_code == 200 and r.json()["settings"]["default"] == "עכו"
    # empty is no default — the key goes, it is not kept as ""
    for empty in ("", "   ", [], None):
        r = client.patch(f"/api/forms/{f['id']}/components/{q['id']}",
                         json={"settings": {"default": empty}}, headers=AS(admin_id))
        assert r.status_code == 200, (empty, r.text)
        assert "default" not in r.json()["settings"], empty


def test_a_default_has_a_closed_shape(client, admin_id):
    bid = _board(client, admin_id, "צורת ברירת מחדל")
    city = _add_col(client, bid, admin_id, "עיר", "text")
    f = _form(client, bid, admin_id)
    for bad, why in (({"a": 1}, "an object"),
                     ("x" * 2001, "a text past the cap"),
                     ([str(i) for i in range(101)], "a list past the cap")):
        r = _ask(client, f["id"], admin_id, city, {"default": bad})
        assert r.status_code == 400, why
    # a number is a line of text like any other
    r = _ask(client, f["id"], admin_id, city, {"default": 42})
    assert r.status_code == 200 and r.json()["settings"]["default"] == "42"


def test_a_default_is_not_an_answer(client, admin_id):
    """The page puts the default into the control; what is sent is whatever
    stands there. A respondent who cleared it sent nothing, and the item says
    nothing — the server does not put the default back."""
    bid = _board(client, admin_id, "ברירת מחדל אינה תשובה")
    city = _add_col(client, bid, admin_id, "עיר", "text")
    f = _form(client, bid, admin_id)
    _ask(client, f["id"], admin_id, "title", {})
    q = _ask(client, f["id"], admin_id, city, {"default": "חיפה"}).json()
    tok = _publish(client, f["id"], admin_id)
    pub = client.get(f"/api/public/forms/{tok}", headers=ANON).json()
    title_q = [c for c in pub["components"] if c["kind"] == "question" and c["id"] != q["id"]][0]
    r = client.post(f"/api/public/forms/{tok}/submit", headers=ANON,
                    json={"answers": {str(title_q["id"]): "פנייה בלי עיר"}})
    assert r.status_code == 200, r.text
    task = [t for t in client.get(f"/api/boards/{bid}").json()["tasks"]
            if t["title"] == "פנייה בלי עיר"][0]
    assert not (task.get("custom_fields") or {}).get(city)


def test_the_renderer_opens_each_control_holding_its_default():
    """Driven harness: tests/frontend/form_default_value.mjs."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    h = Path(__file__).resolve().parent / "frontend" / "form_default_value.mjs"
    r = subprocess.run([node, str(h)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
