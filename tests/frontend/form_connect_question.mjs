/* שאלת קישור לפריטים בלוח אחר — כפי שהמשיב רואה אותה.

   The server decides who may be offered another board's items, and answers
   with {type:'connect', options:[{value,label}], multiple, truncated?}. This
   harness checks the other half: that the ONE renderer (frontend/form-paper.js)
   draws that answer as something a person can use, and gives it back as what
   the server will check.

     · a radio per item where the column takes one, a tick where it takes several
     · an item's title is text, never markup — a title is anybody's to write
     · the search box narrows the list
     · a capped list says it is capped
     · no options (a stranger, or no access) is a sentence, not an empty box —
       and it carries the question's id and can take the focus, so a required
       one is reported beside the field
     · collect() answers with numbers, the ids the server compares
     · a required question left empty is reported beside the field

   The renderer is run, not read, and its output is parsed into a small tree
   so collect() and filterConnect() act on the very markup the renderer drew.
   Driven by tests/test_form_connect_question.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const PAPER = fs.readFileSync(path.join(ROOT, 'frontend', 'form-paper.js'), 'utf8');

let pass = 0, fail = 0;
const ck = (n, c, x = '') => { c ? (pass++, console.log('  OK   ' + n))
                                 : (fail++, console.log('  FAIL ' + n + (x ? '  → ' + x : ''))); };

/* ── a tree for the renderer's own markup ─────────────────────────────
   Just what collect() and filterConnect() reach for: querySelector(All) with
   simple selectors, classList, getAttribute, style, hidden, checked. Anything
   it cannot read throws rather than quietly matching nothing. */
const VOID = new Set(['input', 'img', 'br', 'hr', 'meta', 'link']);
class El {
  constructor(tag, attrs) {
    this.tagName = tag.toUpperCase(); this.attrs = attrs; this.kids = [];
    this.parentNode = null; this.style = {}; this.checked = false;
    this._hidden = 'hidden' in attrs;
  }
  get id() { return this.attrs.id || ''; }
  get value() { return this.attrs.value == null ? '' : unesc(this.attrs.value); }
  set value(v) { this.attrs.value = String(v); }
  get hidden() { return this._hidden; }
  set hidden(v) { this._hidden = !!v; }
  get classList() {
    const l = (this.attrs.class || '').split(/\s+/).filter(Boolean);
    return {contains: c => l.includes(c)};
  }
  getAttribute(n) { return n in this.attrs ? this.attrs[n] : null; }
  get children() { return this.kids.filter(k => k instanceof El); }
  get textContent() { return this.kids.map(k => typeof k === 'string' ? k : k.textContent).join(''); }
  querySelector(s) { return this.querySelectorAll(s)[0] || null; }
  querySelectorAll(sel) {
    const out = [];
    const walk = n => { for (const k of n.children) { if (match(k, sel)) out.push(k); walk(k); } };
    walk(this); return out;
  }
  focus() {}
}
const unesc = s => String(s).replace(/&quot;/g, '"').replace(/&lt;/g, '<')
  .replace(/&gt;/g, '>').replace(/&amp;/g, '&');
