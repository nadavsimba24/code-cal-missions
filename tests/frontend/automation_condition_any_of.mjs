/* "אחד מ…" — a status column's condition may hold several values, the builder's
   side of it.

   The rule that asked for it: on "מעקב שימועים", remind two people fourteen
   days after the hearing if "פרוטוקול" is still empty AND "האם השימוע התקיים
   במועד?" is כן, or כן, שיחת בירור, or התקיימה שיחה עם. One value per
   condition could not say that without dragging the protocol condition into an
   OR with it. So the value picker of a status-kind column asked "שווה" /
   "אינו שווה" lets several values be ticked:

     · one ticked value is stored as the plain string it always was — a rule
       that never ticks a second value is saved exactly as before;
     · two or more are stored, and posted, as a list;
     · the row reads them joined by "או";
     · nothing ticked is as unfinished as no value — "צור והפעל" stays off —
       while "פרוטוקול ריק" beside it, which needs no value, must not hold it
       off once a value is ticked;
     · a saved list comes back labelled when the rule is opened again.

   Runs the real Automations object out of index.html, lifted the way
   tests/frontend/automation_column_condition.mjs lifts it. Driven by
   tests/test_automation_condition_any_of.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

function grabConst(name){
  const m = new RegExp(`^const ${name} = \\{`,'m').exec(src);
  if(!m) throw new Error('not found: '+name);
  let i=src.indexOf('{',m.index), d=0;
  for(let j=i;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){d--; if(!d) return src.slice(m.index,j+1)+';';} }
  throw new Error('unbalanced: '+name);
}
function grabTable(decl){
  const i=src.indexOf(decl);
  if(i<0) throw new Error('not found: '+decl);
  const open=src.indexOf(decl.includes('[')?'[':'{', i), close=decl.includes('[')?']':'}';
  let d=0;
  for(let j=open;j<src.length;j++){
    if(src[j]===src[open])d++;
    else if(src[j]===close){ d--; if(!d) return src.slice(i,j+1)+';'; }
  }
  throw new Error('unbalanced: '+decl);
}

const HAPPENED=['כן','כן, שיחת בירור','התקיימה שיחה עם'];
const COLS=[
  {id:'c_held', type:'status', title:'האם השימוע התקיים במועד?',
   options:[{id:'o1',label:'כן',color:'#00c875'},
            {id:'o2',label:'כן, שיחת בירור',color:'#579bfc'},
            {id:'o3',label:'התקיימה שיחה עם',color:'#fdab3d'},
            {id:'o4',label:'לא',color:'#e2445c'}]},
  {id:'c_proto', type:'text', title:'פרוטוקול'},
  {id:'c_date',  type:'date', title:'מועד שימוע / פגישת בירור'},
  {id:'c_kind',  type:'dropdown', title:'סוג פנייה', options:['תשתיות','גינון','חינוך']},
];
const st={board:{id:1,name:'מעקב שימועים',groups:[],my_role:'admin',col_perms:{}},boards:[]};

let posted=null, toasts=[], pops=[], fieldValue='';

/* The capabilities as the server publishes them for this feature: status
   columns take eq/ne/empty/filled, text takes "ריק", and eq/ne may carry many
   values. */
const CAPS={
  fields:[{type:'status',kind:'status',condition:true,operators:['eq','ne','empty','filled']},
          {type:'dropdown',kind:'status',condition:true,operators:['eq','ne','empty','filled']},
          {type:'text',kind:'text',condition:true,
           operators:['eq','ne','has','nhas','empty','filled']},
          {type:'date',kind:'date',condition:true,
           operators:['on','before','after','between','empty','filled']}],
  operator_labels:{eq:'שווה',ne:'אינו שווה',has:'מכיל',nhas:'אינו מכיל',
                   empty:'ריק',filled:'אינו ריק',on:'בתאריך',before:'לפני',after:'אחרי',
                   between:'בטווח'},
  operators_without_value:['empty','filled','yes','no','linked','not_linked'],
  operators_with_two_values:['between'],
  operators_with_many_values:['eq','ne'],
  group_operators:['and','or'],
};

