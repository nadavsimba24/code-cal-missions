/* A column header's sort is part of the question a large board asks.

   Past filter_client_max the rows on screen are the server's answer, fifty at
   a time. A header click used to reorder only those fifty, because the order
   never travelled: Paged.query() carried the filters and nothing else, so
   page one was the first fifty rows by position sorted against themselves,
   and page two repeated and skipped. Now Paged.query() carries

     · sort      — the toolbar's מיון, from st.filters.sort ('' when none)
     · col_sort  — the header's arrows, from st.colSort, as {key, dir} with
                   dir normalised to 'asc' | 'desc', or null with no key

   and because refreshToolbar re-asks exactly when JSON.stringify(Paged.query())
   differs from the question last sent, a header click must CHANGE that string
   or the board would sit on the old order. The re-ask block is lifted
   verbatim out of refreshToolbar, as filter_reasks_only_on_a_new_question.mjs
   does, so a change to it is a change to what this covers.

   Driven by tests/test_col_sort_travels_in_the_paged_question.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

function cut(start, end, what){
  const i = src.indexOf(start);
  if (i < 0) throw new Error('not found — has ' + what + ' changed? ' + start);
  const j = src.indexOf(end, i);
  if (j < 0) throw new Error('no end for ' + what);
  return src.slice(i, j + end.length);
}

let pass = 0, fail = 0;
const ck = (n, c, x = '') => { c ? (pass++, console.log('  OK   ' + n))
                                 : (fail++, console.log('  FAIL ' + n + (x ? '  → ' + x : ''))); };

const PAGED = cut('const Paged = {', '\n};', 'Paged');
const REASK = cut("  if(st.board && filterMode()==='server'){", '\n  }', 'the re-ask');

function harness(){
  const sent = [];
  const timers = [];
  const env = {
    st: {board: {id: 7, tasks: [], item_count: 900, filter_client_max: 300},
         filters: {q: '', people: [], status: '', priority: '', sort: '', links: null, adv: null},
         colSort: null},
    document: {getElementById: () => null},
    advQuery: node => ({filter: node, today: '2026-11-29', tz_offset: 120, ids_only: true}),
    withMe: b => b,
    toast: () => {},
    renderView(){}, refreshToolbar(){},
    setTimeout: (fn, ms) => { timers.push({fn, ms}); return timers.length; },
    clearTimeout: () => {},
    api(_p, opt){
      sent.push(JSON.parse(JSON.stringify(opt.body)));
      return Promise.resolve({items: [], next_offset: 0, has_more: false, matched: 0, total: 0});
    },
  };
  const keys = Object.keys(env);
  const made = new Function(...keys, 'filterMode', 'filtersActive',
    'let _pagedTimer=null;\n' + PAGED + '\n' +
    'function REASK_FN(){\n' + REASK + '\n}\n' +
    'return {Paged, REASK_FN};')
    (...keys.map(k => env[k]), () => 'server', () => true);
  return {...made, st: env.st, sent, timers};
}

// ── col_sort, from st.colSort ─────────────────────────────────────────────
{
  const h = harness();
  const q = () => h.Paged.query();

  ck('no header sort → col_sort is null', q().col_sort === null, JSON.stringify(q().col_sort));
  h.st.colSort = {key: '', dir: 'asc'};
  ck('…an empty key is no sort either', q().col_sort === null, JSON.stringify(q().col_sort));
  h.st.colSort = {dir: 'asc'};
  ck('…nor is a dir with no key', q().col_sort === null, JSON.stringify(q().col_sort));

  h.st.colSort = {key: 'due', dir: 'asc'};
  ck('an ascending header sort travels as asc',
     JSON.stringify(q().col_sort) === '{"key":"due","dir":"asc"}', JSON.stringify(q().col_sort));
  h.st.colSort = {key: 'c_txt', dir: 'desc'};
  ck('a descending one as desc, custom column ids too',
     JSON.stringify(q().col_sort) === '{"key":"c_txt","dir":"desc"}', JSON.stringify(q().col_sort));
  for (const d of [undefined, null, 'DESC', 'ASC', 'up', 1]){
    h.st.colSort = {key: 'item', dir: d};
    ck('dir ' + JSON.stringify(d) + ' is normalised to desc',
       JSON.stringify(q().col_sort) === '{"key":"item","dir":"desc"}', JSON.stringify(q().col_sort));
  }
  h.st.colSort = {key: 'item', dir: 'asc', extra: 'x'};
  ck('only key and dir go out',
     JSON.stringify(Object.keys(q().col_sort)) === '["key","dir"]', JSON.stringify(q().col_sort));
  ck('the paged question still asks for rows, not ids', q().ids_only === false);
}

// ── sort, from st.filters.sort ────────────────────────────────────────────
{
  const h = harness();
  ck('no toolbar sort → sort is ""', h.Paged.query().sort === '', JSON.stringify(h.Paged.query().sort));
  h.st.filters.sort = 'due';
  ck('the toolbar sort travels', h.Paged.query().sort === 'due', JSON.stringify(h.Paged.query().sort));
  delete h.st.filters.sort;
  ck('…and a missing one is ""', h.Paged.query().sort === '');
  h.st.filters.sort = 'title'; h.st.colSort = {key: 'due', dir: 'asc'};
  const both = h.Paged.query();
  ck('both travel together — the server decides which wins',
     both.sort === 'title' && both.col_sort && both.col_sort.key === 'due', JSON.stringify(both));
}

// ── a header click changes the question, so it re-asks ───────────────────
{
  const h = harness();
  const s = () => JSON.stringify(h.Paged.query());
  const none = s();
  h.st.colSort = {key: 'due', dir: 'asc'};
  const asc = s();
  h.st.colSort = {key: 'due', dir: 'desc'};
  const desc = s();
  h.st.colSort = {key: 'item', dir: 'desc'};
  const other = s();
  ck('a header click changes the question', none !== asc);
  ck('…flipping the arrow changes it', asc !== desc);
  ck('…another column changes it', desc !== other);
  h.st.colSort = {key: 'item', dir: 'desc'};
  ck('…the same sort again does not', s() === other);
  h.st.colSort = null;
  ck('…and clearing it returns to the unsorted question', s() === none);
  h.st.filters.sort = 'priority';
  ck('a toolbar sort changes it too', s() !== none);
}

// ── through the real re-ask block, and into the request body ─────────────
{
  const h = harness();
  await h.Paged.load(true);
  ck('a fresh load records the question it asked', h.Paged.question === JSON.stringify(h.Paged.query()));
  const before = h.timers.length;
  h.REASK_FN();
  ck('a render with nothing changed does not re-ask', h.timers.length === before);
  h.st.colSort = {key: 'due', dir: 'asc'};
  h.REASK_FN();
  ck('a header click arms a re-ask', h.timers.length === before + 1, (h.timers.length - before) + ' armed');
  await h.timers[h.timers.length - 1].fn();
  await new Promise(r => setTimeout(r, 0));
  const body = h.sent[h.sent.length - 1] || {};
  ck('…which sends the column sort to the server',
     JSON.stringify(body.col_sort) === '{"key":"due","dir":"asc"}', JSON.stringify(body.col_sort));
  // "from the top" is now the head of every group (per_group) rather than
  // board-order offset 0 — see every_group_loads_its_own_rows.mjs
  ck('…from the top', typeof body.per_group === 'number' && body.per_group > 0 && body.group_id == null,
     JSON.stringify({per_group: body.per_group, group_id: body.group_id, offset: body.offset}));
  const n = h.timers.length;
  h.REASK_FN();
  ck('…and once it is asked, the same render does not ask again', h.timers.length === n);
}

console.log(`\n${pass} passed, ${fail} failed`);
if (fail) process.exit(1);
