/* Every group of a big board loads its own rows, the bottom group included,
   and a page that arrives does not move the row being read.

   Reported on production board "H3": the rows of a board past the client
   threshold arrived fifty at a time in strict board order, so the bottom
   group, «הסתיים», showed "עוד N פריטים ממתינים לטעינה" and never a row of its
   own; only the first unfinished group had a «טען עוד» button; and the scroll
   handler filled whichever group was first unfinished — always ABOVE the
   reader — so each page pushed the screen down under her and the bottom of
   the board could not be reached.

   The server now answers `per_group: k` (the head of every group) and
   `group_id` + an in-group offset (one group's next page) — pinned on the API
   side by tests/test_every_group_of_a_big_board_gets_its_own_rows.py. What is
   pinned here, out of the real index.html over stubbed globals:

   * a fresh load asks per_group with k = max(5, min(25, ~200/#groups)) and no
     board-order offset, and keeps group_next / group_more as Paged.gNext /
     Paged.gMore, with Paged.more = any group having more;
   * a footer press on the LAST group asks group_id = that group at its own
     gNext offset, fifty at a time, and moves only that group's gNext;
   * a load with no group named goes to the first incomplete open group; a
     group the server called whole is never asked again; the «ללא קבוצה»
     footer asks for "null";
   * every incomplete group's footer is a working «מוצגים X מתוך Y · טען עוד»
     button for its own group — no waiting line anywhere — and a group whose
     gMore is false has no footer at all; «טוען…» is shown only on the footer
     whose page is coming;
   * the near-bottom scroll handler never loads a group whose footer is above
     the viewport (Paged.scrollKey, through the real bind);
   * the anchor: Paged.markAnchor notes the row at the top of the screen, and
     the block renderView applies puts it back at the same screen offset after
     a page has been inserted above it — run over a small layout model.

   Driven by tests/test_every_group_of_a_big_board_gets_its_own_rows.py. */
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
function grab(name){
  const m = new RegExp(`^(?:async )?function ${name}\\(`, 'm').exec(src);
  if (!m) throw new Error('not found: ' + name);
  let d = 0;
  for (let k = src.indexOf('{', m.index); k < src.length; k++){
    if (src[k] === '{') d++;
    else if (src[k] === '}'){ d--; if (!d) return src.slice(m.index, k + 1); }
  }
  throw new Error('unbalanced: ' + name);
}
const escLine = /^const esc = .*$/m.exec(src);
if (!escLine) throw new Error('esc not found');
const esc = new Function(escLine[0] + '; return esc;')();

let pass = 0, fail = 0;
const ck = (n, c, x = '') => { c ? (pass++, console.log('  OK   ' + n))
                                 : (fail++, console.log('  FAIL ' + n + (x ? '  → ' + x : ''))); };

const PAGED = cut('const Paged = {', '\n};', 'Paged');

/* A server that answers the way /items/query does: groups in board order,
   per_group → the head of every group, group_id → one group's page. */
function server(sizes){
  const order = Object.keys(sizes);
  const all = []; let id = 1;
  for (const k of order) for (let i = 0; i < sizes[k]; i++)
    all.push({id: id++, group_id: k === 'null' ? null : +k});
  const of = k => all.filter(x => (x.group_id == null ? 'null' : String(x.group_id)) === k);
  const gm = Object.fromEntries(order.map(k => [k, sizes[k]]));
  const calls = [];
  async function api(_p, opt){
    const b = JSON.parse(opt.body); calls.push(b);
    const base = {matched: all.length, total: all.length, group_matched: {...gm}};
    if (b.group_id != null){
      const k = String(b.group_id), r = of(k).slice(b.offset, b.offset + b.limit);
      const more = b.offset + r.length < sizes[k];
      return {...base, items: r, group_next: {[k]: b.offset + r.length},
              group_more: {[k]: more}, has_more: more, next_offset: b.offset + r.length};
    }
    if (b.per_group != null){
      const gn = {}, gmo = {}; let items = [];
      for (const k of order){ const r = of(k).slice(0, b.per_group); items = items.concat(r);
                              gn[k] = r.length; gmo[k] = r.length < sizes[k]; }
      return {...base, items, group_next: gn, group_more: gmo,
              has_more: Object.values(gmo).some(Boolean), next_offset: items.length};
    }
    const r = all.slice(b.offset, b.offset + b.limit);
    return {...base, items: r, next_offset: b.offset + r.length,
            has_more: b.offset + r.length < all.length};
  }
  return {api, calls, of};
}

