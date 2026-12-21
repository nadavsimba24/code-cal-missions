/* The chart editor's split list offers the board's own columns.
 *
 * monday's "פורטפוליו" chart — contracts by month, stacked by authority —
 * stacks by a status column of the board, and the split here offered only
 * group, status, person and source board, so the chart could not be built.
 * The server half is tests/test_a_chart_stacks_by_a_board_column.py; this is
 * Dash.Editor, lifted out of index.html and run headless. What it pins:
 *
 *  · the split list offers the board's groupable columns, and not the one
 *    the chart is already grouped by (the server refuses that split);
 *  · picking a column sets chart.split AND writes the mapping for every
 *    source board — the column has a different id on each, and without the
 *    mapping the server cannot find it on the second board;
 *  · moving the dimension onto the split column lets the split go, rather
 *    than leaving a save the server will refuse;
 *  · a "קישור בין לוחות" column is groupable too — prod's "פורטפוליו" stacks
 *    by «לקוחות», a link to the customers board — so the board loader puts
 *    it in `dims` and the split list offers it (server half:
 *    tests/test_a_chart_stacks_by_a_linked_board.py).
 *
 * Driven by tests/test_a_chart_stacks_by_a_board_column.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

const esc = s=>(s==null?'':String(s)).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const from = src.indexOf('Dash.Editor = {');
if(from < 0){ console.log('  FAIL Dash.Editor not found in index.html'); process.exit(1); }
const code = src.slice(from, src.indexOf('\n};', from) + 3);

let html = '';
const stub = () => {};
/* api() is what Dash.Editor.cols() reads the source boards through; a test
   below points it at a canned board. */
let apiImpl = async () => { throw new Error('no api in this harness'); };
const Dash = {fmt: m => String(m.result), chartBody: () => '<chart/>',
              listBody: () => '<list/>', _onBoard: false,
              onBoard(){ return this._onBoard; }};
new Function('esc','Dash','document','setHTML','showModal','closeModals','toast','api','st',
  code + '\nreturn 0;')(
  esc, Dash, {getElementById: id => (id === 'dw-body' ? {} : null)},
  (_el, h) => { html = h; }, stub, stub, stub, (...a) => apiImpl(...a), {});
const E = Dash.Editor;

let pass = 0, fail = 0;
const ck = (n, c, x='') => { c ? (pass++, console.log('  OK   ' + n))
                               : (fail++, console.log('  FAIL ' + n + (x ? '  → ' + x : ''))); };

for(const m of ['splitColumns','split','mapCol','dim','dimColumns'])
  ck(`Dash.Editor has ${m}()`, typeof E[m] === 'function');

/* Two source boards, each with its own "תאריך חוזה" and "רשות" — same title
   and kind, different ids, which is how two boards hold "the same" column.
   The text column is not groupable and is not in `dims` (the loader filters
   it out); it is in `cols` so a slip that read the wrong list would show. */
const north = {name:'חוזים צפון', cols:[{id:'n_note', title:'הערה', type:'text'}], dates:[],
  dims:[{id:'n_date', title:'תאריך חוזה', type:'date'},
        {id:'n_city', title:'רשות', type:'status'},
        {id:'n_owner', title:'אחראי חוזה', type:'people'},
        {id:'n_only', title:'רק בצפון', type:'dropdown'}]};
const south = {name:'חוזים דרום', cols:[], dates:[],
  dims:[{id:'s_city', title:'רשות', type:'status'},
        {id:'s_date', title:'תאריך חוזה', type:'date'},
        {id:'s_owner', title:'אחראי חוזה', type:'people'}]};

function open(sources){
  Dash._onBoard = false;
  Dash.d = {id:1, config_version:1, can_edit:true,
            sources: sources.map(b => ({board_id:b, groups:null}))};
  E.boards = {7: north, 8: south};
  E.draft = E.blank();
  E.draft.type = 'chart';
  E.draft.sources = sources.map(b => ({board_id:b, groups:null}));
  E.draft.chart = {type:'stacked'};
  E.draft.mapping = {};
}
const ids = xs => xs.map(c => c.id).sort().join(',');

// ── the list ──
open([7, 8]);
ck('with no dimension, every column both boards share is offered as a split',
   ids(E.splitColumns()) === 'n_city,n_date,n_owner', ids(E.splitColumns()));
ck('…and a column only one board has is not',
   !E.splitColumns().some(c => c.id === 'n_only'));
ck('…nor a text column', !E.splitColumns().some(c => c.type === 'text'));

E.dim('n_date');
ck('the dimension is set to the date column', E.draft.chart.dimension === 'n_date');
ck('…and is no longer offered as the split',
   ids(E.splitColumns()) === 'n_city,n_owner', ids(E.splitColumns()));

