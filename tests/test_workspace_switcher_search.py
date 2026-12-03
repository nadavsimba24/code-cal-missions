"""Workspaces are searched from the sidebar's search field: free text, or a pick
from a list that hangs from the field itself.

"כמשתמשת במערכת, אני רוצה לחפש סביבה מתוך הרשימה הנפתחת" — then "הכוונה
הייתה שזה יהיה מפה sb-search", then "שהאופציות ייפתחו כבר בלחיצה על ה־input",
and finally "אין צורך בחלון נוסף — בשורת החיפוש יש אופציה לחיפוש חופשי ובחירה
מהרשימה". So the field is a combobox. Pinned here:

  · the field at the top of the sidebar is live, labelled «חיפוש סביבה», and
    is an ARIA combobox that owns its own listbox;
  · entering the field opens the whole list; typing narrows it by "the name
    contains the text", case folded — no button;
  · the workspace switcher below is left alone: no filter, no second field;
  · no match says «לא נמצאו סביבות התואמות לחיפוש»; clearing shows them all;
  · the keyboard never leaves the field: arrows move a highlight
    (aria-activedescendant), Enter takes it — or the first match — and Escape
    clears, then closes.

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


def _field():
    m = re.search(r'<input id="sb-search"[^>]*>', SRC)
    assert m, "the sidebar search field is gone"
    return m.group(0)


def test_the_sidebar_field_is_a_live_combobox_for_workspaces():
    f = _field()
    assert "disabled" not in f and "בקרוב" not in f
    assert 'placeholder="חיפוש סביבה"' in f and 'aria-label="חיפוש סביבה"' in f
    assert 'role="combobox"' in f and 'aria-controls="sb-search-list"' in f
    assert 'aria-autocomplete="list"' in f
    assert re.search(r'<div id="sb-search-list" class="sb-search-list" role="listbox"', SRC)


def test_entering_the_field_opens_the_list_and_typing_narrows_it():
    f = _field()
    assert 'onfocus="Env.comboOpen()"' in f and 'onclick="Env.comboOpen()"' in f
    assert 'oninput="Env.comboType(this.value)"' in f
    assert "לא נמצאו סביבות התואמות לחיפוש" in _method("comboPaint")


def test_the_switcher_below_is_not_a_second_search():
    r = _method("render")
    assert "data-name=" not in r and "ws-dd-none" not in r and 'id="ws-q"' not in SRC


def test_an_option_click_does_not_steal_the_focus_from_the_field():
    assert 'onmousedown="event.preventDefault()" onclick="Env.comboPick(' in _method("comboPaint")


def test_matching_and_the_keyboard_work():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    names = ["מחלקת שיווק", "מערכות מידע", "Marketing EU", "חדשנות"]
    methods = ",".join(_method(n) for n in ("comboMatches", "comboType", "comboKey", "comboClose", "comboPick"))
    script = """
const items=%s.map((n,i)=>({id:i+1,name:n}));
const picked=[];
const field={value:'',blur(){}};
const document={getElementById:id=>id==='sb-search'?field:null};
const Env=new Function('document','items','picked','return {items,cq:"",cOpen:false,cActive:-1,'+
  'comboPaint(){},comboOpen(){this.cOpen=true;},select(id){picked.push(id);},'+%s+'};')(document,items,picked);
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
Env.comboType('abc'); field.value='abc'; key('Escape'); out.esc1=[Env.cq, Env.cOpen];
key('Escape'); out.esc2=Env.cOpen;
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
    assert out["esc2"] is False, "the second closes the list"
