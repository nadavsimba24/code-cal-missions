/* The item's panel closes when you leave the board or the workspace it
   belongs to.

   The conversation, the files and the log are three tabs of one panel, opened
   from one item. Switching board left it open: the panel of an item that is
   no longer anywhere on screen, floating over a board it has nothing to do
   with. paintBoard then rewrote the URL to #/board/<the new one>, so the
   address said one thing and the panel showed another — and a reload closed
   it without being asked to, which is the app disagreeing with itself.

   Two rules, and the second is what keeps the first from being destructive:
   it closes where the board CHANGES, and nowhere else. Reopening the same
   board — a revalidation, a deep link landing where you already are — must
   leave an open conversation exactly as it was, with whatever is typed in it.

   Driven by tests/test_item_panel_closes.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT,'frontend','index.html'),'utf8');

function grab(name){
  const m=new RegExp(`^(?:async )?function ${name}\\(`,'m').exec(src);
  if(!m) throw new Error('not found: '+name);
  let i=src.indexOf('{',m.index), d=0;
  for(let j=i;j<src.length;j++){ if(src[j]==='{')d++; else if(src[j]==='}'){d--; if(!d) return src.slice(m.index,j+1);} }
  throw new Error('unbalanced: '+name);
}
/* `from` scopes the search. Several objects declare a `close` — the form
   editor's, the AI panel's, the chat's — and this harness is about the chat. */
function grabMethod(header, from){
  const i=src.indexOf(header, from||0);
  if(i<0) throw new Error('not found: '+header);
  let d=0, j=src.indexOf('{', i);
  for(let k=j;k<src.length;k++){ if(src[k]==='{')d++; else if(src[k]==='}'){ d--; if(!d) return src.slice(i,k+1); } }
  throw new Error('unbalanced: '+header);
}

let pass=0, fail=0;
const ck=(n,c,x='')=>{ c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+String(x).slice(0,200):''))); };

/* A Chat stub that records what the real code asks of it — including HOW it
   is asked to close. Since browser Back returns to the previous screen, a
   close comes in two kinds: the default one, which takes the item out of the
   address, and {keepAddress:true}, used when another screen (a board, a
   dashboard) is about to be pushed right after it. Which kind a caller asks
   for is now part of the rule. */
function world({board=null, openItem=null}={}){
  const w = {closes:0, drafts:0, opts:[], cached:[], painted:[], env:null};
  const st = {board: board && {id:board, tasks:[]}, boards:[{id:1,environment_id:1},{id:2,environment_id:2}],
              env:null, openSubs:new Set(), selected:new Set(), collapsedGroups:new Set(),
              filters:{}, view:'table'};
  const Chat = {taskId:openItem, close(opts){ w.closes++; w.drafts++; w.opts.push(opts); this.taskId=null; }};
  const made = new Function('Chat','st','localStorage','Env','renderSidebar','closeItemPanelRef',
    grab('closeItemPanel') + '; return {closeItemPanel};')(
      Chat, st, {setItem(){},getItem:()=>null,removeItem(){}},
      {items:[],render(){}}, ()=>{}, null);
  return {w, st, Chat, closeItemPanel: made.closeItemPanel};
}
const keeps = o => !!(o && o.keepAddress);

// ── the helper itself ──────────────────────────────────────────────────────
{
  const t = world({openItem:7});
  t.closeItemPanel();
  ck('an open item panel is closed', t.w.closes===1);
  ck('...by the default close, which takes the item out of the address',
     !keeps(t.w.opts[0]), JSON.stringify(t.w.opts[0]));
}
{
  const t = world({openItem:null});
  t.closeItemPanel();
  ck('...and nothing happens when none is open', t.w.closes===0);
}
{
  const t = world({openItem:7});
  t.closeItemPanel(true);
  ck('leaving for another screen closes it without touching the address',
     t.w.closes===1 && keeps(t.w.opts[0]), JSON.stringify(t.w.opts));
}
{
  const t = world({openItem:null});
  t.closeItemPanel(true);
  ck('...and leaving with nothing open does nothing either', t.w.closes===0);
}

