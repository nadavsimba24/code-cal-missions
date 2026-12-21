/* A date column may carry a time of day, and the cell shows and takes it.

   A with_time date column stores "YYYY-MM-DDTHH:MM" — a wall clock in the
   board's zone — and its rules fire at that moment rather than at nine in the
   morning. The cell must therefore offer the time beside the day, read it
   back as DD/MM/YYYY HH:MM like every other date on the board, and a column
   WITHOUT a time must draw exactly the cell it drew before: a board of
   day-only date columns is most boards, and none of them asked for a change.

   Runs the real fdateVal, fdateTimeVal, colWithTime and dateCellHTML out of
   index.html, nothing stubbed but esc. Driven by
   tests/test_date_column_with_time_cell.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

function braceFrom(start, tail){
  let i=src.indexOf('{',start), d=0;
  for(let j=i;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){d--; if(!d) return src.slice(start,j+1)+tail;} }
  throw new Error('unbalanced from '+start);
}
/* A helper may be a function declaration, a one-line arrow, or an arrow whose
   body runs over several lines — whichever the frontend chose, take all of it. */
function grab(name){
  let m = new RegExp(`^(?:async )?function ${name}\\(`,'m').exec(src);
  if(m) return braceFrom(m.index,'');
  m = new RegExp(`^(?:const|let|var) ${name}\\s*=`,'m').exec(src);
  if(!m) throw new Error('not found: '+name);
  const line = src.slice(m.index, src.indexOf('\n', m.index));
  const open=(line.match(/\{/g)||[]).length, close=(line.match(/\}/g)||[]).length;
  return open===close ? line : braceFrom(m.index,';');
}

let pass=0, fail=0;
const ck=(n,c,extra='')=>{ c?(pass++,console.log('  OK   '+n)) : (fail++,console.log('  FAIL '+n+(extra?'  → '+extra:''))); };

/* Small helpers the cell builder leans on (joining the day and the time into
   the one value the hidden input carries). Taken when they exist, so the
   harness runs whatever the real dateCellHTML calls rather than a stand-in. */
const optional = name => { try{ return grab(name); }catch(e){ return ''; } };

let api;
try{
  api = new Function('esc',
    [optional('dateTimeJoin'),
     grab('fdateVal'), grab('fdateTimeVal'), grab('colWithTime'), grab('dateCellHTML'),
     grab('parseTypedTime'),
     'return {fdateVal, fdateTimeVal, colWithTime, dateCellHTML, parseTypedTime};'].join('\n'))
    (s=>String(s==null?'':s));
}catch(e){
  console.log('  FAIL the helpers could not be loaded from index.html  → '+e.message);
  console.log(`\n0 passed, 1 failed`);
  process.exit(1);
}

// ── a cell with a time ──
const timed = api.dateCellHTML('2026-12-10T14:30', 'x()', {withTime:true});
/* The time box is typed, not the native time control: that control draws in
   the browser's locale, so an English browser showed AM/PM and took only
   1–12 under a "24 שעות" tooltip (20.12). */
const TIME_BOX = /<input[^>]*class="cc-inp cc-date-time"[^>]*>/;
const tbox = (timed.match(TIME_BOX)||[''])[0];
ck('a with-time cell offers a time box', !!tbox, timed);
ck('which holds the cell\'s time', /value="14:30"/.test(tbox), tbox);
ck('and is a typed box, not the locale-drawn native time control',
   /type="text"/.test(tbox) && !/type="time"/.test(timed) && !/datetime-local/.test(timed), tbox);
ck('the day still reads DD/MM/YYYY in the typable box',
   /class="cc-inp cc-date-txt"[^>]*value="10\/12\/2026"|value="10\/12\/2026"[^>]*class="cc-inp cc-date-txt"/.test(timed)
   || timed.includes('10/12/2026'), timed);
ck('and the hidden cc-date carrier is still there to hold the value',
   /<input type="hidden"[^>]*class="cc-date"/.test(timed), timed);
ck('the hidden carrier holds the day the cell is on',
   /<input type="hidden"[^>]*class="cc-date" value="2026-12-10/.test(timed), timed);
ck('the change handler is wired through',
   timed.includes('x()'), timed);
ck('and still no native date widget in the row',
   !/type="date"/.test(timed), timed);

// ── a cell without one is the cell it always was ──
const TODAY_SHAPE = '<span class="cc-datewrap"><input class="cc-inp cc-date-txt" value="10/12/2026" placeholder="DD/MM/YYYY" inputmode="numeric" autocomplete="off" title="הקלד תאריך או בחר מלוח השנה" onkeydown="dateCellKey(event)" onchange="dateTyped(this)"><button type="button" class="cc-date-cal" tabindex="-1" title="בחר מלוח השנה" onclick="dateCellPick(event)"><i class="fa-regular fa-calendar"></i></button><input type="hidden" class="cc-date" value="2026-12-10" onchange="x()"></span>';
const plain = api.dateCellHTML('2026-12-10', 'x()');
ck('a day-only cell draws exactly what it drew before the time existed',
   plain===TODAY_SHAPE, plain);
ck('and offers no time input',
   !/type="time"/.test(plain) && !plain.includes('cc-date-time'), plain);
const plainOpts = api.dateCellHTML('2026-12-10', 'x()', {withTime:false});
ck('withTime:false is the same as no option at all',
   plainOpts===TODAY_SHAPE, plainOpts);

// ── reading it out ──
ck("fdateTimeVal('2026-12-10T14:30') is 10/12/2026 14:30",
   api.fdateTimeVal('2026-12-10T14:30')==='10/12/2026 14:30', api.fdateTimeVal('2026-12-10T14:30'));
ck("fdateTimeVal('2026-12-10') is the day alone",
   api.fdateTimeVal('2026-12-10')==='10/12/2026', api.fdateTimeVal('2026-12-10'));
ck("fdateTimeVal('') is nothing",
   api.fdateTimeVal('')==='', JSON.stringify(api.fdateTimeVal('')));
ck('and fdateVal of a timed value is still the day',
   api.fdateVal('2026-12-10T14:30')==='10/12/2026', api.fdateVal('2026-12-10T14:30'));

// ── which columns carry a time ──
ck('a date column with with_time carries a time',
   api.colWithTime({type:'date', with_time:true})===true);
ck('a date column without it does not',
   api.colWithTime({type:'date'})===false && api.colWithTime({type:'date', with_time:false})===false);
ck('a text column never does, whatever its config says',
   api.colWithTime({type:'text'})===false && api.colWithTime({type:'text', with_time:true})===false);

// ── a typed time is a 24-hour time ──
const T = api.parseTypedTime;
for(const [inp,out] of [['14:30','14:30'],['9:05','09:05'],['14.30','14:30'],['1430','14:30'],
    ['930','09:30'],['9','09:00'],['21','21:00'],['0:00','00:00'],['23:59','23:59'],[' 13:15 ','13:15']])
  ck(`"${inp}" is read as ${out}`, T(inp)===out, JSON.stringify(T(inp)));
ck('an empty box is no time, not a bad one', T('')==='' && T(null)==='');
for(const bad of ['24:00','12:60','25','abc','2:30 PM','1:2:3'])
  ck(`"${bad}" is not a time`, T(bad)===null, JSON.stringify(T(bad)));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