function match(el, sel) {
  return sel.split(',').some(one => {
    const s = one.trim();
    const tag = /^[a-zA-Z][\w-]*/.exec(s);
    if (tag && el.tagName !== tag[0].toUpperCase()) return false;
    const rest = s.slice(tag ? tag[0].length : 0);
    const parts = rest.match(/\[[^\]]*\]|[.#][\w-]+|:checked/g) || [];
    if (parts.join('').length !== rest.length) throw new Error('selector the harness cannot read: ' + s);
    return parts.every(p => {
      if (p === ':checked') return el.checked;
      if (p[0] === '.') return el.classList.contains(p.slice(1));
      if (p[0] === '#') return el.id === p.slice(1);
      const a = /^\[([\w-]+)(?:="([^"]*)")?\]$/.exec(p);
      if (!a) throw new Error('attribute selector the harness cannot read: ' + p);
      const got = el.getAttribute(a[1]);
      return got !== null && (a[2] === undefined || got === a[2]);
    });
  });
}
function parse(html) {
  const root = new El('#root', {}), stack = [root];
  const re = /<(\/?)([a-zA-Z][\w-]*)((?:"[^"]*"|'[^']*'|[^>])*)>/g;
  let m, last = 0;
  while ((m = re.exec(html))) {
    const text = html.slice(last, m.index);
    if (text) stack[stack.length - 1].kids.push(text);
    last = re.lastIndex;
    if (m[1]) { if (stack.length > 1) stack.pop(); continue; }
    const attrs = {};
    const ar = /([:@\w-]+)(?:\s*=\s*"([^"]*)"|\s*=\s*'([^']*)')?/g;
    let a; while ((a = ar.exec(m[3]))) attrs[a[1]] = a[2] ?? a[3] ?? '';
    const el = new El(m[2], attrs);
    el.parentNode = stack[stack.length - 1];
    stack[stack.length - 1].kids.push(el);
    if (!VOID.has(m[2].toLowerCase())) stack.push(el);
  }
  return root;
}

/* The renderer, with a document whose getElementById reads the tree the
   test mounted — filterConnect() goes through `document`, as it must on the
   page. */
let mounted = null;
globalThis.document = {getElementById: id => mounted && mounted.querySelector('#' + id)};
const FormPaper = new Function(PAPER + ';return FormPaper;')();
const FILL = {fill: true, upload: true};
const mount = (components, opts = FILL) => {
  const doc = {design: {}, components};
  mounted = parse(FormPaper.html(doc, opts));
  return {doc, root: mounted, html: FormPaper.html(doc, opts)};
};
const Q = (over) => ({id: 7, kind: 'question', type: 'connect', label: 'לקוח',
                      description: '', required: false, settings: {}, ...over});
const ITEMS = [{value: 31, label: 'אגס'}, {value: 32, label: 'בננה'}, {value: 33, label: 'גזר'}];
const rowInputs = (root, id) => root.querySelector('#fa-' + id)
  .querySelectorAll('input').filter(i => i.value !== '');

// ── 1 · fillable at all ──────────────────────────────────────────────
ck('connect is a question a form can be filled in with',
   FormPaper.FILLABLE.includes('connect'), FormPaper.FILLABLE.join(','));
{
  const {html} = mount([Q({options: ITEMS})]);
  ck('…so the page does not refuse it', !/fv-unsupported/.test(html), html.slice(0, 200));
}

// ── 2 · one or several ───────────────────────────────────────────────
{
  const {root} = mount([Q({options: ITEMS, multiple: true})]);
  const ins = rowInputs(root, 7);
  ck('several: a tick box per item', ins.length === 3 && ins.every(i => i.attrs.type === 'checkbox'),
     ins.map(i => i.attrs.type).join(','));
  ck('…each carrying the item id', ins.map(i => i.value).join() === '31,32,33');
  ck('…in a group named by the question',
     root.querySelector('#fa-7').getAttribute('role') === 'group'
     && root.querySelector('#fa-7').getAttribute('aria-labelledby') === 'fvq-7-l');
}
{
  const {root} = mount([Q({options: ITEMS, multiple: false})]);
  const ins = rowInputs(root, 7);
  ck('one: a radio per item', ins.length === 3 && ins.every(i => i.attrs.type === 'radio'),
     ins.map(i => i.attrs.type).join(','));
  ck('…sharing one name, so choosing one un-chooses the other',
     new Set(ins.map(i => i.attrs.name)).size === 1 && !!ins[0].attrs.name);
  ck('…in a radiogroup', root.querySelector('#fa-7').getAttribute('role') === 'radiogroup');
}

// ── 3 · a title is text ──────────────────────────────────────────────
{
  const evil = '<img src=x onerror="alert(1)">';
  const {html, root} = mount([Q({options: [{value: 40, label: evil}]})]);
  ck('an item title is escaped, never markup', !html.includes('<img src=x')
     && html.includes('&lt;img src=x onerror=&quot;alert(1)&quot;&gt;'),
     (/.{0,60}onerror.{0,60}/.exec(html) || [''])[0]);
  ck('…and no <img> reaches the page', !root.querySelectorAll('img').length);
  const evilId = '1" onfocus="alert(1)';
  const h2 = mount([Q({options: [{value: evilId, label: 'x'}]})]).html;
  ck('…nor does a value break out of its attribute', !/ onfocus="alert/.test(h2));
}

// ── 4 · the search box ───────────────────────────────────────────────
{
  const {root} = mount([Q({options: ITEMS})]);
  const box = root.querySelector('#fa-7-q');
  ck('there is a search box for the list', !!box && box.attrs.type === 'search');
  const rows = () => root.querySelector('#fa-7').querySelectorAll('label')
    .filter(l => l.getAttribute('data-l') !== null);
  const shown = () => rows().filter(r => r.style.display !== 'none').map(r => r.textContent.trim());
  box.value = 'בננ';
  FormPaper.filterConnect(box);
  ck('typing narrows the list to what matches', JSON.stringify(shown()) === '["בננה"]',
     JSON.stringify(shown()));
  ck('…and the "nothing found" line stays hidden while something matches',
     root.querySelector('#fa-7-none').hidden === true);
  box.value = 'zzz';
  FormPaper.filterConnect(box);
  ck('a search that matches nothing hides every row', shown().length === 0, JSON.stringify(shown()));
  ck('…and says so', root.querySelector('#fa-7-none').hidden === false);
  box.value = '';
  FormPaper.filterConnect(box);
  ck('clearing the search brings every row back', shown().length === 3, JSON.stringify(shown()));
  rowInputs(root, 7)[1].checked = true;
  box.value = 'אגס';
  FormPaper.filterConnect(box);
  const got = FormPaper.collect({components: [Q({options: ITEMS})]}, root);
  ck('a chosen item filtered out of view is still the answer',
     JSON.stringify(got.answers['7']) === '[32]', JSON.stringify(got.answers));
}

// ── 5 · the cap ──────────────────────────────────────────────────────
{
  const {root} = mount([Q({options: ITEMS, truncated: true, limit: 750})]);
  const note = root.querySelector('.fv-cx-more');
  ck('a truncated list says it is truncated', !!note && note.textContent.trim().length > 10,
     note && note.textContent);
  ck('…by the limit the server sent, not a number of its own',
     !!note && /\b750\b/.test(note.textContent) && !/1000/.test(note.textContent),
     note && note.textContent);
  /* The search is local, over what was sent: an item past the cap is not on
     the page, so a note telling somebody to type to find it is a promise the
     box cannot keep. */
  ck('…and does not promise that typing finds more',
     !!note && !/הקלידו|חפשו|לחפש/.test(note.textContent), note && note.textContent);
  ck('…and a whole list says nothing of the kind',
     !mount([Q({options: ITEMS})]).root.querySelector('.fv-cx-more'));
}

// ── 6 · nobody to offer ──────────────────────────────────────────────
{
  const {root, html} = mount([Q({options: [], required: true})]);
  const el = root.querySelector('#fa-7');
  ck('no options: a sentence, not an empty list', !!el && el.classList.contains('fv-connect-off')
     && !el.querySelectorAll('input').length && el.textContent.trim().length > 20, html.slice(0, 300));
  ck('…saying it is open only to people with access', /גישה/.test(el.textContent), el.textContent);
  ck('…carrying the question id, so collect() finds it', el.getAttribute('data-q') === '7');
  ck('…and able to take the focus', el.getAttribute('tabindex') === '-1');
  const got = FormPaper.collect({components: [Q({options: [], required: true})]}, root);
  ck('…so a required one is reported missing, with the reason',
     got.missing.length === 1 && got.missing[0].id === 7 && !!got.missing[0].why,
     JSON.stringify(got.missing));
  ck('…and nothing is sent for it', !('7' in got.answers));
}

// ── 6b · allowed to look, and nothing there ──────────────────────────
/* No items is not no access. A member of an empty target board is told
   there is nothing to choose yet — the no-access sentence would be telling
   them the form is closed to them, which is false. */
{
  const {root} = mount([Q({options: [], may_see: true})]);
  const el = root.querySelector('#fa-7');
  ck('an empty board, to someone who may see it: "nothing to choose yet"',
     !!el && el.textContent.includes('אין בלוח המקושר פריטים שאפשר לבחור כרגע.'),
     el && el.textContent);
  ck('…and not the no-access sentence', !!el && !/גישה/.test(el.textContent), el && el.textContent);
  ck('…still a sentence carrying the question id, able to take the focus',
     !!el && el.getAttribute('data-q') === '7' && el.getAttribute('tabindex') === '-1'
     && !el.querySelectorAll('input').length);
  const none = mount([Q({options: [], may_see: false})]).root.querySelector('#fa-7');
  ck('may_see false is the no-access sentence', /גישה/.test(none.textContent)
     && !none.textContent.includes('אין בלוח המקושר'), none.textContent);
}

// ── 7 · what comes back out ──────────────────────────────────────────
{
  const {root, doc} = mount([Q({options: ITEMS})]);
  const ins = rowInputs(root, 7);
  ins[0].checked = true; ins[2].checked = true;
  const got = FormPaper.collect(doc, root);
  ck('collect() answers with the ids as numbers',
     JSON.stringify(got.answers['7']) === '[31,33]', JSON.stringify(got.answers));
  ck('…and refuses nothing', !got.missing.length && !got.bad.length);
}
{
  const {root, doc} = mount([Q({options: ITEMS, multiple: false})]);
  rowInputs(root, 7)[1].checked = true;
  const got = FormPaper.collect(doc, root);
  ck('one link is still a list of one number', JSON.stringify(got.answers['7']) === '[32]',
     JSON.stringify(got.answers));
}
{
  const {root, doc} = mount([Q({options: ITEMS})]);
  const got = FormPaper.collect(doc, root);
  ck('an optional question left blank sends nothing', !('7' in got.answers) && !got.missing.length,
     JSON.stringify(got));
}

// ── 8 · required and empty ───────────────────────────────────────────
{
  const {root, doc, html} = mount([Q({options: ITEMS, required: true})]);
  ck('a required question is marked so', /class="fv-req"/.test(html)
     && root.querySelector('#fa-7').getAttribute('aria-required') === 'true');
  ck('…and has an error slot beside the field', !!root.querySelector('#fa-7-e')
     && root.querySelector('#fa-7-e').getAttribute('role') === 'alert');
  const got = FormPaper.collect(doc, root);
  ck('left empty, it is reported missing by its own id',
     got.missing.length === 1 && got.missing[0].id === 7 && got.missing[0].label === 'לקוח',
     JSON.stringify(got.missing));
  ck('…and is not sent', !('7' in got.answers));
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
