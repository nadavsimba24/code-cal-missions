/* תנאי אוטומציה על עמודת מראה — ערך טקסט, לא "אין אפשרויות".

   ADV_KINDS.mirror = 'mirror' was added so the board filter could treat a
   mirror as a list of values. The automation builder read the same table for
   its "only if" conditions, and its value picker (Automations.pickColCondValue)
   has branches for number/text, people, status, check and date — none for
   'mirror'. A mirror condition fell through every one of them and offered
   "אין אפשרויות זמינות בעמודה הזאת", though the engine
   (automations.FIELD_MATRIX["mirror"], kind "text") accepts it.

   The fix reads a mirror as text at each of the four places the builder
   asks what kind a condition's column is (_condValueLabel, pickColCondValue,
   setColCondText and the save path), and ADV_KINDS everywhere else. Pinned:
     · at each of the four sites, the expression that assigns `kind` answers
       'text' for a mirror and ADV_KINDS[t] (or 'text') for every other type
       — evaluated, not only pattern-matched, so a site written differently
       but meaning the same still passes;
     · pickColCondValue on a mirror condition opens the text box, not the
       empty-options note;
     · setColCondText stores a typed value on a mirror condition as text;
     · nothing in the builder still reads a bare ADV_KINDS[c.colType]||'text'.

   Driven by tests/test_filter_by_mirror_column.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

let pass=0,fail=0;
const ck=(n,c,x='')=>{ c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+String(x).slice(0,300):''))); };

function grabConst(name){
  const m = new RegExp(`^const ${name}\\s*=`,'m').exec(src);
  if(!m) throw new Error('not found: const '+name);
  let d=0;
  for(let j=m.index;j<src.length;j++){
    const ch=src[j];
    if('([{'.includes(ch))d++;
    else if(')]}'.includes(ch))d--;
    else if(ch===';'&&d===0) return src.slice(m.index,j+1);
  }
  throw new Error('unbalanced: const '+name);
}
/* An object-literal method of Automations, by its two-space indent. */
function grabMethod(name){
  const m = new RegExp(`^  ${name}\\([^)]*\\)\\s*\\{`,'m').exec(src);
  if(!m) throw new Error('not found: method '+name);
  let i=src.indexOf('{',m.index+name.length), d=0;
  for(let j=i;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){d--; if(!d) return src.slice(m.index,j+1);} }
  throw new Error('unbalanced: method '+name);
}

let K;
try {
  const extra=(src.match(/^\s*ADV_KINDS\.mirror\s*=[^;]*;/gm)||[]).join('\n');
  K=new Function([grabConst('ADV_KINDS'),extra,'return ADV_KINDS;'].join('\n'))();
} catch(e){ console.log('  FAIL ADV_KINDS could not be assembled  → '+e.message); process.exit(1); }
ck('the board filter still reads a mirror as its own kind', K.mirror==='mirror', K.mirror);

/* The `const kind=…;` of one condition reader, as a function of the column
   type, run against the page's own ADV_KINDS. */
function kindAt(body){
  const m=/const kind=([^;]*);/.exec(body||'');
  if(!m) return null;
  return new Function('ADV_KINDS','c', 'return ('+m[1]+');').bind(null,K);
}
function checkSite(name, body){
  const f=kindAt(body);
  if(!f){ ck(`${name} decides the kind of the condition's column`, false, 'no `const kind=` found'); return; }
  ck(`${name}: a mirror condition reads as text`, f({colType:'mirror'})==='text', f({colType:'mirror'}));
  const off=Object.keys(K).filter(k=>k!=='mirror'&&f({colType:k})!==K[k]);
  ck(`${name}: every other type reads as the filter table says`, off.length===0, JSON.stringify(off));
  ck(`${name}: an unknown type reads as text`,
     f({colType:'no_such_type'})==='text' && f({colType:undefined})==='text');
}
for(const m of ['_condValueLabel','pickColCondValue','setColCondText']){
  let body=''; try { body=grabMethod(m); } catch(e){ body=''; }
  checkSite(m, body);
}
{
  // the save path is a long method; the condition loop inside it is enough
  const i=src.indexOf("if(!c.col){ toast('יש לבחור עמודה בתנאי'); return; }");
  checkSite('the save path', i<0?'':src.slice(i,i+400));
}
ck('nothing in the builder reads a bare ADV_KINDS[c.colType]||\'text\' any more',
   !/=\s*ADV_KINDS\[c\.colType\]\s*\|\|\s*'text'\s*;/.test(src));

// ── the value picker, on a mirror condition ──────────────────────────────
function builder(cond){
  const pops=[]; let rendered=0, toasted=[], inputValue='';
  const methods=[grabMethod('pickColCondValue'),grabMethod('setColCondText')].join(',\n');
  const home={conds:[cond]};
  const STUBS=['ADV_KINDS','ADV_DATES','openCellPop','closeCellPops','esc','toast',
               'fdate','avatarInner','setTimeout','document'];
  const make=new Function(...STUBS, 'self', `return Object.assign(self, {\n${methods}\n});`);
  const self={
    members:[], _condSecond:false, _popItems:null,
    _condCols(){ return [{id:'c_mir',title:'שם הרשות',type:'mirror'}]; },
    _condHome(){ return home; },
    _condColOptions(){ return []; },
    _peopleMenu(){ return [[],'<PEOPLE>']; },
    condCmpLine(){ return ''; },
    condRef(){ return null; },
    pickCondCol(){ pops.push('PICK-COL'); },
    render(){ rendered++; },
  };
  const A=make(K, [['today','היום']],
    (_a,html)=>pops.push(html), ()=>{}, s=>String(s==null?'':s), m=>toasted.push(m),
    v=>'D:'+v, ()=>'', ()=>0,
    {getElementById:id=>id==='au-cv'?{value:inputValue,focus(){},select(){}}:null},
    self);
  return {A, pops, home, get rendered(){return rendered;}, toasted,
          type(v){ inputValue=v; }};
}

{
  const cond={kind:'col',col:'c_mir',colType:'mirror',v:null,label:''};
  let B;
  try { B=builder(cond); }
  catch(e){ ck('the condition builder could be assembled', false, e.message); B=null; }
  if(B){
    try { B.A.pickColCondValue({currentTarget:{}},0,cond); }
    catch(e){ ck('pickColCondValue runs on a mirror condition', false, e.message); }
    const html=B.pops.join('\n');
    ck('a mirror condition opens a value box to type into',
       /id="au-cv"/.test(html) && /type="text"/.test(html), html);
    ck('…and not "אין אפשרויות זמינות"', !html.includes('אין אפשרויות זמינות'), html);
    B.type('עיריית חיפה');
    try { B.A.setColCondText(0); }
    catch(e){ ck('setColCondText runs on a mirror condition', false, e.message); }
    ck('the typed value is stored on the condition as text',
       cond.v==='עיריית חיפה' && cond.label==='עיריית חיפה', JSON.stringify(cond));
    ck('…and the builder redrawn', B.rendered===1, B.rendered);
  }
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
