"""Workspaces are searched from the first row of the workspace switcher.

"כמשתמשת במערכת, אני רוצה לחפש סביבה מתוך הרשימה הנפתחת". The search first
lived in the sidebar's top field with a list hanging from it; on 13.12 she
asked for it where monday has it — "אני רוצה שהחיפוש יופיע במיקום של הרשומה
הראשונה" — and for that top field to be kept for the search of the whole
system. Pinned here:

  · the sidebar's top field is the general search's placeholder again:
    disabled, saying it is coming, and no longer a workspace combobox;
  · the switcher's first row is a field labelled «חיפוש סביבה», an ARIA
    combobox that owns the switcher's own listbox, focused when it opens;
  · typing narrows the rows by "the name contains the text", case folded —
    no button; no match says «לא נמצאו סביבות התואמות לחיפוש»; clearing
    shows them all, in their order;
  · the keyboard: arrows move a highlight (aria-activedescendant), Enter
    takes it — or the first match — and Escape clears, then closes; arrow up
    off the first row returns to the field.

The matching and the keyboard are run for real in node.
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


def _sidebar_field():
    m = re.search(r'<input id="sb-search"[^>]*>', SRC)
    assert m, "the sidebar search field is gone"
    return m.group(0)


def test_the_sidebar_field_is_kept_for_the_general_search():
    f = _sidebar_field()
    assert "disabled" in f and "בקרוב" in f
    assert "combobox" not in f and "Env." not in f
    assert "sb-search-list" not in SRC


def test_the_switchers_first_row_is_the_workspace_search():
    r = _method("render")
    dd = r[r.index('<div class="ws-dd"'):]
    assert dd.index('id="ws-q"') < dd.index('id="ws-dd-list"'), "the search is the first row"
    q = re.search(r'<input id="ws-q"[^>]*>', r, re.S).group(0)
    assert 'placeholder="חיפוש סביבה"' in q and 'aria-label="חיפוש סביבה"' in q
    assert 'role="combobox"' in q and 'aria-controls="ws-dd-list"' in q
    assert 'oninput="Env.comboType(this.value)"' in q
    assert 'onkeydown="Env.comboKey(event)"' in q
    assert 'role="listbox"' in r


def test_opening_the_switcher_puts_the_cursor_in_the_search():
    s = _method("_set")
    assert "this.cq=''" in s and "getElementById('ws-q')" in s and "focus(" in s


def test_no_match_says_so():
    assert "לא נמצאו סביבות התואמות לחיפוש" in _method("rowsHTML")


def test_arrow_up_off_the_first_row_returns_to_the_field():
    assert "getElementById('ws-q')" in _method("optKey")


def test_matching_and_the_keyboard_work():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    names = ["מחלקת שיווק", "מערכות מידע", "Marketing EU", "חדשנות"]
    methods = ",".join(_method(n) for n in ("comboMatches", "comboType", "comboKey", "comboPick"))
    script = """
const items=%s.map((n,i)=>({id:i+1,name:n}));
const picked=[];
const field={value:'',blur(){}};
const document={getElementById:id=>id==='ws-q'?field:null};
const Env=new Function('document','items','picked','return {items,cq:"",open:true,cActive:-1,'+
  'comboPaint(){},close(){this.open=false;},select(id){picked.push(id);},'+%s+'};')(document,items,picked);
const names=()=>Env.comboMatches().map(e=>e.name);
const key=k=>{const e={key:k,target:field,preventDefault(){},stopPropagation(){}}; Env.comboKey(e);};
const out={};
out.all=names();
Env.comboType('מ');        out.mem=names();
Env.comboType('MARKET');   out.case=names();
Env.comboType('אין כזה');  out.none=names();
Env.comboType('מ'); key('Enter'); out.enterFirst=picked.slice();
Env.comboType('מ'); key('ArrowDown'); key('ArrowDown'); key('Enter'); out.arrows=picked.slice();
Env.comboType('מ'); key('ArrowDown'); key('ArrowDown'); key('ArrowDown'); key('ArrowUp'); out.active=Env.cActive;
Env.comboType('abc'); field.value='abc'; key('Escape'); out.esc1=[Env.cq, Env.open];
key('Escape'); out.esc2=Env.open;
console.log(JSON.stringify(out));
""" % (json.dumps(names, ensure_ascii=False), json.dumps(methods))
    r = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["all"] == names, "an empty field offers every workspace"
    assert out["mem"] == ["מחלקת שיווק", "מערכות מידע"]
    assert out["case"] == ["Marketing EU"], "matching must not care about case"
    assert out["none"] == []
    assert out["enterFirst"] == [1], "Enter with nothing highlighted takes the first match"
    assert out["arrows"] == [1, 2], "the arrows move the highlight and Enter takes it"
    assert out["active"] == 0, "the highlight stays within the matches"
    assert out["esc1"] == ["", True], "the first Escape clears what was typed"
    assert out["esc2"] is False, "the second closes the switcher"
