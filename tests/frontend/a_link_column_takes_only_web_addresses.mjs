/* A link column takes a web address, and nothing that is not one.

   The "קישור" column is the one cell on the board whose value the browser
   turns into an href, so what its editor accepts is a security boundary, not
   a nicety: "javascript:alert(1)" stored once runs in the session of whoever
   clicks it next. The editor reads what was typed the way a person means it —
   "example.com" is https://example.com, "localhost:3000" is a host and a port,
   not a "localhost" scheme — and refuses, with the column's own sentence,
   anything that is not http(s) with a host, has whitespace in it, or is
   longer than 2048 characters. A display text longer than 255 characters is
   refused before it is sent.

   And the drawing side is stricter than the editor on purpose: linkSafeHref
   prefixes nothing, so a stored value that did not come through the door is
   shown, never linked.

   Runs the real linkNormalize, linkSafeHref and LinkCell.commit out of
   index.html. Driven by tests/test_a_link_column_takes_only_web_addresses.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

function grab(name){
  const m = new RegExp(`^(?:async )?function ${name}\\(`,'m').exec(src);
  if(!m) throw new Error('not found: '+name);
  let i=src.indexOf('{',m.index), d=0;
  for(let j=i;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){d--; if(!d) return src.slice(m.index,j+1);} }
}
function grabObj(name){
  const m = new RegExp(`^const ${name} *= *\\{`,'m').exec(src);
  if(!m) throw new Error('not found: '+name);
  let i=src.indexOf('{',m.index), d=0;
  for(let j=i;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){d--; if(!d) return src.slice(m.index,j+1)+';';} }
}
function grabLine(re){ const m=re.exec(src); if(!m) throw new Error('not found: '+re); return m[0]; }

const CONSTS = [
  grabLine(/^const LINK_URL_MAX=.*$/m),
  grabLine(/^const LINK_BAD_URL=.*$/m),
  grabLine(/^const LINK_LONG_TEXT=.*$/m),
].join('\n');

// what LinkCell.commit reaches for, recorded
const calls={api:[], errs:[], closed:0};
let editable=true;
const task={id:7, custom_fields:{}};
const L = new Function('customColumns','findAnyTask','canEditCol','toast','api','withMe','applyWriteEcho',
  'refreshRow','setCell','closeCellPops','openCellPop','copyToClipboard','document','esc',
  [CONSTS, grab('linkNormalize'), grab('linkSafeHref'), /* a shared helper, if the two doors are given one */ (/^function linkUrlSound\(/m.test(src)?grab('linkUrlSound'):''), grab('linkValue'), grab('linkCellLabel'),
   grabObj('LinkCell'),
   'return {LINK_URL_MAX, LINK_TEXT_MAX, LINK_BAD_URL, LINK_LONG_TEXT, linkNormalize, linkSafeHref, LinkCell};'].join('\n'))(
  ()=>[{id:'lk',type:'link'}],
  id=>id===7?task:null,
  ()=>editable,
  ()=>{},
  async (url,opts)=>{ calls.api.push({url,opts}); return {custom_fields:JSON.parse(opts.body).custom_fields}; },
  o=>JSON.stringify({...(o||{}),user_id:1}),
  ()=>{}, ()=>{}, async()=>{},
  ()=>{calls.closed++;},
  ()=>null, ()=>{},
  {querySelector:()=>null, getElementById:()=>null},
  s=>String(s));

let pass=0, fail=0;
const ck=(n,c,extra='')=>{ c?(pass++,console.log('  OK   '+n)) : (fail++,console.log('  FAIL '+n+(extra?'  → '+extra:''))); };
const N = s=>L.linkNormalize(s);
const ok = (s,want)=>{ const r=N(s); return r.url===want && !r.error; };
const refused = s=>{ const r=N(s); return r.error===L.LINK_BAD_URL && !('url' in r); };
const show = s=>JSON.stringify(N(s));

ck('the limits are the spec\'s: 2048 for an address, 255 for its text',
   L.LINK_URL_MAX===2048 && L.LINK_TEXT_MAX===255);
ck('the refusal says it in the column\'s own sentence',
   L.LINK_BAD_URL==='יש להזין כתובת קישור תקינה', L.LINK_BAD_URL);

