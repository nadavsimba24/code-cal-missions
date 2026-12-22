"""The advanced filter, as a tree the server can be asked to evaluate.

The board's toolbar filters one question at a time. An advanced filter asks
several at once — "mine, overdue, and not done" — and the shape that holds
that is a tree, because "A and (B or C)" is a different question from
"(A and B) or C" and a flat list cannot tell the two apart.

    group = {"type": "group", "operator": "and" | "or", "rules": [ node, … ]}
    rule  = {"type": "rule", "field": "<id>", "operator": "<op>",
             "value": …, "value2": …}

Nothing here touches the database or the request. It takes the tree and a dict
describing one item, and answers yes or no — which is what makes it testable
against the browser's copy of the same rules, one case at a time.

── Two things this module is careful about ─────────────────────────────────

**Dates belong to the person looking.** "היום" is not a fact about the server.
A board viewed from Israel at 01:30 is on a different day from the UTC clock,
and an item created at 22:30 UTC is already tomorrow's to the person reading
it. So the tokens are never resolved against the server's clock: the request
carries `today` — the client's own local date — and every span is worked out
from that. A value that carries a TIME is converted to the viewer's day using
the offset the client sends, for the same reason.

**Empty means empty.** A NULL in the database and an empty string are the same
nothing to the person looking at the cell, and so is a cell holding a space.
What is NOT empty is 0 and False: a budget of zero is a budget, and an
unticked box is an answer. A truthiness test would file both under "empty" and
hide every zero on the board from anybody filtering for a value.

── And one it is careful about because the tree arrives from outside ───────

It is untrusted input shaped like a program. A tree can be deep, wide, or
self-referential by accident, and evaluating it blindly is an invitation. So
it is parsed before it is run: unknown operators are refused by name, the
depth and the number of rules are capped, and anything that is not one of the
two shapes above is rejected rather than ignored.
"""
import datetime as _dt
import re

MAX_DEPTH = 8          # a tree deeper than this is not a question anybody asked
MAX_RULES = 200        # across the whole tree
GROUP_OPS = ("and", "or")

# The operators each kind of column offers. The same table the browser holds,
# and tests/test_filter_ast.py compares the two rather than trusting that they
# were kept in step by hand.
OPS = {
    "text":   ("eq", "ne", "has", "nhas", "empty", "filled"),
    "status": ("eq", "ne", "empty", "filled"),
    "number": ("eq", "ne", "gt", "lt", "between", "empty", "filled"),
    "people": ("has", "nhas", "empty", "filled"),
    "date":   ("on", "before", "after", "between", "empty", "filled"),
    "check":  ("yes", "no"),
    # The questions a text column takes, in the same order, because a mirror
    # is read as text — whatever the far column holds, the mirror is what it
    # displays. Its own kind and not "text" because its CELL is not text: see
    # the mirror branch of _cell.
    "mirror": ("eq", "ne", "has", "nhas", "empty", "filled"),
}
ALL_OPS = {o for ops in OPS.values() for o in ops}

# What a column type can be asked about. Mirrors ADV_KINDS in the frontend.
KINDS = {
    "text": "text", "email": "text", "long_text": "text", "phone": "text",
    # קישור — asked as text. Its cell is {url, text}, and _cell reads it as
    # the two words it says, so "מכיל gov.il" finds the address and "מכיל
    # טופס" the label.
    "link": "text",
    "status": "status", "dropdown": "status", "priority": "status",
    "number": "number", "rating": "number", "formula": "number",
    "people": "people", "created_by": "people", "assignees": "people",
    "date": "date", "created_at": "date", "timeline": "date", "due": "date",
    "checkbox": "check", "files": "check",
    # מזהה פריט — every board is issued one on creation, and it was the only
    # column on any board that the filter would not offer. Nothing was missing
    # underneath: the value already reaches here, because the board filter
    # feeds _derived_cells alongside the item's own cells. It was absent from
    # this table alone, so the column was drawn on the board, answered a
    # question the automations could ask, and had no row in the filter panel.
    # Text, because an item id is matched and searched rather than compared.
    "item_id": "text",
    # עמודת מראה — searched on every board size and yet missing from the
    # filter panel, because nothing here named it. It is a field of a LINKED
    # item and stores nothing of its own; whoever evaluates a tree that names
    # one must lay the computed cells (main._mirror_cells) into the item
    # first, exactly as the board payload does. A kind of its own, so _cell
    # can read that list shape rather than stringify it.
    "mirror": "mirror",
}

