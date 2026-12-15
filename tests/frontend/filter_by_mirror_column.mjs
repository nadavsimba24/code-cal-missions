/* סינון לפי עמודת מראה — המנוע שבדפדפן.

   A mirror column shows a field of the item(s) a connect column links to, and
   the board payload carries it as a LIST — one {item_id, text, color} entry
   per visible linked item. The filter did not offer the column at all
   (ADV_KINDS had no row for it), so a board arranged by "which רשות" could be
   searched by it and not filtered by it.

   What is pinned here, and mirrored on the server by
   tests/test_filter_by_mirror_column.py:
     · the column is offered, as its own kind 'mirror', unless the reader may
       not see it;
     · advCell reads the cell as the list of non-empty texts (a bare string in
       the list counts as its own text);
     · advRuleMatch answers eq/ne by case-insensitive membership, has/nhas by a
       substring of any one value, empty/filled by whether the list is empty —
       and never by the list's repr, which would make "מכיל text" match every
       row;
     · the column panel offers one 'eq' chip per distinct value on the rows in
       hand, and picking a chip writes a rule that finds the rows carrying it;
     · qfCounts counts each value on its own chip.

   `--dump-tables` prints ADV_KINDS and ADV_OPS (operator ids only) as JSON, so
   the pytest side can compare them with filter_ast.KINDS / OPS.

   Driven by tests/test_filter_by_mirror_column.py. */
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
  throw new Error('unbalanced: '+name);
}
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
const isFn=name=>new RegExp(`^(?:async )?function ${name}\\(`,'m').test(src);
const isConst=name=>new RegExp(`^const ${name}\\s*=`,'m').test(src);
const stripComments=s=>s.replace(/\/\*[\s\S]*?\*\//g,'').replace(/(^|[^:'"\\])\/\/.*$/gm,'$1');

/* The functions under test, and whatever top-level helpers they reach that
   the stubs below do not stand in for. Resolved rather than listed, because
   the mirror branches are free to lean on a helper of their own (the list of
   values on the loaded rows, say) and a harness that names every helper by
   hand fails on a refactor instead of on a behaviour. Capped, so a stray
   reference to something enormous is a loud failure and not a slow one. */
function resolve(roots, provided){
  const done=new Set(), out=[];
  const queue=[...roots];
  while(queue.length){
    const n=queue.shift();
    if(done.has(n)||provided.has(n))continue;
    done.add(n);
    const body=isFn(n)?grab(n):grabConst(n);
    out.push(body);
    if(out.length>40) throw new Error('dependency walk ran away: '+[...done].join(', '));
    for(const id of new Set(stripComments(body).match(/[A-Za-z_$][\w$]*/g)||[])){
      if(id===n||done.has(id)||provided.has(id))continue;
      if(isFn(id)||isConst(id))queue.push(id);
    }
  }
  return out;
}

if(process.argv.includes('--dump-tables')){
  const extra=(src.match(/^\s*ADV_(?:OPS|KINDS)\.mirror\s*=[^;]*;/gm)||[]).join('\n');
  const t=new Function([grabConst('ADV_KINDS'),grabConst('ADV_OPS'),extra,
                        'return {ADV_KINDS,ADV_OPS};'].join('\n'))();
  const ops={};
  for(const [k,v] of Object.entries(t.ADV_OPS)) ops[k]=v.map(o=>o[0]);
  console.log(JSON.stringify({kinds:t.ADV_KINDS, ops}));
  process.exit(0);
}

/* The column under test, as the board payload carries it: the connect column
   it reads through, and the mirror itself. */
const LINK={id:'c_link',title:'רשות',type:'connect',connect:{board_ids:[9],multiple:true}};
const MIR ={id:'c_mir', title:'שם הרשות',type:'mirror',mirror_of:{connect:'c_link',field:'title'}};

const ROWS=[
  {id:1,title:'תיקון מדרכה', custom_fields:{c_link:[91],    c_mir:[{item_id:91,text:'עיריית חיפה',color:'#00c875'}]}},
  {id:2,title:'תאורת רחוב',  custom_fields:{c_link:[91,92], c_mir:[{item_id:91,text:'עיריית חיפה',color:null},
                                                                    {item_id:92,text:'עיריית תל אביב',color:null}]}},
  {id:3,title:'גיזום עצים',  custom_fields:{c_link:[92],    c_mir:[{item_id:92,text:'עיריית תל אביב',color:null}]}},
  // an older payload carried bare strings; a filter must not read them as nothing
  {id:4,title:'שיפוץ רציף',  custom_fields:{c_link:[93],    c_mir:['Eilat Port']}},
  {id:5,title:'בלי רשות',    custom_fields:{c_link:[],      c_mir:[]}},
  // linked to an item whose mirrored field is blank: shows nothing
  {id:6,title:'רשות בלי שם', custom_fields:{c_link:[94],    c_mir:[{item_id:94,text:'',color:null}]}},
  {id:7,title:'לא נשאל',     custom_fields:{}},
];

const STUBS=['st','customColumns','Paged','ADV_DATES','meId','statusKeyOf','priorityKeyOf',
             'advDay','advSpan','loadedRows','boardStatusList','boardPriorityList',
             'boardPeople','statusColOpts','advPickedAll','esc',
             // the server's list of who a people column holds, for a paged
             // board; absent here, so the rows in hand answer (colAssigned)
             'PeopleInUse'];

function world({rows=ROWS, cols=[LINK,MIR], perms={}, picked=[]}={}){
  const st={board:{id:1,name:'עבודות',tasks:rows.slice(),columns:cols,item_count:rows.length,
                   groups:[],my_role:'admin',col_perms:perms,col_hidden:[]},
            users:[],me:{id:1},filters:{}};
  const code=resolve(['ADV_KINDS','advFields','advField','advCell','advEmpty','advRuleMatch',
                      'advMatch','colFilterChips','QF_COUNT_MAX','qfCounts'],
                     new Set(STUBS)).join('\n')
    +'\n;return {advCell,advRuleMatch,advMatch,advFields,colFilterChips,qfCounts};';
  return new Function(...STUBS, code)(
    st, ()=>cols, {on:false}, [], ()=>1,
    t=>t.status||null, t=>t.priority||null, v=>v||null, ()=>null,
    ()=>rows, ()=>[], ()=>[], ()=>[], ()=>[],
    id=>picked.filter(p=>p.field===id), s=>String(s), undefined);
}

let pass=0,fail=0;
const ck=(n,c,x='')=>{ c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+String(x).slice(0,240):''))); };
const same=(a,b)=>a.length===b.length&&[...a].sort().join('|')===[...b].sort().join('|');

