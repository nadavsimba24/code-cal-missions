/* A link column takes part in everything a column does: sort, filter, Excel,
   the activity log, the type picker and "שנה סוג עמודה".

   A link cell is {url, text}, an object, and every generic path here reads an
   object by its .label — which a link does not have. Left to those paths, a
   link column sorted as all-equal, filtered against "[object Object]",
   exported as an empty column and logged as "—". So each one reads a link
   through its own helper:
     - sort: by the text, else the address, case-insensitively, empties last
       (not by the column's default text — on a column that leans on it every
       one of those cells would tie);
     - filter: the text AND the address, so "מכיל" finds either (AC-13);
     - Excel: two columns, "{title} - כתובת" and "{title} - טקסט לתצוגה",
       because one spreadsheet cell holds one value (AC-14);
     - log: "טקסט (url)", or the bare url.
   And the picker names it "קישור", a name no other type shares.
   The monday import report names the link cells it refused (escaped), a
   dashboard list may show a link column, and the form builder offers none.

   Runs the real linkSortKey, linkFilterWords, linkLogText, customSortVal,
   colCompare, advCell, advRuleMatch, exportable, subColLabel, exportCell,
   Chat.transVal, ADV_KINDS, RETYPE_TYPES and COLUMN_TYPES out of index.html.
   Driven by tests/test_a_link_column_sorts_filters_exports_and_logs.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

function balanced(from, open, close){
  let i=src.indexOf(open,from), d=0;
  for(let j=i;j<src.length;j++){ if(src[j]===open)d++; else if(src[j]===close){d--; if(!d) return src.slice(from,j+1);} }
}
function grab(name){
  const m = new RegExp(`^(?:async )?function ${name}\\(`,'m').exec(src);
  if(!m) throw new Error('not found: '+name);
  return balanced(m.index,'{','}');
}
function grabConst(name, open, close){
  const m = new RegExp(`^const ${name} *= *\\${open}`,'m').exec(src);
  if(!m) throw new Error('not found: '+name);
  return balanced(m.index,open,close)+';';
}
function grabLine(re){ const m=re.exec(src); if(!m) throw new Error('not found: '+re); return m[0]; }
/* a method of a top-level object literal, as "name(...){...}" — the first
   one at two-space indent after the object opens */
