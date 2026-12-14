"""מי שמורשה לצפייה בלבד לא יכול לפתוח את בוחר האחראים.

A board צופה clicked the אחראים cell, got the whole people list, picked
somebody — and only then was told the change was not allowed. The status and
priority pickers already refused before opening (fieldPicker asks
canEditItem); the assignee circles did not. Pinned here, by running the real
functions in node:

  * someone who may not edit the item gets the circles with no click on them,
    in the table and on a kanban card;
  * openPeople itself opens nothing for them, whichever way it is reached;
  * an editor still gets the picker.

The server still refuses the write on its own (_item_perm); this is about not
offering what will be refused.
"""
import json
import pathlib
import re
import shutil
import subprocess

import pytest

SRC = (pathlib.Path(__file__).resolve().parent.parent / "frontend" / "index.html").read_text(encoding="utf-8")


def _fn(name):
    m = re.search(r"^function %s\(" % name, SRC, re.M)
    assert m, name
    depth = 0
    for p in range(SRC.index("{", m.start()), len(SRC)):
        if SRC[p] == "{":
            depth += 1
        elif SRC[p] == "}":
            depth -= 1
            if depth == 0:
                return SRC[m.start():p + 1]
    raise AssertionError(name)


def _run(perm):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    script = """
const T={id:7,title:'x',assignees:[],my_perm:%s};
let opened=0;
const findAnyTask=()=>T, avatars=()=>'<span class="avatars"></span>', esc=s=>String(s);
const builtinColLocked=()=>false, BUILTIN_LOCKED_MSG='', toast=()=>{};
const statusPill=()=>'',priorityPill=()=>'',fdate=()=>'',dateCellHTML=()=>'';
const boardStatusMap=()=>({}),boardPriorityMap=()=>({});
const advColHidden=()=>false, taskPriorityView=()=>({c:'#000',he:''});
const openCellPop=()=>{opened++;}, assigneePopHTML=()=>'';
const document={body:{}};
%s
%s
%s
%s
%s
const cell=builtinCellHTML('assignees',T);
const card=kcard(T);
openPeople({stopPropagation(){},target:null,currentTarget:{}},7);
console.log(JSON.stringify({cellClick:cell.includes('openPeople('),
  cardClick:/<span onclick="openPeople\\(/.test(card), opened}));
""" % (json.dumps(perm), _fn("itemPerm"), _fn("canEditItem"),
       _fn("builtinCellHTML"), _fn("kcard"), _fn("openPeople"))
    r = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_a_viewer_gets_circles_with_nothing_to_click():
    out = _run("view")
    assert out["cellClick"] is False, "the table cell still opens the picker"
    assert out["cardClick"] is False, "the kanban card still opens the picker"


def test_the_picker_does_not_open_for_a_viewer_however_it_is_reached():
    assert _run("view")["opened"] == 0


def test_an_editor_still_gets_the_picker():
    out = _run("edit")
    assert out["cellClick"] is True and out["cardClick"] is True
    assert out["opened"] == 1
