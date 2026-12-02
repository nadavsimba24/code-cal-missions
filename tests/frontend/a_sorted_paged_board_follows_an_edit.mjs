/* A sorted board the server is paging follows an edit, never shows a row
   twice, and keeps the server's order once the server has answered.

   Once the server orders a heavy board by a column (col_sort), the pages are
   cut by offset out of an order that a cell edit can change: «בהמתנה» →
   «הושלם» sends row 10 to the end, offset 50 is now what was row 51, the old
   row 51 is never shown and row 10 comes back a second time on the last page.
   Three things guard that, and this harness drives each one lifted out of
   index.html rather than transcribed:

     1. pagedSortStale, called from advWrote after a write to /api/tasks:
        on a paged board with a column sort or a toolbar sort it debounces
        400ms and then revalidatePaged(st.board.id); unsorted or not paged, it
        does nothing. A GET, or a POST that is not to /api/tasks, is no write.
     2. Paged.load and Paged.loadAll drop arriving rows whose id is already
        held, and revalidatePaged — when more rows are held than it re-asks
        for — drops tail rows the fresh head already holds.
     3. applyFilters' paged branch re-sorts locally by st.colSort ONLY while
        the answer to the current question is not in yet
        (Paged.question !== JSON.stringify(Paged.query())). Once it is, the
        server's order stands: re-sorting it could only disagree with it.

   Driven by tests/test_a_sorted_paged_board_follows_an_edit.py. */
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
const drain = () => new Promise(r => setTimeout(r, 0));

const PAGED = cut('const Paged = {', '\n};', 'Paged');
const REVALIDATE = cut('async function revalidatePaged(id){', '\n}', 'revalidatePaged');
const ADV_WROTE = cut('function advWrote(path,opt){', '\n}', 'advWrote');
const STALE = cut('let _pagedSortT=0;', '\n}', 'pagedSortStale');
const APPLY = cut('function applyFilters(tasks){', '\n}\n', 'applyFilters');

/* One environment for all of it: Paged, revalidatePaged, advWrote,
   pagedSortStale and applyFilters, over a fake clock and a server stub whose
   answer each test sets. */
function harness(){
  const timers = new Map(); let nextId = 0;
  const calls = {revalidate: [], advStale: 0, api: []};
  let answer = () => ({items: [], next_offset: 0, has_more: false, matched: 0, total: 0});
  const env = {
    st: {board: {id: 7, tasks: [], item_count: 900, filter_client_max: 300},
         filters: {q: '', people: [], status: '', priority: '', sort: '', links: null, adv: null},
         colSort: null},
    document: {getElementById: () => null, querySelectorAll: () => []},
    advQuery: node => ({filter: node, today: '2026-11-29', tz_offset: 120, ids_only: true}),
    withMe: b => b,
    toast: () => {},
    renderView(){}, refreshToolbar(){},
    setTimeout: (fn, ms) => { timers.set(++nextId, {fn, ms}); return nextId; },
    clearTimeout: id => { timers.delete(id); },
    api: async (p, opt) => { const body = JSON.parse(JSON.stringify(opt.body));
                             calls.api.push({p, body}); return answer(body); },
    advAnswerStale: () => { calls.advStale++; },
    _pagedCache: new Map(),
    colCompare: (a, b, key) => (a[key] < b[key] ? -1 : a[key] > b[key] ? 1 : 0),
  };
  const keys = Object.keys(env);
  const made = new Function(...keys, 'filterMode', 'filtersActive',
    'let _pagedTimer=null;\n' + PAGED + '\n' + REVALIDATE + '\n' + ADV_WROTE + '\n' + STALE + '\n' + APPLY + '\n' +
    // revalidatePaged is called by pagedSortStale; spy on it without losing it
    'const _realRevalidate=revalidatePaged;\n' +
    'return {Paged, advWrote, pagedSortStale, applyFilters, revalidatePaged:_realRevalidate};')
    (...keys.map(k => env[k]), () => 'server', () => true);
  return {...made, st: env.st, timers, calls, setAnswer: f => { answer = f; }};
}
const rows = (...ids) => ids.map(id => ({id, v: id}));
const idsOf = rs => rs.map(r => r.id).join(',');