let F;
try { F=world(); }
catch(e){ console.log('  FAIL the filter engine could not be assembled  → '+e.message); process.exit(1); }
const field=F.advFields().find(f=>f.id==='c_mir');
const titles=r=>ROWS.filter(t=>F.advRuleMatch(t,{field:'c_mir',...r})).map(t=>t.title);

// ── the column is offered ─────────────────────────────────────────────────
ck('a mirror column is offered by the filter, as its own kind',
   field&&field.kind==='mirror', JSON.stringify(field&&{id:field.id,kind:field.kind}));
if(!field){ console.log(`\n${pass} passed, ${fail+1} failed`); process.exit(1); }
{
  const G=world({perms:{c_mir:'none'}});
  ck('…but not to somebody who may not see it',
     !G.advFields().some(f=>f.id==='c_mir'));
}

// ── the cell reads as the list of what it shows ───────────────────────────
{
  const c=F.advCell(ROWS[1],field);
  ck('a row linked to two items reads as both texts',
     Array.isArray(c)&&same(c,['עיריית חיפה','עיריית תל אביב']), JSON.stringify(c));
  const b=F.advCell(ROWS[3],field);
  ck('a bare string in the list is read as its own text',
     Array.isArray(b)&&same(b,['Eilat Port']), JSON.stringify(b));
  const e=F.advCell(ROWS[5],field);
  ck('an entry with no text is not a value', Array.isArray(e)&&e.length===0, JSON.stringify(e));
  const n=F.advCell(ROWS[6],field);
  ck('a row with no cell at all reads as nothing',
     n==null||(Array.isArray(n)&&n.length===0), JSON.stringify(n));
}

