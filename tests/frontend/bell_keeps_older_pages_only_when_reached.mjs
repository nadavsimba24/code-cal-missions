/* הפעמון שומר את הדפים הישנים שנטענו רק כשהדף העליון מגיע אליהם.

   The bell pages back through old notifications as it is scrolled
   (tests/test_the_bell_reaches_old_notifications.py is the server's half).
   Notif.load() runs on a timer and on every live event and fetches only the
   newest page, so it keeps the pages somebody already scrolled down to under
   it. It must keep them only when the new page REACHES them: after a burst
   larger than a page, keeping them would leave the stretch between the new
   top and the held rows unseen for good, since paging continues below them.

   Driven by tests/test_the_bell_reaches_old_notifications.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

// Searched for inside Notif only: other objects in the app have a load() too.
const NOTIF = src.indexOf('const Notif={');
function method(name){
  const re = new RegExp(`\\n  (?:async )?${name}\\(`, 'g'); re.lastIndex = NOTIF;
  const m = re.exec(src);
  if (!m) throw new Error('not found: ' + name);
  let d = 0;
  for (let k = src.indexOf('{', m.index); k < src.length; k++){
    if (src[k] === '{') d++;
    else if (src[k] === '}'){ d--; if (!d) return src.slice(m.index + 1, k + 1); }
  }
}

let pass = 0, fail = 0;
const ck = (n, c, x = '') => { c ? (pass++, console.log('  OK   ' + n)) : (fail++, console.log('  FAIL ' + n + (x ? '  → ' + x : ''))); };

// notification id i, written at minute i: newest first, like the server
const at = i => `2026-12-13T10:${String(Math.floor(i / 60)).padStart(2, '0')}:${String(i % 60).padStart(2, '0')}`;
const row = i => ({id: i, created_at: at(i), is_read: true});
const range = (hi, lo) => { const a = []; for (let i = hi; i >= lo; i--) a.push(row(i)); return a; };

function bell(serverPage){
  const N = new Function('meId', 'api', 'document',
    'return {items:[],unread:0,hasMore:false,_more:false,badge(){},render(){},'
    + method('_before') + ',' + method('load') + '};')(
      () => 7,
      async () => serverPage(),
      {getElementById: () => null});
  return N;
}

// ── a few new ones: the held pages are reached and kept ───────────────────
{
  const N = bell(() => ({notifications: range(1003, 974), has_more: true, unread_count: 0}));
  N.items = range(1000, 941); N.hasMore = true;      // two pages scrolled
  await N.load();
  const ids = N.items.map(n => n.id);
  ck('three new arrivals: the new top page overlaps, the older pages stay',
     ids[0] === 1003 && ids[ids.length - 1] === 941 && ids.length === 63, ids.length);
  ck('…with no row twice', new Set(ids).size === ids.length);
  ck('…and the bell still knows there is more below', N.hasMore === true);
}

// ── a burst larger than a page: the held pages are dropped ────────────────
{
  const N = bell(() => ({notifications: range(1045, 1016), has_more: true, unread_count: 0}));
  N.items = range(1000, 941); N.hasMore = true;
  await N.load();
  const ids = N.items.map(n => n.id);
  ck('forty-five new arrivals: nothing is kept below a gap (1015..1001)',
     ids.length === 30 && ids[ids.length - 1] === 1016, ids.slice(-3).join(','));
  ck('…and paging goes on from the new top', N.hasMore === true);
}

// ── order is the server's (created_at, id), not the id alone ──────────────
{
  const late = {id: 999, created_at: at(1001) , is_read: true};   // id older, time newer
  const N = bell(() => ({notifications: range(1010, 1002), has_more: false, unread_count: 0}));
  N.items = [late].concat(range(1001, 990)); N.hasMore = false;
  await N.load();
  const ids = N.items.map(n => n.id);
  ck('a row whose id is older but whose time is newer than the page floor is not mistaken for a held older row',
     !ids.slice(9).includes(999) || ids.indexOf(999) < ids.indexOf(1001), ids.join(','));
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