function build(){
  posted=null; toasts=[]; pops=[]; fieldValue='';
  const A=new Function('st','esc','toast','BoardLog','fdatetime','fdatetimeY','fdate',
    'avatarInner','boardStatusList','boardPriorityList','customColumns','statusColOpts',
    'advColHidden','meId','api','openCellPop','closeCellPops','askConfirm','showModal',
    'closeModals','document','renderView','localStorage','colTypeHe',
    grabTable('const ADV_KINDS = {')+grabTable('const ADV_DATES = [')
    +grabTable('const COLUMN_TYPES=[')
    +grabConst('Automations')+' return Automations;')(
    st, x=>String(x==null?'':x), m=>toasts.push(m), {ago:()=>'',goto(){}},
    ()=>'', ()=>'', d=>String(d),
    ()=>'', ()=>[], ()=>[],
    ()=>COLS.slice(),
    col=>{ const c=(col&&typeof col==='object')?col:COLS.find(x=>x.id===col);
           return ((c&&c.options)||[]).map(o=>typeof o==='string'
             ?{id:null,label:o,color:'#c4c4c4'}
             :{id:o.id||null,label:o.label,color:o.color||'#c4c4c4'}); },
    ()=>false, ()=>1,
    async(url,opt)=>{ if(opt&&opt.method==='POST'){ posted={url,body:JSON.parse(opt.body)}; return {}; } return {}; },
    (anchor,html)=>{ pops.push(html); },
    ()=>{}, ()=>{}, ()=>{}, ()=>{},
    {getElementById:()=>({value:fieldValue,focus(){},select(){}}),
     querySelectorAll:()=>[]},
    ()=>{}, {getItem:()=>null,setItem(){}},
    t=>(COLS.find(c=>c.type===t)&&t)||t);
  A.conds=[
    {kind:'status_is',   label:'הסטטוס הוא …', type:'status', value_label:'סטטוס'},
    {kind:'no_assignee', label:'אין אחראי לפריט', type:null, value_label:''},
    {kind:'column_is',     label:'העמודה … היא …',  type:'column', value_label:'ערך'},
    {kind:'column_is_not', label:'העמודה … אינה …', type:'column', value_label:'ערך'},
  ];
  A.maxConds=3; A.acts=[]; A.maxActs=4; A.members=[];
  A.colKinds={text:['text'],status:['status','dropdown'],number:['number'],
              people:['people'],date:['date'],check:['checkbox']};
  A.multiCols=['dropdown','people','files'];
  A.caps=JSON.parse(JSON.stringify(CAPS));
  A.data={can_manage:true,automations:[],people:[]};
  A.recipes=[{id:'created_set_priority',trigger:'item_created',action:'set_priority',
              sentence:'כאשר נוצר פריט חדש, שנה את העדיפות ל{a_priority}',
              fields:[{key:'a_priority',type:'priority',label:'עדיפות'}],conditions:[]}];
  A.render=()=>{};
  A.pick('created_set_priority');
  A.building.values['a_priority']={v:'high',label:'גבוהה',color:'#e2445c'};
  return A;
}

const EV={preventDefault(){},stopPropagation(){},currentTarget:{}};

function addCond(A,kind){
  A.pickCond(EV);
  const i=(A._condOffer||[]).findIndex(x=>x.kind===kind);
  if(i<0) return false;
  A.addCond(i);
  return true;
}
function chooseCol(A,i,type,colId){
  A.pickCondCol(EV,i);
  A.colPickType(EV,type);
  const j=((A._colPick||{}).offer||[]).findIndex(c=>c.id===colId);
  if(j<0) return false;
  A.colPickOne(j);
  return true;
}
/* Tick a value in the open picker by the label a person sees — the index is
   read off the menu that was drawn, not assumed. */