function grabMethod(obj, name){
  const o = new RegExp(`^const ${obj} *= *\\{`,'m').exec(src);
  if(!o) throw new Error('not found: '+obj);
  const re = new RegExp(`^  ${name}\\(`,'mg'); re.lastIndex=o.index;
  const m = re.exec(src);
  if(!m) throw new Error('not found: '+obj+'.'+name);
  /* …up to where the next member begins. Not by counting braces: _decode
     holds a regex with a lone "{" in it. */
  const next = /\n  (?:\/\*|[A-Za-z_$][\w$]*\()/g; next.lastIndex=m.index+1;
  const n = next.exec(src);
  return src.slice(m.index, n?n.index:undefined).trim().replace(/,$/,'');
}
let cols=[];
const X = new Function('customColumns','statusKeyOf','priorityKeyOf','advDay','advField','meId',
  'colStatusOrder','linkText','st','fdateVal','boardStatusMap','boardPriorityMap','STATUS','PRIORITY',
  'taskStatusView','bStat','taskPriorityView','statusCellView','STATUS_UNSET','xdate','evalFormula','fdatetimeY',
  [grabLine(/^const advEmpty = [\s\S]*?\n\s*\|\|.*$/m),
   grab('linkValue'), grab('linkSortKey'), grab('linkFilterWords'), grab('linkLogText'), grab('linkSafeHref'), /* a shared helper, if the two doors are given one */ (/^function linkUrlSound\(/m.test(src)?grab('linkUrlSound'):''),
   grabLine(/^const LINK_URL_MAX=.*$/m),
   grabConst('ADV_KINDS','{','}'),
   grabConst('DERIVED_CELL','{','}'),
   grab('advCell'), grab('advRuleMatch'),
   grab('customSortVal'), grab('connectIsMulti'), grab('sortVal'), grab('colCompare'),
   grabLine(/^const EXPORT_AUTO_COLS=.*$/m), grabLine(/^const exportable=.*$/m),
   grab('subColLabel'), grab('exportCell'),
   grabConst('COLUMN_TYPES','[',']'), grabConst('COL_DEFAULTS','{','}'), grabConst('RETYPE_TYPES','[',']'),
   'const Chat={', grabMethod('Chat','transVal')+',', grabMethod('Chat','_decode')+',',
   grabMethod('Chat','_checkState')+',', grabMethod('Chat','short'), '};',
   `return {linkSortKey, linkFilterWords, linkLogText, ADV_KINDS, advCell, advRuleMatch, colCompare,
            exportable, subColLabel, exportCell, COLUMN_TYPES, COL_DEFAULTS, RETYPE_TYPES, Chat};`].join('\n'))(
  ()=>cols, ()=>null, ()=>null, d=>d, id=>advFieldStub(id), ()=>1,
  ()=>0, ()=>'', {users:[]}, d=>d, ()=>({}), ()=>({}), {}, {},
  ()=>({}), ()=>({}), ()=>null, ()=>null, {label:'',color:''}, d=>d, ()=>null, d=>d);
let advFieldStub=()=>null;

let pass=0, fail=0;
const ck=(n,c,extra='')=>{ c?(pass++,console.log('  OK   '+n)) : (fail++,console.log('  FAIL '+n+(extra?'  → '+extra:''))); };

const col={id:'lk',type:'link',title:'אתר',default_text:'AAA ברירת מחדל'};
cols=[col];
const T=(id,v)=>({id,title:'p'+id,custom_fields:v===undefined?{}:{lk:v}});

// ── sort ──
ck('the sort key is the text, lower-cased', X.linkSortKey({url:'https://z.com',text:'Beta'})==='beta');
ck('else the address, lower-cased', X.linkSortKey({url:'HTTPS://Alpha.com',text:''})==='https://alpha.com');
ck('an empty cell sorts as \\uffff', X.linkSortKey(null)==='￿' && X.linkSortKey('')==='￿' && X.linkSortKey({url:'',text:''})==='￿');
ck('a value with text and no address sorts as empty', X.linkSortKey({text:'Alpha'})==='\uffff' && X.linkSortKey({})==='\uffff');
const rows=[T(1), T(2,{url:'https://z.com',text:'gamma'}), T(3,{url:'https://b.com',text:'Alpha'}),
            T(4,{url:'https://c.com',text:''}), T(5,{url:'',text:''}), T(6,{url:'https://a.com',text:'BETA'}),
            T(7,{url:'https://q.com',text:'תפוז'})];
const order=[...rows].sort((a,b)=>X.colCompare(a,b,'lk')).map(t=>t.id);
// colCompare collates in 'he', which puts Hebrew ahead of Latin — the
// board's own order, not the link column's; what is pinned is the Latin run
ck('ascending, the column orders by text-else-address case-insensitively',
   order.filter(id=>[2,3,4,6].includes(id)).join(',')==='3,6,2,4', order.join(','));
ck('a Hebrew text sorts among the filled cells, not among the empty ones', order.indexOf(7)<order.indexOf(1) && order.indexOf(7)<order.indexOf(5), order.join(','));
ck('and the empty cells come last', [1,5].every(id=>order.indexOf(id)>=5), order.join(','));

// ── AC-13: filter ──
ck('AC-13 a link is asked about as text', X.ADV_KINDS.link==='text');
ck('AC-13 its filter words are its text and its address',
   JSON.stringify(X.linkFilterWords({url:'https://a.com',text:'אתר'}))==='["אתר","https://a.com"]');
ck('AC-13 a cell with no text has only the address', JSON.stringify(X.linkFilterWords({url:'https://a.com',text:''}))==='["https://a.com"]');
ck('AC-13 an empty cell has no words', X.linkFilterWords(null).length===0 && X.linkFilterWords({url:'',text:'  '}).length===0);
ck('AC-13 a value with text and no address has no words (it is an empty cell)',
   X.linkFilterWords({text:'x'}).length===0 && X.linkFilterWords({}).length===0, JSON.stringify(X.linkFilterWords({text:'x'})));
const F={id:'lk',kind:'text',col};
ck('AC-13 advCell reads a link cell as its word list',
   JSON.stringify(X.advCell(T(1,{url:'https://a.com/x',text:'אתר העירייה'}),F))==='["אתר העירייה","https://a.com/x"]');
advFieldStub=id=>id==='lk'?F:null;
const R=(t,op,v)=>X.advRuleMatch(t,{field:'lk',op,v});
const full=T(1,{url:'https://www.Example.gov.il/forms',text:'טפסים מקוונים'}), none=T(2);
ck('AC-13 "מכיל" finds a word of the text', R(full,'has','מקוונים'));
ck('AC-13 "מכיל" finds a piece of the address, case-insensitively', R(full,'has','example.GOV'));
ck('AC-13 "לא מכיל" answers for neither', R(full,'nhas','zzz') && !R(full,'nhas','forms'));
ck('AC-13 "שווה ל" answers for the whole text or the whole address',
   R(full,'eq','טפסים מקוונים') && R(full,'eq','https://www.example.gov.il/forms') && !R(full,'eq','טפסים'));
ck('AC-13 "ריק" is the empty cell and only it', R(none,'empty') && !R(full,'empty'));
ck('AC-13 "ריק" counts a value with text and no address as empty', R(T(4,{text:'רק טקסט'}),'empty'));
ck('AC-13 "לא ריק" is the filled one', R(full,'filled') && !R(none,'filled'));
ck('AC-13 the column default text is not a word of the cell (it is not stored there)',
   !R(T(3,{url:'https://a.com',text:''}),'has','ברירת'));

// ── AC-14: Excel ──
const descr=[{kind:'builtin',key:'item',label:'פריט'},{kind:'custom',col},{kind:'custom',col:{id:'n',type:'number',title:'מספר'}}];
const snapshot=JSON.stringify(descr);
const ex=X.exportable(descr);
ck('AC-14 a link column is two columns in the file', ex.length===4 && ex[1].col===col && ex[2].col===col, JSON.stringify(ex.map(c=>c.part||c.key||c.col.id)));
ck('AC-14 the address first, then the text', ex[1].part==='url' && ex[2].part==='text');
ck('the descriptors it was given are not changed (orderedColumns is shared)', JSON.stringify(descr)===snapshot);
ck('AC-14 headed "{title} - כתובת"', X.subColLabel(ex[1])==='אתר - כתובת', X.subColLabel(ex[1]));
ck('AC-14 and "{title} - טקסט לתצוגה"', X.subColLabel(ex[2])==='אתר - טקסט לתצוגה', X.subColLabel(ex[2]));
ck('other headings are untouched', X.subColLabel(ex[0])==='פריט' && X.subColLabel(ex[3])==='מספר');
const row=T(1,{url:'https://a.com/x?y=1',text:'אתר'});
ck('AC-14 the address column holds the address', X.exportCell(ex[1],row)==='https://a.com/x?y=1', String(X.exportCell(ex[1],row)));
ck('AC-14 the text column holds the text', X.exportCell(ex[2],row)==='אתר', String(X.exportCell(ex[2],row)));
ck('AC-14 an empty cell is two empty cells', X.exportCell(ex[1],T(2))==='' && X.exportCell(ex[2],T(2))==='');
ck('AC-14 a bare stored string goes out as the address, with no text',
   X.exportCell(ex[1],T(3,'https://b.com'))==='https://b.com' && X.exportCell(ex[2],T(3,'https://b.com'))==='');
ck('a descriptor nobody split still gets the address, never "[object Object]"',
   X.exportCell({kind:'custom',col},row)==='https://a.com/x?y=1');

// ── the activity log ──
ck('the log writes "טקסט (url)"', X.linkLogText({url:'https://a.com',text:'אתר'})==='אתר (https://a.com)');
ck('or the bare url', X.linkLogText({url:'https://a.com',text:''})==='https://a.com' && X.linkLogText('https://a.com')==='https://a.com');
ck('and nothing for an empty cell', X.linkLogText(null)==='');
const tv=X.Chat.transVal('col:lk', JSON.stringify({url:'https://a.com/p',text:'אתר'}));
ck('a link change in the item log reads "טקסט (url)", not "—"', tv==='אתר (https://a.com/p)', tv);
const tv2=X.Chat.transVal('col:lk', JSON.stringify({url:'https://a.com/p',text:''}));
ck('a link with no text reads as its url', tv2==='https://a.com/p', tv2);
ck('a cleared link reads "—"', X.Chat.transVal('col:lk', 'null')==='—');

// ── the type itself ──
const link=X.COLUMN_TYPES.find(c=>c.type==='link');
ck('the picker offers a "קישור" type', link && link.he==='קישור', link&&link.he);
ck('a new link column is titled קישור', X.COL_DEFAULTS.link==='קישור', X.COL_DEFAULTS.link);
ck('no other type is called קישור', X.COLUMN_TYPES.filter(c=>c.he==='קישור').length===1);
const he=X.COLUMN_TYPES.map(c=>c.he);
ck('no two types in the picker share a name', new Set(he).size===he.length, he.filter((l,i)=>he.indexOf(l)!==i).join(', '));
ck('the accounts type is now "חשבון מקושר"', (X.COLUMN_TYPES.find(c=>c.type==='accounts')||{}).he==='חשבון מקושר');
ck('a column can be converted to a link', X.RETYPE_TYPES.includes('link'));

// ── the monday import says which link cells it left behind ──
/* report.links_refused: {item, column, url, reason} per cell the board's rule
   would not take. It is monday's data, so every field of it is escaped —
   an import is exactly where a "javascript:" with markup in it arrives. */
{
  let shown='';
  const importReport = new Function('showModal','st','document',
    grabLine(/^const esc = .*$/m)+'\n'+grab('importReport')+'\nreturn importReport;')(
    h=>{shown=h;}, {}, {querySelector:()=>null});
  importReport({name:'לוח', items:2, report:{items:2, links_refused:[
    {item:'<b>פריט</b>', column:'אתר"><i>', url:'javascript:alert(1)<img src=x onerror=alert(1)>', reason:'יש להזין כתובת קישור תקינה'},
    {item:'פריט 2', column:'אתר', url:'mailto:a@example.com', reason:'יש להזין כתובת קישור תקינה'}]}});
  ck('the import report names the refused link cells', shown.includes('mailto:a@example.com') && shown.includes('פריט 2'), shown.slice(0,400));
  ck('and the reason', shown.includes('יש להזין כתובת קישור תקינה'));
  ck('every field of a refused cell is escaped',
     !shown.includes('<img') && !shown.includes('<b>פריט</b>') && !shown.includes('"><i>')
     && shown.includes('&lt;img') && shown.includes('&lt;b&gt;פריט'), shown);
  shown=''; importReport({name:'לוח', items:2, report:{items:2}});
  ck('a report with no refused links says nothing about them', !shown.includes('javascript:') && !shown.includes('mailto:'));
}

// ── a dashboard list may show a link column ──
{
  const m=/all:\(b\.columns\|\|\[\]\)\.filter\(c=>\[([^\]]*)\]/.exec(src);
  const types=m?[...m[1].matchAll(/'(\w+)'/g)].map(x=>x[1]):[];
  ck('a dashboard list offers link columns as a source', types.includes('link'), types.join(','));
}

// ── the form builder does not offer a link field ──
/* A form is filled in by a stranger, and a link question is a stranger
   writing an href onto the board; the server's FORM_FIELD_TYPES has no link,
   so the builder must not offer one either — neither an existing link column
   as a question nor "link" as a new field's type. */

/* The board's own column model, taken from the source as it is: the field
   picker is built from orderedColumns(), so a stub of it would test a
   different picker — names from col_labels, order from col_order, hidden
   built-ins and sub-item-only columns left out. */
function grabFn(name){
  const m=new RegExp(`^function ${name}\\(`,'m').exec(src);
  if(!m) throw new Error('not found: function '+name);
  let i=src.indexOf('{',src.indexOf(')',m.index)), d=0;
  for(let j=i;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){d--; if(!d) return src.slice(m.index,j+1);} }
  throw new Error('unbalanced: function '+name);
}
const BOARD_MODEL=[
  /^const BUILTIN_COLS=\[[\s\S]*?\];/m.exec(src)[0],
  /^const FORM_BUILTIN_KEY_OF_COL=[\s\S]*?\)\);/m.exec(src)[0],
  grabFn('builtinLabel'), grabFn('advColHidden'), grabFn('_orderedColumns'),
  'function orderedColumns(){ return _orderedColumns(); }',
].join('\n');