DATE_TOKENS = ("today", "yesterday", "tomorrow", "this_week", "next_week",
               "last_week", "this_month", "next_month", "last_month",
               "last_7", "last_30")

_ISO_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# A date column that carries a time stores it as the board's own wall clock,
# "2026-12-10T14:00" — to the minute, no seconds, no zone. That shape is
# written nowhere else: a timestamp the database wrote has seconds on it. It
# matters because day_in_zone reads a zoneless time as UTC and moves it to the
# viewer, so 23:30 on a board in Jerusalem would land on the NEXT day in every
# filter and condition — the cell says the tenth, and "on the tenth" would
# refuse it.
_WALL_MINUTE = re.compile(r"^(\d{4}-\d{2}-\d{2})T\d{2}:\d{2}$")


class BadFilter(ValueError):
    """The tree is not one this module will run, and the reason is in the text."""


# ── parsing ────────────────────────────────────────────────────────────────
def parse(node, _depth=0, _count=None):
    """Validate the tree and return it normalised. Raises BadFilter.

    Normalised means: a group always has `operator` and `rules`, a rule always
    has `field`, `operator`, `value`, `value2`. Everything downstream can then
    read fields without asking whether they are there.
    """
    if _count is None:
        _count = [0]
    if node is None:
        return None
    if not isinstance(node, dict):
        raise BadFilter("כל צומת בעץ הסינון חייב להיות אובייקט")
    if _depth > MAX_DEPTH:
        raise BadFilter(f"עץ הסינון עמוק מדי (מעל {MAX_DEPTH} רמות)")

    # A group is anything carrying `rules`; the explicit type is accepted and
    # not required, because the browser's own in-memory shape omits it.
    if "rules" in node or node.get("type") == "group":
        op = str(node.get("operator") or node.get("op") or "and").lower()
        if op not in GROUP_OPS:
            raise BadFilter(f"קשר לוגי לא מוכר: {op}")
        raw = node.get("rules")
        if raw is None:
            raw = []
        if not isinstance(raw, list):
            raise BadFilter("rules חייב להיות רשימה")
        kids = [parse(k, _depth + 1, _count) for k in raw]
        return {"type": "group", "operator": op,
                "rules": [k for k in kids if k is not None]}

    _count[0] += 1
    if _count[0] > MAX_RULES:
        raise BadFilter(f"יותר מדי תנאים בסינון (מעל {MAX_RULES})")
    field = node.get("field")
    if not isinstance(field, str) or not field.strip():
        raise BadFilter("תנאי בלי עמודה")
    op = str(node.get("operator") or node.get("op") or "").lower()
    if op not in ALL_OPS:
        raise BadFilter(f"אופרטור לא מוכר: {op or '—'}")
    return {"type": "rule", "field": field.strip(), "operator": op,
            "value": node.get("value", node.get("v")),
            "value2": node.get("value2", node.get("v2"))}


def prune(node, fields):
    """Drop every rule naming a column that is no longer on the board.

    Returns (tree, removed) — the tree without them, and the field ids that
    went. A saved view outlives the board it was saved on, and somebody
    deleting a column turns every view that mentioned it into a question
    about something that does not exist.

    Removing the rule is not the same as letting it answer true, and the
    difference is the whole reason this function exists. Inside an "and"
    group the two are identical. Inside an "or" group they are opposites: a
    rule that answers true makes the group true, so ONE deleted column would
    quietly show the whole board — the filter still on, the badge still
    counting, nothing filtered. Removing it leaves the remaining
    alternatives to decide, which is what whoever wrote them meant.

    A group left empty is dropped for the same reason, one level up.

    A rule naming a PERSON is never pruned here: the column still exists, and
    somebody having left the organisation does not unassign them from what
    they were working on. See the people branch of match_rule.
    """
    removed = []

    def walk(n):
        if not n:
            return None
        if n.get("type") == "group" or "rules" in n:
            kids = [k for k in (walk(x) for x in (n.get("rules") or [])) if k]
            if not kids:
                return None
            return {"type": "group", "operator": n.get("operator", "and"), "rules": kids}
        if n.get("field") in fields:
            return n
        removed.append(n.get("field"))
        return None

    out = walk(node)
    if out is None and node:
        out = {"type": "group", "operator": node.get("operator", "and"), "rules": []}
    return out, removed


