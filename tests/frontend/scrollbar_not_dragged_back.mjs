/* A scrollbar being dragged is not dragged back by a redraw.

   On a board other people are working on, every item they add and every rule
   that runs redraws the whole board, and renderView then puts back the offset
   it found — on every frame for up to twelve. Somebody who was dragging the
   horizontal scrollbar at that moment had the thumb pulled back under the
   pointer, frame after frame: in production that read as a scrollbar that
   keeps getting stuck.

   The restore now gives the offset up the moment a hand is on the scroll
   (_viewHand changes), and it still lets go of the holder once the columns
   can carry the width, so her own offset is not clamped away either.

   Runs the real restore loop out of index.html, the same way
   sort_keeps_scroll.mjs does. Driven by tests/test_scrollbar_not_dragged_back.py. */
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

// RTL scroller that clamps the way a browser does and honours the holder
const CLIENT_W = 600;
function fakeView(room){
  let sl = 0, stp = 0;
  const cls = new Set();
  const el = {
    contentW: CLIENT_W + room, holdW: 0, clientWidth: CLIENT_W,
    classList: { add: c => cls.add(c), remove: c => cls.delete(c), has: c => cls.has(c) },
    style: {},
    get scrollWidth(){ return Math.max(this.contentW, cls.has('restoring-x') ? this.holdW : 0); },
    get room(){ return Math.max(0, this.scrollWidth - this.clientWidth); },
    get held(){ return cls.has('restoring-x'); },
    get scrollLeft(){ return sl; },
    set scrollLeft(v){ sl = Math.max(-this.room, Math.min(0, v)); },
    get scrollTop(){ return stp; },
    set scrollTop(v){ stp = Math.max(0, v); },
  };
  el.style.setProperty = (k, v) => { if (k === '--restore-x') el.holdW = parseFloat(v) || 0; };
  el.style.removeProperty = k => { if (k === '--restore-x') el.holdW = 0; };
  return el;
}

/* `hand` — on which frame she takes the scrollbar, and where she drags it
   to on each frame after that (null: nobody touches it). */
function run({wanted, roomAtFirst, roomLater, growsAfter, hand = null, dragTo = 0}){
  globalThis._viewHand = 0;
  const el = fakeView(roomAtFirst);
  const queue = [];
  const raf = fn => queue.push(fn);
  new Function('el', 'top', 'left', 'wide', 'requestAnimationFrame', RESTORE)
    (el, 0, wanted, CLIENT_W + roomLater, raf);
  let frames = 0;
  while (queue.length && frames < 40) {
    if (frames === growsAfter) el.contentW = CLIENT_W + roomLater;
    if (hand !== null && frames >= hand) { globalThis._viewHand++; el.scrollLeft = dragTo; }
    queue.shift()();
    frames++;
  }
  return {landed: el.scrollLeft, frames, stillHeld: el.held, holdW: el.holdW};
}

// ── the report: dragging while a redraw restores ────────────────
const drag = run({wanted: -1800, roomAtFirst: 0, roomLater: 2000, growsAfter: 3,
                  hand: 1, dragTo: -600});
ck('a scrollbar dragged during the restore stays where it is dragged to',
   drag.landed === -600, 'landed at ' + drag.landed);
ck('...and the holder is still let go once the columns can carry the board',
   !drag.stillHeld && drag.holdW === 0);
ck('...within the same bound of frames', drag.frames <= 12, 'frames=' + drag.frames);

/* Taken hold of before the columns arrive, dragged past what the bare
   board could scroll to: the holder must not be dropped under her early. */
const early = run({wanted: -1800, roomAtFirst: 0, roomLater: 2000, growsAfter: 5,
                   hand: 1, dragTo: -1500});
ck('a drag further than the half-built board reaches is not clamped away',
   early.landed === -1500, 'landed at ' + early.landed);

// ── and nobody touching it still restores in full ───────────────
const still = run({wanted: -1800, roomAtFirst: 0, roomLater: 2000, growsAfter: 3});
ck('without a hand on it the offset is restored as before',
   still.landed === -1800, 'landed at ' + still.landed);

// ── the live redraw waits for a still board ───────────────────────
const live = src.slice(src.indexOf('const Live'), src.indexOf('const Automations'));
ck('a live event is not applied while the board is being scrolled',
   /async apply\(\)\{[\s\S]*?this\.busy\(\)\|\|this\.scrolling\(\)/.test(live));
ck('...nor is the whole board refetched and redrawn',
   /async refreshBoard\(\)\{[\s\S]*?this\.busy\(\)\|\|this\.scrolling\(\)/.test(live));
const busy = live.slice(live.indexOf('  busy(){'), live.indexOf('  scrolling(){'));
ck('busy() itself is unchanged — it also gates the row after one\'s own write',
   busy.length > 0 && !/_viewHandT/.test(busy));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