function tick(A,i,label){
  const menu=pops[pops.length-1]||'';
  const re=new RegExp(`toggleCondValue\\(${i},(\\d+)\\)[^]*?>${label.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')}<`);
  const parts=menu.split(/(?=<button)/);
  const hit=parts.find(p=>p.includes(`toggleCondValue(${i},`) && p.includes('>'+label+'<'));
  const m=hit&&re.exec(hit);
  if(!m) throw new Error('no toggle for '+label+' in: '+menu.slice(0,400));
  A.toggleCondValue(i,+m[1]);
  // the picker stays open for the next tick; reopen it the way a click on the
  // chip would, so the next tick reads a fresh menu
  A.pickCondValue(EV,i);
}
const isDisabled=A=>/disabled title="יש להשלים/.test(A.buildHTML());

let pass=0,fail=0;
const ck=(n,c,x='')=>{ c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+String(x).slice(0,400):''))); };
const cond=(A,i=0)=>A.building.conds[i];

// ── the picker lets several values be ticked ──────────────────────────────
{
  const A=build();
  addCond(A,'column_is'); chooseCol(A,0,'status','c_held');
  A.pickCondValue(EV,0);
  const menu=pops[pops.length-1]||'';
  ck('a status column asked "שווה" offers its labels as things to tick',
     HAPPENED.every(l=>menu.includes(l)) && menu.includes('toggleCondValue(0,'), menu);
  ck('...each one a checkbox item, so a screen reader says it can be ticked',
     menu.includes('menuitemcheckbox') && menu.includes('aria-checked'), menu);
}

// ── one ticked is a string, two are a list ────────────────────────────────
{
  const A=build();
  addCond(A,'column_is'); chooseCol(A,0,'status','c_held');
  A.pickCondValue(EV,0);
  tick(A,0,'כן');
  ck('ticking one value stores it as the plain string it always was',
     cond(A).v==='כן', JSON.stringify(cond(A)));
  tick(A,0,'כן, שיחת בירור');
  ck('ticking a second stores a list of both',
     Array.isArray(cond(A).v) && cond(A).v.length===2
     && cond(A).v.includes('כן') && cond(A).v.includes('כן, שיחת בירור'),
     JSON.stringify(cond(A)));
  tick(A,0,'כן, שיחת בירור');
  ck('unticking back to one stores a string again',
     cond(A).v==='כן', JSON.stringify(cond(A)));
}

// ── the row reads as the alternatives ─────────────────────────────────────
{
  const A=build();
  addCond(A,'column_is'); chooseCol(A,0,'status','c_held');
  A.pickCondValue(EV,0);
  tick(A,0,'כן'); tick(A,0,'כן, שיחת בירור');
  const h=A.condsHTML();
  ck('the row shows both labels', h.includes('כן, שיחת בירור') && /«כן»|>כן</.test(h), h);
  ck('...joined by "או"', h.includes('או'), h);
  ck('...and the value is still clickable, to change the list',
     h.includes('pickCondValue(event,0)'), h);
}
{
  const A=build();
  addCond(A,'column_is'); chooseCol(A,0,'status','c_held');
  A.setCondOp2 ? A.setCondOp2(0,'ne') : (cond(A).op='ne');
  A.pickCondValue(EV,0);
  tick(A,0,'כן'); tick(A,0,'לא');
  const h=A.condsHTML();
  ck('a negative list reads as "אינו אחד מ", the negation said once over all of it',
     h.includes('אינו אחד מ'), h);
}