def count(node):
    """How many conditions the tree holds — the number on the toolbar badge."""
    if not node:
        return 0
    if node.get("type") == "group" or "rules" in node:
        return sum(count(k) for k in (node.get("rules") or []))
    return 1


# ── dates, in the viewer's day ─────────────────────────────────────────────
def _day(v):
    """A YYYY-MM-DD out of whatever the cell holds, or None.

    A bare date is returned as it is: it names a day, not a moment, and
    putting it through a timezone would move it. Anything carrying a time is
    the caller's business — see `day_in_zone`.
    """
    if v is None:
        return None
    s = str(v).strip()
    if not s:
        return None
    if _ISO_DAY.match(s):
        return s
    return s[:10] if len(s) >= 10 else None


def day_in_zone(v, offset_min):
    """The calendar day a stored value falls on for a viewer at `offset_min`.

    `offset_min` is minutes EAST of UTC — Israel in winter is +120. It is the
    client's own offset, sent with the request, because the only clock that
    can answer "is this today?" is the one the person is reading.

    A value with no time in it is a day already and is returned untouched.
    """
    if v is None:
        return None
    s = str(v).strip()
    if not s:
        return None
    if _ISO_DAY.match(s):
        return s
    wall = _WALL_MINUTE.match(s)
    if wall:
        return wall.group(1)       # a wall clock on the board: its day is its own
    try:
        iso = s.replace(" ", "T").replace("Z", "+00:00")
        d = _dt.datetime.fromisoformat(iso)
    except ValueError:
        return _day(s)
    if d.tzinfo is None:
        d = d.replace(tzinfo=_dt.timezone.utc)      # the database writes UTC
    local = d.astimezone(_dt.timezone(_dt.timedelta(minutes=offset_min or 0)))
    return local.date().isoformat()


def span(value, today):
    """A token or a plain date, as the inclusive span [from, to] it covers.

    `today` is the CLIENT's date, never the server's. Weeks start on Sunday,
    as they do in Israel.
    """
    if value is None or value == "":
        return None
    s = str(value).strip()
    if _ISO_DAY.match(s):
        return (s, s)
    try:
        t = _dt.date.fromisoformat(str(today))
    except (TypeError, ValueError):
        return None
    day = lambda n: t + _dt.timedelta(days=n)
    # Monday is 0 in Python; Sunday-first means shifting by one
    sunday = t - _dt.timedelta(days=(t.weekday() + 1) % 7)

    def month(n):
        y, m = t.year, t.month + n
        y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
        first = _dt.date(y, m, 1)
        ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
        return first, _dt.date(ny, nm, 1) - _dt.timedelta(days=1)

    table = {
        "today":      (t, t),
        "yesterday":  (day(-1), day(-1)),
        "tomorrow":   (day(1), day(1)),
        "this_week":  (sunday, sunday + _dt.timedelta(days=6)),
        "next_week":  (sunday + _dt.timedelta(days=7), sunday + _dt.timedelta(days=13)),
        "last_week":  (sunday - _dt.timedelta(days=7), sunday - _dt.timedelta(days=1)),
        "this_month": month(0),
        "next_month": month(1),
        "last_month": month(-1),
        "last_7":     (day(-6), t),
        "last_30":    (day(-29), t),
    }
    got = table.get(s)
    return (got[0].isoformat(), got[1].isoformat()) if got else None


# ── emptiness ──────────────────────────────────────────────────────────────
def is_empty(c):
    """NULL, an empty string and a string of spaces — all the same nothing.

    0 and False are deliberately NOT empty: a budget of zero is a budget, and
    an unticked box is an answer.
    """
    if c is None:
        return True
    if isinstance(c, str):
        return c.strip() == ""
    if isinstance(c, (list, tuple, dict)):
        return len(c) == 0
    return False


# ── one rule against one item ──────────────────────────────────────────────
def link_words(v):
    """A link cell as the words it says — [text, url], or [url] — and [] when
    it has no address, whatever text it carries: there is nothing to open,
    and the board draws it blank, so every question but "ריק" passes it by.
    A bare string is an older or hand-written cell and is its own one word."""
    if isinstance(v, dict):
        url = str(v.get("url") or "").strip()
        if not url:
            return []
        text = str(v.get("text") or "").strip()
        return [text, url] if text else [url]
    s = "" if v is None else str(v).strip()
    return [s] if s else []


