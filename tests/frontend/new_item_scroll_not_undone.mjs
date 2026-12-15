/* "פריט חדש" pressed halfway down a long board must leave the board at the new
   row, not carry it back down to where she was.

   The button puts the item at the top of the first group, renders, and
   focusNewItemTitle scrolls the row into view and opens its title. But the
   render had remembered the old offset, and its restore loop goes on putting
   that offset back for up to twelve frames — so a frame after the row was
   brought into view, the board was back where she had been, with the title
   open for typing somewhere off the screen.

   A deliberate scroll after a render now bumps _viewScrollClaim, and a restore
   that sees it change gives the vertical offset up. This runs the real restore
   loop out of index.html (the same slice tests/frontend/sort_keeps_scroll.mjs
   runs) against a stand-in element, with and without that claim.

   Driven by tests/test_new_item_scroll_not_undone.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

const from = src.indexOf('const want=()=>{ el.scrollTop=top; el.scrollLeft=left; };');
if (from < 0) throw new Error('the restore loop was not found — has renderView changed?');
const END = '};\n    requestAnimationFrame(settle);';
const to = src.indexOf(END, from) + END.length;
if (to < END.length) throw new Error('the restore loop ends somewhere new');
const RESTORE = src.slice(from, to);

let pass = 0, fail = 0;
const ck = (n, c, x = '') => { c ? (pass++, console.log('  OK   ' + n)) : (fail++, console.log('  FAIL ' + n + (x ? '  → ' + x : ''))); };

function fakeView(){
  let sl = 0, stp = 0;
  const cls = new Set();
  return {
    clientWidth: 600, scrollWidth: 3000,
    classList: { add: c => cls.add(c), remove: c => cls.delete(c) },
    style: {setProperty(){}, removeProperty(){}},
    get scrollLeft(){ return sl; },
    set scrollLeft(v){ sl = Math.max(-2400, Math.min(0, v)); },
    get scrollTop(){ return stp; },
    set scrollTop(v){ stp = Math.max(0, v); },
  };
}

/* She was 4,000px down and 300px across. `focus` stands for focusNewItemTitle
   running right after the render: it scrolls to the new row at the top and,
   when `claims`, says so the way the real one does. */
function run({claims}){
  globalThis._viewScrollClaim = 0;
  const el = fakeView();
  const queue = [];
  const raf = fn => queue.push(fn);
  new Function('el', 'top', 'left', 'wide', 'requestAnimationFrame', RESTORE)
    (el, 4000, -300, 3000, raf);
  if (claims) globalThis._viewScrollClaim++;
  el.scrollTop = 40;                              // scrollIntoView, to the new row
  let frames = 0;
  while (queue.length && frames < 40) { queue.shift()(); frames++; }
  return {top: el.scrollTop, left: el.scrollLeft, frames};
}

const before = run({claims: false});
ck('without a claim the restore puts the old offset back (the reported bug)',
   before.top === 4000, 'top=' + before.top);

const after = run({claims: true});
ck('a claimed scroll to the new row is not undone a frame later',
   after.top === 40, 'top=' + after.top);
ck('...while the horizontal offset is still restored', after.left === -300,
   'left=' + after.left);
ck('...and the loop stops rather than spinning', after.frames <= 1,
   'frames=' + after.frames);

/* And the one place that scrolls to a new row says so before it scrolls. */
const i = src.indexOf('function focusNewItemTitle(');
const body = src.slice(i, src.indexOf('\n}', i));
ck('focusNewItemTitle claims the scroll before bringing the row into view',
   /_viewScrollClaim\+\+;\s*span\.scrollIntoView/.test(body));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
