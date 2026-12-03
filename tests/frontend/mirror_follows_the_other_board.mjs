/* A mirror follows the item it reads, while she stays on the board.
   Driven by tests/test_mirror_follows_the_other_board.py.

   A mirror stores nothing — the server reads the linked item's field every
   time the row is fetched. The live stream told the open board only about its
   own items, so when the source item on the OTHER board changed, the mirror
   kept the old value until she reloaded or left and came back.

   Pinned here: Live.mirrorEcho turns an event about an item on another board
   into "this row changed" for every row whose mirror reads it — and for none
   that do not; it hears my own edit there too (I changed the linked item from
   its panel and came back); and a source half the board points at costs one
   board fetch, not dozens of row fetches. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

let pass = 0, fail = 0;
const ck = (n, c, x = '') => { c ? (pass++, console.log('  OK   ' + n))
                                 : (fail++, console.log('  FAIL ' + n + (x ? '  → ' + x : ''))); };

const m = /\n  mirrorEcho\(ev\)\{[\s\S]*?\n  \},/.exec(src);
if (!m) { console.log('  FAIL mirrorEcho is not on Live'); process.exit(1); }

const make = (board, rows) => {
  const st = {board};
  let applied = 0;
  const live = new Function('st', 'loadedRows', 'setTimeout', 'clearTimeout',
    'return {_pending:new Map(),_flush:null,apply(){},' + m[0].slice(3, -1) + '};')(
    st, () => rows, fn => { applied++; return 1; }, () => {});
  return {live, st, applied: () => applied};
};
const board = {id: 1, columns: [
  {id: 'k', type: 'connect', connect: {board_ids: [2]}},
  {id: 'k2', type: 'connect', connect: {board_ids: [3]}},
  {id: 'm', type: 'mirror', mirror_of: {connect: 'k', field: 'status'}}]};
const rows = () => [
  {id: 10, custom_fields: {k: [500]}, subtasks: [{id: 11, custom_fields: {k: [500, 501]}}]},
  {id: 12, custom_fields: {k: [501]}, subtasks: []},
  {id: 13, custom_fields: {k2: [500]}, subtasks: []}];   // linked, but no mirror reads k2
const ev = (o = {}) => ({type: 'task.changed', board_id: 2, task_id: 500, actor_id: 9, ...o});

let r = make(board, rows());
ck('an event about another board\'s item is taken', r.live.mirrorEcho(ev()) === true);
const keys = [...r.live._pending.keys()].sort();
ck('...and the rows whose mirror reads that item are queued — item and sub-item',
   JSON.stringify(keys) === JSON.stringify(['task.changed:10', 'task.changed:11']), keys.join(','));
ck('...as rows of THIS board, so apply() refetches them',
   [...r.live._pending.values()].every(e => e.board_id === 1));
ck('...and apply is scheduled', r.applied() === 1);

r = make(board, rows());
r.live.mirrorEcho(ev({task_id: 777}));
ck('an item nothing here links to queues nothing', r.live._pending.size === 0);

r = make(board, rows());
r.live.mirrorEcho(ev({board_id: 1, task_id: 10}));
ck('an event about this board is left to the ordinary path',
   r.live.mirrorEcho(ev({board_id: 1, task_id: 10})) === false && r.live._pending.size === 0);

r = make({...board, columns: board.columns.filter(c => c.type !== 'mirror')}, rows());
r.live.mirrorEcho(ev());
ck('a board without a mirror refetches nothing', r.live._pending.size === 0);

for (const t of ['task.deleted', 'automation.ran']) {
  r = make(board, rows()); r.live.mirrorEcho(ev({type: t}));
  ck(`${t} on the source refreshes the mirror too`, r.live._pending.size === 2);
}
r = make(board, rows()); r.live.mirrorEcho(ev({type: 'comment.added'}));
ck('a comment on the source item changes no mirror', r.live._pending.size === 0);

const many = Array.from({length: 25}, (_, i) => ({id: 100 + i, custom_fields: {k: [500]}, subtasks: []}));
r = make(board, many); r.live.mirrorEcho(ev());
ck('a source half the board reads costs one board fetch, not 25 row fetches',
   r.live._pending.size === 1 && r.live._pending.has('board.changed:0'));

ck('it is asked BEFORE my own edits are dropped — I may have changed the source from its panel',
   /this\.mirrorEcho\(ev\)[\s\S]{0,2000}if\(ev\.actor_id===meId\(\) && ev\.type!=='automation\.ran'\)return;/.test(src));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
