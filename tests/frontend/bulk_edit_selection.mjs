/* One edit over many selected items — the browser half (BulkEdit, BoardLog).

   The server writes a batch and undoes it; what the page decides is WHEN an
   edit is a batch, what it sends, and how the folded log line offers the undo.
   Each of the rules below is one that, broken, turns a single action into
   something the person did not ask for:

   · BulkEdit.targets is null with one item ticked, null on a phone (the
     selection bar is hidden there, so the fan-out would be invisible), and
     never mixes levels — an edit in a sub-item row does not reach the
     top-level rows ticked above it.
   · cellApplies refuses the column types the server refuses
     (BULK_UNWRITABLE_COLUMNS) BEFORE sending — otherwise the whole edit is a
     400 and even the one cell the person changed is not saved.
   · While a picker (.cell-pop) is open on the edited row nothing is sent;
     after it closes ONE request carries the final value. Each click used to
     be its own batch, and two in flight landed in either order.
   · Never two bulk requests in flight at once.
   · The toast's undo goes to the board the batch was written on, even after
     the person has moved to another board.
   · The log's "בטל הכל" carries the batch key in a data- attribute — a
     server string inside an inline onclick is a quote away from script.
   · No "ועוד N בעמודים הבאים" note when the log has no next page: a
     promise of lines that will never come.

   Lifted out of frontend/index.html and run with stubs — no DOM, no browser.
   Driven by tests/test_bulk_edit_selection.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

let pass = 0, fail = 0;
const ck = (n, c, x = '') => { c ? (pass++, console.log('  OK   ' + n)) : (fail++, console.log('  FAIL ' + n + (x ? '  → ' + x : ''))); };
const sleep = ms => new Promise(r => setTimeout(r, ms));

/* An object literal from its opening line to the first column-zero "};" —
   brace counting does not survive this file. */
function lift(open){
  const i = src.indexOf(open);
  if (i < 0) throw new Error(open + ' not found');
  const end = src.indexOf('\n};', i);
  if (end < 0) throw new Error(open + ' does not close');
  return src.slice(i, end + 3);
}
function liftLine(open){
  const i = src.indexOf(open);
  if (i < 0) throw new Error(open + ' not found');
  return src.slice(i, src.indexOf('\n', i));
}