function paged({sizes, groups, collapsed = [], document = null}){
  const s = server(sizes);
  const st = {board: {id: 7, groups, tasks: []}, filters: {}};
  let renders = 0;
  const env = {
    st, api: s.api, advQuery: () => ({}), withMe: o => JSON.stringify(o || {}),
    renderView: () => { renders++; }, refreshToolbar: () => {}, toast: () => {},
    filterMode: () => 'server',
    document: document || {getElementById: () => null, querySelectorAll: () => []},
    groupsOf: () => groups.map(g => ({...g, tasks: []})),
    groupCollapsed: gid => collapsed.includes(gid),
  };
  const names = Object.keys(env);
  const Paged = new Function(...names, 'let _pagedTimer=null;\n' + PAGED + '\nreturn Paged;')
                  (...names.map(k => env[k]));
  return {Paged, calls: s.calls, of: s.of, st, renders: () => renders};
}

const ABC = [{id: 1, name: 'א'}, {id: 2, name: 'ב'}, {id: 3, name: 'הסתיים'}];

// ── (a) the first answer is the head of every group ───────────────────────
{
  const w = paged({sizes: {'1': 120, '2': 7, '3': 300}, groups: ABC});
  await w.Paged.load(true);
  const q = w.calls[0];
  ck('a fresh load asks for the head of every group (per_group)',
     q.per_group === 25, JSON.stringify(q));
  ck('...and not for a board-order page', q.group_id == null && !q.offset, JSON.stringify(q));
  ck('the bottom group has rows of its own after the first answer',
     w.Paged.rows.filter(r => r.group_id === 3).length === 25,
     String(w.Paged.rows.filter(r => r.group_id === 3).length));
  ck('group_next is kept as Paged.gNext',
     JSON.stringify(w.Paged.gNext) === '{"1":25,"2":7,"3":25}', JSON.stringify(w.Paged.gNext));
  ck('group_more is kept as Paged.gMore',
     JSON.stringify(w.Paged.gMore) === '{"1":true,"2":false,"3":true}', JSON.stringify(w.Paged.gMore));
  ck('Paged.more is whether any group has more', w.Paged.more === true);

  const many = paged({sizes: {'1': 3}, groups: Array.from({length: 100}, (_, i) => ({id: i + 1, name: 'g' + i}))});
  await many.Paged.load(true);
  ck('a board of a hundred groups asks five apiece, never fewer',
     many.calls[0].per_group === 5, JSON.stringify(many.calls[0]));
  const ten = paged({sizes: {'1': 3}, groups: Array.from({length: 10}, (_, i) => ({id: i + 1, name: 'g' + i}))});
  await ten.Paged.load(true);
  ck('a board of ten groups asks about two hundred rows in all',
     ten.calls[0].per_group >= 18 && ten.calls[0].per_group <= 20, JSON.stringify(ten.calls[0]));

  const done = paged({sizes: {'1': 4, '2': 2, '3': 1}, groups: ABC});
  await done.Paged.load(true);
  ck('a board whose every group fit in the first answer has no more',
     done.Paged.more === false && done.Paged.rows.length === 7);
}

// ── (b) a footer asks for its OWN group ───────────────────────────────────
{
  const w = paged({sizes: {'1': 120, '2': 7, '3': 300}, groups: ABC});
  await w.Paged.load(true);
  w.Paged.loadFromFooter({dataset: {gid: '3', key: '3:25'}});
  for (let i = 0; i < 5 && w.Paged.loading; i++) await new Promise(r => setTimeout(r, 0));
  const q = w.calls[1];
  ck('the LAST group\'s footer asks for that group', q && q.group_id === 3, JSON.stringify(q));
  ck('...from its own gNext offset, fifty at a time',
     q && q.offset === 25 && q.limit === 50, JSON.stringify(q));
  ck('...and its rows arrive into it',
     w.Paged.rows.filter(r => r.group_id === 3).length === 75);
  ck('only that group\'s gNext moved',
     w.Paged.gNext['3'] === 75 && w.Paged.gNext['1'] === 25, JSON.stringify(w.Paged.gNext));
  ck('the rows of the group are its rows in order, once each',
     JSON.stringify(w.Paged.rows.filter(r => r.group_id === 3).map(r => r.id))
       === JSON.stringify(w.of('3').slice(0, 75).map(r => r.id)));

  await w.Paged.load(false, '2');
  ck('a group the server called whole is not asked again', w.calls.length === 2, String(w.calls.length));

  // walking the bottom group to its end
  for (let i = 0; i < 10 && w.Paged.gMore['3']; i++) await w.Paged.load(false, '3');
  ck('the bottom group can be walked to its end by its own footer',
     w.Paged.rows.filter(r => r.group_id === 3).length === 300 && w.Paged.gMore['3'] === false,
     String(w.Paged.rows.filter(r => r.group_id === 3).length));
  ck('...and the board still has more while the top group does',
     w.Paged.more === true && w.Paged.gMore['1'] === true);
}

