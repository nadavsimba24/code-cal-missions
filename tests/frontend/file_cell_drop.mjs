/* A file dragged onto a files cell is uploaded into that cell.

   The files column took a file only through its ➕ and the system dialog, so a
   document already open on the desktop or sitting in a mail was found a second
   time in a folder picker. FileCellDrop listens once on the document: a drag
   that carries files lights the cell under it and a drop hands the files to
   uploadFilesToCell — the same upload the picker uses.

   What is pinned, and why each matters:
   - only a drag carrying FILES is touched: a row dragged by Sortable passes
     through the same cells and must not be swallowed;
   - a cell the viewer may not edit is neither lit nor accepts the drop, so a
     צופה is not invited to drop and then refused;
   - a file let go beside the cell, anywhere in the board view or on the
     cover of an upload still running, is swallowed: left to the browser it
     navigates away to the file and the board is gone;
   - a drop elsewhere (the updates composer, a form) is left alone.
   Driven by tests/test_file_cell_drop.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

const a = src.indexOf('const FileCellDrop={');
const b = src.indexOf('\nFileCellDrop.init();', a);
if (a < 0 || b < 0) throw new Error('FileCellDrop not found');

let fails = 0;
const ok = (cond, msg) => { if (!cond) { fails++; console.log('FAIL', msg); } else console.log('ok  ', msg); };

/* a tiny DOM: elements know their class list, dataset and parent */
class El {
  constructor(cls, parent, data={}) { this.cls = new Set(cls.split(' ')); this.parent = parent; this.dataset = data; this.tag = cls.split(' ')[0]; }
  get classList() { const s = this.cls; return { add: c => s.add(c), remove: c => s.delete(c), contains: c => s.has(c) }; }
  matches(sel) {
    return sel.split(',').map(x => x.trim()).some(one => {
      if (one.startsWith('#')) return this.id === one.slice(1);
      const [tag, ...cls] = one.split('.'); return (!tag || this.tag === tag) && cls.every(c => this.cls.has(c));
    });
  }
  closest(sel) { for (let e = this; e; e = e.parent) if (e.matches(sel)) return e; return null; }
  contains(o) { for (let e = o; e; e = e.parent) if (e === this) return true; return false; }
}
const view = new El('div', null); view.id = 'view';
const table = new El('table tbl', view);
const groupHead = new El('div group-head', view);
const viewFileInput = new El('input', view); viewFileInput.tagName = 'INPUT'; viewFileInput.type = 'file';
const cover = new El('div imp-busy', null); cover.id = 'imp-busy';
const tdEdit = new El('td cell cell-custom cell-files', table, {ftask: '7', fcol: 'c_files'});
const chip = new El('span file-chip', tdEdit);
const tdLocked = new El('td cell cell-custom cell-files', table, {ftask: '8', fcol: 'c_files'});
const tdText = new El('td cell cell-custom', table);
const composer = new El('div composer', null);

const handlers = {};
const document = { addEventListener: (t, f) => { handlers[t] = f; } };
const TASKS = {7: {id: 7}, 8: {id: 8}};
const uploads = [];
const make = new Function('document','findAnyTask','canEditCol','uploadFilesToCell',
  src.slice(a, b) + '\nFileCellDrop.init(); return FileCellDrop;');
const FCD = make(document, id => TASKS[id], (t) => t.id === 7, (...args) => uploads.push(args));

const ev = (target, types, files=[]) => {
  const e = { target, defaultPrevented: false, stopped: false,
    dataTransfer: { types, files, dropEffect: 'move' },
    preventDefault() { this.defaultPrevented = true; }, stopPropagation() { this.stopped = true; } };
  return e;
};
const FILES = ['Files'];
const f1 = {name: 'a.pdf'}, f2 = {name: 'b.png'};

// a file over an editable cell — even over a chip inside it — lights it and takes the drop
let e = ev(chip, FILES); handlers.dragover(e);
ok(e.defaultPrevented && e.dataTransfer.dropEffect === 'copy', 'a file over an editable files cell is accepted as a copy');
ok(tdEdit.classList.contains('file-drop-over'), 'the cell under the file lights up');