// ── each operator ─────────────────────────────────────────────────────────
{
  const got=titles({op:'eq',v:'עיריית חיפה'});
  ck('שווה ל finds every row where one of the linked items shows it',
     same(got,['תיקון מדרכה','תאורת רחוב']), JSON.stringify(got));
}
{
  const got=titles({op:'eq',v:'חיפה'});
  ck('…by the whole value, not a part of one', got.length===0, JSON.stringify(got));
}
{
  const got=titles({op:'eq',v:'eilat port'});
  ck('…and whatever case it was typed in', same(got,['שיפוץ רציף']), JSON.stringify(got));
}
{
  const yes=titles({op:'eq',v:'עיריית חיפה'}), no=titles({op:'ne',v:'עיריית חיפה'});
  ck('שווה ל and לא שווה ל divide the board between them',
     yes.length+no.length===ROWS.length && !yes.some(t=>no.includes(t)), JSON.stringify({yes,no}));
}
{
  const got=titles({op:'has',v:'תל אביב'});
  ck('מכיל finds the word inside any one of the values',
     same(got,['תאורת רחוב','גיזום עצים']), JSON.stringify(got));
}
{
  const got=titles({op:'has',v:'PORT'});
  ck('…case-folded', same(got,['שיפוץ רציף']), JSON.stringify(got));
}
{
  const got=titles({op:'nhas',v:'עיריית'});
  ck('לא מכיל is the rows none of whose values hold it',
     same(got,['שיפוץ רציף','בלי רשות','רשות בלי שם','לא נשאל']), JSON.stringify(got));
}
{
  const got=titles({op:'has',v:'text'});
  ck('the list is not read as its repr — "מכיל text" matches nothing',
     got.length===0, JSON.stringify(got));
}
{
  const got=titles({op:'empty'});
  ck('ריק is the rows that show nothing — no link, a blank link, no cell',
     same(got,['בלי רשות','רשות בלי שם','לא נשאל']), JSON.stringify(got));
  const fl=titles({op:'filled'});
  ck('אינו ריק is the four that show something',
     same(fl,['תיקון מדרכה','תאורת רחוב','גיזום עצים','שיפוץ רציף']), JSON.stringify(fl));
}
{
  const got=titles({op:'eq',v:''});
  ck('a rule with no value yet does not hide the board', got.length===ROWS.length, JSON.stringify(got));
}

// ── the column panel: one chip per value on the rows in hand ──────────────
{
  let chips=[];
  try { chips=F.colFilterChips(field)||[]; } catch(e){ chips=[]; ck('colFilterChips runs on a mirror', false, e.message); }
  const vals=chips.map(c=>c.v);
  ck('the panel offers one chip per distinct value on the loaded rows',
     same(vals,['עיריית חיפה','עיריית תל אביב','Eilat Port']), JSON.stringify(chips));
  ck('…each one an "שווה ל" chip', chips.length>0&&chips.every(c=>c.op==='eq'), JSON.stringify(chips));
  ck('…labelled', chips.length>0&&chips.every(c=>typeof c.label==='string'&&c.label.trim()), JSON.stringify(chips));
  ck('…and a value on two rows is offered once', new Set(vals).size===vals.length, JSON.stringify(vals));
  // picking a chip writes the rule the chip stands for, and the rule finds the rows
  const haifa=chips.find(c=>c.v==='עיריית חיפה');
  const got=haifa?ROWS.filter(t=>F.advMatch(t,{op:'and',rules:[{field:'c_mir',op:haifa.op,v:haifa.v}]})).map(t=>t.title):[];
  ck('the chip, picked, finds the rows that carry it',
     same(got,['תיקון מדרכה','תאורת רחוב']), JSON.stringify(got));
}

// ── the counts beside the chips ───────────────────────────────────────────
{
  const all=F.qfCounts();
  const n=(all&&all['c_mir'])||{};
  ck('each value is counted on its own chip',
     n['eq|עיריית חיפה']===2 && n['eq|עיריית תל אביב']===2 && n['eq|Eilat Port']===1, JSON.stringify(n));
  ck('…nothing is counted under the joined list or the repr',
     !Object.keys(n).some(k=>k.includes(',')||k.includes('[object')||k.includes('{')), JSON.stringify(Object.keys(n)));
  ck('ריק and אינו ריק count the rows', n['empty|']===3 && n['filled|']===4, JSON.stringify(n));
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