// ── an empty list is unfinished; "פרוטוקול ריק" never blocks ──────────────
{
  const A=build();
  addCond(A,'column_is'); chooseCol(A,0,'status','c_held');
  A.pickCondValue(EV,0);
  tick(A,0,'כן'); tick(A,0,'כן, שיחת בירור');
  tick(A,0,'כן'); tick(A,0,'כן, שיחת בירור');
  ck('unticking everything leaves "צור והפעל" disabled', isDisabled(A),
     A.buildHTML().slice(-600));
  cond(A).v=[]; cond(A).label='';
  ck('...and so does a condition holding an empty list', isDisabled(A),
     A.buildHTML().slice(-600));
  A.save();
  ck('...and saving it posts nothing', posted===null, JSON.stringify(posted));
}
{
  const A=build();
  addCond(A,'column_is'); chooseCol(A,0,'text','c_proto');
  A.setCondOp2(0,'empty');
  addCond(A,'column_is'); chooseCol(A,1,'status','c_held');
  ck('with "פרוטוקול ריק" and nothing ticked yet, "צור והפעל" is disabled',
     isDisabled(A), A.buildHTML().slice(-600));
  A.pickCondValue(EV,1);
  tick(A,1,'כן');
  ck('one value ticked beside "פרוטוקול ריק" enables it', !isDisabled(A),
     A.buildHTML().slice(-600));
  tick(A,1,'כן, שיחת בירור'); tick(A,1,'התקיימה שיחה עם');
  ck('three values ticked beside "פרוטוקול ריק" enable it', !isDisabled(A),
     A.buildHTML().slice(-600));
}

// ── what save posts ───────────────────────────────────────────────────────
{
  const A=build();
  addCond(A,'column_is'); chooseCol(A,0,'text','c_proto');
  A.setCondOp2(0,'empty');
  addCond(A,'column_is'); chooseCol(A,1,'status','c_held');
  A.pickCondValue(EV,1);
  HAPPENED.forEach(l=>tick(A,1,l));
  await A.save();
  const cs=posted&&posted.body.config.conditions;
  const held=(cs||[]).find(c=>c.value&&c.value.col==='c_held');
  ck('save posts the hearing condition', !!held, JSON.stringify(cs));
  ck('...as a list of the three labels',
     !!held && Array.isArray(held.value.value)
     && JSON.stringify([...held.value.value].sort())===JSON.stringify([...HAPPENED].sort()),
     JSON.stringify(held));
  ck('...on the status column, asked "is"',
     !!held && held.kind==='column_is' && held.value.type==='status'
     && (held.value.op===undefined || held.value.op==='eq'), JSON.stringify(held));
  const proto=(cs||[]).find(c=>c.value&&c.value.col==='c_proto');
  ck('...beside "פרוטוקול ריק", unchanged',
     !!proto && proto.value.op==='empty' && proto.value.value===undefined,
     JSON.stringify(proto));
}
{
  const A=build();
  addCond(A,'column_is'); chooseCol(A,0,'status','c_held');
  A.pickCondValue(EV,0);
  tick(A,0,'כן');
  await A.save();
  const v=posted&&posted.body.config.conditions[0].value.value;
  ck('one ticked value is posted as a string, not a list of one', v==='כן',
     JSON.stringify(posted&&posted.body.config.conditions));
}

// ── a saved list comes back labelled ──────────────────────────────────────
{
  const A=build();
  const c=A._condFrom({kind:'column_is',
                       value:{col:'c_held',type:'status',op:'eq',value:HAPPENED.slice()}});
  ck('a stored list loads as a list', Array.isArray(c.v) && c.v.length===3, JSON.stringify(c));
  ck('...labelled with every value, joined by "או"',
     HAPPENED.every(l=>c.label.includes(l)) && c.label.includes('או'), JSON.stringify(c));
  A.building.conds=[c];
  const h=A.condsHTML();
  ck('...and the row draws it with the values in it',
     h.includes('כן, שיחת בירור') && h.includes('התקיימה שיחה עם'), h);
  ck('...a complete condition, so "צור והפעל" is on', !isDisabled(A),
     A.buildHTML().slice(-600));
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