// ── AC-02: a valid address is kept ──
ck('AC-02 an https address is kept as typed', ok('https://example.com/a?b=1#c','https://example.com/a?b=1#c'), show('https://example.com/a?b=1#c'));
ck('AC-02 an http address is kept as http, not upgraded', ok('http://example.com','http://example.com'), show('http://example.com'));
ck('AC-02 surrounding spaces are trimmed', ok('  https://example.com/x  ','https://example.com/x'), show('  https://example.com/x  '));
ck('AC-02 an upper-case scheme is still http(s)', ok('HTTPS://Example.com','HTTPS://Example.com'), show('HTTPS://Example.com'));
ck('AC-02 a Hebrew path stays readable, not percent-encoded',
   ok('https://example.co.il/דף-הבית','https://example.co.il/דף-הבית'), show('https://example.co.il/דף-הבית'));

// ── AC-03: https:// is put in front of a bare address ──
ck('AC-03 example.com becomes https://example.com', ok('example.com','https://example.com'), show('example.com'));
ck('AC-03 www.example.com/x becomes https://www.example.com/x', ok('www.example.com/x','https://www.example.com/x'), show('www.example.com/x'));
ck('AC-03 a host with a port is a host, not a scheme: example.com:8080/x',
   ok('example.com:8080/x','https://example.com:8080/x'), show('example.com:8080/x'));
ck('AC-03 localhost:3000 is a host and a port', ok('localhost:3000','https://localhost:3000'), show('localhost:3000'));
ck('AC-03 a scheme-relative //host/x is given https', ok('//host.example/x','https://host.example/x'), show('//host.example/x'));
ck('AC-03 a bare Hebrew address keeps its Hebrew', ok('gov.il/טפסים','https://gov.il/טפסים'), show('gov.il/טפסים'));

// ── AC-06: what is not an address is refused, with the message ──
for(const s of ['', '   ', null, undefined, 'exa mple.com', 'https://exa mple.com', 'https://example.com/a\tb',
                'https://example.com/\nx', 'https://', 'http://', '//', 'https://exa%mple.com'])
  ck(`AC-06 ${JSON.stringify(s)} is refused with the message`, refused(s), show(s));

// ── AC-16: no scheme but http(s), in any case ──
for(const s of ['javascript:alert(1)', 'JavaScript:alert(1)', 'JAVASCRIPT:alert(document.cookie)',
                'javascript://example.com/%0aalert(1)', 'data:text/html,<script>alert(1)</script>',
                'data:text/html;base64,PHNjcmlwdD4=', 'file:///etc/passwd', 'ftp://example.com/x',
                'mailto:a@example.com', 'vbscript:msgbox(1)'])
  ck(`AC-16 ${s} is refused, never turned into https://${s}`, refused(s), show(s));

// ── length ──
const base='https://example.com/';
const at2048 = base+'a'.repeat(2048-base.length);
const at2049 = base+'a'.repeat(2049-base.length);
ck('an address of exactly 2048 characters is taken', ok(at2048, at2048), N(at2048).error||'');
ck('an address of 2049 characters is refused', refused(at2049), show(at2049).slice(0,60));
const bare2041 = 'example.com/'+'a'.repeat(2041-12);   // 2049 once https:// is put in front
ck('the 2048 limit is counted after https:// is put in front', refused(bare2041), show(bare2041).slice(0,60));

/* The editor's own comment says it applies "the same rule the server applies
   on write". Where they part, the person is told the address is fine and
   then told by a toast that it is not — and, if a value of that shape ever
   lands, linkSafeHref will not link it. Pinned as agreement with the server's
   _link_url (backend/main.py), which refuses both of these. */
ck('an address the editor accepts is one the cell will link: https:example.com (no //) is refused or completed',
   (r=>r.error || L.linkSafeHref(r.url)!=='')(N('https:example.com')), show('https:example.com'));
ck('a right-to-left override inside an address is refused, as the server refuses it',
   refused('https://example.com/‮gpj.exe'), show('https://example.com/‮gpj.exe'));

/* A backslash, a user part and a host that is not a host. A browser reads
   "https://evil.com\\@good.com" as a path on evil.com, while a reader (and
   some parsers) see good.com; "https://google.com@evil.com" shows google and
   opens evil. The server's _link_url refuses all three shapes, and so does
   the editor — agreeing is the point. */
const tricky=['https://evil.com\\@good.com', 'https://good.com\\evil.com', 'example.com\\x',
              'https://google.com@evil.com', 'https://u:p@x.com', 'google.com@evil.com', '//u@host.example',
              'https://{}'];
