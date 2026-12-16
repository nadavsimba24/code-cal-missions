/* "שליחת תשובה נוספת" starts a new form that can be sent.

   The public page guards against a double send with a `sending` flag. It
   was released only when a send FAILED: after a send that succeeded it
   stayed set, so the fresh form drawn by "שליחת תשובה נוספת" sat on screen
   and every press of send returned on the first line of send() — no
   request, no error, no second record on the board.

   Run here as the page runs it: the page's own script, against a fetch that
   answers like the server and a document just big enough to hold it.
   Pinned: the second form sends; it sends under a NEW submission id (the
   same id would be taken by the server for a replay of the first and
   create nothing); and a retry after a failure keeps its id, as before.

   Driven by tests/test_public_form_page.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'public-form.html'), 'utf8');
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
const page = scripts.find(s => s.includes('async function send()'));
if(!page) throw new Error('the public page script is no longer where this can read it');

/* the smallest document the page needs: elements by id, created on demand */
const els = {};
const el = id => els[id] || (els[id] = {
  id, innerHTML: '', textContent: '', hidden: false, disabled: false, value: '',
  classList: {toggle(){}, add(){}, remove(){}},
  addEventListener(type, fn){ (this._on = this._on || {})[type] = fn; },
  querySelectorAll(){ return []; }, prepend(){}, remove(){ delete els[id]; },
  focus(){}, scrollIntoView(){}, setAttribute(){},
});
const document = {
  getElementById: id => (id === 'app' || els[id]) ? el(id) : null,
  createElement: () => el('fv-top'),
  title: '',
};
const location = {pathname: '/forms/tok123', replace(){}};
/* the renderer's two answers: a form with a send button and one question */
const FormPaper = {
  html(){ el('fv-form'); el('fv-send'); return '<form>'; },
  collect(){ return {answers: {'1': 'תשובה'}, missing: [], bad: []}; },
};
const fpEsc = s => String(s == null ? '' : s);
let failNext = false;
const sent = [];
const fetch = async (url, opts) => {
  if(/\/submit$/.test(url)){
    sent.push(JSON.parse(opts.body).submission_id);
    if(failNext){ failNext = false;
      return {ok: false, status: 503, json: async () => ({detail: 'תקלה'})}; }
    return {ok: true, status: 200, json: async () => ({ok: true, allow_another: true, title: 'תודה'})};
  }
  return {ok: true, status: 200, json: async () => ({components: [{id: 1, kind: 'question'}], design: {}})};
};
let n = 0;
const crypto = {randomUUID: () => 'sid-' + (++n)};

const run = new Function('document', 'location', 'FormPaper', 'fpEsc', 'fetch', 'crypto',
  page.replace(/\nload\(\);\s*$/, '\n') + '\nreturn {load, send};');
const P = run(document, location, FormPaper, fpEsc, fetch, crypto);
const tick = () => new Promise(r => setTimeout(r, 0));

let fails = 0;
const ck = (label, ok, got) => {
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${label}${ok ? '' : `  (got ${JSON.stringify(got)})`}`);
  if(!ok) fails++;
};

await P.load(); await tick();
await P.send(); await tick();
ck('the first response is sent', sent.length === 1, sent);
ck('…and the thank-you screen offers another', /שליחת תשובה נוספת/.test(el('app').innerHTML),
   el('app').innerHTML.slice(0, 120));

// "שליחת תשובה נוספת" — the button calls load()
await P.load(); await tick();
await P.send(); await tick();
ck('the second response is sent too', sent.length === 2, sent);
ck('…under a new submission id, so the server makes a second record',
   sent.length === 2 && sent[0] !== sent[1], sent);

// a third, with a failure in the middle: the retry is the SAME attempt
await P.load(); await tick();
failNext = true;
await P.send(); await tick();
await P.send(); await tick();
ck('a retry after a failure is sent', sent.length === 4, sent);
ck('…and keeps the id of the attempt it repeats', sent[2] === sent[3] && sent[2] !== sent[1], sent);

process.exit(fails ? 1 : 0);
