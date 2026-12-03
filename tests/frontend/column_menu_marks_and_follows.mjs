/* A column's menu marks the column it is about, and it does not hang over the
   board once the board scrolls.

   "בפתיחת תפריט עמודה צריך להיות סימון של 'תפריט פתוח' שנדע על איזו עמודה
   אנחנו עובדים — וגם התפריט לא אמור לצוף על כל המסך תוך גלילה."

   Runs the real followCellPop and closeCellPops out of index.html against
   stand-in elements: an anchor whose position the test moves, a #view box,
   and a popover. Driven by tests/test_column_menu_marks_and_follows.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');
function grab(name){
  const m = new RegExp(`^function ${name}\\(`,'m').exec(src);
  if(!m) throw new Error('not found: '+name);
  let i=src.indexOf('{',m.index), d=0;
  for(let j=i;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){d--; if(!d) return src.slice(m.index,j+1);} }
}
let pass=0, fail=0;
const ck=(n,c,x='')=>{c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+x:'')));};

const cls=()=>{const s=new Set(); return {add:c=>s.add(c),remove:c=>s.delete(c),contains:c=>s.has(c),_s:s};};
const view={getBoundingClientRect:()=>({top:100,bottom:700,left:0,right:1000})};
const head={classList:cls()};
const anchor={isConnected:true, rect:{top:120,bottom:140,left:500,right:520},
  getBoundingClientRect(){return this.rect;}, closest:s=>s==='#view'?view:head, classList:cls()};
let pops=[];
const mkPop=()=>({_anchor:anchor,_dx:-200,_dy:24,style:{},removed:false,
  contains:()=>false, remove(){this.removed=true; pops=pops.filter(p=>p!==this);}});
const document={
  querySelector:q=>q==='.cell-pop.cell-pop-fixed'?(pops[0]||null):null,
  querySelectorAll:q=>q==='.cell-pop'?pops.slice()
    :q==='.th-open'?(head.classList.contains('th-open')?[head]:[])
    :q==='.th-menu.on'?(anchor.classList.contains('on')?[anchor]:[])
    :q==='.brole-btn[aria-expanded="true"]'?[]:[],
  documentElement:view,
  getElementById:id=>id==='view'?viewEl:null,
};
// #view's scroll offsets, for the column-menu-closes-on-scroll rule
const viewEl={scrollTop:0,scrollLeft:0};
const api=new Function('document',grab('closeCellPops')+'\n'+grab('followCellPop')+'\nreturn {closeCellPops,followCellPop};')(document);

// A cell popover (a status picker, a date) — not a column's menu — follows
// its anchor while the board scrolls. A column's menu does not: see below.
// open: marked
pops=[mkPop()]; anchor.classList.add('on'); head.classList.add('th-open');
// a sideways scroll moves the header 150 to the left — the menu goes with it
anchor.rect={top:120,bottom:140,left:350,right:370};
api.followCellPop({target:{}});
ck('a cell popover follows its anchor when the board scrolls', pops[0]&&pops[0].style.left==='150px'&&pops[0].style.top==='144px',
   JSON.stringify(pops[0]&&pops[0].style));
// a scroll inside the menu itself moves nothing
const p0=pops[0]; p0.contains=()=>true; p0.style.left='x';
api.followCellPop({target:{nodeType:1}});
ck('a scroll inside the menu leaves it alone', p0.style.left==='x');
p0.contains=()=>false;
// the column scrolls off the board — the menu closes, and the mark goes with it
anchor.rect={top:120,bottom:140,left:-300,right:-280};
api.followCellPop({target:{}});
ck('the menu closes once its column has left the screen', p0.removed && pops.length===0);
ck('…and the column is no longer marked', !head.classList.contains('th-open') && !anchor.classList.contains('on'));

// a menu whose column was redrawn away closes too
anchor.rect={top:120,bottom:140,left:500,right:520}; pops=[mkPop()]; anchor.isConnected=false;
api.followCellPop({target:{}});
ck('a menu whose column was redrawn away closes', pops.length===0);

// ── a COLUMN's menu closes when the board scrolls ──────────────────────
// "התפריט לא אמור לצוף על כל המסך תוך גלילה": the header is sticky, so
// scrolling down never moved the anchor and a following menu stood over the
// middle of the screen while the rows ran under it.
anchor.isConnected=true; anchor.rect={top:120,bottom:140,left:500,right:520};
const mkColPop=()=>Object.assign(mkPop(),{_colKey:'text',_colGid:'7',_scroll:{top:300,left:0}});
viewEl.scrollTop=300; viewEl.scrollLeft=0;
pops=[mkColPop()]; anchor.classList.add('on'); head.classList.add('th-open');
viewEl.scrollTop=302;
api.followCellPop({target:{}});
ck('a few pixels of jitter do not close a column menu', pops.length===1);
viewEl.scrollTop=360;
api.followCellPop({target:{}});
ck('scrolling the board down closes a column menu, though its sticky header never moved',
   pops.length===0 && !head.classList.contains('th-open') && !anchor.classList.contains('on'));
viewEl.scrollTop=300; pops=[mkColPop()];
viewEl.scrollLeft=-120;
api.followCellPop({target:{}});
ck('scrolling the board sideways closes a column menu too', pops.length===0);
viewEl.scrollLeft=0;
pops=[mkColPop()]; const pc=pops[0]; pc.contains=()=>true; viewEl.scrollTop=500;
api.followCellPop({target:{nodeType:1}});
ck('a scroll inside the column menu itself keeps it open', pops.length===1);
pops=[]; viewEl.scrollTop=300;

// ── the mark survives a redraw under the open menu ──────────────────────
// A page of rows arriving on a big board is a render, and a render replaces
// every header cell — the mark used to go with the old one.
{
  const mkTh=(key,gid)=>{
    const th={dataset:{colkey:key},classList:cls()};
    const btn={classList:cls(),isConnected:true};
    btn.classList.add('th-menu');
    th.querySelector=q=>q==='.th-menu'?btn:null;
    th.closest=q=>q==='.group'?{querySelector:()=>({dataset:{gid}})}:null;
    th._btn=btn; return th;
  };
  const a1=mkTh('text','6'), a2=mkTh('status','7'), a3=mkTh('text','7');
  const root={querySelectorAll:q=>q==='th[data-colkey]'?[a1,a2,a3]:[]};
  const doc2={querySelector:q=>q==='.cell-pop.cell-pop-fixed'?pop2:null};
  const pop2={_colKey:'text',_colGid:'7',_anchor:{isConnected:false}};
  const re=new Function('document',grab('remarkOpenColumn')+'\nreturn remarkOpenColumn;')(doc2);
  re(root);
  ck('after a redraw the same column of the same group is marked again',
     a3.classList.contains('th-open') && a3._btn.classList.contains('on'));
  ck('…and not the same column in another group, nor another column',
     !a1.classList.contains('th-open') && !a2.classList.contains('th-open'));
  ck('…and the menu now follows the new header', pop2._anchor===a3._btn);
  const before=pop2._anchor; a1.classList.remove('th-open');
  re(root);
  ck('a menu whose header is still on the board is left alone', pop2._anchor===before && !a1.classList.contains('th-open'));
}
ck('every render puts the mark back', /function wireTable\(el\)\{[\s\S]{0,400}remarkOpenColumn\(el\)/.test(src));

// the marking is wired where every column menu opens
ck('opening a column menu marks the button and its header',
   /anchor\.classList\.contains\('th-menu'\)[\s\S]{0,120}anchor\.classList\.add\('on'\)[\s\S]{0,120}head\.classList\.add\('th-open'\)/.test(src));
ck('the follow is listened for on every scroll', src.includes("document.addEventListener('scroll',followCellPop,true);"));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