{
  const fe = new Function('customColumns','st',
    [grabConst('FORM_BUILTIN_FIELDS','[',']'), grabConst('FORM_BUILTIN_COL_KEY','{','}'),
     grabLine(/^const DERIVED_COLS=.*$/m), grabConst('FORM_NEW_FIELD_TYPES','[',']'),
     // the list available() reads, when there is one; absent, it is an empty list
     (/^const FORM_UNBOUND_TYPES=/m.test(src)?grabLine(/^const FORM_UNBOUND_TYPES=.*$/m):'const FORM_UNBOUND_TYPES=[];'),
     BOARD_MODEL,
     'const FE={form:{components:[]},', grabMethod('FormEditor','available'), '};',
     'return {FE, FORM_NEW_FIELD_TYPES};'].join('\n'))(
    ()=>[{id:'lk',type:'link',title:'אתר'},{id:'tx',type:'text',title:'הערה'}], {board:{col_hidden:[]}});
  const offered=fe.FE.available().map(f=>f.key);
  ck('the form builder offers ordinary columns', offered.includes('tx'), offered.join(','));
  ck('but not a link column', !offered.includes('lk'), offered.join(','));
  ck('and "link" is not a type a new form field can be', !fe.FORM_NEW_FIELD_TYPES.some(t=>t.type==='link'));
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