for(const s of tricky)
  ck(`AC-16 ${JSON.stringify(s)} is refused by the editor`, refused(s), show(s));
for(const s of ['https://evil.com\\@good.com', 'https://google.com@evil.com', 'https://u:p@x.com', 'https://{}'])
  ck(`AC-16 a stored ${JSON.stringify(s)} gets no href`, L.linkSafeHref(s)==='', L.linkSafeHref(s));
ck('an "@" in the path, after the host, is not a user part', ok('https://example.com/@user','https://example.com/@user'), show('https://example.com/@user'));
ck('a bracketed IPv6 host is a host', ok('https://[::1]:8080/x','https://[::1]:8080/x'), show('https://[::1]:8080/x'));
ck('and is linked when stored', L.linkSafeHref('https://[::1]:8080/x')==='https://[::1]:8080/x');
ck('a hyphenated, Hebrew (IDN) host is a host', ok('https://עיריה-דוגמה.co.il/x','https://עיריה-דוגמה.co.il/x'), show('https://עיריה-דוגמה.co.il/x'));

// ── linkSafeHref: the href side prefixes nothing and admits only http(s) ──
const H = s=>L.linkSafeHref(s);
ck('an https address is its own href', H('https://example.com/x')==='https://example.com/x');
ck('an http address is its own href', H('http://example.com')==='http://example.com');
ck('a stored bare example.com is not linked (it did not come through the door)', H('example.com')==='');
ck('a stored //host is not linked', H('//example.com')==='');
ck('a stored javascript:alert(1) is never an href', H('javascript:alert(1)')==='');
ck('nor JavaScript: in another case', H('JavaScript:alert(1)')==='');
ck('nor data:', H('data:text/html,<b>x</b>')==='');
ck('nor file:', H('file:///etc/passwd')==='');
ck('nor an address with whitespace in it', H('https://example.com/a b')==='' && H('https://example.com/\tb')==='');
ck('nor one longer than 2048 characters', H(at2049)==='' && H(at2048)===at2048);
ck('nor something that is not a string', H(null)==='' && H(undefined)==='' && H({url:'https://x.com'})==='' && H(42)==='');

// ── through the editor: what Save does with each field ──
function commitWith(url,text){
  calls.api.length=0; calls.errs.length=0;
  const ui={value:url}, ti={value:text};
  const pop={_lk:{taskId:7,colId:'lk',prev:null}, querySelector:s=>s==='.wl-url'?ui:s==='.wl-text'?ti:null};
  L.LinkCell._pop=()=>pop;
  L.LinkCell._err=(inp,msg)=>calls.errs.push({field:inp===ui?'url':'text',msg});
  L.LinkCell._refocus=()=>{};
  return L.LinkCell.commit(false);
}
await commitWith('javascript:alert(1)','x');
ck('AC-16 Save on javascript: is refused under the address field, and nothing is sent',
   calls.api.length===0 && calls.errs.length===1 && calls.errs[0].field==='url' && calls.errs[0].msg===L.LINK_BAD_URL,
   JSON.stringify(calls));
await commitWith('not a url','');
ck('AC-06 Save on an invalid address shows "יש להזין כתובת קישור תקינה" and sends nothing',
   calls.api.length===0 && calls.errs[0] && calls.errs[0].msg==='יש להזין כתובת קישור תקינה', JSON.stringify(calls));
await commitWith('example.com','x'.repeat(256));
ck('a display text of 256 characters is refused before it is sent, under the text field',
   calls.api.length===0 && calls.errs.length===1 && calls.errs[0].field==='text' && calls.errs[0].msg===L.LINK_LONG_TEXT,
   JSON.stringify(calls));
await commitWith('example.com','x'.repeat(255));
const sent = calls.api[0] && JSON.parse(calls.api[0].opts.body).custom_fields.lk;
ck('AC-03 255 characters is taken, and the address goes out with https:// in front',
   calls.errs.length===0 && calls.api.length===1 && sent && sent.url==='https://example.com' && sent.text.length===255,
   JSON.stringify(calls.errs)+' '+JSON.stringify(sent&&{url:sent.url,len:sent.text.length}));
ck('the write is a PATCH of the task', calls.api[0] && calls.api[0].url==='/api/tasks/7' && calls.api[0].opts.method==='PATCH');

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
