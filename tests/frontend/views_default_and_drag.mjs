/* The board's default view, and dragging the strip — the board admin's.

   Pinned, by running the real Views object out of index.html (the same lift
   view_strip.mjs uses):
     · the default view is drawn on its own (tabsHTML(true)) and left out of
       the rest of the strip, so renderTabs can put it first — right-most,
       ahead of "טבלה ראשית" — and it carries its own labelled mark;
     · the menu offers "הגדרה כתצוגת ברירת מחדל" / "ביטול…" only where the
       server said can_arrange, and never on a form or a dashboard;
     · each tab names its view (data-vid), which is what the drag reads back;
     · renderTabs draws the default first and the saved run in #tab-views,
       and arms the drag.
   Driven by tests/test_board_default_view_and_order.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

let pass = 0, fail = 0;
const ck = (n, c, x = '') => { c ? (pass++, console.log('  OK   ' + n))
                                 : (fail++, console.log('  FAIL ' + n + (x ? '  → ' + String(x).slice(0, 240) : ''))); };

const i = src.indexOf('const Views = {');
const j = src.indexOf('\n};', i);
const Views = new Function('esc', 'st', 'isMobile', 'toast', 'closeCellPops', 'openCellPop',
  'return ' + src.slice(i + 'const Views = '.length, j + 2))(
    x => String(x == null ? '' : x), {board: {id: 1}}, () => false, () => {}, () => {}, () => {});

const V = (over = {}) => Object.assign({
  id: 7, name: 'תצוגה', locked: false, pinned: false, blocked: false, needs_fix: [],
  can_edit: true, can_lock: true, can_duplicate: true,
}, over);

Views.items = [V({id: 1, name: 'חוזים פעילים'}), V({id: 2, name: 'הכל'}), V({id: 3, name: 'ארכיון'})];
Views.defaultId = 1;
Views.active = null;
Views.dirty = () => false;

// ── the default is drawn apart, first ───────────────────────────────────────
{
  const first = Views.tabsHTML(true), rest = Views.tabsHTML();
  ck('the default view is drawn on its own', /חוזים פעילים/.test(first) && !/הכל/.test(first), first);
  ck('…and left out of the rest of the strip', !/חוזים פעילים/.test(rest) && /הכל/.test(rest) && /ארכיון/.test(rest), rest);
  ck('…with a labelled mark', /fa-house[^>]*aria-label="תצוגת ברירת המחדל של הלוח"/.test(first), first);
  ck('every tab names its view for the drag', /data-vid="2"/.test(rest) && /data-vid="3"/.test(rest), rest);
  Views.defaultId = null;
  ck('with no default, the whole strip is drawn as before',
     ['חוזים פעילים', 'הכל', 'ארכיון'].every(n => Views.tabsHTML().includes(n)) && Views.tabsHTML(true) === '');
  Views.defaultId = 1;
}

// ── the menu ────────────────────────────────────────────────────────────────
{
  const acts = v => Views.actionsFor(v).map(a => a[0]);
  Views.canArrange = true;
  ck('the board admin is offered "make this the default"', acts(V({id: 2})).includes('default'));
  ck('…and on the default, "take it off"', acts(V({id: 1})).includes('undefault') && !acts(V({id: 1})).includes('default'));
  ck('…worded in Hebrew', Views.actionsFor(V({id: 2})).some(a => a[1] === 'הגדרה כתצוגת ברירת מחדל'));
  ck('a form is never offered as the default', !acts(V({id: 9, kind: 'form'})).some(a => /default/.test(a)));
  ck('a dashboard neither', !acts(V({id: 9, kind: 'dash'})).some(a => /default/.test(a)));
  Views.canArrange = false;
  ck('someone who is not the board admin is not offered it', !acts(V({id: 2})).some(a => /default/.test(a)));
}

// ── renderTabs puts it first and arms the drag ─────────────────────────────
{
  const a = src.indexOf('function renderTabs(){');
  const fn = src.slice(a, src.indexOf('\n}\n', a));
  ck('renderTabs draws the default before the board\'s own tabs', /dd \+ firstV \+ tabs \+ saved/.test(fn));
  ck('…the rest of the saved run inside #tab-views', /id="tab-views"/.test(fn));
  ck('…and arms the drag after drawing', /Views\.armDrag\(\)/.test(fn));
  const a2 = src.indexOf('  armDrag(){'), arm = src.slice(a2, src.indexOf('\n  },', a2));
  ck('the drag is armed only for the board admin', /if\(!el\|\|!this\.canArrange/.test(arm));
  ck('…one instance, the previous destroyed first (the strip is a new element each render)',
     /this\._drag\.destroy\(\)/.test(arm) && arm.indexOf('_drag.destroy') < arm.indexOf('sortableOn('));
  ck('…by Sortable\'s own fallback, as every other drag here — the browser\'s drag never started on a tab',
     /forceFallback:true/.test(arm) && /fallbackTolerance:/.test(arm));
  ck('…and a drag reorders the strip in place, not by reloading (which drops the open view)',
     /renderTabs\(\)/.test(arm) && !/\.then\(\(\)=>this\.load/.test(arm));
}

console.log(`\n${pass} passed, ${fail} failed`);
if (fail) process.exit(1);