// moving inside the cell does not switch the light off
handlers.dragleave({ relatedTarget: chip });
ok(tdEdit.classList.contains('file-drop-over'), 'moving onto a chip inside the cell keeps it lit');

e = ev(chip, FILES, [f1, f2]); handlers.drop(e);
ok(e.defaultPrevented, 'the drop is not left to the browser');
ok(uploads.length === 1 && uploads[0][0] === 7 && uploads[0][1] === 'c_files', 'the drop uploads into that item and column');
ok(uploads[0] && uploads[0][2].length === 2, 'every dropped file is handed on, not just the first');
ok(!tdEdit.classList.contains('file-drop-over'), 'the light goes out after the drop');

// a cell the viewer may not edit
e = ev(tdLocked, FILES); handlers.dragover(e);
ok(!tdLocked.classList.contains('file-drop-over'), 'a cell the viewer may not edit is not lit');
ok(e.dataTransfer.dropEffect === 'none', 'and says the file cannot go there');
e = ev(tdLocked, FILES, [f1]); handlers.drop(e);
ok(uploads.length === 1, 'and a drop on it uploads nothing');
ok(e.defaultPrevented, 'while the browser still does not open the file over the board');

// beside the cell, on the board
e = ev(tdText, FILES, [f1]); handlers.drop(e);
ok(uploads.length === 1 && e.defaultPrevented, 'a file dropped on another cell of the board is swallowed, not uploaded');

// beside the table but still on the board, and on a running upload's cover
e = ev(groupHead, FILES, [f1]); handlers.drop(e);
ok(uploads.length === 1 && e.defaultPrevented, 'a file dropped between groups, outside the table, is swallowed');
e = ev(cover, FILES); handlers.dragover(e);
ok(e.defaultPrevented && e.dataTransfer.dropEffect === 'none', 'a file over the upload cover is refused');
e = ev(cover, FILES, [f1]); handlers.drop(e);
ok(uploads.length === 1 && e.defaultPrevented, 'and a second file let go on it does not open in the browser');
e = ev(viewFileInput, FILES, [f1]); handlers.drop(e);
ok(!e.defaultPrevented, 'a real file input in the view keeps its own drop');

// a row being dragged carries no files
e = ev(tdEdit, ['text/plain']); handlers.dragover(e);
ok(!e.defaultPrevented && !tdEdit.classList.contains('file-drop-over'), 'a row drag over a files cell is not taken');
e = ev(tdEdit, ['text/plain']); handlers.drop(e);
ok(!e.defaultPrevented && uploads.length === 1, 'and its drop is left to whoever owns it');

// off the board entirely
e = ev(composer, FILES, [f1]); handlers.dragover(e);
ok(!e.defaultPrevented, 'a file over the updates composer is left to the composer');
e = ev(composer, FILES, [f1]); handlers.drop(e);
ok(!e.defaultPrevented && !e.stopped && uploads.length === 1, 'and so is its drop');

// leaving the cell switches the light off; so does a drag abandoned
handlers.dragover(ev(tdEdit, FILES));
handlers.dragleave({ relatedTarget: table });
ok(!tdEdit.classList.contains('file-drop-over'), 'leaving the cell switches its light off');
handlers.dragover(ev(tdEdit, FILES)); handlers.dragend();
ok(!tdEdit.classList.contains('file-drop-over'), 'a drag abandoned switches it off too');

// the grid cell carries what the drop needs
ok(/c\.type==='files'\)\s*return `<td class="cell cell-custom cell-files" data-ftask="\$\{id\}" data-fcol="\$\{esc\(c\.id\)\}">/.test(src),
   'the files cell in the grid names its item and column for the drop');
ok(/td\.cell-files\.file-drop-over\{[^}]*var\(--primary\)/.test(src), 'the lit cell is drawn in the primary colour');

if (fails) { console.log(`\n${fails} failed`); process.exit(1); }
console.log('\nall passed');
