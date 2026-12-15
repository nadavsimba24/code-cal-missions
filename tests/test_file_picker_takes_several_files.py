"""The file pickers take several files at once, and keep all of them.

"אני רוצה לאפשר בלחיצה על הוספת קובץ לבחור מעל קובץ אחד — כרגע ניתן באופציה
הזו להוסיף רק אחד." Both pickers built their <input type=file> without
`multiple` and read `files[0]`, so choosing four documents attached the first
and dropped the other three without a word.

Pinned here against the source, the way tests/test_assets.py reads the page:
the files column's «העלה קובץ» and the updates composer's paperclip both ask
for several files, both go through every one of them, and the files column
writes the cell once with all of them rather than once per file.
"""
import pathlib
import re

SRC = (pathlib.Path(__file__).resolve().parent.parent / "frontend" / "index.html").read_text(encoding="utf-8")


def _body(start):
    i = SRC.index(start)
    j = SRC.index("{", i)
    depth = 0
    for k in range(j, len(SRC)):
        if SRC[k] == "{":
            depth += 1
        elif SRC[k] == "}":
            depth -= 1
            if depth == 0:
                return SRC[i:k + 1]
    raise AssertionError("unterminated: " + start)


def test_the_files_column_picker_asks_for_several_files_and_keeps_them_all():
    picker = _body("function uploadFileCell(taskId,colId){")
    assert "inp.multiple=true" in picker
    assert "inp.files[0]" not in picker, "reading only the first file drops the rest"
    # the picker hands the whole list on; the batch itself lives in
    # uploadFilesToCell, shared with a drop onto the cell
    assert "uploadFilesToCell(taskId,colId,inp.files)" in picker
    fn = _body("async function uploadFilesToCell(taskId,colId,fileList){")
    assert re.search(r"for\(let i=0;i<files\.length;i\+\+\)", fn)
    # one write for the whole batch: five writes would be five audit lines and
    # five automation runs for one gesture
    assert fn.count("setCell(") == 1
    assert ".concat(up)" in fn


def test_a_files_column_upload_that_partly_fails_keeps_what_made_it_and_says_so():
    fn = _body("async function uploadFilesToCell(taskId,colId,fileList){")
    assert "failed++" in fn
    assert "לא הועלו" in fn


def test_the_updates_paperclip_asks_for_several_files_and_attaches_each():
    i = SRC.index("  attach(){ const inp=document.createElement('input');")
    fn = SRC[i:SRC.index("\n  // ---- drag & drop import", i)]
    assert "inp.multiple=true" in fn
    assert "inp.files[0]" not in fn
    assert re.search(r"for\(const f of \[\.\.\.\(inp\.files\|\|\[\]\)\]\) await this\._upload\(f\)", fn)