// ── (c) no group named: the first incomplete, open one ────────────────────
{
  const w = paged({sizes: {'1': 120, '2': 7, '3': 300}, groups: ABC, collapsed: [1]});
  await w.Paged.load(true);
  await w.Paged.load(false);
  ck('a load naming no group passes over a folded one',
     w.calls[1].group_id === 3 && w.calls[1].offset === 25, JSON.stringify(w.calls[1]));

  const orphan = paged({sizes: {'1': 3, 'null': 40}, groups: [{id: 1, name: 'א'}]});
  await orphan.Paged.load(true);
  orphan.Paged.loadFromFooter({dataset: {gid: '', key: ':25'}});
  for (let i = 0; i < 5 && orphan.Paged.loading; i++) await new Promise(r => setTimeout(r, 0));
  ck('the «ללא קבוצה» footer asks for group "null"',
     orphan.calls[1] && orphan.calls[1].group_id === 'null' && orphan.calls[1].offset === 25,
     JSON.stringify(orphan.calls[1]));
}

// ── (d) every incomplete group has a button; a whole one has nothing ──────
{
  const bundle = ['boardIsNarrowed', 'groupCountKnown', 'groupRowsMissing',
                  'firstIncompleteGroupKey', 'groupMoreRowHTML'].map(grab).join('\n');
  const EMPTY_F = {q: '', people: [], status: '', priority: '', sort: '',
                   links: {col: '', mode: '', item: 0}, adv: null};
  const rows = (n, gid, from) => Array.from({length: n}, (_, i) => ({id: from + i, group_id: gid}));
  const st = {board: {id: 1, groups: ABC, tasks: [], group_counts: {'1': 120, '2': 7, '3': 300}},
              filters: {...EMPTY_F}, colSort: null};
  const Paged = {on: true, more: true, rows: [], group_matched: null, _footerBusy: false, _busyKey: null,
                 gNext: {'1': 25, '2': 7, '3': 25}, gMore: {'1': true, '2': false, '3': true}};
  const env = {st, Paged, esc, advCount: () => 0, filterMode: () => 'server',
               applyFilters: ts => ts, totalCols: () => 5,
               groupsOf: () => ABC.map(g => ({...g, tasks: []}))};
  const names = Object.keys(env);
  const f = new Function(...names, bundle + '; return {groupMoreRowHTML};')(...names.map(k => env[k]));
  const A = {...ABC[0], tasks: rows(25, 1, 1)}, B = {...ABC[1], tasks: rows(7, 2, 200)},
        C = {...ABC[2], tasks: rows(25, 3, 300)};
  const a = f.groupMoreRowHTML(A, 120), c = f.groupMoreRowHTML(C, 300), b = f.groupMoreRowHTML(B, 7);
  ck('the top group gets a «טען עוד» button',
     /<button[^>]*class="grp-more"/.test(a) && a.includes('מוצגים 25 מתוך 120 · טען עוד'), a);
  ck('...and so does the bottom group — its own button, not a waiting line',
     /<button[^>]*class="grp-more"/.test(c) && c.includes('מוצגים 25 מתוך 300 · טען עוד'), c);
  ck('...which names its own group to the loader',
     /data-gid="3"/.test(c) && /onclick="Paged\.loadFromFooter\(this\)"/.test(c), c);
  ck('no footer anywhere says «ממתינים לטעינה»',
     ![a, b, c].some(h => /ממתי|grp-more-wait|grp-wait/.test(h)), a + c);
  ck('a group the server says is whole has no footer', b === '', b);
  // even a stale count that disagrees cannot bring a footer back
  ck('...even when the board\'s count says rows are missing',
     f.groupMoreRowHTML({...C, tasks: rows(25, 3, 300)}, 300) !== '' &&
     (Paged.gMore['3'] = false, f.groupMoreRowHTML(C, 300) === ''));
  Paged.gMore['3'] = true;

  // «טוען…» only on the footer whose page is coming
  Paged._footerBusy = true; Paged._busyKey = '3';
  const aBusy = f.groupMoreRowHTML(A, 120), cBusy = f.groupMoreRowHTML(C, 300);
  ck('while the bottom group\'s page is coming, only its footer says «טוען…»',
     cBusy.includes('>טוען…</button>') && !aBusy.includes('>טוען…</button>'), aBusy + cBusy);
  Paged._footerBusy = false; Paged._busyKey = null;

  Paged.more = false;
  ck('once no group has more, nobody has a footer',
     f.groupMoreRowHTML(A, 120) === '' && f.groupMoreRowHTML(C, 300) === '');
}

