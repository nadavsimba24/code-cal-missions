"""«הורד הכל» — every file on an item, in one zip: GET /api/tasks/{id}/files/zip.

An item collects files in two places — the attachments on its updates (the
chat) and every files column on its board — and somebody who needs all of
them used to click them out one at a time. The zip is the same bytes the
single-file route serves, so it has to answer exactly the questions that route
answers, and not one fewer:

  * who may see the item — an outsider to the board is refused (403), and an
    item that does not exist is 404, never a 500;
  * who may take files out at all — the `download_files` capability, off for
    an אורח. "הורדה מרוכזת" is the same act as one download; a guest who may
    not save one attachment may not save forty of them in an archive;
  * which columns the reader may see — a files column hidden from somebody by
    a column permission does not travel to them inside a zip either.

And what goes in:

  * the chat attachments and every files column, or — with `?col=` — that one
    column only; a `col` that is not a files column on the board is 400;
  * no `dead` entry (an imported file that never arrived) and no external
    link — the server does not go and fetch the internet into an archive;
  * two files called "a.pdf" are "a.pdf" and "a (2).pdf", because a zip with
    two entries of one name loses one of them when it is unpacked — and
    "A.PDF" collides with them too, because on macOS and Windows it is the
    same name; the same upload attached twice (on an update and in a
    column) is one file, not two copies;
  * an item whose title cleans to nothing is still a named archive,
    "item_files.zip";
  * nothing left after all of that is 404, not an empty archive.

Every board here is built through the API and deleted in a `finally` (or in
the module fixture's teardown), and the one user whose role is changed to
אורח is changed back, so the file can run again and again on the same DB.
"""
import io
import urllib.parse
import zipfile

import pytest

from conftest import ADMIN_ID, GUINEA_ID, PRIMARY_ENV_ID, _ensure_user


def H(uid):
    return {"X-CityOS-User": str(uid)}


def _board(client, name):
    bid = client.post("/api/boards", json={"name": name}, headers=H(ADMIN_ID)).json()["id"]
    gid = client.get(f"/api/boards/{bid}", headers=H(ADMIN_ID)).json()["groups"][0]["id"]
    return bid, gid


def _add_columns(client, bid, specs):
    """Add custom columns. The PATCH is a full replacement of the column list,
    so what is already there is sent back with the new ones."""
    cur = client.get(f"/api/boards/{bid}", headers=H(ADMIN_ID)).json().get("columns") or []
    r = client.patch(f"/api/boards/{bid}",
                     json={"columns": list(cur) + [{"type": t, "title": n} for n, t in specs]},
                     headers=H(ADMIN_ID))
    assert r.status_code == 200, r.text
    cols = r.json()["columns"]
    assert len(cols) == len(cur) + len(specs), "a column was lost"
    by_title = {c["title"]: c["id"] for c in cols}
    return [by_title[n] for n, _t in specs]


def _invite(client, bid, uid, role):
    r = client.post(f"/api/boards/{bid}/members", json={"user_id": uid, "role": role},
                    headers=H(ADMIN_ID))
    assert r.status_code == 200, r.text


def _item(client, bid, gid, title):
    r = client.post("/api/tasks", json={"board_id": bid, "group_id": gid, "title": title},
                    headers=H(ADMIN_ID))
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _upload(client, name, body, ctype="application/octet-stream"):
    r = client.post("/api/upload", files={"file": (name, io.BytesIO(body), ctype)},
                    headers=H(ADMIN_ID))
    assert r.status_code == 200, r.text
    return r.json()


def _set_cells(client, tid, cells):
    r = client.patch(f"/api/tasks/{tid}", json={"custom_fields": cells}, headers=H(ADMIN_ID))
    assert r.status_code == 200, r.text


def _comment(client, tid, attachments):
    r = client.post(f"/api/tasks/{tid}/comments",
                    json={"content": "מצורף", "attachments": attachments}, headers=H(ADMIN_ID))
    assert r.status_code == 200, r.text


def _zip(client, tid, uid=ADMIN_ID, col=None):
    url = f"/api/tasks/{tid}/files/zip"
    if col is not None:
        url += "?col=" + urllib.parse.quote(str(col))
    return client.get(url, headers=H(uid))


def _open(r):
    assert r.status_code == 200, r.text
    return zipfile.ZipFile(io.BytesIO(r.content))


A_CHAT = b"%PDF- the a.pdf that came in on an update"
A_CELL = b"%PDF- the a.pdf that was put in the documents column"
PLAN = b"PK\x03\x04 a word document, as far as anyone checks"
PHOTO = b"\x89PNG\r\n\x1a\n a photo"
LOST = b"bytes of a file whose cell entry is marked dead"