// ── where openBoard calls it, and where it must not ────────────────────────
{
  const body = grab('openBoard');
  ck('openBoard closes the panel', /closeItemPanel\(true\)/.test(body), body.slice(0,300));
  ck('...only when the board actually changes — reopening the same board must '
     +'leave an open conversation and its draft alone',
     /st\.board && st\.board\.id!==id\)\{? ?closeItemPanel\(true\)/.test(body),
     (body.match(/.*closeItemPanel.*/)||[''])[0]);
  // a second, unconditional call anywhere in openBoard would undo the rule
  // above; and a bare closeItemPanel() would write the bare board into the
  // address just before the new board is pushed — two entries for one board
  ck('...and nowhere else in openBoard, in neither kind',
     (body.match(/closeItemPanel\(/g)||[]).length===1,
     (body.match(/.*closeItemPanel.*/g)||[]).join(' | '));
  // the CALL, not the mention of it in the comment above — matching prose is
  // how an assertion ends up checking the explanation instead of the code
  ck('...and before the new board is painted over the old one',
     body.indexOf('closeItemPanel(true)') < body.indexOf('paintBoard(id)'), 'order');
}

// ── a standalone dashboard leaves the board too ────────────────────────────
{
  const open = grabMethod('  async open(id){', src.indexOf('const Dash'));
  ck('opening a dashboard closes the panel without touching the address',
     /closeItemPanel\(true\)/.test(open), open.slice(0,300));
  const apply = grabMethod('  async apply(){', src.indexOf('const Router'));
  ck('...and so does Back onto a dashboard, before the dashboard opens',
     /closeItemPanel\(true\); *await Dash\.open\(/.test(apply),
     (apply.match(/.*closeItemPanel.*/)||[''])[0]);
}

// ── and where Env.select calls it ──────────────────────────────────────────
{
  const sel = grabMethod('  select(id){');
  ck('switching workspace closes it too', /closeItemPanel\(\)/.test(sel), sel);
  ck('...by the default kind — the board stays on screen, so the address must '
     +'stop naming the item', !/closeItemPanel\(true\)/.test(sel), sel);
  ck('...and still remembers the workspace it moved to',
     /rememberEnv\(\)/.test(sel), sel);
}

// ── the real Env.select, run ───────────────────────────────────────────────
{
  const w = {closes:0, args:[], remembered:[]};
  const st = {env:null, board:{id:1}};
  // an object METHOD: it has to be put back inside a literal to be callable
  const select = new Function('st','rememberEnv','closeItemPanel','renderSidebar',
    'return {' + grabMethod('  select(id){') + '}.select;')(
      st, ()=>w.remembered.push(st.env&&st.env.id),
      (...a)=>{ w.closes++; w.args.push(a); }, ()=>{});
  const Env = {items:[{id:1,name:'ראשית'},{id:2,name:'בינוי'}], _set(){}};
  select.call(Env, 2);
  ck('running the page own select closes the panel once',
     w.closes===1, 'closes='+w.closes);
  ck('...and not as a leaving close (no keepAddress)',
     w.args.length===1 && !w.args[0][0], JSON.stringify(w.args));
  ck('...having switched the workspace', st.env && st.env.id===2, JSON.stringify(st.env));
  ck('...and written it down', w.remembered.join()==='2', w.remembered.join());
}

// ── the panel's close is the one that saves the draft ──────────────────────
const CLOSE = grabMethod('  close(opts){', src.indexOf('const Chat'));
{
  ck('the chat close is the one found (not another object)',
     /saveDraft\(\)/.test(CLOSE) && /chat-panel/.test(CLOSE), CLOSE.slice(0,200));
  ck('closing saves whatever was typed before clearing the item',
     CLOSE.indexOf('saveDraft()') < CLOSE.indexOf('this.taskId=null'), CLOSE);
}

/* Run the real Chat.close against stubs. It is a method: put back inside a
   literal, with the few siblings it calls stubbed on the same object.

   The Router stub carries a `boot` token, and a marked entry carries the
   same token as `load`, because that is the rule Chat.close applies: an
   entry is its own to step back from only when it was marked by THIS page
   load. A stub without `boot` and a marker without `load` would count as
   marked by undefined===undefined, and the cases below would pass whether
   or not the token were checked at all. */
const BOOT='this-load';
function runClose({opts, boardId=5, taskId=7, histState=null}={}){
  const w = {sets:[], backs:0, draftSeenWith:undefined, drafts:0};
  const el = ()=>({classList:{remove(){}, add(){}}});
  const document = {getElementById:el, querySelectorAll:()=>[]};
  const history = {state:histState, back(){ w.backs++; }};
  const Router = {boot:BOOT, set(...a){ w.sets.push(a); }};
  const st = {board:{id:boardId}};
  const close = new Function('document','history','Router','st',
    'return {' + CLOSE + '}.close;')(document, history, Router, st);
  const chat = {taskId, _reveal:null,
    closeTitleEdit(){}, markOpenRow(){},
    saveDraft(){ w.drafts++; w.draftSeenWith=this.taskId; }};
  close.call(chat, opts);
  return {w, chat};
}
{
  const {w, chat} = runClose({opts:undefined});
  ck('run: the draft is saved while the item is still known',
     w.drafts===1 && w.draftSeenWith===7, 'drafts='+w.drafts+' seen='+w.draftSeenWith);
  ck('run: ...and the item is cleared afterwards', chat.taskId===null, chat.taskId);
  ck('run: the default close takes the item out of the URL, so the address '
     +'matches the screen',
     w.sets.length===1 && w.sets[0][0]===5 && w.sets[0][1]===null,
     JSON.stringify(w.sets));
  ck('run: ...replacing the entry rather than pushing one (a programmatic close '
     +'is not a new screen)',
     w.sets.length===1 && w.sets[0][3] && w.sets[0][3].replace===true,
     JSON.stringify(w.sets));
  ck('run: ...and never steps back in history', w.backs===0, 'backs='+w.backs);
}
{
  const {w, chat} = runClose({opts:{keepAddress:true}});
  ck('run: a keepAddress close writes nothing to the address',
     w.sets.length===0 && w.backs===0, JSON.stringify(w.sets)+' backs='+w.backs);
  ck('run: ...but still saves the draft and clears the item',
     w.drafts===1 && w.draftSeenWith===7 && chat.taskId===null,
     'drafts='+w.drafts+' taskId='+chat.taskId);
}
{
  // even if the current entry is the item's own: only a close BY HAND steps back
  const {w} = runClose({opts:{keepAddress:true}, histState:{ccItem:7, load:BOOT}});
  ck('run: a keepAddress close never steps back, even on the item own entry',
     w.backs===0 && w.sets.length===0, JSON.stringify(w.sets)+' backs='+w.backs);
}
{
  const {w} = runClose({opts:{byHand:true}, histState:{ccItem:7, load:BOOT}});
  ck('run: closed by hand on the item own entry, it goes Back instead of writing',
     w.backs===1 && w.sets.length===0, JSON.stringify(w.sets)+' backs='+w.backs);
}
{
  const {w} = runClose({opts:{byHand:true}, histState:{ccItem:99, load:BOOT}});
  ck('run: closed by hand on another entry, it pushes the bare board',
     w.backs===0 && w.sets.length===1 && w.sets[0][1]===null
       && w.sets[0][3] && w.sets[0][3].replace===false,
     JSON.stringify(w.sets)+' backs='+w.backs);
}
{
  const {w} = runClose({opts:undefined, histState:{ccItem:7, load:BOOT}});
  ck('run: a programmatic close never steps back, even on the item own entry',
     w.backs===0 && w.sets.length===1, JSON.stringify(w.sets)+' backs='+w.backs);
}

{
  // the item's own entry, marked by an earlier page load: history.state
  // survives a reload, the entry under it belongs to the previous document
  const {w} = runClose({opts:{byHand:true}, histState:{ccItem:7, load:'an-earlier-load'}});
  ck('run: closed by hand on an entry marked by an earlier page load, it pushes '
     +'the bare board instead of stepping back',
     w.backs===0 && w.sets.length===1 && w.sets[0][1]===null
       && w.sets[0][3] && w.sets[0][3].replace===false,
     JSON.stringify(w.sets)+' backs='+w.backs);
}
{
  // a marker with no token at all is not this load's either
  const {w} = runClose({opts:{byHand:true}, histState:{ccItem:7}});
  ck('run: ...and so it does on a marker that carries no load token',
     w.backs===0 && w.sets.length===1, JSON.stringify(w.sets)+' backs='+w.backs);
}

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail?1:0);
