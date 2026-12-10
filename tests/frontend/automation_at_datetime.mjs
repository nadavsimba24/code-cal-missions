/* «כאשר מגיע {at}» — the blank of a rule on a fixed moment.

   The rule carries one moment, YYYY-MM-DDTHH:MM, a wall clock in the board's
   zone. Its blank is picked in a datetime-local box (the same control a
   "כולל שעה" cell's calendar opens), and once picked it reads the way every
   other moment on the board does — 15/12/2026 14:00 — on the chip and inside
   the rule's sentence.

   Runs the real fdateTimeVal and the Automations methods pickDateTime,
   setDateTime and _momentsInText out of index.html, with openCellPop,
   document, toast and render stubbed. Driven by
   tests/test_automation_at_datetime_picker.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

function braceFrom(start){
  let i=src.indexOf('{',start), d=0;
  for(let j=i;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){d--; if(!d) return src.slice(start,j+1);} }
  throw new Error('unbalanced from '+start);
}
function grabArrow(name){
  const m = new RegExp(`^const ${name} = `,'m').exec(src);
  if(!m) throw new Error('not found: const '+name);
  return braceFrom(m.index)+';';
}
function grabFn(name){
  const m = new RegExp(`^function ${name}\\(`,'m').exec(src);
  if(!m) throw new Error('not found: function '+name);
  return braceFrom(m.index);
}
/* An object method, written `  name(args){` at the start of its line. */
function grabMethod(name){
  const m = new RegExp(`^\\s+${name}\\(([^)]*)\\)\\{`,'m').exec(src);
  if(!m) throw new Error('not found: method '+name);
  return `function ${name}(${m[1]})` + braceFrom(m.index).slice(braceFrom(m.index).indexOf('{'));
}
function grabProp(name){
  const m = new RegExp(`^\\s+${name}:('(?:[^'\\\\]|\\\\.)*'),`,'m').exec(src);
  if(!m) throw new Error('not found: property '+name);
  return m[1];
}

let pass=0, fail=0;
const ck=(n,c,extra='')=>{ c?(pass++,console.log('  OK   '+n)) : (fail++,console.log('  FAIL '+n+(extra?'  → '+extra:''))); };

let popped='', toasted='', rendered=0, closed=0;
const inputs={};
const env = {
  esc: s=>String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'),
  openCellPop: (_a,html)=>{ popped=html; },
  closeCellPops: ()=>{ closed++; },
  toast: m=>{ toasted=m; },
  document: { getElementById: id=>inputs[id]||null },
  setTimeout: ()=>0,
};

let A, fdateTimeVal;
try{
  const names=Object.keys(env);
  const body=[grabArrow('fdateVal'), grabFn('fdateTimeVal'),
    `const AT_HINT=${grabProp('AT_HINT')};`,
    grabMethod('_localNowMin'), grabMethod('pickDateTime'),
    grabMethod('setDateTime'), grabMethod('_momentsInText'),
    `return {fdateTimeVal, AT_HINT, _localNowMin, pickDateTime, setDateTime, _momentsInText};`].join('\n');
  const got=new Function(...names, body)(...names.map(k=>env[k]));
  fdateTimeVal=got.fdateTimeVal;
  A={ building:{values:{}}, AT_HINT:got.AT_HINT, render(){ rendered++; },
      _localNowMin:got._localNowMin, pickDateTime:got.pickDateTime,
      setDateTime:got.setDateTime, _momentsInText:got._momentsInText };
}catch(e){
  console.log('  FAIL the helpers could not be loaded from index.html  → '+e.message);
  console.log(`\n0 passed, 1 failed`);
  process.exit(1);
}

// ── how a moment reads ──
ck("a fixed moment reads 15/12/2026 14:00",
   fdateTimeVal('2026-12-15T14:00')==='15/12/2026 14:00', fdateTimeVal('2026-12-15T14:00'));
ck('the chip of a datetime blank reads it through fdateTimeVal',
   /if\(f\.type==='datetime'\)\s*return mk\(fdateTimeVal\(v\)/.test(src));
ck('a sentence from the server shows its moment the board\'s way',
   A._momentsInText('כאשר מגיע 2026-12-15T14:00, העבר')==='כאשר מגיע 15/12/2026 14:00, העבר',
   A._momentsInText('כאשר מגיע 2026-12-15T14:00, העבר'));
ck('and a sentence with no moment in it is left alone',
   A._momentsInText('כאשר סטטוס משתנה')==='כאשר סטטוס משתנה');

// ── the picker ──
A.building.values={t_at:{v:'2099-12-15T14:00'}};
A.pickDateTime({}, 't_at', {label:'תאריך ושעה'});
ck('the blank opens a datetime-local box',
   /<input[^>]*type="datetime-local"/.test(popped), popped);
ck('which steps by the minute',
   /type="datetime-local"[^>]*step="60"/.test(popped), popped);
ck('and holds the moment already picked',
   /type="datetime-local"[\s\S]*?value="2099-12-15T14:00"/.test(popped), popped);
ck('it will not offer a moment that has gone',
   /type="datetime-local"[\s\S]*?min="\d{4}-\d{2}-\d{2}T\d{2}:\d{2}"/.test(popped), popped);
ck('the box is labelled for a screen reader',
   /id="au-at"[\s\S]*?aria-label="[^"]+"/.test(popped), popped);
ck('Enter in the box confirms it',
   /onkeydown="[^"]*Enter[^"]*setDateTime\('t_at'\)/.test(popped), popped);
ck('it says the board\'s time zone decides',
   popped.includes(A.AT_HINT) && A.AT_HINT.includes('אזור הזמן'), popped);

// ── confirming it ──
inputs['au-at']={value:'2099-12-15T14:00', focus(){}};
A.building.values={}; toasted=''; rendered=0;
A.setDateTime('t_at');
ck('a future moment is stored as the box gave it',
   A.building.values.t_at && A.building.values.t_at.v==='2099-12-15T14:00', JSON.stringify(A.building.values));
ck('and labelled the board\'s way',
   A.building.values.t_at && A.building.values.t_at.label==='15/12/2099 14:00', JSON.stringify(A.building.values));
ck('and the builder is redrawn', rendered===1);

inputs['au-at']={value:'2000-01-01T09:00', focus(){}};
A.building.values={}; toasted=''; rendered=0;
A.setDateTime('t_at');
ck('a moment already gone is refused with a word',
   !A.building.values.t_at && toasted!=='' && rendered===0, toasted);

inputs['au-at']={value:'', focus(){}};
A.building.values={}; toasted='';
A.setDateTime('t_at');
ck('and so is an empty box', !A.building.values.t_at && toasted!=='', toasted);

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
