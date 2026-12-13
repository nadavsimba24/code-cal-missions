/* Two rules of the status editors, pinned on the code that draws them.

   1. A colour another row already wears is not offered. Two statuses in one
      colour read as one status on the board — the pill is recognised by its
      colour before its word is read. The grid draws a taken colour faded and
      disabled, the row's own colour marked and disabled (picking it changes
      nothing), and swatchPick refuses a taken colour for every way into it
      that is not the grid.

   2. "הוסף סטטוס" leaves the person on the row they just added. showModal
      replaces the modal's contents, so every redraw used to throw the list
      back to its top; on a long column the new row was then out of sight at
      the bottom. _vocabRedraw carries the scroll across the redraw and brings
      the new row into view with its name focused and selected.

   Driven by tests/test_status_editor_colours_and_scroll.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

function grab(name){
  const m = new RegExp(`^(?:async )?function ${name}\\(`, 'm').exec(src);
  if (!m) throw new Error('not found: ' + name);
  let d = 0;
  for (let k = src.indexOf('{', m.index); k < src.length; k++){
    if (src[k] === '{') d++;
    else if (src[k] === '}'){ d--; if (!d) return src.slice(m.index, k + 1); }
  }
}
function grabConst(name){
  const m = new RegExp(`^const ${name}=[\\s\\S]*?;\\n`, 'm').exec(src);
  if (!m) throw new Error('not found: const ' + name);
  return m[0];
}

let pass = 0, fail = 0;
const ck = (n, c, x = '') => { c ? (pass++, console.log('  OK   ' + n)) : (fail++, console.log('  FAIL ' + n + (x ? '  → ' + x : ''))); };

// ── a minimal DOM: just enough of #modal / .mbody / .st-row for a redraw ─────
function fakeDom(){
  const dom = {modal: null, focused: null, selected: null, scrolledInto: null};
  dom.paint = rowsCount => {
    const rows = Array.from({length: rowsCount}, (_, i) => {
      const inp = {focus(){ dom.focused = i; }, select(){ dom.selected = i; }};
      return {scrollIntoView(){ dom.scrolledInto = i; }, querySelector: () => inp};
    });
    const mbody = {scrollTop: 0, querySelectorAll: () => rows};
    dom.modal = {scrollTop: 0, querySelector: () => mbody};
  };
  dom.document = {getElementById: id => String(id).startsWith('sw-')
    ? {style: {}, dataset: {}} : dom.modal};
  return dom;
}

function editor(draft){
  const dom = fakeDom();
  const env = {
    document: dom.document,
    toast: m => env.toasts.push(m), toasts: [],
    openCellPop: (_b, html) => { env.pop = html; }, pop: '',
    closeCellPops: () => {},
    window: {},
    _csDraft: draft, _stDraft: [], _prDraft: [], _csUse: {},
    STATUS_COL_MAX: 30,
    renderCount: 0,
  };
  const keys = Object.keys(env);
  const names = ['safeColor', 'paletteKey', 'vocabColorClash', 'vocabClashMsg', '_vocabRedraw', '_vocabFreeColor', 'swatchTaken', 'swatchPop', 'swatchPick', '_csAdd', '_csMove', '_csSet'];
  const body = grabConst('HEX6') + grabConst('STATUS_PALETTE') + grabConst('SWATCH_SET') + grabConst('SWATCH_DRAFT')
    // the real modal is replaced by the stub: every paint starts at scrollTop 0
    + 'function _renderColStatusModal(){ env.renderCount++; dom.paint(_csDraft.length); }'
    + names.map(grab).join(';')
    + `; window._csSet=_csSet; return {${names.join(',')}};`;
  const fns = new Function('env', 'dom', ...keys, body).apply(null, [env, dom, ...keys.map(k => env[k])]);
  dom.paint(draft.length);
  return {env, dom, ...fns};
}

// ── 1. colours ───────────────────────────────────────────────────────────────
{
  const e = editor([{label:'א', color:'#0F7F4D'}, {label:'ב', color:'#9dd335'}, {label:'ג', color:'#FECA29'}]);
  const btn = {dataset: {color: '#0F7F4D'}};
  e.swatchPop({preventDefault(){}, stopPropagation(){}, currentTarget: btn}, 'cs', 0);
  const cell = c => (e.env.pop.split('<button').find(p => p.includes(`background:${c}`)) || '');
  ck('the row\'s own colour is marked and not pressable',
     /sw-cell on/.test(cell('#0F7F4D')) && /\bdisabled\b/.test(cell('#0F7F4D')), cell('#0F7F4D'));
  ck('a colour another row wears is disabled (compared case-blind)',
     /\bused\b/.test(cell('#9DD335')) && /\bdisabled\b/.test(cell('#9DD335')), cell('#9DD335'));
  ck('...and says why', cell('#FECA29').includes('הצבע כבר בשימוש'));
  ck('a free colour stays pressable', !/\bdisabled\b/.test(cell('#C9B549')), cell('#C9B549'));

  e.swatchPick('cs', 0, '#FECA29');
  ck('swatchPick refuses a colour another row wears', e.env._csDraft[0].color === '#0F7F4D');
  ck('...and says so', e.env.toasts.some(t => t.includes('בשימוש')));
  e.swatchPick('cs', 0, '#C9B549');
  ck('a free colour is taken', e.env._csDraft[0].color === '#C9B549');

  e._csAdd();
  const added = e.env._csDraft[e.env._csDraft.length - 1].color.toUpperCase();
  const others = e.env._csDraft.slice(0, -1).map(s => s.color.toUpperCase());
  ck('a new status gets a colour nobody wears', !others.includes(added), added);
}

// ── 1b. a saved colour off the palette counts as the palette colour it looks like
{
  // #00c875 is monday's green — on screen it is the palette's #1AC877
  const e = editor([{label:'בוצע', color:'#00c875'}, {label:'חדש', color:'#C4C4C4'}]);
  e.swatchPop({preventDefault(){}, stopPropagation(){}, currentTarget: {dataset: {color: '#C4C4C4'}}}, 'cs', 1);
  const cell = c => (e.env.pop.split('<button').find(p => p.includes(`background:${c}`)) || '');
  ck('the palette green that looks like a saved #00c875 is not offered',
     /\bdisabled\b/.test(cell('#1AC877')), cell('#1AC877'));
  ck('...while its palette neighbour stays available', !/\bdisabled\b/.test(cell('#0F7F4D')));
  e.swatchPick('cs', 1, '#1AC877');
  ck('swatchPick refuses the look-alike too', e.env._csDraft[1].color === '#C4C4C4');
  ck('two neighbouring palette entries are never merged',
     e.paletteKey('#9BADBC') === '#9BADBC' && e.paletteKey('#9D99B8') === '#9D99B8');
}

// ── 1c. the save refuses a list that already holds a clash ─────────────────
{
  const e = editor([]);
  const cl = e.vocabColorClash([{label:'בוצע', color:'#00c875'}, {label:'אחר', color:'#AABEE7'},
                                {label:'גמור', color:'#1AC877'}]);
  ck('a list with two look-alike colours is a clash', cl && cl[0].label === 'בוצע' && cl[1].label === 'גמור',
     JSON.stringify(cl));
  ck('...and the message names both statuses', cl && e.vocabClashMsg(cl).includes('בוצע') && e.vocabClashMsg(cl).includes('גמור'));
  ck('distinct colours are no clash',
     e.vocabColorClash([{label:'א', color:'#1AC877'}, {label:'ב', color:'#DB2D4C'}]) === null);
  ck('a blank row does not count',
     e.vocabColorClash([{label:'א', color:'#1AC877'}, {label:'  ', color:'#1AC877'}]) === null);
  for (const fn of ['_csSave', '_stSave', '_prSave'])
    ck(`${fn} checks the colours before it writes`, /vocabColorClash\(/.test(grab(fn)));
}

// ── 2. scroll ────────────────────────────────────────────────────────────────
{
  const draft = Array.from({length: 18}, (_, i) => ({label: 'ס' + i, color: '#C4C4C4'}));
  const e = editor(draft);
  e.dom.modal.querySelector().scrollTop = 420;
  e._csAdd();
  ck('adding redraws the modal', e.env.renderCount === 1);
  ck('the list keeps its scroll instead of jumping to the top',
     e.dom.modal.querySelector().scrollTop === 420, String(e.dom.modal.querySelector().scrollTop));
  ck('the new row is brought into view', e.dom.scrolledInto === 18, String(e.dom.scrolledInto));
  ck('its name is focused and selected, ready to type over',
     e.dom.focused === 18 && e.dom.selected === 18);

  e.dom.modal.querySelector().scrollTop = 300; e.dom.focused = null;
  e._csMove(5, 1);
  ck('moving a row keeps the scroll too', e.dom.modal.querySelector().scrollTop === 300);
  ck('...and does not steal focus', e.dom.focused === null);
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