// ── 1. a write on a sorted paged board re-asks the rows held ──────────────
{
  const h = harness();
  const fire = () => [...h.timers.values()];
  h.Paged.on = false;
  h.st.colSort = {key: 'due', dir: 'asc'};
  h.pagedSortStale();
  ck('not paged → a write arms nothing', h.timers.size === 0);

  h.Paged.on = true; h.st.colSort = null; h.st.filters.sort = '';
  h.pagedSortStale();
  ck('paged but unsorted → a write arms nothing', h.timers.size === 0);

  h.st.colSort = {key: 'due', dir: 'asc'};
  h.pagedSortStale();
  ck('paged and sorted by a column → one re-ask armed', h.timers.size === 1);
  ck('…debounced 400ms', fire()[0] && fire()[0].ms === 400, String(fire()[0] && fire()[0].ms));
  h.pagedSortStale(); h.pagedSortStale();
  ck('…a bulk edit is still one re-ask', h.timers.size === 1, h.timers.size + ' armed');

  h.timers.clear(); h.st.colSort = null; h.st.filters.sort = 'priority';
  h.pagedSortStale();
  ck('a toolbar sort arms it too', h.timers.size === 1);

  // and the armed function is revalidatePaged for THIS board
  h.timers.clear(); h.st.colSort = {key: 'item', dir: 'desc'}; h.st.filters.sort = '';
  h.Paged.rows = rows(1, 2, 3); h.Paged.question = JSON.stringify(h.Paged.query());
  h.setAnswer(() => ({items: rows(3, 2, 1), next_offset: 3, has_more: false, matched: 3, total: 3}));
  h.pagedSortStale();
  const t = fire()[0]; h.timers.clear();
  await t.fn(); await drain();
  const last = h.calls.api[h.calls.api.length - 1];
  // "from the top" is the head of every group (per_group) since the H3
  // report, no longer board-order offset 0
  ck('…which asks the board again from the top', last && last.p === '/api/boards/7/items/query'
     && typeof last.body.per_group === 'number' && last.body.group_id == null,
     JSON.stringify(last && last.body));
  ck('…with the sort in the question', last && last.body.col_sort && last.body.col_sort.key === 'item');
  ck('…and takes the server’s new order', idsOf(h.Paged.rows) === '3,2,1', idsOf(h.Paged.rows));
}
{
  const h = harness();
  h.Paged.on = true; h.st.colSort = {key: 'due', dir: 'asc'};
  h.advWrote('/api/tasks/5', {method: 'PATCH'});
  ck('advWrote: a PATCH to /api/tasks/5 arms the re-ask', h.timers.size === 1 && h.calls.advStale === 1);
  h.timers.clear();
  h.advWrote('/api/tasks', {method: 'POST'});
  ck('advWrote: a POST to /api/tasks arms it', h.timers.size === 1);
  h.timers.clear();
  h.advWrote('/api/tasks/5', {method: 'GET'});
  h.advWrote('/api/tasks/5');
  ck('advWrote: a GET is not a write', h.timers.size === 0);
  h.advWrote('/api/boards/7/items/query', {method: 'POST'});
  ck('advWrote: the query itself is not a write (no loop)', h.timers.size === 0);
  h.advWrote('/api/tasksx', {method: 'POST'});
  ck('advWrote: only /api/tasks and below', h.timers.size === 0);
}

