/* The dashboard reads like the boards people come from: every bar carries
   its number, a stacked bar its total above and each segment's count inside,
   names that do not fit under a bar are tilted rather than cut to a letter,
   and a pie's legend says each slice's share.

   Drawn headless out of index.html, the same way dashboard_charts.mjs does.
   Driven by tests/test_dashboard_looks.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

const esc = s=>(s==null?'':String(s)).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const from = src.indexOf('const Charts = {');
const to = src.indexOf('/* ---- עורך הווידג׳ט (DASH-11) ----');
const Dash = {fmt:m=>m.result==null?'—':String(m.result)};
const {Charts} = new Function('esc','Dash', src.slice(from,to)+'\nreturn {Charts};')(esc,Dash);

let pass=0, fail=0;
const ck=(n,c,x='')=>{c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+x:'')));};
const chart=(type,cats,series,extra={})=>({
  widget_id:7, type, legend:true, value_labels:true,
  categories:cats.map((l,i)=>({key:'c'+i,label:l,color:'#0073ea'})),
  series:series.map((s,i)=>({key:'m'+(i?'::s'+i:''),label:s.label,metric:'m',
                             color:['#0073ea','#00c875'][i]||'#fdab3d',
                             points:s.points,precision:0})),
  ...extra});
const vals=(svg,cls)=>[...svg.matchAll(new RegExp('class="'+cls+'"[^>]*>([^<]*)<','g'))].map(m=>m[1].trim());

// ── every bar its number ──
const vb=Charts.draw(chart('vbar',['א','ב'],[{label:'ספירה',points:[61,4]}]));
ck('each bar carries its value', JSON.stringify(vals(vb,'ch-val'))==='["61","4"]', JSON.stringify(vals(vb,'ch-val')));
const off=Charts.draw(chart('vbar',['א'],[{label:'x',points:[3]}],{value_labels:false}));
ck('…unless the widget turned them off', vals(off,'ch-val').length===0);

// ── a stack: the total above, the segments inside ──
const st=Charts.draw(chart('stacked',['א','ב'],[{label:'נחתמה',points:[16,1]},{label:'בוטלה',points:[2,0]}]));
ck('a stacked bar carries its total', vals(st,'ch-val').includes('18') && vals(st,'ch-val').includes('1'),
   JSON.stringify(vals(st,'ch-val')));
ck('a tall segment carries its own count', vals(st,'ch-seg').includes('16'), JSON.stringify(vals(st,'ch-seg')));
ck('a segment too thin for a number has none', !vals(st,'ch-seg').includes('1'), JSON.stringify(vals(st,'ch-seg')));

// ── long names tilt, short ones do not ──
const many=['פרויקטים בתכנון','פרויקט ייזום חדש','פרויקט בביצוע','התחלת עבודות','בהכנה','מושהה','סגור','בוטל'];
const tl=Charts.draw(chart('vbar',many,[{label:'x',points:many.map((_,i)=>i+1)}]));
ck('crowded names are tilted', /class="ch-cat" text-anchor="end"\s*transform="rotate\(-40/.test(tl));
ck('…and keep more of themselves than a slot would allow',
   tl.includes('פרויקטים בתכנון') || tl.includes('פרויקטים בתכנ'));
const roomy=Charts.draw(chart('vbar',['א','ב'],[{label:'x',points:[1,2]}]));
ck('names that fit stay level', !roomy.includes('rotate('));
const p=Charts.plot(40,Math.round(Charts.TILT_ROOM*Math.sin(Charts.TILT*Math.PI/180))+16);
ck('a tilted chart keeps its plot inside the box', p.y0+p.h<Charts.H && p.h>60, JSON.stringify(p));

// ── a pie's legend says each share ──
const pie=chart('donut',['ליז','שלומי','רמית'],[{label:'x',points:[2,1,1]}]);
const lg=Charts.legend(pie,{pct:true});
ck('the legend beside a pie carries each share',
   lg.includes('50.0%') && (lg.match(/25\.0%/g)||[]).length===2, lg);
ck('the ordinary legend does not', !Charts.legend(pie).includes('%'));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
