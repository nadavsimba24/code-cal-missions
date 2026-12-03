/* A narrowed parent draws only the sub-items the filter left, and its badge
   says "shown/total". Driven by tests/test_sub_badge_counts_the_cut.py.

   Reported 2026-12-03 beside monday's "2/7": a view filtered by אחראי showed
   a parent with all seven of its sub-items on a board the browser filters
   itself, and the badge said 7 — nothing told the five apart from the two.

   Runs the real itemRow, filteredSubs, panelSubs, rowCut, searchedSubs and
   applyFilters out of index.html, with the board's other machinery stubbed. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

const grab = name => {
  const m = new RegExp(`\\n(?:async )?function ${name}\\(([^)]*)\\)\\{[\\s\\S]*?\\n\\}`).exec(src);
  if (!m) throw new Error('not found: ' + name);
  return m[0];
};

let pass = 0, fail = 0;
const ck = (n, c, x = '') => { c ? (pass++, console.log('  OK   ' + n))
                                 : (fail++, console.log('  FAIL ' + n + (x ? '  → ' + x : ''))); };

const DANA = 5, OTHER = 6;
const sub = (id, who) => ({id, title: 'תת ' + id, status: 'todo', assignees: who ? [{id: who}] : []});
// a parent nobody is assigned to, two of whose seven sub-items are Dana's
const PARENT = {id: 1, title: 'מעבר לפורטל ספקים', group_id: 3, comment_count: 0, assignees: [],
                subtasks: [sub(11, DANA), sub(12, OTHER), sub(13, DANA), sub(14), sub(15, OTHER),
                           sub(16), sub(17)]};
// a parent that is Dana's own, none of whose sub-items are
const OWN = {id: 2, title: 'של דנה', group_id: 3, comment_count: 0, assignees: [{id: DANA}],
             subtasks: [sub(21, OTHER), sub(22)]};
// neither
const NONE = {id: 3, title: 'של אחר', group_id: 3, comment_count: 0, assignees: [{id: OTHER}],
              subtasks: [sub(31, OTHER)]};

const st = {board: {id: 1, groups: [{id: 3, color: '#579bfc'}], my_role: 'admin',
                    tasks: [PARENT, OWN, NONE]},
            openSubs: new Set(), selected: new Set(),
            filters: {q: '', people: [], status: '', priority: '', sort: '', adv: null, advIds: null}};
const Paged = {on: false, rows: []};
let panelGot = null;
const env = {
  st, Paged,
  esc: x => String(x == null ? '' : x),
  canEditItem: () => true, isBoardAdmin: () => true, totalCols: () => 5,
  rowCellsAfterItem: () => '<td class="cell"></td>',
  subPanelHTML: (t, subs) => { panelGot = subs.map(s => s.id); return '<<<PANEL>>>'; },
  findAnyTask: () => null,
  filterMode: () => 'client',
  advCount: n => (n && n.rules ? n.rules.length : 0),
  advMatch: () => true, statusKeyOf: t => t.status, priorityKeyOf: () => '',
  linkIdsOf: () => [], linkNamesOf: () => [], searchRow: () => false,
  advDisagreed: () => {}, IS_ITEM_ID: /^\d{3,}$/,
};
const names = Object.keys(env);
const lib = new Function(...names,
  grab('chatStaleDays') + grab('chatIdleDays') + grab('chatBtnHTML')
  + 'const _subsKept=new Set();'
  + grab('rowCut') + grab('filteredSubs') + grab('subsCutOn') + grab('keepSubShown') + grab('bumpSubTotal')
  + grab('panelSubs') + grab('searchedSubs')
  + grab('sortedSubs') + grab('itemRow') + grab('applyFilters') + grab('byPosition')
  + '; return {itemRow, filteredSubs, panelSubs, applyFilters, keepSubShown, bumpSubTotal};'
).apply(null, names.map(n => env[n]));

const badge = html => { const m = /class="sub-badge([^"]*)"[^>]*title="([^"]*)"[\s\S]*?<\/i> ([^<]*)<\/span>/.exec(html);
                        return m ? {cls: m[1], title: m[2], text: m[3].trim()} : null; };

// ── nothing filtering: the whole count, as before ──
let b = badge(lib.itemRow(PARENT, '#579bfc'));
ck('with no filter the badge counts every sub-item', b && b.text === '7' && !b.cls.includes('cut'), JSON.stringify(b));

// ── a view filtered by אחראי = Dana ──
st.filters.people = [DANA];
const shown = lib.applyFilters(st.board.tasks).map(t => t.id);
ck('the unassigned parent stays, for the sub-items that are Dana\'s', shown.includes(1), JSON.stringify(shown));
ck('…Dana\'s own item stays', shown.includes(2));
ck('…and an item with nothing of Dana\'s goes', !shown.includes(3));

b = badge(lib.itemRow(PARENT, '#579bfc'));
ck('the badge says 2/7', b && b.text === '2/7', JSON.stringify(b));
ck('…is marked as cut', b && b.cls.includes('cut'));
ck('…and says it in words', b && b.title.includes('מוצגים 2 מתוך 7'), b && b.title);

st.openSubs.add(1);
panelGot = null;
lib.itemRow(PARENT, '#579bfc');
ck('the open panel draws only Dana\'s two', JSON.stringify(panelGot) === '[11,13]', JSON.stringify(panelGot));

b = badge(lib.itemRow(OWN, '#579bfc'));
ck('a parent that matched while none of its children did reads 0/2', b && b.text === '0/2', JSON.stringify(b));

// ── the server's answer, when it is in, decides which children ──
const ids = new Set([1, 2]);
ids.subs = {'1': [13], '2': []};
st.filters.advIds = ids;
ck('the server\'s per-parent list is what is drawn',
   JSON.stringify(lib.filteredSubs(PARENT, PARENT.subtasks).map(s => s.id)) === '[13]');
st.filters.advIds = null;

// ── a board the server pages: the rows arrive narrowed, with the total ──
Paged.on = true;
const PAGED = {id: 9, title: 'דף', group_id: 3, comment_count: 0, subtasks: [sub(91, DANA), sub(92, DANA)], sub_total: 7};
b = badge(lib.itemRow(PAGED, '#579bfc'));
ck('a paged row reads its shown children against sub_total', b && b.text === '2/7', JSON.stringify(b));
Paged.on = false;

// ── a sub-item made under a filtered parent stays drawn ──
PARENT.subtasks.push(sub(18));                 // «תת-פריט חדש»: nobody's
lib.keepSubShown(18);
ck('a sub-item just made is drawn although the filter would hide it',
   lib.filteredSubs(PARENT, PARENT.subtasks).map(s => s.id).includes(18));
b = badge(lib.itemRow(PARENT, '#579bfc'));
ck('…and counted among the shown: 3/8', b && b.text === '3/8', JSON.stringify(b));

// ── an older view: the toolbar's person beside the tree ──
const both = new Set([1]);
both.subs = {'1': [11, 12, 13]};               // the tree alone let 12 (not Dana's) through
st.filters.advIds = both;
st.filters.adv = {op: 'and', rules: [{field: 'status', op: 'is', v: 'todo'}]};
ck('the server\'s list is still held to the toolbar\'s person',
   JSON.stringify(lib.filteredSubs(PARENT, PARENT.subtasks).map(s => s.id)) === '[11,13,18]',
   JSON.stringify(lib.filteredSubs(PARENT, PARENT.subtasks).map(s => s.id)));
st.filters.advIds = null; st.filters.adv = null;

// ── a paged board with nothing cutting: no fraction, whatever sub_total says ──
st.filters.people = [];
Paged.on = true;
const STALE = {id: 8, title: 'אחרי מחיקה', group_id: 3, comment_count: 0,
               subtasks: [sub(81), sub(82)], sub_total: 3};   // one deleted, total a step behind
b = badge(lib.itemRow(STALE, '#579bfc'));
ck('no filter, a stale sub_total: the badge is a count, not a cut', b && !b.cls.includes('cut') && b.text === '3',
   JSON.stringify(b));
lib.bumpSubTotal(STALE, -1);
ck('…and a deletion moves sub_total with it', STALE.sub_total === 2);

// ── the search finds, it does not cut: its narrowing is not counted ──
st.filters.q = 'תת 91';
b = badge(lib.itemRow(PAGED, '#579bfc'));
ck('a search alone on a paged board is no fraction either', b && !b.cls.includes('cut'), JSON.stringify(b));
Paged.on = false;
b = badge(lib.itemRow(PARENT, '#579bfc'));
ck('a search alone leaves the badge at the whole count', b && b.text === '8', JSON.stringify(b));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
