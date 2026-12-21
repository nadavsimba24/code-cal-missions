/* "עמודת קישור בין לוחות" — a filter box over the list of boards to link.

   Converting a column into a connect column ("המרה לעמודת קישור ללוח") has
   had a "סנן לוחות לפי שם…" box over its board list; adding a NEW connect
   column did not, and on a workspace of dozens of boards the board had to be
   found by scrolling a 170px box. Pinned, by running the real
   openConnectConfig and ccFilterBoards out of index.html against stubs:

     · with two or more boards to choose from, the box is there, labelled —
       six boards already scroll the list, and "more than six" left a QA
       workspace of exactly six with a long list and no box (21.12);
     · with a single board there is nothing to filter, and no box;
     · every row carries its name, lowercased, for the filter to read;
     · typing hides the rows that do not match and shows "לא נמצא לוח בשם
       הזה" when none do;
     · a ticked board that the filter hides stays ticked;
     · clearing the box brings every row back.
   Driven by tests/test_connect_config_board_filter.py. */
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
let pass=0, fail=0;
const ck=(n,c,x='')=>{c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+x:'')));};

const esc = s => String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;')
  .replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');

/* The dialog's markup, as openConnectConfig hands it to showModal. */
function dialog(boards, existing=null){
  let html='';
  const stubs = {
    st:{board:{id:1}, boards:[{id:1,name:'הלוח הזה'}, ...boards]},
    isBoardAdmin:()=>true, toast:()=>{},
    customColumns:()=>existing?[existing]:[],
    showModal:h=>{ html=h; },
    esc, mirrorNoteHTML:()=>'', renderMirrorNote:()=>{}, renderMatchField:()=>{},
  };
  const names = Object.keys(stubs);
  // the module-level lets the function writes to
  new Function(...names, 'let _ccExisting,_ccFields,_ccDisplay;'+grab('openConnectConfig')
    +'\nopenConnectConfig('+(existing?`'${existing.id}'`:'')+');')(...names.map(k=>stubs[k]));
  return html;
}
const many = Array.from({length:9}, (_,i)=>({id:10+i, name:['לקוחות','ספקים','חוזים','פרויקטים',
  'רשויות','ערבויות','מכרזים','Stories','ביקורים'][i]}));

// ── the box ─────────────────────────────────────────────────────────────────
const h = dialog(many);
ck('with nine boards the dialog offers «סנן לוחות לפי שם…»',
   /<input[^>]*id="cc-bq"[^>]*placeholder="סנן לוחות לפי שם…"/.test(h), h.slice(0,600));
ck('…with an accessible name', /id="cc-bq"[^>]*aria-label="סינון רשימת הלוחות"/.test(h));
ck('…wired to ccFilterBoards', /id="cc-bq"[^>]*oninput="ccFilterBoards\(this\.value\)"/.test(h));
ck('…styled as the wizard\'s box is', /<input class="lm-q" id="cc-bq"/.test(h));
ck('with six boards the box is there — six already scroll', dialog(many.slice(0,6)).includes('cc-bq'));
ck('with two boards the box is there', dialog(many.slice(0,2)).includes('cc-bq'));
ck('with one board there is no box', !dialog(many.slice(0,1)).includes('cc-bq'));
ck('every board row carries its lowercased name for the filter',
   (h.match(/class="cc-brow" data-q="/g)||[]).length===9 && h.includes('data-q="stories"'));
ck('a "nothing found" line is there, hidden', /id="cc-bnone" style="display:none/.test(h));
ck('no boards at all still says so', dialog([]).includes('אין לוחות אחרים זמינים'));

// ── filtering ───────────────────────────────────────────────────────────────
/* A row stub per board, and the "none" line — the DOM the filter walks. */
function dom(boards, ticked=[]){
  const rows = boards.map(b=>({dataset:{q:b.name.toLowerCase()}, style:{display:'flex'},
                               id:b.id, checked:ticked.includes(b.id)}));
  const none = {style:{display:'none'}};
  const document = {
    querySelectorAll:sel=> sel==='#cc-boards .cc-brow' ? rows : [],
    getElementById:id=> id==='cc-bnone' ? none : null,
  };
  const f = new Function('document', grab('ccFilterBoards')+'\nreturn ccFilterBoards;')(document);
  return {rows, none, f};
}
const shown = rows => rows.filter(r=>r.style.display!=='none').map(r=>r.dataset.q);

let d = dom(many, [11]);
d.f('חוז');
ck('typing keeps only the boards whose name holds it', shown(d.rows).join('|')==='חוזים', shown(d.rows).join('|'));
ck('…and the "nothing found" line stays hidden', d.none.style.display==='none');
ck('a hidden board that was ticked stays ticked', d.rows.find(r=>r.id===11).checked===true);
d.f('STOR');
ck('matching ignores case', shown(d.rows).join('|')==='stories');
d.f('אין כזה');
ck('no match hides every row and says so', shown(d.rows).length===0 && d.none.style.display==='');
d.f('');
ck('clearing the box brings every row back, as rows', shown(d.rows).length===9
   && d.rows.every(r=>r.style.display==='flex'));
ck('…and hides the "nothing found" line again', d.none.style.display==='none');

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
