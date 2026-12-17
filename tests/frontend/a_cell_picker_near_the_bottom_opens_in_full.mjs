/* A cell's picker opens where the whole of it can be seen, even on a row at
   the bottom of the screen.

   "בעמודת אנשים, צריך לוודא שמי שרוצה לבחור אנשים יוכל לראות תמיד את
   הרשימה ושלא יחתך חלון הבחירה … גם אם נמצאים ברשומה בתחתית המסך."

   The people, list and files cells opened their popover EMPTY and filled it
   a moment later. The placement measured the empty box, a 16px box always
   fits below a cell, and the 260px of names that arrived next hung off the
   bottom edge. placeCellPop now measures the popover with its contents in
   it, and those three openers call it once they are filled.

   Runs the real placeCellPop out of index.html against a stand-in popover
   whose height the test sets, and checks the openers call it after they
   fill the popover. Driven by
   tests/test_a_cell_picker_near_the_bottom_opens_in_full.py. */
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

const window={innerHeight:800, innerWidth:1200};
const placeCellPop=new Function('window',grab('placeCellPop')+'\nreturn placeCellPop;')(window);

/* A popover with a natural height. maxHeight caps what offsetHeight reports,
   the way the browser would, so a cleared cap reads the full height again. */
function mkPop(anchorRect,natural,above){
  const pop={_anchor:{getBoundingClientRect:()=>anchorRect},_above:!!above,offsetWidth:220,natural,style:{maxHeight:''}};
  Object.defineProperty(pop,'offsetHeight',{get(){
    const cap=parseFloat(pop.style.maxHeight); return isNaN(cap)?pop.natural:Math.min(pop.natural,cap);
  }});
  return pop;
}
const shown=p=>{ const top=parseFloat(p.style.top), h=p.offsetHeight; return {top,bottom:top+h,h}; };

// A row in the bottom fifth of the screen. Opened empty, the popover was
// placed below the cell; once filled with 260px of names it must move up.
const bottomRow={top:700,bottom:736,left:500,right:640,width:140,height:36};
let p=mkPop(bottomRow,16);
placeCellPop(p);
ck('measured empty, it sits below the cell', parseFloat(p.style.top)===740, p.style.top);
p.natural=260;                       // the names arrive
placeCellPop(p);
let s=shown(p);
ck('measured full, the picker on a bottom row opens upward', s.bottom<=bottomRow.top, JSON.stringify(s));
ck('…and the whole list is on the screen', s.top>=8 && s.bottom<=window.innerHeight-8 && s.h===260, JSON.stringify(s));

// A row near the top: the list opens below and keeps its full height.
const topRow={top:150,bottom:186,left:500,right:640,width:140,height:36};
p=mkPop(topRow,260); placeCellPop(p); s=shown(p);
ck('a picker on a top row opens below, in full', s.top===190 && s.h===260, JSON.stringify(s));

// A list taller than either side: it stays inside the screen and scrolls.
const midRow={top:380,bottom:416,left:500,right:640,width:140,height:36};
p=mkPop(midRow,900); placeCellPop(p); s=shown(p);
ck('a list taller than the room scrolls inside the screen', s.top>=8 && s.bottom<=window.innerHeight-8 && p.style.maxHeight!=='', JSON.stringify(s));

// A cap an earlier placement set does not stick once there is room again.
p=mkPop(topRow,260); p.style.maxHeight='40px'; placeCellPop(p);
ck('an old height cap is cleared before measuring', shown(p).h===260, p.style.maxHeight);

// The openers that fill the popover after opening it place it again.
for(const opener of ['peopleCellMenu','dropdownCellMenu','openFilesList']){
  const body=grab(opener);
  const fill=body.search(/build(People|Dropdown|Files)Pop\(/), place=body.indexOf('placeCellPop(pop)');
  ck(`${opener} places the popover after filling it`, fill>=0 && place>fill);
}
// …and openCellPop itself places through the same function
ck('openCellPop places through placeCellPop', /placeCellPop\(pop\)/.test(grab('openCellPop')));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
