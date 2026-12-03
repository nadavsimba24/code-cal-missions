"""The workspaces can be searched by name, from the sidebar's search field.

"כמשתמשת במערכת, אני רוצה לחפש סביבה מתוך הרשימה הנפתחת, כדי להגיע במהירות
לסביבת העבודה הרצויה" — and then "הכוונה הייתה שזה יהיה מפה sb-search": the
field at the top of the sidebar, which used to sit there disabled reading
"חיפוש… (בקרוב)". Pinned here:

  · that field is live and labelled «חיפוש סביבה»;
  · typing opens the switcher's list under it and filters as she types — no
    button — by "the name contains the text", with case folded on both sides;
  · the list has no second search field of its own;
  · rows are hidden, never rebuilt, and a CSS rule makes `hidden` win over
    the row's own display:flex (without it the attribute does nothing);
  · no match says «לא נמצאו סביבות התואמות לחיפוש»;
  · clearing it shows every row again;
  · clicking in the field does not count as leaving the list;
  · the keyboard goes from the field to the results and back.

Behaviour of filter() is run for real in node against a stand-in list.
"""
import json
import pathlib
import re
import shutil
import subprocess

import pytest

SRC = (pathlib.Path(__file__).resolve().parent.parent / "frontend" / "index.html").read_text(encoding="utf-8")


def _method(name):
    """The text of one Env method, from `name(` to its closing brace."""
    i = SRC.index("const Env = {")
    j = SRC.index("\n  " + name + "(", i)
    k = SRC.index("{", j)
    depth = 0
    for p in range(k, len(SRC)):
        if SRC[p] == "{":
            depth += 1
        elif SRC[p] == "}":
            depth -= 1
            if depth == 0:
                return SRC[j + 3:p + 1]
    raise AssertionError(name)


def test_the_sidebar_search_field_is_live_and_searches_workspaces():
    m = re.search(r'<input id="sb-search"[^>]*>', SRC)
    assert m, "the sidebar search field is gone"
    field = m.group(0)
    assert "disabled" not in field and "בקרוב" not in field
    assert 'placeholder="חיפוש סביבה"' in field and 'aria-label="חיפוש סביבה"' in field
    assert 'oninput="Env.search(this.value)"' in field
    # the list opens on entering the field, before anything is typed
    assert 'onfocus="Env.search(this.value)"' in field
    assert 'onclick="Env.search(this.value)"' in field
    assert 'onkeydown="Env.searchKey(event)"' in field
    r = _method("render")
    assert "לא נמצאו סביבות התואמות לחיפוש" in r
    assert 'id="ws-q"' not in SRC, "one search field, not two"
    # the name each row is matched against, folded the same way as the needle
    assert "data-name=\"${esc(String(e.name||'').toLocaleLowerCase())}\"" in r


def test_typing_opens_the_list_already_narrowed():
    s = _method("search")
    assert "this.open=true" in s and "this.render()" in s and "this.filter(this.q)" in s
    # and a click in the field is not a click outside the list
    assert "sf.contains(ev.target)" in _method("_onDoc")


def test_a_hidden_row_is_really_hidden():
    assert re.search(r"\.ws-opt\[hidden\][^{]*\{display:none\}", SRC)


def test_the_keyboard_reaches_the_switcher_its_field_and_its_results():
    r = _method("render")
    assert 'id="ws-btn" role="button" tabindex="0"' in r
    assert 'onkeydown="Env.optKey(event)"' in r
    sk, ok = _method("searchKey"), _method("optKey")
    assert "ArrowDown" in sk and "Enter" in sk and "Escape" in sk
    assert "ArrowDown" in ok and "ArrowUp" in ok and "getElementById('sb-search')" in ok


def test_filtering_shows_the_names_that_contain_the_text_and_clearing_shows_all():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    names = ["מחלקת שיווק", "מערכות מידע", "Marketing EU", "חדשנות"]
    script = """
const names=%s;
const rows=names.map(n=>({dataset:{name:n.toLocaleLowerCase()},hidden:false,n}));
const none={hidden:true};
const document={querySelectorAll:q=>q==='#ws-dd-list .ws-opt'?rows:[],
                getElementById:id=>id==='ws-dd-none'?none:null};
const Env=new Function('document','return {q:"",'+%s+'};')(document);
const shown=()=>rows.filter(r=>!r.hidden).map(r=>r.n);
const out={};
Env.filter('מ');          out.mem=shown();
Env.filter('MARKET');     out.case=shown();
Env.filter('  שיווק ');   out.trim=shown();
Env.filter('אין כזה');    out.none=[shown(), none.hidden];
Env.filter('');           out.all=[shown(), none.hidden];
console.log(JSON.stringify(out));
""" % (json.dumps(names, ensure_ascii=False), json.dumps(_method("filter")))
    r = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["mem"] == ["מחלקת שיווק", "מערכות מידע"]
    assert out["case"] == ["Marketing EU"], "matching must not care about case"
    assert out["trim"] == ["מחלקת שיווק"]
    assert out["none"] == [[], False], "no match must say so"
    assert out["all"] == [names, True], "clearing must give the whole list back"
