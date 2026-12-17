/* A board entered from outside opens on the saved view she left it on — and
   with it, the groups she folded there.

   "אפשרות להגדיר ברמת תצוגת טבלה אם קבוצה תהיה במצב מורחב או מצומצם … זה
   לא נשמר אחרי שאני יוצאת מהלוח". The folds were saved (per person, per
   saved view), but every entry landed on the main table, which opens
   expanded by design, so the folds looked lost. The server has kept the
   last view all along (set_last_view / last_view_id); the screen never read
   it back. Views.landOnLast now does, and Views.rememberLast writes it.

   Runs the real Views.landOnLast and Views.rememberLast out of index.html
   against a stand-in Router, api and st. Driven by
   tests/test_a_board_reopens_on_the_view_it_was_left_on.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');
function grabMethod(name){
  const m = new RegExp(`^  ${name}\\(`,'m').exec(src);
  if(!m) throw new Error('not found: '+name);
  let i=src.indexOf('{',m.index), d=0;
  for(let j=i;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){d--; if(!d) return src.slice(m.index+2,j+1);} }
}
let pass=0, fail=0;
const ck=(n,c,x='')=>{c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+x:'')));};

let hash='#/board/83', calls=[], formOpen=false, dashOn=false;
const st={board:{id:83}, view:'table', filters:{q:''}};
const Router={parse(){ const m=hash.match(/board\/(\d+)/), v=hash.match(/\/view\/(\d+)/), i=hash.match(/\/item\/(\d+)/);
  return {boardId:m?+m[1]:null, viewId:v?+v[1]:null, itemId:i?+i[1]:null}; },
  quietly(fn){ calls.push('quietly'); return fn(); }};
const FormEditor={isOpen:()=>formOpen};
const Dash={onBoard:()=>dashOn};
const api=(url,opts)=>{ calls.push(['api',url,JSON.parse(opts.body)]); return Promise.resolve({}); };
const meId=()=>8, withMe=o=>JSON.stringify(o);
const mk=new Function('st','Router','FormEditor','Dash','api','meId','withMe',
  `return {items:[], active:null, last:null, _land:null, applied:[],
    apply(v){ this.applied.push(v.id); this.active=v.id; },
    ${grabMethod('landOnLast')},
    ${grabMethod('landKey')},
    ${grabMethod('rememberLast')} };`);
const fresh=()=>{ calls=[]; return mk(st,Router,FormEditor,Dash,api,meId,withMe); };
const items=[{id:26,kind:'saved'},{id:27,kind:'form'},{id:28,kind:'dash'},{id:29,kind:'saved',blocked:true}];

// ── landing ───────────────────────────────────────────────────────────
let V=fresh(); V.items=items; V.last=26; V._land=83;
V.landOnLast(83);
ck('a board entered from outside opens on the view it was left on', V.applied.join()==='26', V.applied.join());
ck('…through Router.quietly, so Back does not step through the landing', calls.includes('quietly'));
ck('…and the entry mark is spent', V._land===null);

V=fresh(); V.items=items; V.last=26; V._land=null;
V.landOnLast(83);
ck('a reload of the views from inside the board does not move her', V.applied.length===0);

V=fresh(); V.items=items; V.last=null; V._land=83;
V.landOnLast(83);
ck('left on the main table, it opens on the main table', V.applied.length===0 && V._land===null);

for(const [id,why] of [[27,'a form'],[28,'a dashboard'],[29,'a cut she may no longer run'],[99,'a view since deleted']]){
  V=fresh(); V.items=items; V.last=id; V._land=83; V.landOnLast(83);
  ck(`${why} is not landed on`, V.applied.length===0);
}

hash='#/board/83/view/30'; V=fresh(); V.items=items; V.last=26; V._land=83; V.landOnLast(83);
ck('an address naming a view wins over the last one', V.applied.length===0);
hash='#/board/83/item/5'; V=fresh(); V.items=items; V.last=26; V._land=83; V.landOnLast(83);
ck('an address naming an item opens the board as asked', V.applied.length===0);
hash='#/board/83';

formOpen=true; V=fresh(); V.items=items; V.last=26; V._land=83; V.landOnLast(83); formOpen=false;
ck('a form already open is left alone', V.applied.length===0);
dashOn=true; V=fresh(); V.items=items; V.last=26; V._land=83; V.landOnLast(83); dashOn=false;
ck('a dashboard already open is left alone', V.applied.length===0);

V=fresh(); V.items=items; V.last=26; V._land=84; V.landOnLast(83);
ck("another board's entry mark does not land this one", V.applied.length===0 && V._land===84);

// she switched layout or typed a search while the views were on their way
V=fresh(); V.items=items; V.last=26; V._land=83; V._landFrom=V.landKey();
st.view='kanban'; V.landOnLast(83); st.view='table';
ck('a layout switched while the views loaded is not undone by the landing', V.applied.length===0);
V=fresh(); V.items=items; V.last=26; V._land=83; V._landFrom=V.landKey();
st.filters.q='שימוע'; V.landOnLast(83); st.filters.q='';
ck('a search typed while the views loaded is not thrown away', V.applied.length===0);
V=fresh(); V.items=items; V.last=26; V._land=83; V._landFrom=V.landKey();
st.filters.advIds=[1,2]; V.landOnLast(83); delete st.filters.advIds;
ck('a working value the screen sets itself does not block the landing', V.applied.join()==='26');

// ── remembering ───────────────────────────────────────────────────────
V=fresh(); V.last=null;
V.rememberLast(26);
let put=calls.find(c=>Array.isArray(c));
ck('entering a view tells the server', put && put[1].startsWith('/api/boards/83/views/last') && put[2].view_id===26, JSON.stringify(put));
calls=[]; V.rememberLast(26);
ck('…and only when it changes', !calls.some(c=>Array.isArray(c)));
calls=[]; V.rememberLast(null);
put=calls.find(c=>Array.isArray(c));
ck('back on the main table tells the server null', put && put[2].view_id===null, JSON.stringify(put));

// ── wired in ──────────────────────────────────────────────────────────
const apply=grabMethod('apply'), leave=grabMethod('leave');
// Views.load is async; the object's other `load`s are not this one
const load=(()=>{ const i=src.indexOf('  async load(boardId){'); return src.slice(i, src.indexOf('\n  },',i)); })();
ck('Views.apply records the view it opens', /rememberLast\(v\.id\)/.test(apply));
ck('Views.leave records the main table', /rememberLast\(null\)/.test(leave));
ck('Views.load reads last_view_id and lands', /last_view_id/.test(load) && /landOnLast\(boardId\)/.test(load));
const ob=(()=>{ const m=/^async function openBoard\(/m.exec(src); return src.slice(m.index, src.indexOf('\n}\n',m.index)); })();
ck('openBoard marks a real entry', /Views\._land=land\?id:null/.test(ob));
// decided at the entry, not when the views answer: by then paintBoard has
// already rewritten a /view/ or /item/ address to the bare board
ck('…never when the router opens it (a link, a refresh, Back/Forward)', /Router\._applying>0/.test(ob));
ck('…nor when a caller opens it to show one item',
   /Views\._noLand===id/.test(ob) && /function openBoardForItem\(id\)\{[\s\S]{0,80}Views\._noLand=id;[\s\S]{0,30}openBoard\(id\)/.test(src));
for(const [what,re] of [['a notification',/if\(!sameBoard\) await openBoardForItem\(boardId\)/],
                         ['a linked item',/async function gotoLinkedItem[\s\S]{0,80}openBoardForItem\(bid\)/],
                         ["a dashboard's item",/async openItem\(tid,bid\)[\s\S]{0,300}openBoardForItem\(bid\)/]])
  ck(`${what} opens its board without landing`, re.test(src));
ck('deleting the open view tells the server the main table', /this\.active===id\)\{ this\.foldsLeave\(\); this\.active=null; this\.rememberLast\(null\); \}/.test(src));
ck('opening a form from a view tells the server the main table', /Views\.rememberLast\(null\);\n    Views\.active=null; Views\.base=null;/.test(src));

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