@pytest.fixture(scope="module")
def world(client):
    """One board, one item with files in every place a file can be:

      chat     a.pdf (A_CHAT)
      מסמכים   a.pdf (A_CELL), plan.docx, an external link, a dead entry
      תמונות   photo.png  — hidden from guinea by a column permission
      הערות    a text column, which is no place for ?col= to point
    """
    bid, gid = _board(client, "לוח הורדת קבצים מרוכזת")
    try:
        docs, pics, notes = _add_columns(client, bid, [("מסמכים", "files"), ("תמונות", "files"),
                                                       ("הערות", "text")])
        tid = _item(client, bid, gid, "פריט עם קבצים")
        empty_tid = _item(client, bid, gid, "פריט בלי קבצים")
        hollow_tid = _item(client, bid, gid, "פריט עם קישור ועם קובץ מת")

        a_chat = _upload(client, "a.pdf", A_CHAT, "application/pdf")
        a_cell = _upload(client, "a.pdf", A_CELL, "application/pdf")
        plan = _upload(client, "plan.docx", PLAN,
                       "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        photo = _upload(client, "photo.png", PHOTO, "image/png")
        lost = _upload(client, "lost.pdf", LOST, "application/pdf")
        external = {"name": "ext.pdf", "url": "https://example.com/ext.pdf"}
        # A dead entry that still names a real upload: if it is left out of the
        # archive, it is because it is dead, not because there was nothing to fetch.
        dead = {"name": "lost.pdf", "url": lost["url"], "dead": True}

        _comment(client, tid, [a_chat])
        _set_cells(client, tid, {docs: [a_cell, plan, external, dead], pics: [photo]})
        _set_cells(client, hollow_tid, {docs: [external, dead]})

        _invite(client, bid, GUINEA_ID, "editor")
        r = client.post(f"/api/boards/{bid}/columns/{pics}/permissions",
                        json={"user_id": GUINEA_ID, "perm": "none"}, headers=H(ADMIN_ID))
        assert r.status_code == 200, r.text

        yield {"bid": bid, "gid": gid, "tid": tid, "empty": empty_tid, "hollow": hollow_tid,
               "docs": docs, "pics": pics, "notes": notes}
    finally:
        client.delete(f"/api/boards/{bid}", headers=H(ADMIN_ID))


# ── who may ask ────────────────────────────────────────────────────────────
def test_an_item_that_does_not_exist_is_404(client):
    assert _zip(client, 987654321).status_code == 404


def test_somebody_not_on_the_board_is_refused(client, world, member_id):
    """member_id is on board 1 and on nothing built here."""
    r = _zip(client, world["tid"], uid=member_id)
    assert r.status_code == 403, r.text
    assert not r.content.startswith(b"PK"), "an archive reached an outsider"


def test_a_guest_on_the_board_may_not_take_the_files_out_in_bulk(client, world):
    """The refusal is about the capability, not about the board: the guest is
    a full member of it, and the same request from the admin succeeds."""
    uid = _ensure_user("בודק אורח זיפ", "test.zip.guest@cityos.test")
    if PRIMARY_ENV_ID:
        client.post(f"/api/environments/{PRIMARY_ENV_ID}/members",
                    json={"user_id": uid, "role": "member"}, headers=H(ADMIN_ID))
    _invite(client, world["bid"], uid, "editor")
    r = client.patch(f"/api/users/{uid}", json={"role": "guest"}, headers=H(ADMIN_ID))
    assert r.status_code == 200, r.text
    try:
        matrix = client.get("/api/role-permissions", headers=H(ADMIN_ID)).json()["matrix"]
        assert matrix["guest"]["download_files"] is False, "precondition: a guest may download"
        r = _zip(client, world["tid"], uid=uid)
        assert r.status_code == 403, r.text
        assert not r.content.startswith(b"PK")
        # the control
        assert _zip(client, world["tid"]).status_code == 200
    finally:
        client.patch(f"/api/users/{uid}", json={"role": "member"}, headers=H(ADMIN_ID))


# ── what goes in ───────────────────────────────────────────────────────────
def test_the_archive_holds_the_chat_and_every_files_column_byte_for_byte(client, world):
    z = _open(_zip(client, world["tid"]))
    names = set(z.namelist())
    assert names == {"a.pdf", "a (2).pdf", "plan.docx", "photo.png"}, names
    assert z.read("plan.docx") == PLAN
    assert z.read("photo.png") == PHOTO
    # which of the two a.pdf files gets the plain name is the server's choice;
    # that both arrive whole, under two names, is not
    assert {z.read("a.pdf"), z.read("a (2).pdf")} == {A_CHAT, A_CELL}


def test_a_dead_entry_and_an_external_link_are_left_out(client, world):
    z = _open(_zip(client, world["tid"]))
    assert "lost.pdf" not in z.namelist()
    assert "ext.pdf" not in z.namelist()
    assert LOST not in [z.read(n) for n in z.namelist()]


def test_the_response_is_a_zip_named_after_the_item(client, world):
    r = _zip(client, world["tid"])
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].split(";")[0].strip() == "application/zip"
    cd = r.headers.get("content-disposition", "")
    assert cd.lower().startswith("attachment"), cd
    assert "filename*=UTF-8''" in cd, cd
    fname = urllib.parse.unquote(cd.split("filename*=UTF-8''", 1)[1].split(";")[0].strip())
    assert fname.endswith("_files.zip"), fname