// ── (e) the scroll never loads a group whose footer is above the view ─────
/* #view at the top of the window, 800px tall. A footer's rect is where it
   stands on the screen. The real bind() attaches the real scroll handler,
   which asks scrollKey which group may be filled. */
{
  const VIEW_TOP = 100;
  const footer = (gid, top, shut = false) => ({
    dataset: {gid, key: gid + ':25'},
    getBoundingClientRect: () => ({top, bottom: top + 30}),
    closest: () => ({querySelector: () => ({classList: {contains: c => c === 'collapsed' && shut}})}),
  });
  function scrolled(footers){
    let onScroll = null;
    const view = {scrollTop: 5000, clientHeight: 800, scrollHeight: 5900,
                  getBoundingClientRect: () => ({top: VIEW_TOP, bottom: VIEW_TOP + 800}),
                  querySelectorAll: s => (s === '.grp-more' ? footers : []),
                  addEventListener: (ev, fn) => { if (ev === 'scroll') onScroll = fn; }};
    const doc = {getElementById: id => (id === 'view' ? view : null), querySelectorAll: () => []};
    const w = paged({sizes: {'1': 120, '2': 70, '3': 300}, groups: ABC, document: doc});
    return {w, view, fire: () => onScroll && onScroll()};
  }
  {
    // the reader is at the bottom: A's and B's footers are far above her
    const {w, fire} = scrolled([footer('1', -4000), footer('2', -900), footer('3', 600)]);
    await w.Paged.load(true);
    w.Paged.bind();
    const before = w.calls.length;
    fire();
    for (let i = 0; i < 5 && w.Paged.loading; i++) await new Promise(r => setTimeout(r, 0));
    const q = w.calls[before];
    ck('near the bottom, the scroll fills the group whose footer is on screen',
       q && q.group_id === 3, JSON.stringify(q));
    ck('...and never one whose footer is above the view',
       w.calls.slice(before).every(c => c.group_id !== 1 && c.group_id !== 2),
       JSON.stringify(w.calls.slice(before)));
  }
  {
    const {w, fire} = scrolled([footer('1', -4000), footer('2', -900)]);
    await w.Paged.load(true);
    w.Paged.bind();
    const before = w.calls.length;
    fire();
    await new Promise(r => setTimeout(r, 0));
    ck('with every unfinished group\'s footer above the view, the scroll asks nothing',
       w.calls.length === before, JSON.stringify(w.calls.slice(before)));
    ck('scrollKey says so directly', w.Paged.scrollKey({getBoundingClientRect: () => ({top: VIEW_TOP}),
       querySelectorAll: () => [footer('1', -4000), footer('2', -900)]}) == null);
  }
  {
    const {w} = scrolled([]);
    await w.Paged.load(true);
    const el = {getBoundingClientRect: () => ({top: VIEW_TOP}),
                querySelectorAll: () => [footer('1', 300), footer('3', 700, true)]};
    ck('a folded group\'s footer is not filled by the scroll',
       w.Paged.scrollKey(el) === '1', String(w.Paged.scrollKey(el)));
    const el2 = {getBoundingClientRect: () => ({top: VIEW_TOP}),
                 querySelectorAll: () => [footer('1', 200), footer('3', 700)]};
    ck('of two footers on screen, the bottom-most is the one the scroll fills',
       w.Paged.scrollKey(el2) === '3', String(w.Paged.scrollKey(el2)));
  }
}

