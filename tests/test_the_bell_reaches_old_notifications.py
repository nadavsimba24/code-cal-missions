"""הפעמון מגיע לכל ההתראות, גם לישנות — בגלילה.

The bell used to answer with the thirty newest notifications and nothing more:
the panel scrolled to the end of them and stopped, so anything older than a
busy afternoon could not be reached at all ("גוללים קצת וזה רק מה שרואים").

/api/notifications is paged now. `before` is the id of the last row the panel
already shows; the next page is what follows it, newest first, and `has_more`
says whether to ask again. What is pinned here:

  * paging walks the whole history once — every row, none twice, in order;
  * rows written in the same instant are ordered by id, so a page boundary
    that falls inside such a run neither skips nor repeats one (the bell gets
    bursts like that: an automation notifying several things at once);
  * a notification that arrives while somebody is scrolling does not shift the
    pages they have yet to reach — the cursor is a row, not an offset;
  * the unread count is about the whole bell, the same on every page;
  * `before` must be one of THEIR notifications: someone else's id answers 404
    exactly as an id that does not exist, and pages nothing.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

import main as cityos_main
from models import Notification


def _seed(uid, n, *, base=None, same_instant_every=5, tag="דף"):
    """n notifications for uid, oldest first, with runs of identical
    created_at so ties are exercised. Returns their ids, newest first."""
    # in the future, so the seeded rows are the newest whatever else the
    # test user was sent by earlier tests
    base = base or datetime(2030, 1, 1, tzinfo=timezone.utc)
    with Session(cityos_main.engine) as db:
        rows = []
        for i in range(n):
            at = base + timedelta(minutes=i // same_instant_every)
            rows.append(Notification(user_id=uid, type="test_paging",
                                     title=f"{tag} {i}", body="", is_read=(i % 3 != 0),
                                     created_at=at))
        db.add_all(rows)
        db.commit()
        return [r.id for r in sorted(rows, key=lambda r: (r.created_at, r.id), reverse=True)]


def _clear(uid):
    with Session(cityos_main.engine) as db:
        db.query(Notification).filter(Notification.user_id == uid,
                                      Notification.type == "test_paging").delete()
        db.commit()


def _page(client, uid, before=None, limit=30):
    url = f"/api/notifications?user_id={uid}&limit={limit}"
    if before is not None:
        url += f"&before={before}"
    r = client.get(url)
    assert r.status_code == 200, r.text
    return r.json()


def _walk(client, uid, limit, want):
    """Pages until every seeded row has gone by, or the bell says there is
    nothing more. The test user has the rest of the suite's notifications
    under the seeded ones (which are dated in the future, so they come
    first), so walking to the very end would measure the suite, not this."""
    seen, pages, before = [], 0, None
    while True:
        d = _page(client, uid, before, limit)
        rows = [n for n in d["notifications"] if n["type"] == "test_paging"]
        seen += [n["id"] for n in rows]
        pages += 1
        if not d["has_more"] or set(want) <= set(seen):
            return seen, pages
        before = d["notifications"][-1]["id"]
        assert pages < 50, "paging never ended"


def test_paging_reaches_every_notification_once_and_in_order(client, guinea_id):
    _clear(guinea_id)
    try:
        want = _seed(guinea_id, 75)
        # 7 per page puts boundaries inside runs of five identical timestamps
        got, pages = _walk(client, guinea_id, 7, want)
        mine = [i for i in got if i in set(want)]
        assert len(mine) == len(set(mine)), "a notification was shown twice"
        assert mine == want, "a notification was skipped, or the order broke"
        assert pages >= 11
    finally:
        _clear(guinea_id)


def test_the_first_page_says_there_is_more(client, guinea_id):
    _clear(guinea_id)
    try:
        _seed(guinea_id, 45)
        d = _page(client, guinea_id)
        assert len(d["notifications"]) == 30
        assert d["has_more"] is True
    finally:
        _clear(guinea_id)


def test_a_notification_that_arrives_while_scrolling_shifts_nothing(client, guinea_id):
    _clear(guinea_id)
    try:
        want = _seed(guinea_id, 40)
        first = _page(client, guinea_id, limit=10)
        last = first["notifications"][-1]["id"]
        # something new lands at the top while the panel is open
        _seed(guinea_id, 3, base=datetime(2031, 1, 1, tzinfo=timezone.utc), tag="חדש")
        second = _page(client, guinea_id, before=last, limit=10)
        ids = [n["id"] for n in second["notifications"]]
        assert ids == want[10:20], "the next page moved under a new arrival"
    finally:
        _clear(guinea_id)


def test_the_unread_count_is_the_whole_bell_on_every_page(client, guinea_id):
    _clear(guinea_id)
    try:
        _seed(guinea_id, 40)
        a = _page(client, guinea_id, limit=10)
        b = _page(client, guinea_id, before=a["notifications"][-1]["id"], limit=10)
        assert a["unread_count"] == b["unread_count"]
        assert a["unread_count"] >= 14   # every third of the forty is unread
    finally:
        _clear(guinea_id)


def test_someone_elses_notification_is_not_a_cursor(client, guinea_id, member_id):
    _clear(guinea_id)
    _clear(member_id)
    try:
        theirs = _seed(member_id, 3)
        _seed(guinea_id, 3)
        r = client.get(f"/api/notifications?user_id={guinea_id}&before={theirs[0]}")
        assert r.status_code == 404, r.text
        r = client.get(f"/api/notifications?user_id={guinea_id}&before=999999999")
        assert r.status_code == 404, r.text
    finally:
        _clear(guinea_id)
        _clear(member_id)


def test_the_bell_scrolls_on_to_older_pages():
    """The screen's half, read from the source: the panel asks for the page
    after its last row when the list is scrolled near the end, and offers a
    button for a keyboard, which does not scroll a list it is not inside."""
    from pathlib import Path
    html = (Path(__file__).resolve().parent.parent / "frontend" / "index.html").read_text()
    start = html.index("const Notif={")
    src = html[start:html.index("\n};", start)]
    assert "onscroll=\"Notif.onScroll(this)\"" in src
    assert "&before='+last" in src
    assert "Notif.loadMore(event)" in src and "הצג התראות קודמות" in src


def test_a_refresh_keeps_scrolled_pages_only_when_it_reaches_them():
    """Driven harness: tests/frontend/bell_keeps_older_pages_only_when_reached.mjs."""
    import shutil
    import subprocess
    from pathlib import Path
    import pytest
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    harness = Path(__file__).resolve().parent / "frontend" / "bell_keeps_older_pages_only_when_reached.mjs"
    r = subprocess.run([node, str(harness)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