// ── 2. never a row twice ─────────────────────────────────────────────────
{
  const h = harness();
  // a later page is one group's own now (gNext/gMore), so the held state
  // says which group has more and where it goes on
  h.Paged.on = true; h.Paged.rows = rows(1, 2, 3); h.Paged.offset = 3; h.Paged.more = true;
  h.Paged.gNext = {'null': 3}; h.Paged.gMore = {'null': true};
  h.setAnswer(() => ({items: rows(3, 4), next_offset: 5, has_more: false, matched: 4, total: 4,
                      group_next: {'null': 5}, group_more: {'null': false}}));
  await h.Paged.load(false); await drain();
  ck('Paged.load drops an arriving row already held', idsOf(h.Paged.rows) === '1,2,3,4', idsOf(h.Paged.rows));
}
{
  const h = harness();
  h.Paged.on = true; h.Paged.rows = rows(1, 2, 3); h.Paged.offset = 3; h.Paged.more = true;
  let n = 0;
  h.setAnswer(() => (++n === 1
    ? {items: rows(2, 4), next_offset: 5, has_more: true, matched: 6, total: 6}
    : {items: rows(4, 5, 6), next_offset: 8, has_more: false, matched: 6, total: 6}));
  const ok = await h.Paged.loadAll();
  ck('Paged.loadAll finishes', ok === true, String(ok));
  ck('Paged.loadAll drops rows already held, across its pages',
     idsOf(h.Paged.rows) === '1,2,3,4,5,6', idsOf(h.Paged.rows));
}
{
  // more held than revalidatePaged re-asks for (it asks for at most 200)
  const h = harness();
  const held = Array.from({length: 250}, (_, i) => ({id: i + 1, v: i + 1}));
  h.Paged.on = true; h.Paged.rows = held.slice(); h.Paged.offset = 250; h.Paged.more = true;
  h.Paged.gNext = {'null': 250}; h.Paged.gMore = {'null': true};
  h.Paged.matched = 400; h.Paged.total = 400;
  h.Paged.question = JSON.stringify(h.Paged.query());
  // an edit moved row 240 (in the held tail) to the top of the server's order
  // The server's whole order after that edit, cut by offset the way the real
  // route cuts it — revalidatePaged asks for every held row, a largest page at
  // a time, so the stub has to honour offset like the server does.
  const order = [{id: 240, v: 0}].concat(held.filter(r => r.id !== 240),
    Array.from({length: 150}, (_, i) => ({id: 251 + i, v: 251 + i})));
  /* …and, since the H3 report, the per-group shapes too: per_group is the
     head of the (single) group, group_id + offset a page inside it. */
  h.setAnswer(body => {
    const from = body.per_group != null ? 0 : body.offset;
    const n = body.per_group != null ? body.per_group : body.limit;
    const page = order.slice(from, from + n), next = from + page.length;
    const more = next < order.length;
    return {items: page, next_offset: next, has_more: more, matched: 400, total: 400,
            ...(body.per_group != null || body.group_id != null
                ? {group_next: {'null': next}, group_more: {'null': more}} : {})};
  });
  const before = h.calls.api.length;
  await h.revalidatePaged(7);
  const ids = h.Paged.rows.map(r => r.id);
  const asked = h.calls.api.slice(before).map(c => c.body);
  /* The request shape moved from offset/limit to per_group/group_id; what
     is still pinned is that every one of the 250 held rows is asked for, and
     never more than the server's largest page (200) in one request. */
  const covered = asked.reduce((m, b) => Math.max(m, b.per_group != null ? b.per_group
                                           : (b.offset || 0) + (b.limit || 0)), 0);
  ck('revalidatePaged asked for every held row, a largest page at a time',
     covered >= 250 && asked.every(b => (b.per_group != null ? b.per_group : b.limit) <= 200),
     JSON.stringify(asked.map(b => [b.per_group, b.group_id, b.offset, b.limit])));
  ck('revalidatePaged: a row the fresh head holds is dropped from the tail',
     ids.length === new Set(ids).size, (ids.length - new Set(ids).size) + ' duplicate(s)');
  ck('…the moved row is at the top', ids[0] === 240, String(ids[0]));
  /* Everything between the old and the new place of row 240 shifts down by
     one, so row 200 — the last of the old head — is now the server's row 200,
     the first of the tail. The tail kept is the OLD rows from index 200 on,
     which starts at row 201: row 200 is in neither half, and since the next
     page starts at 250 it is never fetched again. */
  ck('…and no held row is lost (row 200 crossed from the head into the tail)',
     ids.length === 250 && ids.includes(200),
     ids.length + ' rows, row 200 ' + (ids.includes(200) ? 'held' : 'missing'));
  // was Paged.offset === 250: the next page is counted per group now
  ck('…and the next page still starts where it did', h.Paged.gNext['null'] === 250,
     JSON.stringify(h.Paged.gNext));
}

// ── 3. the server's order stands once it has answered ────────────────────
{
  const h = harness();
  h.Paged.on = true;
  h.st.colSort = {key: 'v', dir: 'asc'};
  // the server's answer to this question, in an order colCompare disagrees with
  h.Paged.rows = [{id: 1, v: 3}, {id: 2, v: 1}, {id: 3, v: 2}];
  h.Paged.question = JSON.stringify(h.Paged.query());
  ck('answer in hand → applyFilters keeps the server’s order',
     idsOf(h.applyFilters([])) === '1,2,3', idsOf(h.applyFilters([])));
  // a header click: the question changed, the answer is not in yet
  h.st.colSort = {key: 'v', dir: 'desc'};
  ck('answer not in yet → applyFilters sorts the held rows at once',
     idsOf(h.applyFilters([])) === '1,3,2', idsOf(h.applyFilters([])));
  h.st.colSort = {key: 'v', dir: 'asc'}; h.Paged.question = 'the question before the click';
  ck('…ascending too', idsOf(h.applyFilters([])) === '2,3,1', idsOf(h.applyFilters([])));
  h.Paged.question = JSON.stringify(h.Paged.query());
  ck('…and once that answer is in, its order stands again',
     idsOf(h.applyFilters([])) === '1,2,3', idsOf(h.applyFilters([])));
  h.st.colSort = null; h.Paged.question = 'something older';
  ck('no column sort → no local sort, even mid-question',
     idsOf(h.applyFilters([])) === '1,2,3', idsOf(h.applyFilters([])));
  ck('applyFilters does not reorder Paged.rows itself', idsOf(h.Paged.rows) === '1,2,3');
}

console.log(`\n${pass} passed, ${fail} failed`);
if (fail) process.exit(1);
