/* Every tab on a board has an address of its own.

   "לכל תצוגה מכל סוג שהיא צריך שיתקיים נתיב משלה" — the way a monday view
   has /boards/<board>/views/<view>. A saved view and a form already wrote
   #/board/B/view/V; a dashboard tab wrote nothing, so it could not be linked
   to, an item opened from it dropped it from the address, and a refresh or
   Back came back on the main table. The main table's address is the board's.

   Runs the real Router.set against stand-in Views and Dash, and checks that
   each way into and out of a dashboard tab writes the address. Driven by
   tests/test_every_tab_has_its_own_address.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');
function body(startRe){
  const m = startRe.exec(src);
  if(!m) throw new Error('not found: '+startRe);
  let i=src.indexOf('{',m.index+m[0].length-1), d=0;
  for(let j=i;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){d--; if(!d) return src.slice(m.index,j+1);} }
}
let pass=0, fail=0;
const ck=(n,c,x='')=>{c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+x:'')));};

// ── Router.set: the view open is part of every address written ─────────
const setSrc=body(/^  set\(boardId,itemId,viewId,opts\)\{/m).replace(/^  set/,'function set');
const Views={active:null};
const Dash={d:null, onBoard(){ return !!(this.d&&this.d.kind==='board'); }};
const mkRouter=new Function('Views','Dash',
  `const R={written:[], _write(h){ this.written.push(h); }}; R.set=(${setSrc.replace(/^function set/,'function')}).bind(R); return R;`);
const R=mkRouter(Views,Dash);

R.set(83,null,undefined); ck('the main table is the board\'s own address', R.written.pop()==='#/board/83');
Views.active=26; R.set(83,null,undefined);
ck('a saved view writes its own address', R.written.pop()==='#/board/83/view/26');
Views.active=null; Dash.d={kind:'board',view_id:40};
R.set(83,null,undefined);
ck('a dashboard tab writes its own address', R.written.pop()==='#/board/83/view/40');
R.set(83,512,undefined);
ck('an item opened from a dashboard tab keeps the dashboard in the address', R.written.pop()==='#/board/83/view/40/item/512');
R.set(83,null,null);
ck('an explicit null is still the bare board', R.written.pop()==='#/board/83');
Dash.d={kind:'standalone',view_id:40}; R.set(83,null,undefined);
ck('a standalone dashboard is not taken for a board tab', R.written.pop()==='#/board/83');
Dash.d=null;

// ── the ways in and out write it ───────────────────────────────────────
const open=body(/^  async openOnBoard\(dashId, viewId\)\{/m);
ck('opening a dashboard tab writes #/board/B/view/V',
   /Router\.set\(st\.board\.id,[^;]*viewId\)/.test(open));
const apply=body(/^  apply\(v\)\{/m);
ck('leaving a saved view for a dashboard does not write the bare board on the way',
   /this\.leave\(\{render:false,keepAddress:true\}\)/.test(apply));
// Views.leave, told from Dash.leave by the note it opens with
const leave=body(/^  leave\(\)\{(?=\n    \/\* leave\(\{keepAddress)/m);
ck('…and Views.leave honours that', /if\(!\(opts&&opts\.keepAddress\)\) Router\.set\(/.test(leave));
const setView=body(/^function setView\(v\)\{/m);
ck('back to the main table from a dashboard puts the board\'s address back',
   /fromDash && st\.board\) Router\.set\(st\.board\.id,[^;]*null\)/.test(setView));
const deep=body(/^async function openDeepLink\(boardId, itemId, viewId, opts\)\{/m);
ck('Back from a dashboard to the bare board takes the dashboard off the screen',
   /if\(viewId==null && dashOpen\)\{ Dash\.leave\(\);/.test(deep));
ck('Back to a dashboard already open does not reopen it',
   /!\(dashOpen && Dash\.d && Dash\.d\.view_id===viewId\)/.test(deep));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