def _cell(item, field, kind, offset_min, ctype=None):
    """What the field holds on this item, in the shape the operators expect.

    `ctype` is the column's own type, where the kind alone cannot say how
    its cell is shaped — a link is asked as text and stored as {url, text}.
    """
    cf = item.get("custom_fields") or {}
    if field == "title":
        return (item.get("title") or "").strip() or None
    if field == "status":
        return item.get("status_key") or item.get("status") or None
    if field == "priority":
        return item.get("priority_key") or item.get("priority") or None
    # "קבוצה" — which group the item sits in, asked as a status: "is" one of
    # the board's groups. The value is the group's id as a string, the way the
    # builder stores it, so a group renamed later does not break the filter.
    if field == "group":
        g = item.get("group_id")
        return None if g is None else str(g)
    if field == "assignees":
        return [a.get("id") if isinstance(a, dict) else a
                for a in (item.get("assignees") or [])]
    if field == "due":
        return day_in_zone(item.get("due_date"), offset_min)
    v = cf.get(field)
    if kind == "people":
        # Ids, and also the NAMES the monday import keeps when a person had no
        # account here — "Deleted member" on 34 items of "ניהול פרויקטים 2026"
        # (see the people branch of the import in main.py). The board shows
        # that name in the cell, and dropping it here, as only ids were kept
        # before, made "ריק" answer with rows that plainly have a project
        # manager on screen. A name stays a string, so "מוקצה ל", which asks
        # for an int id, can never match it by accident.
        arr = v if isinstance(v, list) else ([] if v in (None, "") else [v])
        out = []
        for x in arr:
            x = x.get("id") if isinstance(x, dict) else x
            try:
                out.append(int(x))
            except (TypeError, ValueError):
                if isinstance(x, str) and x.strip():
                    out.append(x.strip())
        return out
    if kind == "status":
        if v in (None, ""):
            return None
        # A `dropdown` — "רשימה נפתחת" on screen — shares this kind with a
        # status and does NOT share its shape: a status cell holds one option,
        # a dropdown cell holds the LIST of options ticked in it, which is the
        # whole point of the type. Read through the status branch as it stood,
        # a list came back as its own repr — "['ראש העיר']" — so "שווה ל
        # ראש העיר" matched nothing on a board where every row said so, "לא
        # שווה ל" matched all of them, and a cell cleared back to [] counted
        # as filled. The list is returned AS a list; is_empty already knows an
        # empty one is empty, and match_rule compares by membership below.
        if isinstance(v, list):
            out = [(x.get("label") if isinstance(x, dict) else x) for x in v]
            return [str(x) for x in out if x is not None and str(x) != ""]
        return v.get("label") if isinstance(v, dict) else str(v)
    if kind == "number":
        # `v in (None, "", False)` would be a trap here: in Python 0 == False,
        # so a cell holding zero would be read as an empty cell — the exact
        # thing is_empty is written to avoid, undone one function away from it.
        if v is None or isinstance(v, bool) or (isinstance(v, str) and not v.strip()):
            return None
        try:
            return float(v.get("value") if isinstance(v, dict) else v)
        except (TypeError, ValueError):
            return None
    if kind == "date":
        if v in (None, ""):
            return None
        d = (v.get("from") or v.get("date")) if isinstance(v, dict) else v
        return day_in_zone(d, offset_min)
    if kind == "check":
        return bool(len(v)) if isinstance(v, list) else bool(v)
    if kind == "mirror":
        # A computed mirror cell is the LIST of what each visible linked item
        # shows — [{"text", "color"}, ...] — and it goes through the list
        # branch of match_rule for the reason a dropdown does: a row linked to
        # two items answers "is X" when either of them is X. Read through the
        # text fallback below it came back as the list's repr, and "מכיל" then
        # matched the word "text" on every row. A bare string in the list is
        # taken too. Anything that is not a list is a stale value stored under
        # the column's id before it became a mirror, which the board ignores
        # (see _serialize_task), so it is empty here as well.
        if not isinstance(v, list):
            return []
        out = [(x.get("text") if isinstance(x, dict) else x) for x in v]
        return [str(x) for x in out if x is not None and str(x).strip() != ""]
    if ctype == "link":
        # A link cell, {url, text}: the words it says, as a list — so it goes
        # through the list branch of match_rule like a multi-select, and "שווה
        # ל" or "מכיל" answers when either the label or the address does.
        # Known by the COLUMN's type and not by the cell's shape: {} and
        # {"text": "x"} are link cells with no address, empty as the browser
        # reads them, and a shape test let both fall through to str() of the
        # dict, which matched "text" on every such row.
        return link_words(v)
    if v in (None, ""):
        return None
    return v if isinstance(v, str) else str(v)