const esc = s => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
                   .replace(/>/g, '&gt;').replace(/"/g, '&quot;');

/* ── the world BulkEdit reaches into ── */
const tasks = new Map();
const st = {selected: new Set(), board: {id: 7, columns: []}, view: 'table', colSort: null};
let mobile = false;
let pops = [];                       // the open .cell-pop elements: {_anchor:{tid}}
const calls = [];                    // every api() call: {url, body}
let inflight = 0, maxInflight = 0;
let gate = null;                     // when set, bulk-update answers wait on it
const toasts = [], actions = [];

const rowFor = tid => ({tid, contains: a => !!a && a.tid === tid});
const document = {
  body: {},
  activeElement: null,
  querySelector(sel){
    const m = /data-(?:tid|sid)="(\d+)"/.exec(sel);
    return m ? rowFor(+m[1]) : null;
  },
  querySelectorAll(sel){ return sel === '.cell-pop' ? pops : []; },
};
async function api(url, opts = {}){
  const body = opts.body ? JSON.parse(opts.body) : null;
  calls.push({url, body});
  if (/\/bulk-update$/.test(url)){
    inflight++; maxInflight = Math.max(maxInflight, inflight);
    try{
      if (gate) await gate.promise;
      return {batch_id: 'b' + calls.length, updated: body.task_ids, unchanged: [], skipped: [], items: []};
    } finally { inflight--; }
  }
  if (/\/undo$/.test(url)) return {batch_id: 'x', reverted: [], skipped: [], items: []};
  return null;
}
const stubs = {
  st, document, api, esc,
  findAnyTask: id => tasks.get(id) || null,
  isMobile: () => mobile,
  customColumns: () => st.board.columns,
  withMe: b => JSON.stringify({...(b || {}), user_id: 1}),
  toast: m => toasts.push(m),
  toastAction: (m, o) => actions.push({m, o}),
  Live: {replace: () => false, busy: () => false, dropsOutOfView: () => false, patchRow: () => true},
  renderView: () => {}, advAnswerStale: () => {}, pagedSortStale: () => {},
  Chat: {markOpenRow: () => {}, fieldHe: f => f, transVal: (f, v) => String(v)},
  fdatetime: v => String(v), fdatetimeY: v => String(v), avatarInner: () => 'A',
  boardPeople: () => [{id: 5, name: 'א'}, {id: 6, name: 'ב'}, {id: 7, name: 'ג'}],
};
const names = Object.keys(stubs);
const BULK = liftLine('const BULK_UNWRITABLE_TYPES=') + '\n' + lift('const BulkEdit={');
const LOG = lift('const BoardLog = {');
const {BulkEdit, BULK_UNWRITABLE_TYPES} =
  new Function(...names, BULK + '\nreturn {BulkEdit, BULK_UNWRITABLE_TYPES};')(...names.map(k => stubs[k]));
const BoardLog = new Function(...names, 'BulkEdit', LOG + '\nreturn BoardLog;')(...names.map(k => stubs[k]), BulkEdit);
// the line's own value renderers are not what is under test here
Object.assign(BoardLog, {ago: v => String(v), pill: (f, v) => esc(v), pillStyle: () => '',
                         fieldIcon: () => 'fa-pen', render(){ this.rendered = (this.rendered || 0) + 1; }});

const reset = () => {
  calls.length = 0; toasts.length = 0; actions.length = 0; pops = []; gate = null;
  inflight = 0; maxInflight = 0; mobile = false;
  BulkEdit._pend = null; BulkEdit._waiting = null; BulkEdit._queue = Promise.resolve();
  st.board = {id: 7, columns: []};
};
const bulkCalls = () => calls.filter(c => /\/bulk-update$/.test(c.url));

[1, 2, 3].forEach(id => tasks.set(id, {id, parent_id: null}));
[11, 12].forEach(id => tasks.set(id, {id, parent_id: 1}));

/* ── who an edit reaches ── */
reset();
st.selected = new Set([1]);
ck('one item ticked: an ordinary single-item edit', BulkEdit.targets(1) === null);
st.selected = new Set([1, 2]);
ck('two ticked: the edit reaches both', JSON.stringify(BulkEdit.targets(1)) === '[1,2]', JSON.stringify(BulkEdit.targets(1)));
ck('an edit on an item that is not ticked reaches only itself', BulkEdit.targets(3) === null);
mobile = true;
ck('never on a phone', BulkEdit.targets(1) === null);
mobile = false;
st.selected = new Set([1, 2, 11]);
ck('a top-level edit leaves the ticked sub-item out', JSON.stringify(BulkEdit.targets(1)) === '[1,2]', JSON.stringify(BulkEdit.targets(1)));
ck('a lone ticked sub-item among top-level rows is a single edit', BulkEdit.targets(11) === null);
st.selected = new Set([1, 2, 11, 12]);
ck('a sub-item edit reaches the ticked sub-items only', JSON.stringify(BulkEdit.targets(11)) === '[11,12]', JSON.stringify(BulkEdit.targets(11)));

/* ── which columns ── */
const refused = ['mirror', 'connect', 'formula', 'files', 'created_at', 'created_by', 'item_id'];
ck('the page refuses exactly the types the server refuses',
   JSON.stringify([...BULK_UNWRITABLE_TYPES].sort()) === JSON.stringify([...refused].sort()),
   JSON.stringify(BULK_UNWRITABLE_TYPES));
st.selected = new Set([1, 2]);
st.board.columns = refused.map(t => ({id: 'c_' + t, type: t}))
  .concat([{id: 'c_text', type: 'text'}, {id: 'c_date', type: 'date'}]);
for (const t of refused) ck(`a ${t} column stays a single-item edit`, BulkEdit.cellApplies(1, 'c_' + t) === false);
ck('a text column is written in bulk', BulkEdit.cellApplies(1, 'c_text') === true);
ck('a date column is written in bulk', BulkEdit.cellApplies(1, 'c_date') === true);
ck('an unknown column is not', BulkEdit.cellApplies(1, 'c_nope') === false);
st.selected = new Set([1]);
ck('no bulk write with one item ticked', BulkEdit.cellApplies(1, 'c_text') === false);

/* ── a picker open on the row: held, then one request with the final value ── */
reset();
st.selected = new Set([1, 2]);
pops = [{_anchor: {tid: 1}}];
await BulkEdit.run(1, 'col:c_people', [5], 'c_people');
await BulkEdit.run(1, 'col:c_people', [5, 6], 'c_people');
await BulkEdit.run(1, 'col:c_people', [6], 'c_people');
await sleep(800);
ck('nothing is sent while the picker is open, even past the quiet period', bulkCalls().length === 0, bulkCalls().length);
pops = [];
await sleep(900);
ck('after the picker closes, exactly one request goes', bulkCalls().length === 1, bulkCalls().length);
ck('…carrying the final value', bulkCalls()[0] && JSON.stringify(bulkCalls()[0].body.value) === '[6]',
   bulkCalls()[0] && JSON.stringify(bulkCalls()[0].body));
ck('…to every ticked item', bulkCalls()[0] && JSON.stringify(bulkCalls()[0].body.task_ids) === '[1,2]');
ck('…on the edited board', bulkCalls()[0] && bulkCalls()[0].url === '/api/boards/7/bulk-update');

/* a picker on some OTHER row does not hold this one */
reset();
st.selected = new Set([1, 2]);
pops = [{_anchor: {tid: 3}}];
await BulkEdit.run(1, 'status', 'done', 'status');
ck('a picker on another row does not hold the write', bulkCalls().length === 1, bulkCalls().length);

/* ── never two in flight ── */
reset();
st.selected = new Set([1, 2]);
let open; gate = {promise: new Promise(r => { open = r; })};
const a = BulkEdit.run(1, 'status', 'done', 'status');
const b = BulkEdit.run(1, 'priority', 'high', 'priority');
const c = BulkEdit.run(1, 'priority', 'low', 'priority');
await sleep(30);
ck('the second edit waits while the first is in flight', bulkCalls().length === 1 && inflight === 1,
   `${bulkCalls().length} sent, ${inflight} in flight`);
open(); gate = null;
await Promise.all([a, b, c]);
await sleep(10);
ck('never more than one bulk request in flight', maxInflight === 1, maxInflight);
ck('a newer value for a waiting edit replaces it — two requests, not three', bulkCalls().length === 2, bulkCalls().length);
ck('…and the one sent carries the newer value', bulkCalls()[1] && bulkCalls()[1].body.value === 'low',
   bulkCalls()[1] && JSON.stringify(bulkCalls()[1].body));

/* ── the toast's undo goes to the batch's own board ── */
reset();
st.selected = new Set([1, 2]);
await BulkEdit.run(1, 'status', 'done', 'status');
const act = actions[actions.length - 1];
ck('a written batch offers an undo', !!(act && act.o && act.o.label && act.o.onAction));
st.board = {id: 9, columns: []};               // the person has moved to another board
if (act && act.o && act.o.onAction) await act.o.onAction();
const undoCall = calls.find(x => /\/undo$/.test(x.url));
ck('the undo goes to the board the batch was written on',
   !!undoCall && undoCall.url.startsWith('/api/boards/7/bulk-update/'), undoCall && undoCall.url);

/* ── the folded log line ── */
const weird = "ab'c\"d)";
const row = (tid, extra = {}) => ({id: tid * 10, action: 'update', field: 'status', old: 'todo', new: 'done',
  task_id: tid, task_title: 'פריט ' + tid, user_id: 1, user_name: 'משה', created_at: '2027-01-01T10:00:00',
  batch: weird, batch_size: 5, batch_undo: null, can_undo_batch: true, ...extra});
BoardLog._folds = new Map();
BoardLog._cursor = null;
const folded = BoardLog.fold([row(1), row(2), {id: 99, action: 'update', field: 'title', task_id: 3}]);
ck('the batch rows fold into one line, a plain row passes through',
   folded.length === 2 && folded[0].fold && folded[0].rows.length === 2 && !folded[1].fold, JSON.stringify(folded.map(f => !!f.fold)));
const html = BoardLog.batchLineHTML(folded[0]);
const undoBtn = /<button[^>]*class="lg-undo"[^>]*>/.exec(html);
ck('the line offers "בטל הכל"', !!undoBtn && html.includes('בטל הכל'));
ck('the button carries the batch key in a data- attribute',
   !!undoBtn && undoBtn[0].includes(`data-fold="${esc('b' + weird)}"`), undoBtn && undoBtn[0]);
const onclicks = [...html.matchAll(/onclick="([^"]*)"/g)].map(m => m[1]);
ck('no inline onclick carries the server\'s batch string',
   onclicks.length > 0 && onclicks.every(o => !o.includes('ab') && !o.includes('&#39;') && !o.includes("'")),
   JSON.stringify(onclicks));
ck('no "ועוד N" note when the log has no more pages', !html.includes('ועוד'), html.match(/ועוד[^<]*/));
BoardLog._cursor = 'next';
const paged = BoardLog.batchLineHTML(folded[0]);
ck('…while there is a next page the note says how many are still to come',
   paged.includes('ועוד 3 בעמודים הבאים'), paged.match(/lg-batch-more[^<]*/));
BoardLog._cursor = null;
const off = BoardLog.batchLineHTML(BoardLog.fold([row(4, {batch: 'zz', can_undo_batch: false})])[0]);
ck('no "בטל הכל" when no row offers the undo', !off.includes('class="lg-undo"'));
const undoLine = BoardLog.fold([row(5, {batch: null, action: 'undo', batch_undo: 'yy', can_undo_batch: false})]);
ck('the undo rows fold into a line of their own, with no undo on it',
   undoLine[0].fold && undoLine[0].undo && !BoardLog.batchLineHTML(undoLine[0]).includes('class="lg-undo"'));

/* "בטל הכל" undoes the batch it was drawn for, on the board in view */
reset();
st.board = {id: 7, columns: []};
BoardLog._folds = new Map();
BoardLog.fold([row(1), row(2)]);
const btn = {dataset: {fold: 'b' + weird}, disabled: false, setAttribute(){}};
await BoardLog.undoBatch(btn);
const u2 = calls.find(x => /\/undo$/.test(x.url));
ck('"בטל הכל" sends the undo for its own batch',
   !!u2 && u2.url === '/api/boards/7/bulk-update/' + encodeURIComponent(weird) + '/undo', u2 && u2.url);
ck('…and reads the log again', BoardLog.rendered >= 1);

/* ── the built-in אחראים goes through the same door ──
   Its circles write through a route of their own, one person at a time, and
   were the one column a bulk edit skipped (asked for 2026-12-03, "בכל סוג
   עמודה"). With several ticked, the toggle sends the whole set the edited
   item ends up with; with one ticked it is the single route, as before. */
reset();
const fnSrc = name => { const m = new RegExp(`\\nasync function ${name}\\(([^)]*)\\)\\{[\\s\\S]*?\\n\\}`).exec(src);
                        if (!m) throw new Error(name + ' not found'); return m[0]; };
const togglePerson = new Function(...names, 'BulkEdit', 'meId', fnSrc('togglePerson') + '\nreturn togglePerson;')
  (...names.map(k => stubs[k]), BulkEdit, () => 1);
tasks.set(1, {id: 1, parent_id: null, assignees: [{id: 5}]});
st.selected = new Set([1, 2]);
await togglePerson(1, 6, true);
let ab = bulkCalls().find(c => c.body.field === 'assignees');
ck('adding a person on a ticked item sends one bulk edit for all of them',
   !!ab && JSON.stringify(ab.body.task_ids) === '[1,2]', ab && JSON.stringify(ab.body));
ck('…carrying the whole set the edited item ends up with', ab && JSON.stringify(ab.body.value) === '[5,6]',
   ab && JSON.stringify(ab.body.value));
reset();
await togglePerson(1, 5, false);
ab = bulkCalls().find(c => c.body.field === 'assignees');
// the item already shows the 6 the click above added, so taking 5 off leaves 6
ck('removing one sends the set without them', ab && JSON.stringify(ab.body.value) === '[6]', ab && JSON.stringify(ab.body));
/* two quick clicks while the picker is open: the second builds on the
   first, so both people go, in one request */
reset();
tasks.set(1, {id: 1, parent_id: null, assignees: [{id: 5}]});
st.selected = new Set([1, 2]);
pops = [{_anchor: {tid: 1}}];
await togglePerson(1, 6, true);
await togglePerson(1, 7, true);
ck('the edited item shows both at once', JSON.stringify(tasks.get(1).assignees.map(a => a.id)) === '[5,6,7]',
   JSON.stringify(tasks.get(1).assignees));
pops = [];
await sleep(900);
ab = bulkCalls().filter(c => c.body.field === 'assignees');
ck('…and one request carries both people', ab.length === 1 && JSON.stringify(ab[0].body.value) === '[5,6,7]',
   JSON.stringify(ab.map(c => c.body.value)));
reset();
st.selected = new Set([1]);
await togglePerson(1, 6, true);
ck('one item ticked: the single route, and no bulk edit',
   bulkCalls().length === 0 && calls.some(c => c.url === '/api/tasks/1/assignees'), JSON.stringify(calls.map(c => c.url)));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