// ── (f) the anchor: a page arriving does not move the row being read ──────
/* A small layout: rows of 36px stacked in content order inside #view, whose
   top edge is at screen y=100. A row's screen top is viewTop + its content
   y − scrollTop. markAnchor (the real method) notes the first row at the top
   of the screen; then a page of fifty rows is inserted into a group ABOVE it,
   and the block renderView runs to restore the offset (lifted verbatim) works
   out the new scrollTop. The row must stand where it stood. */
{
  const VIEW_TOP = 100, ROW = 36;
  let order = [];                                // [{tid, gid}] in content order
  const mk = (gid, n, from) => Array.from({length: n}, (_, i) => ({tid: String(from + i), gid}));
  order = [...mk(1, 25, 1), ...mk(3, 25, 1000)];
  const yOf = tid => order.findIndex(r => r.tid === tid) * ROW;
  const view = {scrollTop: 30 * ROW + 10, clientHeight: 800};
  const rowEl = r => ({dataset: {tid: r.tid},
                       getBoundingClientRect(){ const t = VIEW_TOP + yOf(r.tid) - view.scrollTop;
                                                return {top: t, bottom: t + ROW}; }});
  const groupEl = gid => ({
    getBoundingClientRect(){
      const mine = order.filter(r => r.gid === gid);
      const t = VIEW_TOP + yOf(mine[0].tid) - view.scrollTop;
      return {top: t, bottom: t + mine.length * ROW};
    },
    querySelectorAll: s => (s === 'tr[data-tid]' ? order.filter(r => r.gid === gid).map(rowEl) : []),
    querySelector: () => null,
  });
  view.getBoundingClientRect = () => ({top: VIEW_TOP, bottom: VIEW_TOP + 800});
  view.querySelectorAll = s => s === '.group' ? [groupEl(1), groupEl(3)]
                             : s === 'tr[data-tid]' ? order.map(rowEl) : [];
  // renderView looks the anchored row up by one selector, tr[data-tid="…"]
  view.querySelector = s => {
    const m = /^tr\[data-tid="(.*)"\]$/.exec(s);
    const r = m && order.find(x => x.tid === m[1]);
    return r ? rowEl(r) : null;
  };
  const doc = {getElementById: id => (id === 'view' ? view : null), querySelectorAll: () => []};
  const w = paged({sizes: {'1': 120, '3': 300}, groups: [ABC[0], ABC[2]], document: doc});
  w.Paged.markAnchor();
  const anc = w.Paged._anchor;
  const firstVisible = order[Math.floor(view.scrollTop / ROW)];
  ck('markAnchor notes the row at the top of the screen',
     anc && anc.tid === firstVisible.tid && anc.board === 7, JSON.stringify(anc));
  const before = rowEl(firstVisible).getBoundingClientRect().top;

  // the page lands in group 1, which is above the reader
  order = [...mk(1, 75, 1), ...mk(3, 25, 1000)];
  const moved = rowEl(firstVisible).getBoundingClientRect().top;
  ck('(without the anchor the row would have moved by the page\'s height)',
     moved - before === 50 * ROW, String(moved - before));

  const BLOCK = cut("  const anc=(typeof Paged!=='undefined')?Paged._anchor:null;",
                    'if(anchorTop){ const t=anchorTop(); if(t!=null) top=t; }', 'the anchor in renderView');
  const run = (top, same, board) => new Function('Paged', 'st', 'el', 'same', 'top',
                                    BLOCK + '\nreturn top;')(w.Paged, {board}, view, same, top);
  const top = run(view.scrollTop, true, {id: 7});
  view.scrollTop = top;
  const after = rowEl(firstVisible).getBoundingClientRect().top;
  ck('a page arriving above the reader keeps the anchored row at the same screen offset',
     after === before, `before=${before} after=${after}`);
  ck('the anchor is read once and dropped', w.Paged._anchor === null);

  // and it is not applied to another board, or to a new place
  w.Paged._anchor = {board: 7, tid: firstVisible.tid, off: 0};
  ck('an anchor noted on another board is not applied',
     run(123, true, {id: 8}) === 123);
  w.Paged._anchor = {board: 7, tid: firstVisible.tid, off: 0};
  ck('...nor on a redraw that is a different place (same=false)',
     run(0, false, {id: 7}) === 0);
}

// ── (g) the page a load paints marks the anchor first ─────────────────────
{
  const body = cut('  async load(fresh,key){', '\n  },', 'Paged.load');
  ck('a later page notes the anchor before it renders',
     /markAnchor\(\)[\s\S]*renderView\(\)/.test(body) && /if\(!fresh\)\s*this\.markAnchor\(\)/.test(body), '');
  const rv = grab('renderView');
  const ia = rv.indexOf('anchorTop'), is = rv.indexOf('el.scrollTop=top');
  ck('renderView applies the anchor before it restores the scroll',
     ia > 0 && is > ia, `anchor@${ia} restore@${is}`);
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
