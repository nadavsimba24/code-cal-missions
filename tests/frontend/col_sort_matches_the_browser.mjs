/* The server's column sort puts every pair of rows in the browser's order.

   Past filter_client_max the browser holds the server's answer one page at a
   time, and still re-sorts what it holds with its own colCompare (applyFilters)
   so a header click reorders the screen at once. The pages only stitch
   together if both sides agree on EVERY pair: one pair the server orders
   differently is a row that jumps at a page boundary, or a row shown twice and
   another never shown.

   So this harness takes the server's stitched answer — written to a JSON file
   by tests/test_a_column_sort_orders_the_whole_board_not_the_page.py and passed
   as argv[2] — and sorts the same rows with index.html's real sortVal /
   colCompare, lifted out of the file, not transcribed. The expected order is
   what the browser does: a stable sort of the board's own order by
   `colCompare * (desc ? -1 : 1)`, with groups kept in board order.

   The JSON: {base:[ids in board order], users, board:{statuses, priorities,
   columns}, titles:{far id: title}, keys:[{key, dir, applied, ids, rows, ld}]} */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const lines = html.split('\n');

const dataPath = process.argv[2];
if (!dataPath) { console.log('usage: node col_sort_matches_the_browser.mjs <answer.json>'); process.exit(2); }
const out = JSON.parse(fs.readFileSync(dataPath, 'utf8'));

// from the line matching `re`, until its braces balance
function grab(re){
  const i = lines.findIndex(l => re.test(l));
  if (i < 0) throw new Error('not found in index.html — has it changed? ' + re);
  let depth = 0, started = false; const got = [];
  for (let k = i; k < lines.length; k++){
    const l = lines[k]; got.push(l);
    for (const ch of l){ if (ch === '{'){ depth++; started = true; } else if (ch === '}') depth--; }
    if (started && depth <= 0) break;
  }
  return got.join('\n');
}

const fstart = lines.findIndex(l => /^const FORMULA_FUNCS = \{/.test(l));
const fend = lines.findIndex((l, i) => i > fstart && /^function evalFormula/.test(l));
if (fstart < 0 || fend < 0) throw new Error('FORMULA_FUNCS / evalFormula not found');
let src = grab(/^const STATUS = \{/) + '\n' + grab(/^const PRIORITY = \{/);
src += '\nconst STATUS_OPTS=[{label:"בוצע"},{label:"בטיפול"},{label:"תקוע"},{label:"הקפאה"},{label:"בוטל"}];\n';
for (const n of ['boardStatusList', 'boardPriorityList', 'statusKeyOf', 'priorityKeyOf', 'statusOrder',
                 'prioOrder', 'colStatusOrder', 'statusColOpts', 'customSortVal', 'connectIsMulti',
                 'sortVal', 'colCompare', 'linkText', 'evalFormula', 'cellValue'])
  src += '\n' + grab(new RegExp('^function ' + n + '\\('));
src += '\n' + lines.slice(fstart, fend).join('\n');

const st = {users: out.users, board: {...out.board, link_display: {}}, linkCache: {}};
for (const [id, t] of Object.entries(out.titles || {})) st.linkCache[id] = {title: t};
const SORT = new Function('st', 'customColumns', 'linkInfo',
  src + '\nreturn {sortVal, colCompare};')(st, () => st.board.columns, id => st.linkCache[id]);

let pass = 0, fail = 0;
const ck = (n, c, x = '') => { c ? (pass++, console.log('  OK   ' + n))
                                 : (fail++, console.log('  FAIL ' + n + (x ? '  → ' + x : ''))); };

ck('the answer has keys to check', (out.keys || []).length > 0);
for (const k of out.keys){
  const name = k.key + ' ' + k.dir;
  if (!k.applied){ ck(name + ': the server applied the sort', false, 'col_sort came back null'); continue; }
  st.board.link_display = k.ld || {};
  const rows = out.base.map(id => k.rows[String(id)]);
  if (rows.some(r => !r)){ ck(name + ': every row of the board came back', false); continue; }
  const s = k.dir === 'desc' ? -1 : 1;
  const sorted = rows.slice().sort((a, b) => SORT.colCompare(a, b, k.key) * s);
  const gidx = {};
  out.base.forEach(id => { const g = String(k.rows[String(id)].group_id);
                           if (!(g in gidx)) gidx[g] = Object.keys(gidx).length; });
  const want = sorted.slice().sort((a, b) => gidx[String(a.group_id)] - gidx[String(b.group_id)]).map(r => r.id);
  let first = -1;
  for (let i = 0; i < want.length; i++) if (want[i] !== k.ids[i]){ first = i; break; }
  if (first < 0 && want.length !== k.ids.length) first = Math.min(want.length, k.ids.length);
  let why = '';
  if (first >= 0){
    const a = k.rows[String(want[first])], b = k.rows[String(k.ids[first])];
    why = `at ${first}: browser has ${want[first]} (${JSON.stringify(a && SORT.sortVal(a, k.key))}), `
        + `server has ${k.ids[first]} (${JSON.stringify(b && SORT.sortVal(b, k.key))})`;
  }
  ck(name + ': the server order is colCompare\'s order', first < 0, why);
}

console.log(`\n${pass} passed, ${fail} failed`);
if (fail) process.exit(1);
