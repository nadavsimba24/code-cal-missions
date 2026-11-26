"""נושא המייל — the subject line of a notice that goes out by mail.

A notice that leaves by mail used to arrive under one fixed subject:
"<rule name> — בלוח "<board>" במערכת MISSIONS". Forty reminders from one
rule were forty identical lines in an inbox, and the one about «עיריית חדרה»
could not be told from the rest without opening each. So the notice carries an
optional subject of its own, with the item's values inside it exactly as the
wording has — "תזכורת: {{item.name}}" — resolved against THIS item on every
firing.

What is pinned here:

* a written subject is what the mail goes out under, values resolved;
* no subject, or one whose values are all empty, is the subject this system
  has always sent — every rule written before now holds no subject;
* the subject is one line. A newline in a subject header is a header
  injection, and a long-text cell can carry newlines into it, so the subject
  is flattened at the save AND again after the values resolve;
* a token nobody can answer is refused at the save, as in the wording;
* the subject is mail-only: in the bell the rule's own name stays the heading.
"""
import pathlib

from sqlalchemy.orm import Session

import automations as recipes
import main as cityos_main
from models import Notification

ROOT = pathlib.Path(__file__).resolve().parent.parent
INDEX = ROOT / "frontend" / "index.html"


def _board(client, admin_id, member_id, name):
    bid = client.post("/api/boards",
                      json={"name": name, "user_id": admin_id}).json()["id"]
    assert client.post(f"/api/boards/{bid}/members",
                       json={"actor_id": admin_id, "user_id": member_id,
                             "role": "editor"}).status_code in (200, 201)
    return bid


def _col(client, bid, admin_id, title, ctype="text"):
    r = client.patch(f"/api/boards/{bid}",
                     json={"actor_id": admin_id,
                           "columns": [{"type": ctype, "title": title}]})
    assert r.status_code == 200, r.text
    return next(c["id"] for c in r.json()["columns"] if c["title"] == title)


def _rule(client, bid, admin_id, member_id, notice, recipe_id="created_notify_person",
          name="תזכורת", **extra):
    cfg = {"a_person": {"kind": "user", "value": member_id}, "a_notice": notice, **extra}
    return client.post(f"/api/boards/{bid}/automations",
                       json={"actor_id": admin_id, "recipe_id": recipe_id,
                             "config": cfg, "name": name})


def _item(client, bid, admin_id, title, cells=None):
    tid = client.post("/api/tasks", json={"board_id": bid, "title": title,
                                          "user_id": admin_id}).json()["id"]
    if cells:
        assert client.patch(f"/api/tasks/{tid}",
                            json={"user_id": admin_id,
                                  "custom_fields": cells}).status_code == 200
    return tid


class _Mails:
    """Whatever the engine queued for sending, without a thread in the way."""

    def __enter__(self):
        self.sent = []
        self._real = cityos_main._mail_when_committed
        cityos_main._mail_when_committed = \
            lambda db, msgs: self.sent.extend([m for m in (msgs or []) if m])
        return self

    def __exit__(self, *a):
        cityos_main._mail_when_committed = self._real
        return False


def test_the_mail_goes_out_under_the_subject_the_rule_wrote(client, admin_id, member_id):
    bid = _board(client, admin_id, member_id, "לוח נושא")
    r = _rule(client, bid, admin_id, member_id,
              {"text": "תזכורת ל{{item.name}}", "mail": True,
               "subject": "תזכורת: {{item.name}}"})
    assert r.status_code == 200, r.text
    assert r.json()["config"]["a_notice"]["subject"] == "תזכורת: {{item.name}}", \
        "the stored subject is anything but the code she wrote"
    with _Mails() as m:
        _item(client, bid, admin_id, "עיריית חדרה")
    assert len(m.sent) == 1, m.sent
    assert m.sent[0][1] == "תזכורת: עיריית חדרה", m.sent[0][1]


def test_a_column_value_lands_in_the_subject(client, admin_id, member_id):
    bid = _board(client, admin_id, member_id, "לוח נושא עמודה")
    cid = _col(client, bid, admin_id, "שם הנוהל")
    r = _rule(client, bid, admin_id, member_id,
              {"text": "גוף", "mail": True,
               "subject": "{{item.name}} — {{field.%s}}" % cid},
              recipe_id="status_notify_person", t_status="done")
    assert r.status_code == 200, r.text
    tid = _item(client, bid, admin_id, "עיריית חיפה", {cid: "נוהל 7"})
    with _Mails() as m:
        assert client.patch(f"/api/tasks/{tid}",
                            json={"user_id": admin_id,
                                  "status": "done"}).status_code == 200
    assert [s for _, s, _ in m.sent] == ["עיריית חיפה — נוהל 7"], m.sent


