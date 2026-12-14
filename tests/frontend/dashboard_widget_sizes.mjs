/* כל ווידג׳ט בדשבורד בגודל משלו, ושינוי הגודל שלו לא נוגע באחרים.

   "לאפשר שינוי גודל של ווידג׳ט ללא השפעה על אחרים", with monday's dashboard
   as the picture. The grid was four columns with every card of a row
   stretched to the height of the tallest, so a taller chart made its
   neighbours taller too, and the only size a widget had was a quarter of
   the width. Now: twelve columns, rows of 40px, and each widget its own
   width and height, dragged from its corner or set from the keyboard.

   Pinned here, headless, on the real Dash:
     · a dashboard saved with the old `span` keeps its widths (span N = 3N);
     · an unsized widget gets its old width and a height that fits its kind;
     · sizes are clamped to the grid;
     · the card carries its own --w/--h and nothing of anyone else's;
     · in Hebrew the arrow toward the handle (left) widens, the other narrows;
     · the description is the title's tooltip, not a second visible line;
     · the stylesheet no longer stretches a row to one height.

   Driven by tests/test_dashboard_widget_sizes.py. */
import fs from 'fs'; import path from 'path'; import {fileURLToPath} from 'url';
const ROOT=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..','..');
const src=fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');
const from=src.indexOf('const Dash = {'), to=src.indexOf('/* ============ CEO City Dashboard ============ */');
const esc=s=>(s==null?'':String(s)).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const stub=()=>{};
let saved=null, styled={};
const card={style:{setProperty:(k,v)=>{styled[k]=v;}},classList:{add:stub,remove:stub},querySelectorAll:()=>[]};
const handlers={};
const doc={getElementById:()=>null,querySelector:()=>null,createElement:()=>({}),body:{appendChild:stub},
           addEventListener:(k,fn)=>{handlers[k]=fn;},removeEventListener:(k)=>{delete handlers[k];}};
const f=new Function('esc','api','st','renderView','showModal','closeModals','toast','setHTML','window','document','openBoard','Chat','sessionStorage','getComputedStyle','setTimeout','clearTimeout',
  src.slice(from,to)+'\nreturn {Dash};');
const sent=[];
const {Dash}=f(esc,async(url,o)=>{saved=JSON.parse(o.body); sent.push(saved.config_version);
  await new Promise(r=>setImmediate(r));
  return {...Dash.d,layout:saved.layout,config_version:saved.config_version+1};},
  {view:'dash',boards:[]},stub,stub,stub,stub,stub,{innerWidth:1400},doc,stub,{},{setItem:stub,getItem:()=>null},
  ()=>({direction:'rtl'}),fn=>{fn();return 1;},stub);
let pass=0,fail=0; const ck=(n,c,x='')=>{c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+x:'')));};

Dash.d={id:9,config_version:3,can_edit:true,kind:'standalone',
  layout:{'1':{span:2},'2':{w:7,h:9},'4':{w:40,h:1}},
  widgets:[{id:1,type:'numbers',title:'א'},{id:2,type:'chart',title:'ב'},
           {id:3,type:'chart',title:'ג',description:'הסבר ארוך'},{id:4,type:'list',title:'ד'}]};
const W=id=>Dash.d.widgets.find(w=>w.id===id);

ck('an old span keeps its width (span 2 = 12 of 24 columns)', Dash.size(W(1)).w===12, JSON.stringify(Dash.size(W(1))));
ck('a size saved on the first, 12-column grid keeps its pixels (7x9 → 14x15)',
   JSON.stringify(Dash.size(W(2)))==='{"w":14,"h":15}', JSON.stringify(Dash.size(W(2))));
ck('an unsized widget gets its old width', Dash.size(W(3)).w===6);
ck('…and a height that fits a chart', Dash.size(W(3)).h===10);
ck('sizes are clamped to the grid', JSON.stringify(Dash.size(W(4)))==='{"w":24,"h":4}', JSON.stringify(Dash.size(W(4))));
Dash.d.layout['5']={w:10,h:7,g:24}; Dash.d.widgets.push({id:5,type:'numbers',title:'ה'});
ck('a size saved on this grid is used as it is', JSON.stringify(Dash.size(W(5)))==='{"w":10,"h":7}');

const c3=Dash.card(W(3));
ck('the card carries its own width and height', c3.includes('--w:6;--h:10'));
ck('every edge can be dragged, not only the corner',
   ['s','e','t','b'].every(k=>c3.includes(`class="dash-re e-${k}`)&&c3.includes(`Dash.rsStart(event,3,'${k}')`)));
ck('the description is the title tooltip, not a visible line',
   c3.includes('title="הסבר ארוך"') && !c3.includes('dash-w-d'));
ck('an editor gets a corner handle that the keyboard can reach',
   c3.includes('class="dash-rs') && c3.includes('Dash.rsKey(event,3)'));

