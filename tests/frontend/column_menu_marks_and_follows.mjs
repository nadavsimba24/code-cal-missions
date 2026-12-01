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
};
const api=new Function('document',grab('closeCellPops')+'\n'+grab('followCellPop')+'\nreturn {closeCellPops,followCellPop};')(document);

// open: marked
pops=[mkPop()]; anchor.classList.add('on'); head.classList.add('th-open');
// a sideways scroll moves the header 150 to the left — the menu goes with it
anchor.rect={top:120,bottom:140,left:350,right:370};
api.followCellPop({target:{}});
ck('the menu follows its column when the board scrolls', pops[0]&&pops[0].style.left==='150px'&&pops[0].style.top==='144px',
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

// the marking is wired where every column menu opens
ck('opening a column menu marks the button and its header',
   /anchor\.classList\.contains\('th-menu'\)[\s\S]{0,120}anchor\.classList\.add\('on'\)[\s\S]{0,120}head\.classList\.add\('th-open'\)/.test(src));
ck('the follow is listened for on every scroll', src.includes("document.addEventListener('scroll',followCellPop,true);"));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
