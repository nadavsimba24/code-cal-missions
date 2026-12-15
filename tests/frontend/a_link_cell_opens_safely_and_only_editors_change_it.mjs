/* A link cell is a real link, drawn safely, and only an editor can change it.

   The cell is an <a> so a click opens the address — the reason the column
   exists, since a url in a text column is an <input> that takes the caret.
   That makes the cell the one place a stored string becomes something the
   browser executes, so: every value in it is escaped (the display text is
   free words — "<img onerror>" is a caption, not markup); an href is drawn
   only for http(s), and a stored "javascript:" is shown as plain text with no
   href; the opened page is handed neither this window nor the referrer.

   What the cell says is its own text, else the column's default text, else
   the address. A viewer sees the link and can open and copy it, and is
   offered no pencil, no "add" and no edit/paste/clear. A write is not
   optimistic: on a refusal the old value stays on screen and the server's
   own sentence is toasted.

   Runs the real linkCellHTML, linkCellLabel, LinkCell and copyToClipboard
   out of index.html, with the real esc. Driven by
   tests/test_a_link_cell_opens_safely_and_only_editors_change_it.py. */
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

// ── the world LinkCell lives in, recorded ──
let cols=[], tasks={}, editable=true, apiImpl=null;
const rec={api:[], toasts:[], copied:[], refreshed:[], pops:[], opened:[], assigned:[]};
const navigatorStub={clipboard:{
  writeText:txt=>{ rec.copied.push(txt); return Promise.resolve(); },
  readText:()=>Promise.resolve(clipText)}};
let clipText='';
const windowStub={open:(...a)=>rec.opened.push(a), location:{assign:u=>rec.assigned.push(u)}};
const documentStub={querySelector:()=>null, getElementById:()=>null, createElement:()=>{throw new Error('fallback copy used');}};

