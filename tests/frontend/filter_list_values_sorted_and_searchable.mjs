/* The advanced filter, on a list column ("רשימה"): its values sorted, and searchable.

   Asked for on 2026-12-20:
     1. the values in alphabetical order, numbers in their running order;
     2. a search box over them, matching any part of a value.

   Pinned, by running the real advChoices / advSortChoices and the real
   Adv.pick / Adv.findIn out of index.html (no browser):
     · a dropdown column's values come sorted — Hebrew and English by their
       alphabets, "2" before "10" — and a value no longer offered stays last;
     · a STATUS column keeps its own order (it is a sequence, not a list);
     · the list opened from a dropdown value has a search box, focused, and
       a status column's list has none;
     · typing hides the values that do not hold the text, anywhere in them,
       case ignored; "בחרו ערך…" is hidden while searching; nothing found
       says so; clearing brings everything back;
     · Enter takes the first value still showing.
   Driven by tests/test_filter_list_values_sorted_and_searchable.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

let pass=0, fail=0;
const ck=(n,c,x='')=>{c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+x:'')));};

// ── 1. the order ────────────────────────────────────────────────────────────
const from = src.indexOf('const ADV_KINDS = {');
const to   = src.indexOf('const IS_ITEM_ID=');
if(from<0||to<0||to<from) throw new Error('the advanced-filter engine is no longer where this can read it');
const engine = src.slice(from, to);

const LIST = {id:'c_list', title:'עיר', type:'dropdown'};
const STAT = {id:'c_stat', title:'שלב', type:'status'};
const NUMS = {id:'c_num', title:'גוש', type:'dropdown'};
const OPTS = {
  c_list:['תל אביב','אשדוד','Zebra','באר שבע','apple','חיפה'],
  c_stat:['נפתח','בטיפול','הושלם'],
  c_num:['10','2','שלב 12','1','שלב 9','100'],
};
const COLUMNS=[LIST, STAT, NUMS];
const st = {board:{columns:COLUMNS, tasks:[], col_order:[], groups:[]}};
const {advFields, advChoices} = new Function('st','meId','customColumns',
  'boardStatusList','boardPriorityList','boardPeople','statusColOpts','statusKeyOf','priorityKeyOf',
  engine + `\n  return {advFields, advChoices};`)(
  st, ()=>1, ()=>COLUMNS, ()=>[], ()=>[], ()=>[],
  col=>(OPTS[col.id]||[]).map(l=>({label:l,color:'#c4c4c4'})), x=>x, x=>x);
const field = id => advFields().find(f=>f.id===id);
const labels = (id,cur) => advChoices(field(id),cur).map(o=>o.label);

ck('a list column\'s values come in alphabetical order',
   labels('c_list').join('|')==='אשדוד|באר שבע|חיפה|תל אביב|apple|Zebra'
   || labels('c_list').join('|')==='apple|Zebra|אשדוד|באר שבע|חיפה|תל אביב', labels('c_list').join('|'));
ck('…case ignored', labels('c_list').indexOf('apple') < labels('c_list').indexOf('Zebra'));
ck('numbers come in their running order, not as text',
   labels('c_num').join('|').startsWith('1|2|10|100'), labels('c_num').join('|'));
ck('…and a number inside a label too: "שלב 9" before "שלב 12"',
   labels('c_num').indexOf('שלב 9') < labels('c_num').indexOf('שלב 12'), labels('c_num').join('|'));
ck('a value no longer offered stays last, after the sorted ones',
   labels('c_list','ירושלים').slice(-1)[0].startsWith('ירושלים') , labels('c_list','ירושלים').join('|'));
ck('a status column keeps its own order', labels('c_stat').join('|')==='נפתח|בטיפול|הושלם',
   labels('c_stat').join('|'));
ck('the choices given to it are not reordered in place',
   OPTS.c_list[0]==='תל אביב');

// ── 2. the search ───────────────────────────────────────────────────────────
function method(obj, name){
  const at = src.indexOf(`const ${obj} = {`);
  const m = new RegExp(`\\n  ${name}\\(`).exec(src.slice(at));
  if(!m) throw new Error('not found: '+obj+'.'+name);
  const i = at + m.index + 1;
  let j = src.indexOf('{', i), d = 0;
  for(;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){ d--; if(!d) break; } }
  return src.slice(i, j+1);
}
const esc = s=>String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;')
  .replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');

/* A DOM small enough to read: the popup's HTML is parsed for the pieces the
   code touches — the option buttons, the search box, the "nothing" line. */
