/* A timeline reads as a period — start on the LEFT, end on its right — and its
   end can never be set before its start.

   The cell used to isolate each date on its own and let the two flow with the
   Hebrew, which put the start on the right; read as a period that looked
   reversed. And an end typed before the start was "straightened" quietly on
   save, swapping the two dates the person had typed into the two boxes they
   had typed them into. Now the range is one left-to-right run, and the picker
   refuses the backwards date out loud and keeps the one it had.

   Runs the real timelineBar and the real Timeline object out of index.html.
   Driven by tests/test_timeline_runs_forwards.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

function grabBlock(re){
  const m = re.exec(src);
  if(!m) throw new Error('not found: '+re);
  let i=src.indexOf('{',m.index), d=0;
  for(let j=i;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){d--; if(!d) return src.slice(m.index,j+1);} }
}
const bar = grabBlock(/^function timelineBar\(/m);
const tl  = grabBlock(/^const Timeline = \{/m);

const toasts=[], writes=[], paints=[];
const api = new Function('toast','setCell','setHTML','document',
  bar+'\n'+tl+'\nreturn {timelineBar, Timeline};')(
  m=>toasts.push(m),
  async (id,col,v)=>writes.push(v),
  ()=>{},
  {getElementById:()=>null, querySelector:()=>null});
const {timelineBar, Timeline} = api;

let pass=0, fail=0;
const ck=(n,c,x='')=>{ c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+x:''))); };

// ── the cell: one left-to-right run, start first ──
const html = timelineBar({from:'2026-03-01', to:'2026-03-20'});
const run = /<bdi dir="ltr"><bdi dir="ltr">01\.03<\/bdi> – <bdi dir="ltr">20\.03<\/bdi><\/bdi>/;
ck('the range is one left-to-right run with the start first', run.test(html), html);
ck('a one-day range is still a single date',
   ((timelineBar({from:'2026-03-01', to:'2026-03-01'}).split('class="tl-txt"')[1]||'').match(/01\.03/g)||[]).length===1);

// ── the picker: an end before the start is refused ──
Timeline.from='2026-03-10'; Timeline.to='2026-03-20'; Timeline.month=new Date(2026,2,1);
Timeline.typed('to','2026-03-05');
ck('an end before the start is refused', Timeline.to==='2026-03-20', Timeline.to);
ck('and nothing is written', writes.length===0, JSON.stringify(writes));
ck('and it is said', toasts.some(t=>t.includes('מועד הסיום')), JSON.stringify(toasts));

Timeline.typed('from','2026-03-25');
ck('a start after the end is refused too', Timeline.from==='2026-03-10', Timeline.from);
ck('also out loud', toasts.some(t=>t.includes('מועד ההתחלה')), JSON.stringify(toasts));

Timeline.typed('to','2026-03-12');
ck('a forward end is taken', Timeline.to==='2026-03-12');
ck('and written as typed', JSON.stringify(writes.at(-1))==='{"from":"2026-03-10","to":"2026-03-12"}',
   JSON.stringify(writes));

ck('_value never returns a backwards range',
   (Timeline.from='2026-04-10', Timeline.to='2026-04-01', Timeline._value())===undefined);

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