// the keyboard, in Hebrew: left is toward the handle
const key=k=>Dash.rsKey({key:k,preventDefault:stub,currentTarget:{closest:()=>card}},3);
styled={}; key('ArrowLeft'); await Dash._saveQ;
ck('ArrowLeft widens in Hebrew', styled['--w']===7, JSON.stringify(styled));
ck('…and was saved, onto this widget alone',
   saved && JSON.stringify(saved.layout['3'])==='{"w":7,"h":10,"g":24}' && JSON.stringify(saved.layout['2'])==='{"w":7,"h":9}',
   JSON.stringify(saved));
key('ArrowRight'); await Dash._saveQ; ck('ArrowRight narrows', styled['--w']===6);
key('ArrowDown');  await Dash._saveQ; ck('ArrowDown makes it taller', styled['--h']===11);
ck('the save carries the config version it was based on', saved.config_version>=3);
ck('the old span is not written back beside a new width',
   !('span' in (saved.layout['3']||{})));

// two sizes saved back to back go one after the other, each on the version
// the one before it left — not both on the same one, which the server
// answers 409 as if somebody else had changed the dashboard
sent.length=0;
const v0=Dash.d.config_version;
Dash.saveSize(1,{w:5,h:4}); Dash.saveSize(2,{w:8,h:9}); await Dash._saveQ;
ck('back-to-back saves carry successive versions', JSON.stringify(sent)===JSON.stringify([v0,v0+1]), JSON.stringify(sent));
ck('…and the second keeps the first', JSON.stringify(Dash.d.layout['1'])==='{"w":5,"h":4,"g":24}', JSON.stringify(Dash.d.layout['1']));
// a save left over from another dashboard writes nothing here
sent.length=0; Dash.saveSize(1,{w:9,h:9},12345); await Dash._saveQ;
ck('a save for a dashboard no longer open is dropped', sent.length===0);
// a size being dragged is the size, even if the card is repainted meanwhile
Dash._rsLive={2:{w:11,h:10}};
ck('a repaint mid-drag keeps the dragged size', Dash.card(W(2)).includes('--w:11;--h:10'));
Dash._rsLive={};

// dragging an edge, in Hebrew: one grid column is 40px + a 12px gap and one
// row 20px + 12px; pulling any side outward grows the widget on that axis only
const COLW=40, GAP=12;
doc.getElementById=()=>({clientWidth:24*COLW+23*GAP});
function drag(edge,dx,dy){
  saved=null; styled={};
  Dash.rsStart({button:0,clientX:500,clientY:300,preventDefault:stub,stopPropagation:stub,
    currentTarget:{closest:()=>card,classList:{add:stub}}},5,edge);
  handlers.pointermove({clientX:500+dx,clientY:300+dy});
  handlers.pointerup();
  return Dash._saveQ.then(()=>Dash.size(W(5)));
}
Dash.d.layout['5']={w:10,h:7,g:24};
let z=await drag('e',-2*(COLW+GAP),0);
ck('the end edge (left in Hebrew) pulled left two columns widens by two', z.w===12&&z.h===7, JSON.stringify(z));
z=await drag('s',2*(COLW+GAP),0);
ck('the start edge (right) pulled right widens too', z.w===14&&z.h===7, JSON.stringify(z));
z=await drag('b',0,3*(20+GAP));
ck('the bottom edge pulled down three rows heightens by three, width untouched', z.w===14&&z.h===10, JSON.stringify(z));
z=await drag('t',0,2*(20+GAP));
ck('the top edge pulled down shrinks', z.h===8, JSON.stringify(z));
z=await drag('e',-5*(COLW+GAP),9*(20+GAP));
ck('a side moves one dimension only, whichever way the pointer drifts', z.w===19&&z.h===8, JSON.stringify(z));
ck('…and nothing is left listening once let go', !handlers.pointermove&&!handlers.pointerup);
doc.getElementById=()=>null;

// the stylesheet
const ph=src.slice(src.indexOf('@media (max-width:820px){'));
ck('on a phone the one-column rule outweighs the desktop grid that comes later',
   ph.includes('#dash-grid.dash-grid{grid-template-columns:1fr;grid-auto-rows:auto')
   && ph.includes('.dash-grid .dash-w{grid-column:auto;grid-row:auto'));
ck('the handle can be dragged on a touch screen', /\.dash-rs\{[^}]*touch-action:none/.test(src));
ck('twenty-four columns and fixed-height rows',
   /\.dash-grid\{display:grid;grid-template-columns:repeat\(24,minmax\(0,1fr\)\);grid-auto-rows:20px/.test(src));
ck('a card spans its own rows and columns',
   src.includes('grid-column:span var(--w,6);grid-row:span var(--h,8)'));
ck('the edge strips can be dragged on a touch screen', /\.dash-re\{[^}]*touch-action:none/.test(src));
ck('a row is no longer stretched to one height',
   !/\.dash-grid\{[^}]*align-items:stretch/.test(src));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