const L = new Function('customColumns','findAnyTask','canEditCol','toast','api','withMe','applyWriteEcho',
  'refreshRow','setCell','BulkEdit','closeCellPops','openCellPop','document','navigator','window','CSS',
  [grabLine(/^const esc = .*$/m),
   grabLine(/^const LINK_URL_MAX=.*$/m), grabLine(/^const LINK_BAD_URL=.*$/m), grabLine(/^const LINK_LONG_TEXT=.*$/m),
   grab('copyToClipboard'),
   grab('linkNormalize'), grab('linkSafeHref'), /* a shared helper, if the two doors are given one */ (/^function linkUrlSound\(/m.test(src)?grab('linkUrlSound'):''), grab('linkValue'), grab('linkCellLabel'), grab('linkCellHTML'),
   grabObj('LinkCell'),
   'return {esc, linkCellHTML, linkCellLabel, LinkCell};'].join('\n'))(
  ()=>cols,
  id=>tasks[id]||null,
  ()=>editable,
  m=>rec.toasts.push(m),
  (url,opts)=>{ rec.api.push({url,opts,body:JSON.parse(opts.body)}); return apiImpl(url,opts); },
  o=>JSON.stringify({...(o||{}),user_id:1}),
  ()=>{},
  (id,a,colId)=>rec.refreshed.push([id,colId]),
  async()=>{ throw new Error('setCell is the optimistic path — not this one'); },
  {cellApplies:()=>false},
  ()=>{},
  (anchor,html,cls)=>{ rec.pops.push({html,cls}); return {querySelector:()=>null, querySelectorAll:()=>[]}; },
  documentStub, navigatorStub, windowStub, {escape:s=>s});

let pass=0, fail=0;
const ck=(n,c,extra='')=>{ c?(pass++,console.log('  OK   '+n)) : (fail++,console.log('  FAIL '+n+(extra?'  → '+extra:''))); };
const reset=()=>{ for(const k in rec) rec[k].length=0; };
const tick=()=>new Promise(r=>setTimeout(r,0));

const col={id:'lk',type:'link',title:'אתר'};
const cell=(v,c=col)=>L.linkCellHTML(c,{id:7,custom_fields:v===undefined?{}:{lk:v}});

// ── AC-04/05: what the cell says ──
ck('AC-04 a cell with its own text says the text',
   L.linkCellLabel({url:'https://a.com',text:'אתר העירייה'},{default_text:'פתח'})==='אתר העירייה');
ck('AC-05 a cell without text says the column\'s default text',
   L.linkCellLabel({url:'https://a.com',text:''},{default_text:'פתח'})==='פתח');
ck('AC-05 and with no default text, the address itself',
   L.linkCellLabel({url:'https://a.com',text:''},{})==='https://a.com' &&
   L.linkCellLabel({url:'https://a.com'},null)==='https://a.com');
ck('a bare stored string is read as an address', L.linkCellLabel('https://a.com',{})==='https://a.com');
ck('an empty cell says nothing', L.linkCellLabel(null,{default_text:'פתח'})==='' && L.linkCellLabel('',{})==='' && L.linkCellLabel({url:'',text:''},{})==='');
const withDefault=cell({url:'https://a.com/x',text:''},{...col,default_text:'לחץ כאן'});
ck('AC-05 the default text is what the drawn cell shows', withDefault.includes('<span class="wl-t">לחץ כאן</span>'), withDefault);

/* A link is its address. A value with words and no address — {text:"x"},
   or {} — is an empty cell everywhere: it has nothing to open or copy, and
   drawing its text as a label made a cell that looks like a link and is not
   one. */
editable=true;
ck('a value with text and no address says nothing', L.linkCellLabel({text:'x'},{default_text:'פתח'})==='' && L.linkCellLabel({url:'',text:'x'},{})==='');
ck('nor does an empty object', L.linkCellLabel({},{default_text:'פתח'})==='');
const textOnlyEd=cell({text:'כיתוב בלי כתובת'}), emptyObjEd=cell({});
ck('an editor sees {text} with no address as an empty cell, with "add"',
   textOnlyEd.includes('class="wl-add"') && !textOnlyEd.includes('כיתוב בלי כתובת') && !textOnlyEd.includes('wl-wrap'), textOnlyEd);
ck('and {} the same', emptyObjEd.includes('class="wl-add"') && !emptyObjEd.includes('wl-wrap'), emptyObjEd);
editable=false;
const textOnlyV=cell({url:'',text:'כיתוב'});
ck('a viewer sees it as the empty dash', textOnlyV.includes('wl-empty') && !textOnlyV.includes('כיתוב'), textOnlyV);
editable=true;

// ── AC-07: a real link, opened in a new tab without handing over this one ──
const h=cell({url:'https://example.com/p?a=1&b=2',text:'דף'});
ck('AC-07 the cell is an <a class="wl-a"> to the address',
   /<a class="wl-a" href="https:\/\/example\.com\/p\?a=1&amp;b=2"/.test(h), h);
ck('AC-07 it opens in a new tab', h.includes(' target="_blank"'), h);
ck('AC-07 without the opener or the referrer', h.includes('rel="noopener noreferrer"'), h);
ck('AC-07 its title is the full address, so a shortened label can be read whole',
   h.includes('title="https://example.com/p?a=1&amp;b=2"'), h);
ck('the link icon is drawn by default', h.includes('wl-ic'), h);
const sameTab=cell({url:'https://example.com',text:'x'},{...col,new_tab:false});
ck('AC-07 new_tab:false opens it in place: no target', !sameTab.includes('target=') && sameTab.includes('rel="noopener noreferrer"'), sameTab);
const noIcon=cell({url:'https://example.com',text:'x'},{...col,show_icon:false});
ck('show_icon:false draws no icon', !noIcon.includes('wl-ic') && noIcon.includes('<a class="wl-a"'), noIcon);

// ── XSS ──
const evilText=cell({url:'https://example.com',text:'<img src=x onerror=alert(1)>'});
ck('a display text of <img src=x onerror=alert(1)> is shown as words, not markup',
   !evilText.includes('<img') && evilText.includes('&lt;img src=x onerror=alert(1)&gt;'), evilText);
/* Read the markup with every quoted attribute value taken out: whatever is
   left is tags and attribute names, and an escape that failed shows up there. */
const bare=html=>html.replace(/="[^"]*"/g,'=""');
const evilUrl=cell({url:'https://example.com/"><img src=x onerror=alert(1)>',text:''});
ck('an address holding a quote cannot leave its attribute', !bare(evilUrl).includes('<img') && evilUrl.includes('&quot;&gt;&lt;img'), evilUrl);
// no whitespace in it, so linkSafeHref links it: the quote is inside a real href
const evilHref=cell({url:'https://example.com/a"onmouseover="alert(1)',text:'x'});
ck('a linked address holding quotes is still an href, escaped',
   evilHref.includes('href="https://example.com/a&quot;onmouseover=&quot;alert(1)"'), evilHref);
ck('and smuggles no attribute into the <a>', !/onmouseover/.test(bare(evilHref)), bare(evilHref));
const evilText2=cell({url:'https://example.com',text:'"><svg onload=alert(1)>'});
ck('a display text holding a quote and a tag is words too', !bare(evilText2).includes('<svg') && evilText2.includes('&quot;&gt;&lt;svg'), evilText2);
const evilDefault=cell({url:'https://example.com',text:''},{...col,default_text:'<script>alert(1)</script>'});
ck('a default text is escaped too', !evilDefault.includes('<script>'), evilDefault);

// ── AC-16: an href only for http(s) ──
const js=cell({url:'javascript:alert(1)',text:'לחץ'});
ck('AC-16 a stored javascript:alert(1) is drawn with no href at all', !js.includes('href='), js);
ck('AC-16 and not as an <a> — as plain text marked bad', !js.includes('<a ') && js.includes('class="wl-a wl-bad"'), js);
ck('AC-16 its label still shows, so the cell is not silently blank', js.includes('<span class="wl-t">לחץ</span>'), js);
for(const u of ['data:text/html,<b>x</b>','JavaScript:alert(1)','example.com','//evil.example','file:///etc/passwd'])
  ck(`AC-16 a stored ${u} gets no href`, !cell({url:u,text:'x'}).includes('href='), cell({url:u,text:'x'}));
ck('a bare stored string that is a real https address is linked', cell('https://a.com').includes('href="https://a.com"'));

// ── AC-10: an editor gets the pencil and "add"; a viewer neither ──
editable=true;
const asEditor=cell({url:'https://a.com',text:'x'}), emptyEditor=cell(undefined);
ck('AC-10 an editor gets the pencil', asEditor.includes('wl-edit'), asEditor);
ck('everybody gets the ⋯ menu', asEditor.includes('wl-more'), asEditor);
ck('an editor\'s empty cell offers "add"', emptyEditor.includes('class="wl-add"') && !emptyEditor.includes('wl-empty'), emptyEditor);
ck('the buttons say what they do', asEditor.includes('aria-label="עריכת קישור"') && asEditor.includes('aria-label="פעולות על הקישור"'));
editable=false;
const asViewer=cell({url:'https://a.com',text:'x'}), emptyViewer=cell(undefined);
ck('AC-10 a viewer gets no pencil', !asViewer.includes('wl-edit') && !asViewer.includes('LinkCell.edit'), asViewer);
ck('AC-10 but can still open the link and reach the ⋯ menu', asViewer.includes('href="https://a.com"') && asViewer.includes('wl-more'), asViewer);
ck('AC-10 a viewer\'s empty cell has no "add", only a dash', !emptyViewer.includes('wl-add') && emptyViewer.includes('wl-empty') && !emptyViewer.includes('LinkCell.edit'), emptyViewer);

// ── AC-10: the menu ──
const actsIn=html=>[...html.matchAll(/LinkCell\.act\('(\w+)'/g)].map(m=>m[1]);
cols=[{...col}];
tasks={7:{id:7,custom_fields:{lk:{url:'https://example.com/full/path',text:'קצר'}}}};
editable=false; reset();
L.LinkCell.menu({stopPropagation(){},preventDefault(){},currentTarget:{}},7,'lk');
const viewerActs=rec.pops[0]?actsIn(rec.pops[0].html):[];
ck('AC-10 a viewer\'s menu offers open and the two copies', ['open','copy','copytext'].every(a=>viewerActs.includes(a)), viewerActs.join(','));
ck('AC-10 and no edit, paste or clear', !viewerActs.some(a=>['edit','paste','clear'].includes(a)), viewerActs.join(','));
editable=true; reset();
L.LinkCell.menu({stopPropagation(){},preventDefault(){},currentTarget:{}},7,'lk');
const editorActs=rec.pops[0]?actsIn(rec.pops[0].html):[];
ck('an editor\'s menu offers all six', ['open','edit','copy','copytext','paste','clear'].every(a=>editorActs.includes(a)), editorActs.join(','));
ck('the menu is a menu to a screen reader', rec.pops[0] && rec.pops[0].html.includes('role="menu"') && rec.pops[0].html.includes('role="menuitem"'));
tasks={7:{id:7,custom_fields:{lk:{url:'javascript:alert(1)',text:'x'}}}}; reset();
L.LinkCell.menu({stopPropagation(){},preventDefault(){},currentTarget:{}},7,'lk');
ck('a stored javascript: is not offered to open', rec.pops[0] && !actsIn(rec.pops[0].html).includes('open'), rec.pops[0]&&actsIn(rec.pops[0].html).join(','));

// a viewer who reaches act() anyway (an old menu, a crafted call) writes nothing
tasks={7:{id:7,custom_fields:{lk:{url:'https://a.com',text:'x'}}}};
editable=false; reset(); apiImpl=async()=>({});
await L.LinkCell.act('clear',7,'lk'); clipText='https://b.com'; await L.LinkCell.act('paste',7,'lk'); await tick();
ck('AC-10 a viewer\'s clear and paste send nothing', rec.api.length===0, JSON.stringify(rec.api));
ck('AC-10 and the cell is untouched', tasks[7].custom_fields.lk.url==='https://a.com');

// ── AC-08: the copies ──
editable=true;
cols=[{...col, default_text:'ברירת מחדל'}];
tasks={7:{id:7,custom_fields:{lk:{url:'https://example.com/full/path?q=1',text:'קצר'}}},
       8:{id:8,custom_fields:{lk:{url:'https://example.com/other',text:''}}}};
reset(); await L.LinkCell.act('copy',7,'lk'); await tick();
ck('AC-08 copy puts the full address on the clipboard, not the label', rec.copied[0]==='https://example.com/full/path?q=1', JSON.stringify(rec.copied));
ck('AC-08 and says so', rec.toasts.includes('הקישור הועתק'), JSON.stringify(rec.toasts));
reset(); await L.LinkCell.act('copytext',7,'lk'); await tick();
ck('AC-08 copy-text puts the display text on the clipboard', rec.copied[0]==='קצר', JSON.stringify(rec.copied));
reset(); await L.LinkCell.act('copytext',8,'lk'); await tick();
ck('AC-08 copy-text of a cell with no text copies what it shows — the default text', rec.copied[0]==='ברירת מחדל', JSON.stringify(rec.copied));

// open
reset(); await L.LinkCell.act('open',7,'lk');
ck('open opens a new tab without opener', rec.opened.length===1 && rec.opened[0][0]==='https://example.com/full/path?q=1' && rec.opened[0][1]==='_blank' && /noopener/.test(rec.opened[0][2]), JSON.stringify(rec.opened));
cols=[{...col,new_tab:false}]; reset(); await L.LinkCell.act('open',7,'lk');
ck('open on a new_tab:false column goes in place', rec.opened.length===0 && rec.assigned[0]==='https://example.com/full/path?q=1', JSON.stringify(rec));
tasks[9]={id:9,custom_fields:{lk:{url:'javascript:alert(1)',text:''}}}; reset(); await L.LinkCell.act('open',9,'lk');
ck('open on a stored javascript: does nothing', rec.opened.length===0 && rec.assigned.length===0);
cols=[{...col}];

// ── AC-09: clear sends null ──
apiImpl=async(url,opts)=>({id:7,custom_fields:{}});
reset(); await L.LinkCell.act('clear',7,'lk');
ck('AC-09 clear writes the cell as null', rec.api.length===1 && rec.api[0].url==='/api/tasks/7' && rec.api[0].opts.method==='PATCH'
   && 'lk' in rec.api[0].body.custom_fields && rec.api[0].body.custom_fields.lk===null, JSON.stringify(rec.api.map(a=>a.body)));
ck('AC-09 and once the server agrees, the cell is empty and redrawn', !('lk' in tasks[7].custom_fields) && rec.refreshed.length===1, JSON.stringify(tasks[7]));
ck('AC-09 and says so', rec.toasts.includes('התא נוקה'), JSON.stringify(rec.toasts));

// paste
tasks[7]={id:7,custom_fields:{lk:{url:'https://old.example',text:'ישן'}}};
apiImpl=async(url,opts)=>({id:7,custom_fields:JSON.parse(opts.body).custom_fields});
clipText='  new.example/x  '; reset(); await L.LinkCell.act('paste',7,'lk');
ck('paste normalises the clipboard and replaces the cell whole (old text dropped)',
   rec.api[0] && rec.api[0].body.custom_fields.lk.url==='https://new.example/x' && rec.api[0].body.custom_fields.lk.text==='',
   JSON.stringify(rec.api.map(a=>a.body)));
clipText='javascript:alert(1)'; reset(); await L.LinkCell.act('paste',7,'lk');
ck('AC-16 pasting javascript: sends nothing and says why', rec.api.length===0 && rec.toasts.includes('יש להזין כתובת קישור תקינה'), JSON.stringify(rec.toasts));

// ── AC-18: a refused write leaves the old value on screen and says the server's words ──
tasks[7]={id:7,custom_fields:{lk:{url:'https://old.example',text:'ישן'}}};
apiImpl=async()=>{ const e=new Error('400'); e.detail='יש להזין כתובת קישור תקינה (מהשרת)'; throw e; };
reset();
const okSave=await L.LinkCell.save(7,'lk',{url:'https://new.example',text:'חדש'});
ck('AC-18 save reports the refusal', okSave===false);
ck('AC-18 the previous value is kept', tasks[7].custom_fields.lk.url==='https://old.example' && tasks[7].custom_fields.lk.text==='ישן', JSON.stringify(tasks[7]));
ck('AC-18 the row is not redrawn with the refused value', rec.refreshed.length===0, JSON.stringify(rec.refreshed));
ck('AC-18 the server\'s own detail is toasted', rec.toasts.length===1 && rec.toasts[0]==='יש להזין כתובת קישור תקינה (מהשרת)', JSON.stringify(rec.toasts));
apiImpl=async()=>{ throw new Error('network'); };
reset(); await L.LinkCell.save(7,'lk',{url:'https://new.example',text:''});
ck('AC-18 with no detail, a sentence of its own, not "undefined"', rec.toasts[0]==='שגיאה בשמירת הקישור', JSON.stringify(rec.toasts));
ck('AC-18 still the old value', tasks[7].custom_fields.lk.url==='https://old.example');

// the server's tidy-up is what lands
apiImpl=async()=>({id:7,custom_fields:{lk:{url:'https://new.example',text:'מהשרת'}}});
reset(); await L.LinkCell.save(7,'lk',{url:'https://new.example',text:'  מהשרת '});
ck('a successful save draws what the server stored', tasks[7].custom_fields.lk.text==='מהשרת' && rec.refreshed.length===1, JSON.stringify(tasks[7]));
editable=false; reset();
ck('a viewer\'s save is refused before any request', (await L.LinkCell.save(7,'lk',{url:'https://x.com',text:''}))===false && rec.api.length===0);

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