function popFrom(html){
  const btns=[...html.matchAll(/<button class="rm-item adv-opt([^"]*)" data-i="(\d+)"\s+data-q="([^"]*)">/g)]
    .map(m=>({cls:m[1], dataset:{i:m[2], q:m[3].replace(/&amp;/g,'&')}, hidden:false, clicked:0,
              click(){ this.clicked++; if(this.onclick) this.onclick(); }}));
  const q = /id="adv-find-q"/.test(html) ? {value:'', focused:false, focus(){ this.focused=true; }} : null;
  const none = /id="adv-find-none"/.test(html) ? {hidden:true} : null;
  return {
    html, btns, q, none,
    querySelectorAll:sel=> sel==='.adv-opt' ? btns : [],
    querySelector:sel=> sel==='#adv-find-q' ? q : sel==='#adv-find-none' ? none
                      : sel==='.adv-opt.on' ? (btns.find(b=>b.cls.includes(' on'))||null) : null,
  };
}
let pop=null, closed=0, changed=null;
const realTimeout=setTimeout;
const Adv = new Function('esc','openCellPop','closeCellPops','avatarInner','st','Event','setTimeout',
  'return {'+method('Adv','pick')+','+method('Adv','findIn')+'};')(
  esc, (_box,html)=>(pop=popFrom(html)), ()=>{closed++;}, ()=>'', {}, class{constructor(t){this.type=t;}},
  f=>f());
globalThis.Adv = Adv;   // the popup's handlers call back by name

function open(values, find){
  const options=[{value:'',textContent:'בחרו ערך…',selected:false,getAttribute:()=>null}]
    .concat(values.map(v=>({value:v,textContent:v,selected:false,getAttribute:()=>null})));
  const sel={options, value:'', dataset:find?{find:'1'}:{},
             dispatchEvent(e){ changed=this.value; }};
  const box={offsetWidth:200, querySelector:()=>sel};
  pop=null; changed=null;
  Adv.pick({preventDefault(){},stopPropagation(){},target:{closest:()=>null}}, box);
  return pop;
}
const VALUES=['אשדוד','באר שבע','חוזים פעילים','הסכם חוזה','Tel Aviv'];
let p = open(VALUES, true);
ck('the list of a list column opens with a search box', !!p.q && /placeholder="חיפוש ערך…"/.test(p.html));
ck('…with an accessible name', /aria-label="חיפוש ערך ברשימה"/.test(p.html));
ck('…already focused, so typing starts at once', p.q.focused);
ck('a status column\'s list has no search box', !open(VALUES, false).q);

p = open(VALUES, true);
const shown = () => p.btns.filter(b=>!b.hidden).map(b=>b.dataset.q);
p.q.value='חוז'; p.q.oninput();
ck('typing keeps the values that hold the text anywhere in them',
   shown().join('|')==='חוזים פעילים|הסכם חוזה', shown().join('|'));
ck('…and "בחרו ערך…" is out of the way while searching', p.btns[0].hidden===true);
p.q.value='AVIV'; p.q.oninput();
ck('case is ignored', shown().join('|')==='tel aviv', shown().join('|'));
p.q.value='  שבע '; p.q.oninput();
ck('spaces around the text are ignored', shown().join('|')==='באר שבע');
p.q.value='ירושלים'; p.q.oninput();
ck('nothing found hides every value and says so', shown().length===0 && p.none.hidden===false);
p.q.value=''; p.q.oninput();
ck('clearing the box brings every value back, "בחרו ערך…" included', shown().length===VALUES.length+1);
ck('…and the "nothing found" line goes again', p.none.hidden===true);

p.q.value='חוז'; p.q.oninput();
let prevented=false;
p.q.onkeydown({key:'Enter', preventDefault(){ prevented=true; }});
ck('Enter takes the first value still showing', changed==='חוזים פעילים' && closed>0, changed);
ck('…without submitting anything around it', prevented);

// the rule's value select is what asks for the box — for a list column only
ck('the value select of a rule is marked searchable for a list column, and only for one',
   /aria-label="ערך"\$\{f\.col&&f\.col\.type==='dropdown'\?' data-find="1"':''\}/.test(method('Adv','ruleHTML')));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