def test_one_column_asked_for_is_that_column_alone(client, world):
    """No chat, no other column — and the duplicate name that came from the
    chat is not there to be deduplicated against."""
    z = _open(_zip(client, world["tid"], col=world["docs"]))
    assert set(z.namelist()) == {"a.pdf", "plan.docx"}, z.namelist()
    assert z.read("a.pdf") == A_CELL
    assert z.read("plan.docx") == PLAN

    z = _open(_zip(client, world["tid"], col=world["pics"]))
    assert z.namelist() == ["photo.png"]
    assert z.read("photo.png") == PHOTO


def test_a_col_that_is_not_a_files_column_is_a_bad_argument(client, world):
    assert _zip(client, world["tid"], col=world["notes"]).status_code == 400
    assert _zip(client, world["tid"], col="no_such_column").status_code == 400


def test_a_column_hidden_from_the_reader_does_not_travel_in_the_zip(client, world, guinea_id):
    z = _open(_zip(client, world["tid"], uid=guinea_id))
    names = set(z.namelist())
    assert "photo.png" not in names, names
    assert PHOTO not in [z.read(n) for n in names]
    # everything they may see still comes
    assert names == {"a.pdf", "a (2).pdf", "plan.docx"}, names


def test_asking_for_the_hidden_column_by_name_gives_nothing_of_it(client, world, guinea_id):
    """The column exists and is a files column, so it is not a bad argument;
    to this reader it simply holds nothing they may have — 404, as for any
    request that leaves nothing to pack, and never the photo."""
    r = _zip(client, world["tid"], uid=guinea_id, col=world["pics"])
    assert r.status_code == 404, r.status_code
    assert PHOTO not in r.content


def test_an_item_with_no_files_is_404(client, world):
    assert _zip(client, world["empty"]).status_code == 404


def test_an_item_with_only_a_link_and_a_dead_file_is_404_not_an_empty_archive(client, world):
    assert _zip(client, world["hollow"]).status_code == 404
    assert _zip(client, world["hollow"], col=world["docs"]).status_code == 404


def test_names_collide_without_regard_to_case_and_one_upload_goes_in_once(client):
    """A.PDF lands beside a.pdf on a Mac as the same file, so it is numbered
    like any other collision. And an upload that sits both on an update and
    in a column is one file: packing it twice would be a duplicate the dedup
    then dresses up as "(2)"."""
    bid, gid = _board(client, "לוח שמות כפולים")
    try:
        (docs,) = _add_columns(client, bid, [("מסמכים", "files")])
        tid = _item(client, bid, gid, "שלושה בשם אחד")
        one = _upload(client, "a.pdf", b"one", "application/pdf")
        two = _upload(client, "a.pdf", b"two", "application/pdf")
        three = _upload(client, "A.PDF", b"three", "application/pdf")
        twice = _upload(client, "shared.txt", b"shared bytes", "text/plain")
        _comment(client, tid, [twice])
        _set_cells(client, tid, {docs: [one, two, three, twice]})

        z = _open(_zip(client, tid))
        names = z.namelist()
        assert sorted(names) == sorted(["a.pdf", "a (2).pdf", "A (3).PDF", "shared.txt"]), names
        assert len({n.lower() for n in names}) == len(names), "two members one name on a Mac"
        assert {z.read("a.pdf"), z.read("a (2).pdf"), z.read("A (3).PDF")} == {b"one", b"two", b"three"}
        assert z.read("shared.txt") == b"shared bytes"
    finally:
        client.delete(f"/api/boards/{bid}", headers=H(ADMIN_ID))


def test_a_title_that_cleans_to_nothing_still_names_the_archive(client):
    bid, gid = _board(client, "לוח שם ריק")
    try:
        tid = _item(client, bid, gid, "...")
        _comment(client, tid, [_upload(client, "x.txt", b"x", "text/plain")])
        r = _zip(client, tid)
        assert r.status_code == 200, r.text
        cd = r.headers.get("content-disposition", "")
        assert cd.endswith("filename*=UTF-8''item_files.zip"), cd
    finally:
        client.delete(f"/api/boards/{bid}", headers=H(ADMIN_ID))