def match_rule(item, rule, fields, today, offset_min, me_id, types=None):
    """One rule. `fields` maps a field id to the kind it is asked about, and
    `types` — where the caller has the columns — to the column's own type
    (see _cell: a link is asked as text but is not stored as text)."""
    kind = fields.get(rule["field"])
    if kind is None:
        return True                     # a column deleted since: stop filtering
    c = _cell(item, rule["field"], kind, offset_min,
              (types or {}).get(rule["field"]))
    op, v, v2 = rule["operator"], rule.get("value"), rule.get("value2")

    if op == "empty":
        return is_empty(c)
    if op == "filled":
        return not is_empty(c)
    if op == "yes":
        return c is True
    if op == "no":
        return c is not True

    if kind == "people":
        want = me_id if v == "me" else v
        try:
            want = int(want)
        except (TypeError, ValueError):
            return True                 # nothing chosen yet
        has = want in (c or [])
        return (not has) if op == "nhas" else has

    if kind == "date":
        if op == "between":
            a, b = span(v, today), span(v2, today)
            if not a or not b:
                return True
            if is_empty(c):
                return False
            return min(a[0], b[0]) <= c <= max(a[1], b[1])
        sp = span(v, today)
        if not sp:
            return True
        if is_empty(c):
            return False
        if op == "on":
            return sp[0] <= c <= sp[1]
        if op == "before":
            return c < sp[0]
        if op == "after":
            return c > sp[1]
        return True

    if kind == "number":
        def num(x):
            try:
                return float(x)
            except (TypeError, ValueError):
                return None
        if op == "between":
            a, b = num(v), num(v2)
            if a is None or b is None:
                return True
            if is_empty(c) or c is None:
                return False
            return min(a, b) <= c <= max(a, b)
        n = num(v)
        if n is None:
            return True
        if c is None:
            return False
        return {"eq": c == n, "ne": c != n, "gt": c > n, "lt": c < n}.get(op, True)

    want = "" if v is None else str(v)
    if want == "":
        return True
    if rule["field"] in ("status", "priority"):
        # the rule holds the key; compare keys, not the Hebrew beside them
        got = "" if c is None else str(c)
        return got != want if op == "ne" else got == want
    if is_empty(c):
        return op in ("ne", "nhas")
    # A cell holding SEVERAL values answers for any one of them. "שווה ל
    # ראש העיר" asked of a multi-select means "ראש העיר is one of the things
    # ticked here", not "it is the only thing ticked" — anything else makes
    # the question unanswerable on a column built to take more than one
    # answer. "לא שווה ל" is its exact negation, so the two still partition
    # the board between them.
    if isinstance(c, (list, tuple)):
        vals = [str(x).lower() for x in c]
        b = want.lower()
        return {"eq": b in vals, "ne": b not in vals,
                "has": any(b in a for a in vals),
                "nhas": not any(b in a for a in vals)}.get(op, True)
    a, b = str(c).lower(), want.lower()
    return {"eq": a == b, "ne": a != b,
            "has": b in a, "nhas": b not in a}.get(op, True)


def match(item, node, fields, today, offset_min=0, me_id=None, types=None):
    """The tree. An empty group matches everything — a filter nobody finished
    building must never hide the board."""
    if not node:
        return True
    if node.get("type") == "group" or "rules" in node:
        kids = [k for k in (node.get("rules") or []) if k]
        if not kids:
            return True
        f = lambda k: match(item, k, fields, today, offset_min, me_id, types)
        return any(map(f, kids)) if node["operator"] == "or" else all(map(f, kids))
    return match_rule(item, node, fields, today, offset_min, me_id, types)