def test_no_subject_is_the_subject_it_always_sent(client, admin_id, member_id):
    bid = _board(client, admin_id, member_id, "לוח בלי נושא")
    r = _rule(client, bid, admin_id, member_id, {"text": "גוף", "mail": True})
    assert r.status_code == 200, r.text
    assert "subject" not in r.json()["config"]["a_notice"], r.json()["config"]
    with _Mails() as m:
        _item(client, bid, admin_id, "פריט")
    assert m.sent[0][1] == 'תזכורת — בלוח "לוח בלי נושא" במערכת MISSIONS', m.sent[0][1]


def test_a_subject_whose_values_are_all_empty_falls_back(client, admin_id, member_id):
    """A mail with an empty subject is worse than the default one."""
    bid = _board(client, admin_id, member_id, "לוח נושא ריק")
    cid = _col(client, bid, admin_id, "הערות")
    _rule(client, bid, admin_id, member_id,
          {"text": "גוף", "mail": True, "subject": "{{field.%s}}" % cid})
    with _Mails() as m:
        _item(client, bid, admin_id, "פריט")
    assert m.sent[0][1] == 'תזכורת — בלוח "לוח נושא ריק" במערכת MISSIONS', m.sent[0][1]


def test_a_newline_typed_into_the_subject_is_flattened_at_the_save(
        client, admin_id, member_id):
    bid = _board(client, admin_id, member_id, "לוח שורה")
    r = _rule(client, bid, admin_id, member_id,
              {"text": "גוף", "mail": True, "subject": "שורה\r\nBcc: x@example.com"})
    assert r.status_code == 200, r.text
    assert r.json()["config"]["a_notice"]["subject"] == "שורה Bcc: x@example.com"


def test_a_newline_inside_an_items_value_never_reaches_the_header(
        client, admin_id, member_id):
    """The rule's subject is one line; the cell it reads need not be."""
    bid = _board(client, admin_id, member_id, "לוח הזרקה")
    cid = _col(client, bid, admin_id, "הערות")
    _rule(client, bid, admin_id, member_id,
          {"text": "גוף", "mail": True, "subject": "על: {{field.%s}}" % cid},
          recipe_id="status_notify_person", t_status="done")
    tid = _item(client, bid, admin_id, "פריט",
                {cid: "שורה אחת\r\nBcc: evil@example.com\nשורה"})
    with _Mails() as m:
        client.patch(f"/api/tasks/{tid}", json={"user_id": admin_id, "status": "done"})
    subject = m.sent[0][1]
    assert "\n" not in subject and "\r" not in subject, repr(subject)
    assert subject == "על: שורה אחת Bcc: evil@example.com שורה", subject


def test_the_subject_is_capped(client, admin_id, member_id):
    bid = _board(client, admin_id, member_id, "לוח ארוך")
    r = _rule(client, bid, admin_id, member_id,
              {"text": "גוף", "mail": True, "subject": "א" * 500})
    assert r.status_code == 200, r.text
    assert len(r.json()["config"]["a_notice"]["subject"]) == recipes.NOTICE_SUBJECT_MAX


def test_a_token_nobody_can_answer_in_the_subject_is_refused(client, admin_id, member_id):
    bid = _board(client, admin_id, member_id, "לוח סימנייה בנושא")
    r = _rule(client, bid, admin_id, member_id,
              {"text": "גוף", "mail": True, "subject": "שלום {{pulse.name}}"})
    assert r.status_code == 400, r.text
    assert "pulse.name" in r.json()["detail"], r.json()


def test_the_bell_keeps_the_rules_name_as_its_heading(client, admin_id, member_id):
    """The subject is the mail's. In the bell the rule's name is how a person
    tells which rule spoke."""
    bid = _board(client, admin_id, member_id, "לוח פעמון")
    _rule(client, bid, admin_id, member_id,
          {"text": "גוף", "mail": True, "subject": "נושא {{item.name}}"},
          name="כלל המעקב")
    with _Mails():
        _item(client, bid, admin_id, "פריט")
    with Session(cityos_main.engine) as db:
        n = (db.query(Notification)
               .filter(Notification.user_id == member_id,
                       Notification.type == "automation")
               .order_by(Notification.id.desc()).first())
    assert n.title == "כלל המעקב", n.title


def test_the_editor_offers_a_subject_beside_the_mail_switch():
    src = INDEX.read_text(encoding="utf-8")
    fn = src[src.index("  pickNotice(key,into){"):]
    fn = fn[:fn.index("\n  },")]
    assert 'id="au-notice-subject"' in fn, fn
    assert "this.tokenMenuHTML('au-notice-subject')" in fn, fn
    # hidden until the mail is on — a subject for a mail that is not sent is
    # a field filled in for nothing
    assert "${mail?'':'hidden'}" in fn, fn
    save = src[src.index("  saveNotice(){"):]
    save = save[:save.index("\n  },")]
    assert "unknownTokens(subject)" in save, save
    assert "v.subject=subject" in save, save