// ── what is drawn ──
html = ''; E.paint();
const splitSel = html.slice(html.indexOf('Dash.Editor.split(this.value)'));
const splitBox = splitSel.slice(0, splitSel.indexOf('</select>'));
ck('the split <select> has a "עמודות הלוח" group', splitBox.includes('<optgroup label="עמודות הלוח">'));
ck('…listing the city column', splitBox.includes('value="n_city"') && splitBox.includes('>רשות<'));
ck('…and not the column the bars are grouped by', !splitBox.includes('value="n_date"'));
ck('…and still the built-in splits', splitBox.includes('value="group"'));

// ── picking one ──
E.split('n_city');
ck('picking the city sets chart.split to it', E.draft.chart.split === 'n_city');
ck('…and maps it on the first board', (E.draft.mapping['7'] || {}).n_city === 'n_city',
   JSON.stringify(E.draft.mapping));
ck('…and on the second, to that board\'s own column',
   (E.draft.mapping['8'] || {}).n_city === 's_city', JSON.stringify(E.draft.mapping));
ck('…keeping the dimension\'s mapping beside it',
   (E.draft.mapping['8'] || {}).n_date === 's_date', JSON.stringify(E.draft.mapping));
html = ''; E.paint();
ck('the drawn split list shows the city as chosen',
   /<option value="n_city"\s+selected>/.test(html.slice(html.indexOf('Dash.Editor.split(this.value)'))));

// ── clearing it ──
E.split('');
ck('choosing no split removes chart.split', !('split' in E.draft.chart));
E.split('n_city');

// ── the dimension moves onto it ──
E.dim('n_city');
ck('moving the dimension onto the split column drops the split',
   !('split' in E.draft.chart), JSON.stringify(E.draft.chart));
ck('…and the dimension is the city', E.draft.chart.dimension === 'n_city');
ck('…which is now the one column not offered as a split',
   ids(E.splitColumns()) === 'n_date,n_owner', ids(E.splitColumns()));

// a dimension change that does NOT collide leaves the split alone
E.split('n_owner');
E.dim('n_date');
ck('a dimension change onto another column keeps the split',
   E.draft.chart.split === 'n_owner', JSON.stringify(E.draft.chart));

// ── one board: its own columns, mapped to themselves ──
open([8]);
E.split('s_city');
ck('on one board the split maps the column to itself',
   JSON.stringify(E.draft.mapping) === '{"8":{"s_city":"s_city"}}', JSON.stringify(E.draft.mapping));

// ── a connect column, through the board loader ──
/* The loader is where a column kind is let into the split list at all:
   splitColumns() only reads `dims`. So this goes through cols() with the
   board as the server returns it, not a hand-built `dims`. */
const portfolio = {name:'פורטפוליו', columns:[
  {id:'p_date', title:'תאריך חוזה', type:'date'},
  {id:'p_cust', title:'לקוחות', type:'connect', connect:{board_ids:[9]}},
  {id:'p_note', title:'הערה', type:'text'},
  {id:'p_mirror', title:'עיר הלקוח', type:'mirror'}]};
apiImpl = async url => {
  if(url === '/api/boards/11') return portfolio;
  throw new Error('unexpected api call ' + url);
};
Dash.d = {id:2, config_version:1, can_edit:true, sources:[{board_id:11, groups:null}]};
const loaded = await E.cols();
const dimsOf = ((loaded[11] || {}).dims || []).map(c => c.id).sort().join(',');
ck('the board loader lets a connect column into the groupable columns',
   dimsOf.split(',').includes('p_cust'), dimsOf);
ck('…and still not a text or a mirror column',
   !dimsOf.split(',').includes('p_note') && !dimsOf.split(',').includes('p_mirror'), dimsOf);

E.boards = loaded;
E.draft = E.blank();
E.draft.type = 'chart';
E.draft.sources = [{board_id:11, groups:null}];
E.draft.chart = {type:'stacked'};
E.draft.mapping = {};
E.dim('p_date');
ck('with the months on the axis, «לקוחות» is offered as the split',
   ids(E.splitColumns()) === 'p_cust', ids(E.splitColumns()));
html = ''; E.paint();
const connSel = html.slice(html.indexOf('Dash.Editor.split(this.value)'));
const connBox = connSel.slice(0, connSel.indexOf('</select>'));
ck('…and drawn in the split <select>',
   connBox.includes('value="p_cust"') && connBox.includes('>לקוחות<'), connBox.slice(0, 400));
E.split('p_cust');
ck('picking «לקוחות» sets chart.split to it', E.draft.chart.split === 'p_cust');
ck('…and maps it on the board, beside the date',
   JSON.stringify(E.draft.mapping) === '{"11":{"p_date":"p_date","p_cust":"p_cust"}}',
   JSON.stringify(E.draft.mapping));
E.dim('p_cust');
ck('the bars can be grouped by «לקוחות» too, letting the split go',
   E.draft.chart.dimension === 'p_cust' && !('split' in E.draft.chart),
   JSON.stringify(E.draft.chart));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
