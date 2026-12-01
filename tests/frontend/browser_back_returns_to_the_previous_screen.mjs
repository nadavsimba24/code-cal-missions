/* The browser's Back button returns to the previous screen inside the app.

   The router wrote every address with history.replaceState. That kept the
   address bar shareable, but it meant that moving from board to board, opening
   a record, or opening a dashboard never added a step to the browser's
   history — the whole session was one entry. Back therefore did not go back to
   the board you were on a moment ago: it left CODE-CAL MISSIONS altogether,
   to whatever page was before it (usually the sign-in round trip). Standalone
   dashboards were worse still: Dash.open never wrote the address at all, so
   there was nothing to come back to even in principle.

   The rule pinned here, as Router implements it:

     * a new in-app place is a new history entry (pushState);
     * the same place again writes nothing — a repaint is not a step;
     * the very first write, from an address that is not an app route yet
       ('', '#', '#/'), REPLACES — otherwise Back from the first board lands
       on an empty app shell instead of leaving;
     * {replace:true} replaces — for corrections that are not navigation;
     * a dashboard is a place too: #/dash/{id}, read by parse(), written by
       setDash();
     * while Router.apply() is handling a Back/Forward, nothing is pushed.
       apply opens the board, the board repaints and writes its address, the
       record opens and writes its own — each of those writes would otherwise
       push a fresh entry on top of the one Back just moved to, wiping out the
       forward history and making Back a loop between two screens.

   The first half lifts the real Router out of frontend/index.html and runs it
   alone, against a fake `location` and a `history` that records every push
   and replace. The second half ("The paths around the Router, run together")
   runs it with the real openDeepLink, Views.leave, closeItemPanel, Chat.open,
   Chat.close and paintBoard's address write, against a history stack with
   working Back and Forward — the paths a review found the real bugs in: Back
   from a saved view or a form, and the conversation panel's own entry
   ({ccItem, load} marker, × stepping back, a marker from before a reload).
   The third ("Second round") runs the real Views, FormEditor and openBoard
   too, against a fake server whose answers can be held: two quick Backs
   overlapping (Router._gen), and the form editor's way out — a pending
   autosave, a failed save and "stay", a form opened over an open item.

   The fake browser fires popstate on every history step and hashchange only
   when the fragment changed, and the page hears them through the listeners
   lifted from index.html, not through a choice made here. The page must
   answer with popstate and only popstate: a step between two entries with
   the same address (Back to an item, its entry corrected to the bare board,
   then a second quick Back) fires no hashchange, so a hashchange listener
   never let the second Back overtake the first; and both together answer one
   navigation twice. Both regressions fail here.

   Driven by tests/test_browser_back_returns_to_the_previous_screen.py. */
import fs from 'fs';
import path from 'path';
import {fileURLToPath} from 'url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const src = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

let pass=0, fail=0;
const ck=(n,c,x='')=>{ c?(pass++,console.log('  OK   '+n)):(fail++,console.log('  FAIL '+n+(x?'  → '+String(x).slice(0,300):''))); };

const routerSrc = (()=>{
  const i = src.indexOf('const Router={');
  if(i<0) throw new Error('Router not found');
  let d=0;
  for(let j=src.indexOf('{', i); j<src.length; j++){
    if(src[j]==='{')d++; else if(src[j]==='}'){ d--; if(!d) return src.slice(i, j+1); }
  }
  throw new Error('Router unbalanced');
})();

const UNKNOWN = new Set();
const tick = () => new Promise(r => setTimeout(r, 0));

/* One browser tab. `calls` is every write the router made to the history, in
   order; pushState/replaceState move location.hash exactly as a browser does
   (and, as in a browser, fire no hashchange).

   The Router is run inside a scope that supplies the globals it is known to
   use (location, history, Views, st, Chat, openDeepLink, Dash) and a harmless
   stand-in for anything else it reaches for, so that a helper added by the
   implementation does not turn every case into a ReferenceError. The names of
   those stand-ins are kept in `w.unknown` and printed, so they are visible. */
function tab({hash='', board=null, viewActive=null, chatTask=null, deepLink, dashOpen}={}){
  const w = {calls:[], backs:0, deepLinks:[], dashOpens:[], unknown:new Set()};
  const location = {
    _h: hash,
    get hash(){ return this._h; },
    set hash(v){ w.calls.push({kind:'assign', url:v}); this._h = v.startsWith('#') ? v : '#'+v; },
  };
  const to = url => { if(url!=null){ const s=String(url); const k=s.indexOf('#'); location._h = k<0 ? '' : s.slice(k); } };
  const history = {
    state: null,
    pushState(state, _t, url){ w.calls.push({kind:'push', url, state}); this.state=state; to(url); },
    replaceState(state, _t, url){ w.calls.push({kind:'replace', url, state}); this.state=state; to(url); },
    back(){ w.backs++; },
  };
  const holder = {};
  const known = {
    location, history,
    Views: {active: viewActive},
    st: {board: board ? {id:board, tasks:[]} : null, boards:[{id:1},{id:2},{id:3}]},
    Chat: {taskId: chatTask, close(){ this.taskId=null; holder.R.set(known.st.board&&known.st.board.id, null); }},
    openDeepLink: async (...a) => { w.deepLinks.push(a); if(deepLink) await deepLink(holder.R, known, ...a); },
    Dash: {open: async (...a) => { w.dashOpens.push(a); if(dashOpen) await dashOpen(holder.R, known, ...a); }},
  };
  const stub = new Proxy(function(){}, {get:(_t,k)=> k===Symbol.toPrimitive ? (()=>'') : undefined, apply:()=>undefined});
  const scope = new Proxy({}, {
    has(_t, k){
      if(typeof k === 'symbol') return false;
      if(k in known) return true;
      if(k in globalThis) return false;
      w.unknown.add(k); UNKNOWN.add(k); return true;
    },
    get(_t, k){ if(typeof k === 'symbol') return undefined; return (k in known) ? known[k] : stub; },
  });
  const R = new Function('__scope', 'with(__scope){\n' + routerSrc + '\nreturn Router;\n}')(scope);
  holder.R = R;
  const pushes = () => w.calls.filter(c=>c.kind==='push');
  const replaces = () => w.calls.filter(c=>c.kind==='replace' || c.kind==='assign');
  return {R, w, location, history, known, pushes, replaces};
}
const show = w => JSON.stringify(w.calls.map(c=>c.kind+' '+c.url));

// ── the address of a dashboard is read ─────────────────────────────────────
{
  const t = tab({hash:'#/dash/7'});
  const r = t.R.parse();
  ck('a dashboard address names the dashboard', r.dashId===7, JSON.stringify(r));
  ck('...and names no board', r.boardId===null && r.itemId===null && r.viewId===null, JSON.stringify(r));
}
{
  const t = tab({hash:'#/board/3/view/4/item/5'});
  const r = t.R.parse();
  ck('a board, view and record address reads exactly as it did',
     r.boardId===3 && r.viewId===4 && r.itemId===5 && r.autos===false && r.autoId===null, JSON.stringify(r));
  ck('...and names no dashboard', r.dashId===null, JSON.stringify(r));
}
{
  const t = tab({hash:'#/board/5/automations/9'});
  const r = t.R.parse();
  ck('the address of a board\'s rules still reads as the rules',
     r.boardId===5 && r.autos===true && r.autoId===9 && r.dashId===null, JSON.stringify(r));
}
{
  const t = tab({hash:''});
  const r = t.R.parse();
  ck('an empty address names neither a board nor a dashboard', r.boardId===null && r.dashId===null, JSON.stringify(r));
}

// ── the first write replaces: no empty entry is left behind the app ────────
for(const start of ['', '#', '#/']){
  const t = tab({hash:start});
  t.R.set(1, null);
  ck(`opening the first board from the address "${start}" replaces it rather than adding a step`,
     t.pushes().length===0 && t.replaces().length===1, show(t.w));
  ck(`...and the address is the board (from "${start}")`, t.location.hash==='#/board/1', t.location.hash);
}

// ── moving to another board is a step Back can return from ─────────────────
{
  const t = tab({hash:'#/board/1', board:1});
  t.R.set(2, null);
  ck('moving from one board to another adds one history entry',
     t.pushes().length===1 && t.replaces().length===0, show(t.w));
  ck('...for the board moved to', t.pushes()[0] && /#\/board\/2$/.test(t.pushes()[0].url), show(t.w));
  const before = t.w.calls.length;
  t.R.set(2, null);
  ck('writing the address the tab is already on adds nothing and replaces nothing',
     t.w.calls.length===before, show(t.w));
}
{
  const t = tab({hash:'#/board/2', board:2});
  t.R.set(2, 5);
  ck('opening a record on the board is a step of its own',
     t.pushes().length===1 && /#\/board\/2\/item\/5$/.test(t.pushes()[0].url), show(t.w));
}

// ── an explicit correction is not a step ───────────────────────────────────
{
  const t = tab({hash:'#/board/2', board:2});
  t.R.set(3, null, undefined, {replace:true});
  ck('a write asked to replace replaces, and adds no entry',
     t.pushes().length===0 && t.replaces().length===1 && t.location.hash==='#/board/3', show(t.w));
}

// ── a dashboard is a place you can go back to and from ─────────────────────
{
  const t = tab({hash:'#/board/2', board:2});
  ck('the router can write a dashboard address', typeof t.R.setDash==='function', typeof t.R.setDash);
  if(typeof t.R.setDash==='function'){
    t.R.setDash(7);
    ck('opening a dashboard from a board adds one history entry for it',
       t.pushes().length===1 && t.pushes()[0].url==='#/dash/7', show(t.w));
    const before = t.w.calls.length;
    t.R.setDash(7);
    ck('...and opening the same dashboard again adds nothing', t.w.calls.length===before, show(t.w));
    t.R.setDash(8, {replace:true});
    ck('...while a dashboard write asked to replace replaces',
       t.pushes().length===1 && t.replaces().length===1 && t.location.hash==='#/dash/8', show(t.w));
    t.R.set(2, null);
    ck('going from a dashboard to a board is a step too, so Back returns to the dashboard',
       t.pushes().length===2 && /#\/board\/2$/.test(t.pushes()[1].url), show(t.w));
  }
}
{
  const t = tab({hash:''});
  if(typeof t.R.setDash==='function'){
    t.R.setDash(7);
    ck('a dashboard opened straight from an empty address replaces it',
       t.pushes().length===0 && t.replaces().length===1 && t.location.hash==='#/dash/7', show(t.w));
  }
}

// ── handling Back/Forward never pushes ─────────────────────────────────────
/* Back has already moved the address to #/board/2/item/9. Reopening that
   board repaints it — paintBoard writes #/board/2, which differs from the
   address — and then the record opens and writes #/board/2/item/9. Both
   writes happen across awaits, as they do in the page. Neither may push. */
{
  const t = tab({hash:'#/board/2/item/9', board:1, deepLink: async (R, k, boardId, itemId) => {
    await tick(); k.st.board = {id:boardId, tasks:[]}; R.set(boardId, null);
    await tick(); R.set(boardId, itemId);
  }});
  await t.R.apply();
  ck('Back to a record on another board reopens it through the deep link',
     t.w.deepLinks.length===1 && t.w.deepLinks[0][0]===2 && t.w.deepLinks[0][1]===9, JSON.stringify(t.w.deepLinks));
  ck('...and the writes made while reopening it push no history entry',
     t.pushes().length===0, show(t.w));
  ck('...and leave the address on the record Back went to', t.location.hash==='#/board/2/item/9', t.location.hash);
  t.R.set(3, null);
  ck('once Back has been handled, moving on is a step again',
     t.pushes().length===1 && /#\/board\/3$/.test(t.pushes()[0].url), show(t.w));
}
{
  const t = tab({hash:'#/board/2', board:1, deepLink: async (R) => {
    await tick(); R.set(2, 4); throw new Error('the board refused');
  }});
  try{ await t.R.apply(); }catch(e){}
  ck('a Back whose board fails to open still pushes nothing while it runs', t.pushes().length===0, show(t.w));
  t.location._h = '#/board/2';
  t.R.set(3, null);
  ck('...and does not leave the router unable to push afterwards',
     t.pushes().length===1, show(t.w));
}
{
  const t = tab({hash:'#/dash/7', board:2, dashOpen: async (R) => {
    await tick(); if(typeof R.setDash==='function') R.setDash(7);
  }});
  await t.R.apply();
  ck('Back to a dashboard opens that dashboard',
     t.w.dashOpens.length===1 && t.w.dashOpens[0][0]===7, JSON.stringify(t.w.dashOpens));
  ck('...without reopening a board instead', t.w.deepLinks.length===0, JSON.stringify(t.w.deepLinks));
  ck('...and whatever it writes while opening pushes no history entry', t.pushes().length===0, show(t.w));
}


/* ═══ The paths around the Router, run together ═══════════════════════════
   Everything above runs the Router alone, with openDeepLink and Chat as
   stand-ins. The bugs a review found were in exactly what those stand-ins
   skipped:

     * Back from a saved view or a form changed the address and nothing else
       — openDeepLink only handled an address that NAMES a view, and apply's
       "same screen" test read Views.active, which a form sets to null;
     * Back onto an item's entry lost its {ccItem} marker on the way (the
       board's repaint replaced it with null), so × afterwards pushed instead
       of stepping back, killing Forward;
     * a marker that survived a reload made × call history.back() onto an
       entry the previous document created.

   So here the real Router, the real openDeepLink, the real closeItemPanel,
   the real Views.leave, the real Chat.open and Chat.close, and the real
   address write at the end of paintBoard are lifted out of index.html and run
   against one fake tab whose history is a real stack: push truncates the
   forward entries, Back and Forward move along it and fire popstate (and
   hashchange when the fragment changed), which reach the listeners lifted
   from index.html — see "How the page hears Back and Forward" below.

   Stubbed, because they are DOM or network: openBoard (reduced to its two
   address-relevant steps — closeItemPanel(true) when the board changes, which
   item_panel_closes.mjs pins in the source, then paintBoard's write, which is
   lifted here verbatim), Views.load / Views.apply (Views.apply mirrors the
   real one's address write and its form branch), FormEditor (open/close as
   the real ones write the address), and the panel's DOM. */
function lift(name){
  const m=new RegExp(`^(?:async )?function ${name}\\(`,'m').exec(src);
  if(!m) throw new Error('not found: '+name);
  let d=0;
  for(let j=src.indexOf('{',m.index); j<src.length; j++){
    if(src[j]==='{')d++; else if(src[j]==='}'){ d--; if(!d) return src.slice(m.index,j+1); }
  }
  throw new Error('unbalanced: '+name);
}
function liftMethod(header, from){
  const i=src.indexOf(header, from);
  if(from<0 || i<0) throw new Error('not found: '+header);
  let d=0;
  for(let k=src.indexOf('{',i); k<src.length; k++){
    if(src[k]==='{')d++; else if(src[k]==='}'){ d--; if(!d) return src.slice(i,k+1); }
  }
  throw new Error('unbalanced: '+header);
}
const DEEP   = lift('openDeepLink');
const CLOSEP = lift('closeItemPanel');
const CHAT_OPEN  = liftMethod('  open(id, opts){', src.indexOf('const Chat = {'));
const CHAT_CLOSE = liftMethod('  close(opts){',    src.indexOf('const Chat = {'));
const VIEWS_LEAVE= liftMethod('  leave(){',        src.indexOf('const Views = {'));
/* paintBoard's last word on the address, verbatim. If it is rewritten this
   throws, and whoever rewrote it has to look at the rule again. */
const PAINT_ADDR = (()=>{
  const m=/const same=Router\.parse\(\)\.boardId===id;\s*\n\s*Router\.set\([^\n]*\);/.exec(lift('paintBoard'));
  if(!m) throw new Error("paintBoard's address write not found");
  return m[0];
})();
{
  ck('the chat open lifted is the panel one (it marks its entry)',
     /ccItem/.test(CHAT_OPEN) && /chat-panel/.test(CHAT_OPEN), CHAT_OPEN.slice(0,200));
  ck('the chat close lifted is the panel one (it can step back)',
     /history\.back\(\)/.test(CHAT_CLOSE) && /chat-panel/.test(CHAT_CLOSE), CHAT_CLOSE.slice(0,200));
  ck('the Views.leave lifted is the board views one (it closes a form first)',
     /FormEditor\.isOpen\(\)/.test(VIEWS_LEAVE), VIEWS_LEAVE.slice(0,200));
}

/* ── How the page hears Back and Forward ──────────────────────────────────
   Not hard-wired here. Every listener index.html registers for popstate or
   hashchange is lifted out of the source as written and bound, in each fake
   tab, to a fake window; the fake browser then fires the events a real one
   would. So the page answers Back exactly as the page's own registration
   says it does — and if that registration goes back to hashchange, the
   events that only popstate carries (a step between two entries with the
   same address) go unanswered here just as they do in a browser.

   As in a browser:
     * history.back() / forward() / go(n) are asynchronous — the tab moves at
       once, and the events are queued, delivered later (settle());
     * every step fires popstate;
     * hashchange fires only when the fragment actually changed;
     * pushState / replaceState fire neither. */
function liftNavListeners(){
  const out = [];
  const re = /\b[\w.]*addEventListener\(\s*(['"])(popstate|hashchange)\1/g;
  let m;
  while((m = re.exec(src))){
    const open = src.indexOf('(', m.index + m[0].indexOf('addEventListener'));
    let d = 0, end = -1;
    for(let j=open; j<src.length; j++){
      if(src[j]==='(') d++; else if(src[j]===')'){ d--; if(!d){ end=j+1; break; } }
    }
    if(end<0) throw new Error('unbalanced listener at '+m.index);
    const code = src.slice(m.index, end) + ';';
    out.push({event:m[2], code, appliesRouter:/Router\.apply\(/.test(code)});
  }
  return out;
}
const NAV_LISTENERS = liftNavListeners();
const ROUTER_LISTENERS = NAV_LISTENERS.filter(l => l.appliesRouter);

/* Binds the page's own listeners to a fake window for one tab, with its
   Router. Router.apply is wrapped so the answers the listeners start can be
   awaited (the listener itself does not return them). */
function bindNav(R, w){
  const listeners = [];
  const win = {addEventListener(ev, fn){ listeners.push({ev, fn}); }};
  for(const l of ROUTER_LISTENERS){
    const code = l.code.replace(/^[\w.]*addEventListener/, 'window.addEventListener');
    new Function('window', 'Router', code)(win, R);
  }
  const realApply = R.apply;
  let started = [];
  R.apply = function(...a){ w.answers++; const p = Promise.resolve(realApply.apply(this, a)); started.push(p); return p; };
  /* Fires one event at the page; returns every Router.apply it started. */
  const fire = ev => {
    started = [];
    if(ev==='popstate') w.popstates++; else w.hashchanges++;
    for(const l of listeners) if(l.ev===ev) l.fn({type:ev});
    const mine = started; started = [];
    return Promise.all(mine);
  };
  return {fire, listeners};
}

/* The traversal half of a fake history over a stack H = {entries, idx,
   pending}: moves at once, queues popstate (always) and hashchange (when the
   fragment changed). */
function traverse(H, w, delta){
  const to = H.idx + delta;
  if(delta===0 || to<0 || to>=H.entries.length) return;
  const was = H.entries[H.idx].url;
  H.idx = to;
  H.pending.push('popstate');
  if(H.entries[H.idx].url !== was) H.pending.push('hashchange');
}
/* Delivers every queued event; returns the answers they started. */
function deliver(H, nav){
  const ps = [];
  while(H.pending.length) ps.push(nav.fire(H.pending.shift()));
  return Promise.all(ps);
}
async function settleAll(H, nav){ while(H.pending.length) await deliver(H, nav); }

{
  const pop  = ROUTER_LISTENERS.filter(l => l.event==='popstate');
  const hash = ROUTER_LISTENERS.filter(l => l.event==='hashchange');
  ck('index.html answers Back and Forward with a popstate listener that calls Router.apply',
     pop.length===1, JSON.stringify(NAV_LISTENERS.map(l=>l.code)));
  ck('...and no hashchange listener calls Router.apply too — one navigation answered twice '
     +'would overtake itself, and a same-address step fires no hashchange at all',
     hash.length===0, JSON.stringify(hash.map(l=>l.code)));
  ck('...nor is either event answered by an on-property instead',
     !/\bon(popstate|hashchange)\s*=/.test(src), (src.match(/\bon(popstate|hashchange)\s*=[^\n]*/)||[''])[0]);
}

const BOOT_SEEN = new Set();
const UNKNOWN2 = new Set();

/* One tab of the whole page. `entries` is the history stack; `idx` the entry
   the tab is on. `views` are what Views.load answers for the board. */
function page({entries=[{url:'#/board/3', state:null}], idx, board=3, viewActive=null,
               form=null, views=[]}={}){
  const w = {calls:[], backs:0, leaves:0, loads:[], applies:[], formOpens:[], formCloses:0,
             openBoards:[], toasts:[], deepLinks:0, sets:[], hashchanges:0, popstates:0, answers:0};
  const H = {entries: entries.map(e=>({url:e.url, state:e.state===undefined?null:e.state})),
             idx: idx==null ? entries.length-1 : idx, pending:[]};
  const location = {
    get hash(){ return H.entries[H.idx].url; },
    set hash(v){ w.calls.push({kind:'assign', url:v}); H.entries[H.idx]={url:v.startsWith('#')?v:'#'+v, state:null}; },
  };
  const history = {
    get state(){ return H.entries[H.idx].state; },
    pushState(state,_t,url){ w.calls.push({kind:'push', url, state});
      H.entries.splice(H.idx+1); H.entries.push({url, state}); H.idx++; },
    replaceState(state,_t,url){ w.calls.push({kind:'replace', url, state}); H.entries[H.idx]={url, state}; },
    /* As in a browser: asynchronous. The tab moves, and popstate (and
       hashchange, if the fragment changed) are delivered later — settle(). */
    back(){ w.backs++; traverse(H, w, -1); },
    forward(){ traverse(H, w, 1); },
    go(n){ traverse(H, w, n|0); },
  };
  const el = () => ({classList:{add(){},remove(){},contains:()=>false}, style:{}, textContent:'', innerHTML:'', dataset:{}});
  const document = {getElementById:el, querySelectorAll:()=>[], querySelector:()=>null, body:el()};
  const st = {board: board ? {id:board, tasks:[], my_role:'member'} : null,
              boards:[{id:1},{id:2},{id:3}], view:'table', dashId:null, filters:{}};
  const holder = {};
  const FormEditor = {
    id: form ? form.id : null, viewId: form ? form.viewId : null,
    isOpen(){ return this.id!=null; },
    open(formId, viewId){ w.formOpens.push([formId, viewId]);
      this.id=formId; this.viewId=viewId; holder.Views.active=null;
      holder.R.set(st.board.id, null, viewId); },
    close(){ w.formCloses++; this.id=null; this.viewId=null;
      holder.R.set(st.board&&st.board.id, null, null); },
  };
  const ViewsBase = {
    items: views.slice(), active: viewActive,
    async load(b){ w.loads.push(b); await tick(); this.items=views.slice(); this.active=null; },
    apply(v){
      if(typeof v==='number') v=this.items.find(x=>x.id===v);
      if(!v) return;
      w.applies.push(v.id);
      if(v.kind==='form'){ FormEditor.open(v.form_id, v.id); return; }
      if(FormEditor.isOpen()) FormEditor.close();
      this.active=v.id;
      holder.R.set(st.board&&st.board.id, holder.Chat.taskId, v.id);
    },
  };
  const ChatBase = {taskId:null, task:null, _pre:null, _reveal:null, tabName:'chat',
    replyTo:null, atts:[], mentions:[],
    closeTitleEdit(){}, saveDraft(){}, markOpenRow(){}, renderTitle(){}, bindDnd(){},
    setTabUI(){}, render(){}, revealOpenRow(){}};
  const known = {
    location, history, document, st, FormEditor,
    __ViewsBase: ViewsBase, __ChatBase: ChatBase, __w: w, __tick: tick,
    toast: m => w.toasts.push(m),
    accessDeniedHTML: m => m,
    followBoardEnv(){},
    findAnyTask: id => ({id}),
    taskForJump: async id => { await tick(); return {id}; },
    filterMode: () => 'client',
    refreshBoardItems: async () => {}, renderView(){}, renderTabs(){}, clearFilters(){},
    closePops(){},
    Automations: {async open(){}, highlight(){}},
    Dash: {async open(){}, onBoard:()=>false},
  };
  const stub = new Proxy(function(){}, {get:(_t,k)=> k===Symbol.toPrimitive ? (()=>'') : undefined, apply:()=>undefined});
  const scope = new Proxy({}, {
    has(_t,k){
      if(typeof k==='symbol') return false;
      if(k in known) return true;
      if(k in globalThis) return false;
      UNKNOWN2.add(k); return true;
    },
    get(_t,k){ if(typeof k==='symbol') return undefined; return (k in known) ? known[k] : stub; },
  });
  const body = `with(__scope){
${routerSrc}
const Chat = Object.assign(__ChatBase, {
${CHAT_OPEN},
${CHAT_CLOSE}
});
const Views = Object.assign(__ViewsBase, {
${VIEWS_LEAVE}
});
${CLOSEP}
${DEEP}
function paintBoardAddress(id){
${PAINT_ADDR}
}
/* openBoard, reduced to what it does to the address and the panel. */
async function openBoard(id){
  __w.openBoards.push(id);
  if(st.board && st.board.id!==id){ closeItemPanel(true); }
  await __tick();
  st.board={id:id, tasks:[], my_role:'member'};
  paintBoardAddress(id);
}
return {Router, Chat, Views, openDeepLink, openBoard};
}`;
  const made = new Function('__scope', body)(scope);
  const R = made.Router;
  holder.R = R; holder.Chat = made.Chat; holder.Views = made.Views;
  known.openBoard = made.openBoard;
  BOOT_SEEN.add(R.boot);
  // count the real Views.leave, still running it
  const realLeave = made.Views.leave;
  made.Views.leave = function(...a){ w.leaves++; return realLeave.apply(this, a); };
  const realSet = R.set;
  R.set = function(...a){ w.sets.push(a); return realSet.apply(this, a); };
  const realDeep = made.openDeepLink;

  /* The page's own Back/Forward listeners, lifted from index.html. The
     person pressing Back is history.back() followed by the browser
     delivering its events; settle() delivers what code-initiated steps
     (× calling history.back()) queued. */
  const nav = bindNav(R, w);
  const settle = () => settleAll(H, nav);
  async function back(){ traverse(H, w, -1); await deliver(H, nav); }
  async function forward(){ traverse(H, w, 1); await deliver(H, nav); }
  const mark = () => w.calls.length;
  const since = (n, kind) => w.calls.slice(n).filter(c=>c.kind===kind || (kind==='replace' && c.kind==='assign'));
  return {R, w, H, st, FormEditor, Views:made.Views, Chat:made.Chat, openDeepLink:realDeep, openBoard:made.openBoard,
          location, history, back, forward, settle, mark, since};
}
const showH = t => JSON.stringify({at:t.H.idx, entries:t.H.entries.map(e=>e.url+(e.state?' '+JSON.stringify(e.state):''))});
const isMark = (s, item, boot) => !!(s && s.ccItem===item && s.load===boot);

// ── 1. Back from a saved view puts the board back without it ──────────────
{
  const t = page({entries:[{url:'#/board/3'},{url:'#/board/3/view/7'}], viewActive:7,
                  views:[{id:7},{id:5}]});
  const n = t.mark();
  await t.back();
  ck('Back from a saved view to the bare board leaves the view',
     t.w.leaves===1, 'leaves='+t.w.leaves+' '+showH(t));
  ck('...so the view is no longer the one on screen', t.Views.active===null, String(t.Views.active));
  ck('...and the address stays on the bare board', t.location.hash==='#/board/3', t.location.hash);
  ck('...and nothing is pushed while it is put back', t.since(n,'push').length===0, JSON.stringify(t.w.calls));
  ck('...and the view is gone for the next write too: opening an item does not '
     +'put /view/7 back into the address',
     (t.R.set(3, 9), /^#\/board\/3\/item\/9$/.test(t.location.hash)), t.location.hash);
}

// ── 2. Back from one view to another applies the one Back landed on ───────
{
  const t = page({entries:[{url:'#/board/3/view/5'},{url:'#/board/3/view/7'}], viewActive:7,
                  views:[{id:7},{id:5}]});
  const n = t.mark();
  await t.back();
  ck('Back from view 7 to view 5 reads the board views and applies view 5',
     t.w.loads.join()==='3' && t.w.applies.join()==='5', 'loads='+t.w.loads+' applies='+t.w.applies);
  ck('...reading them before applying (load awaited, then apply)',
     t.Views.active===5, String(t.Views.active));
  ck('...without leaving to the bare board on the way', t.w.leaves===0, 'leaves='+t.w.leaves);
  ck('...and pushes nothing', t.since(n,'push').length===0, JSON.stringify(t.w.calls));
  ck('...and the address is still view 5', t.location.hash==='#/board/3/view/5', t.location.hash);
}

// ── 3. Back from a form closes the form ───────────────────────────────────
{
  const t = page({entries:[{url:'#/board/3'},{url:'#/board/3/view/11'}], viewActive:null,
                  form:{id:40, viewId:11}, views:[{id:11, kind:'form', form_id:40}]});
  ck('(a form on screen is the shown view, though Views.active is null)',
     t.R._shownView()===11, String(t.R._shownView()));
  const n = t.mark();
  await t.back();
  ck('Back from a form to the bare board is not taken for "the same screen" — '
     +'it reaches the deep link', t.w.leaves===1, 'leaves='+t.w.leaves);
  ck('...which closes the form editor', t.w.formCloses===1 && !t.FormEditor.isOpen(),
     'closes='+t.w.formCloses+' open='+t.FormEditor.isOpen());
  ck('...and pushes nothing', t.since(n,'push').length===0, JSON.stringify(t.w.calls));
  ck('...leaving the address on the bare board', t.location.hash==='#/board/3', t.location.hash);
}

// ── 4. Forward onto a form opens it; one already open is not reopened ─────
{
  const t = page({entries:[{url:'#/board/3'},{url:'#/board/3/view/11'}], idx:0,
                  views:[{id:11, kind:'form', form_id:40}]});
  const n = t.mark();
  await t.forward();
  ck('Forward onto a form view applies it', t.w.applies.join()==='11', 'applies='+t.w.applies);
  ck('...which opens the form editor on it',
     t.FormEditor.isOpen() && t.FormEditor.viewId===11 && t.w.formOpens.length===1, JSON.stringify(t.w.formOpens));
  ck('...and pushes nothing', t.since(n,'push').length===0, JSON.stringify(t.w.calls));
  // the same address answered again, with the form already up
  await t.R.apply();
  ck('the address of the form already on screen is the same screen: nothing is reopened',
     t.w.formOpens.length===1 && t.w.formCloses===0 && t.w.loads.length===1, JSON.stringify(t.w));
}
{
  /* The guard in openDeepLink itself, reached from a link (or an address with
     an item over the form) while the editor is open on that very view:
     reopening it would throw away its unsaved edits. */
  const t = page({entries:[{url:'#/board/3/view/11'}], form:{id:40, viewId:11},
                  views:[{id:11, kind:'form', form_id:40}]});
  await t.R.quietly(()=>t.openDeepLink(3, null, 11, {}));
  ck('a link to the form already open does not reload it or close it',
     t.w.loads.length===0 && t.w.applies.length===0 && t.w.formCloses===0 && t.FormEditor.isOpen(),
     JSON.stringify({loads:t.w.loads, applies:t.w.applies, closes:t.w.formCloses}));
  ck('...and does not leave it on the way either', t.w.leaves===0, 'leaves='+t.w.leaves);
}

// ── 5. item → another board → Back → × steps back ─────────────────────────
{
  const t = page({entries:[{url:'#/board/2'}], board:2});
  const BOOT = t.R.boot;
  t.Chat.open(9, {});
  ck('opening an item pushes an entry marked with it and with this page load',
     t.H.entries.length===2 && isMark(t.history.state, 9, BOOT), showH(t));
  // she goes to board 1 from the sidebar
  const n0 = t.mark();
  await t.openBoard(1);
  ck('(going to another board closes the panel and pushes the board)',
     t.Chat.taskId===null && t.location.hash==='#/board/1' && t.since(n0,'push').length===1, showH(t));
  const n = t.mark();
  await t.back();
  ck('Back to the item reopens it on its board',
     t.st.board.id===2 && t.Chat.taskId===9 && t.location.hash==='#/board/2/item/9', showH(t));
  ck('...pushing nothing while it does (the board repaint and the panel both replace)',
     t.since(n,'push').length===0 && t.since(n,'replace').length>=1, JSON.stringify(t.w.calls.slice(n)));
  ck('...and the entry keeps its marker through the board repaint that did not name the item',
     isMark(t.history.state, 9, BOOT), JSON.stringify(t.history.state));
  ck('...and Forward to the other board is still there', t.H.entries.length===3 && t.H.idx===1, showH(t));
  const m = t.mark();
  t.Chat.close({byHand:true});
  ck('× then steps Back instead of writing the board on top',
     t.w.backs===1 && t.w.calls.length===m, 'backs='+t.w.backs+' '+JSON.stringify(t.w.calls.slice(m)));
  await t.settle();
  ck('...landing on the board under the item, with nothing pushed',
     t.location.hash==='#/board/2' && t.Chat.taskId===null && t.since(m,'push').length===0, showH(t));
}

// ── paintBoard on the board already open ──────────────────────────────────
{
  /* Clicking the board already open, with an item open over it: the repaint
     is the same screen. It used to replace the item's entry with the bare
     board while the panel stayed open — an address that no longer said what
     was on screen, and an entry whose marker named an item it did not. */
  const t = page({entries:[{url:'#/board/2'}], board:2});
  const BOOT = t.R.boot;
  t.Chat.open(9, {});
  const n = t.mark();
  await t.openBoard(2);
  ck('repainting the open board with an item open keeps the item in the address',
     t.location.hash==='#/board/2/item/9' && t.Chat.taskId===9, showH(t));
  ck('...writing no new entry and keeping its marker',
     t.w.calls.length===n && isMark(t.history.state, 9, BOOT), JSON.stringify(t.w.calls.slice(n)));
}
{
  // a repaint of the board the address names, whose address is longer than
  // the screen — the item there is no longer open — corrects it in place
  const t = page({entries:[{url:'#/board/1'},{url:'#/board/2/item/9', state:null}], board:2});
  const n = t.mark();
  await t.openBoard(2);
  ck('a repaint of the board the address already names replaces, it is not a step',
     t.since(n,'push').length===0 && t.since(n,'replace').length===1 && t.location.hash==='#/board/2'
       && t.H.entries.length===2, showH(t));
}

// ── 6. item A → item B → × steps back, the marker having moved to B ───────
{
  const t = page({entries:[{url:'#/board/2'}], board:2});
  const BOOT = t.R.boot;
  t.Chat.open(7, {});
  const n = t.mark();
  t.Chat.open(8, {});
  ck('moving from item A to item B in the open panel replaces the entry',
     t.since(n,'push').length===0 && t.since(n,'replace').length===1 && t.H.entries.length===2, showH(t));
  ck('...and the marker moves to item B, with this load token',
     isMark(t.history.state, 8, BOOT) && t.location.hash==='#/board/2/item/8', JSON.stringify(t.history.state));
  const m = t.mark();
  t.Chat.close({byHand:true});
  ck('× on item B steps Back, writing nothing', t.w.backs===1 && t.w.calls.length===m,
     'backs='+t.w.backs+' '+JSON.stringify(t.w.calls.slice(m)));
  await t.settle();
  ck('...to the board under the panel, not onto item A', t.location.hash==='#/board/2', showH(t));
}
{
  // the marker moves only if the entry had one: item A reached from a link
  const t = page({entries:[{url:'#/board/2/item/7', state:null}], board:2});
  await t.R.quietly(()=>t.Chat.open(7, {}));
  t.Chat.open(8, {});
  ck('item A reached from a link, then item B: the entry is not marked for B',
     !(t.history.state && t.history.state.ccItem!=null), JSON.stringify(t.history.state));
  t.Chat.close({byHand:true});
  ck('...so × does not step Back out of the board, it pushes the bare board',
     t.w.backs===0 && t.location.hash==='#/board/2' && t.H.entries.length===2, showH(t));
}

// ── 7. a marker from before a reload is not believed ──────────────────────
{
  const t = page({entries:[{url:'#/board/2/item/9', state:{ccItem:9, load:'an-earlier-load'}}], board:2});
  t.Chat.taskId = 9;
  const n = t.mark();
  t.Chat.close({byHand:true});
  ck('after a reload, × on the item entry does not step Back onto the previous document',
     t.w.backs===0, 'backs='+t.w.backs);
  ck('...it writes the bare board once, as a new entry',
     t.w.sets.length===1 && t.w.sets[0][0]===2 && t.w.sets[0][1]===null && t.w.sets[0][2]===undefined
       && t.w.sets[0][3] && t.w.sets[0][3].replace===false,
     JSON.stringify(t.w.sets));
  ck('...and that entry is pushed, so Back returns to the item',
     t.since(n,'push').length===1 && t.location.hash==='#/board/2' && t.H.entries.length===2, showH(t));
}
{
  /* The same token rule where the marker MOVES: after a reload the panel is
     open on item 7 over an entry marked by the earlier load; moving to item 8
     must not turn that stale marker into one this load believes. */
  const t = page({entries:[{url:'#/board/2/item/7', state:{ccItem:7, load:'an-earlier-load'}}], board:2});
  t.Chat.taskId = 7;
  t.Chat.open(8, {});
  ck('after a reload, moving to another item does not mint a marker this load trusts',
     !isMark(t.history.state, 8, t.R.boot), JSON.stringify(t.history.state));
  t.Chat.close({byHand:true});
  ck('...so × on it pushes the bare board rather than stepping Back',
     t.w.backs===0 && t.location.hash==='#/board/2' && t.H.entries.length===2, showH(t));
}
{
  const t1 = page(), t2 = page();
  ck('each page load has its own token', typeof t1.R.boot==='string' && t1.R.boot.length>0 && t1.R.boot!==t2.R.boot,
     t1.R.boot+' / '+t2.R.boot);
}

// ── 8. a programmatic close replaces, and the entry is no longer marked ───
{
  const t = page({entries:[{url:'#/board/2'}], board:2});
  t.Chat.open(9, {});
  const n = t.mark();
  t.Chat.close();
  ck('a close by code on the item entry replaces it with the bare board',
     t.since(n,'push').length===0 && t.since(n,'replace').length===1 && t.location.hash==='#/board/2'
       && t.w.backs===0, JSON.stringify(t.w.calls.slice(n)));
  ck('...and the entry carries no item marker, its address no longer naming the item',
     !(t.history.state && t.history.state.ccItem!=null), JSON.stringify(t.history.state));
}


/* ═══ Second round: overlapping Backs, and the form editor's way out ══════
   The page above still stubs the three things the second review found the
   bugs in: openBoard, Views and the FormEditor. Here they are the real ones.

     * Two quick Backs start two Router.apply()s, and the first is still
       awaiting (the board, its views, the item) when the second begins. It
       used to wake up and finish the screen Back had already left — opening
       item 9 over the bare board's entry, putting board 3's view on board 5,
       painting a board nobody asked for any more. Router._gen numbers each
       apply; openDeepLink asks `stale()` after every await; openBoard and
       Dash.open read the number themselves; Views.load drops an answer for a
       board that is no longer open; refreshBoardItems writes rows onto the
       board it fetched for.
     * Back from a form to a saved view with an autosave pending flushed the
       save and THEN wrote the bare board — as a push, the router being done
       by then. FormEditor.leave writes the bare board only while the address
       still names this form, and Views.apply tells it ahead of time that it
       will write the address itself (opts.handover) — unless the board's
       block policy refuses the view, when Views.apply writes the bare board.
     * A save that fails on the way out asks; "stay" after Back puts the
       form's address back over the same entry, unless a newer Back owns it.
     * Opening a form over an open item closes the panel without writing the
       bare board first, so Back from the form lands on the item.

   Lifted verbatim: the Router, openDeepLink, closeItemPanel, Chat.open,
   Chat.close, the whole Views object, the whole FormEditor object (with its
   real autosave queue, flush and FORM_SETTING_PATH), openBoard, paintBoard,
   taskForJump and refreshBoardItems. Stubbed: the DOM, `api` (a fake server
   whose answers can be held and released, or made to fail), askConfirm
   (recorded, so a test can press either button), advPrune (only its verdict
   matters here), and FormEditor.paintBar (it only draws the save badge). */
function liftObj(header){
  const i=src.indexOf(header);
  if(i<0) throw new Error('not found: '+header);
  let d=0;
  for(let j=src.indexOf('{', i); j<src.length; j++){
    if(src[j]==='{')d++; else if(src[j]==='}'){ d--; if(!d) return src.slice(i, j+1)+';'; }
  }
  throw new Error('unbalanced: '+header);
}
const VIEWS_SRC   = liftObj('const Views = {');
const FORM_SRC    = liftObj('const FormEditor={');
const FORM_PATHS  = liftObj('const FORM_SETTING_PATH={');
const OPEN_BOARD  = lift('openBoard');
const PAINT_BOARD = lift('paintBoard');
const TASK_JUMP   = lift('taskForJump');
const REFRESH_ROWS= lift('refreshBoardItems');
{
  ck('(the Views lifted is the board views one: load, apply with the form handover, leave)',
     /async load\(boardId\)/.test(VIEWS_SRC) && /handover:true/.test(VIEWS_SRC) && /\n  leave\(\)\{/.test(VIEWS_SRC),
     VIEWS_SRC.slice(0,120));
  ck('(the FormEditor lifted has open, close and leave)',
     /\n  async open\(formId, viewId\)\{/.test(FORM_SRC) && /\n  async close\(onLeft, opts\)\{/.test(FORM_SRC)
       && /\n  leave\(onLeft, opts\)\{/.test(FORM_SRC), FORM_SRC.slice(0,120));
}

const deferred = () => { let res, rej; const p=new Promise((a,b)=>{res=a; rej=b;}); return {p, res, rej}; };
const UNKNOWN3 = new Set();

/* The whole page: real Router, Views, FormEditor, openBoard, Chat, deep link.
   `views` and `tasks` are what the fake server holds per board; `taskBoard`
   which board an item is on; `policy` a board's filter_column_policy. */
function whole({entries=[{url:'#/board/3'}], idx, board=3, views={}, tasks={}, taskBoard={},
                policy={}}={}){
  const w = {calls:[], backs:0, toasts:[], confirms:[], chatOpens:[], apiCalls:[], hashchanges:0, popstates:0, answers:0};
  const H = {entries: entries.map(e=>({url:e.url, state:e.state===undefined?null:e.state})),
             idx: idx==null ? entries.length-1 : idx, pending:[]};
  const location = {
    get hash(){ return H.entries[H.idx].url; },
    set hash(v){ w.calls.push({kind:'assign', url:v}); H.entries[H.idx]={url:v.startsWith('#')?v:'#'+v, state:null}; },
  };
  const history = {
    get state(){ return H.entries[H.idx].state; },
    pushState(state,_t,url){ w.calls.push({kind:'push', url, state});
      H.entries.splice(H.idx+1); H.entries.push({url, state}); H.idx++; },
    replaceState(state,_t,url){ w.calls.push({kind:'replace', url, state}); H.entries[H.idx]={url, state}; },
    back(){ w.backs++; traverse(H, w, -1); },
    forward(){ traverse(H, w, 1); },
    go(n){ traverse(H, w, n|0); },
  };
  const el = () => ({classList:{add(){},remove(){},contains:()=>false,toggle(){}}, style:{}, textContent:'',
                     innerHTML:'', dataset:{}, value:'', setAttribute(){}, removeAttribute(){},
                     querySelector(){ return /class="spin"/.test(this.innerHTML) ? {} : null; }});
  const els = {};
  const document = {getElementById:id => (els[id]=els[id]||el()), querySelectorAll:()=>[], querySelector:()=>null,
                    body:el()};   // paintBoard drops Dash.open's 'dash-standalone' class from it
  const mkBoard = id => ({id, tasks:(tasks[id]||[]).map(t=>Object.assign({}, t)), my_role:'member',
                          groups:[], columns:[], views:['table'], filter_column_policy:policy[id]||null});
  const st = {board: board ? mkBoard(board) : null,
              boards:[{id:1},{id:2},{id:3},{id:5}], view:'table', dashId:null, filters:{},
              openSubs:new Set(), selected:new Set(), collapsedGroups:new Set(), colSort:null, subSort:null};

  /* The fake server. A hold matches a method and a URL; every call it
     matches waits until it is released, and then answers — or fails, when
     the hold says so. */
  const holds = [];
  /* The people list openBoard fetches beside the board. Held, each call
     gets its own answer, released one at a time from the returned list. */
  let usersHeld = null;
  const holdUsers = () => (usersHeld = []);
  const hold = (method, re, {fail=false}={}) => {
    const h = {method, re, fail, gate:deferred(), hits:0};
    h.release = () => h.gate.res();
    holds.push(h); return h;
  };
  const answer = (url, method) => {
    let m;
    if((m=/^\/api\/boards\/(\d+)\/views/.exec(url))) return {views:(views[+m[1]]||[]).map(v=>Object.assign({}, v))};
    if((m=/^\/api\/boards\/(\d+)(?:\?|$)/.exec(url))) return mkBoard(+m[1]);
    if((m=/^\/api\/forms\/(\d+)$/.exec(url))) return {id:+m[1], name:'טופס', status:'draft', design:{}, components:[]};
    if((m=/^\/api\/tasks\/(\d+)$/.exec(url))) return {id:+m[1], board_id:taskBoard[+m[1]], is_archived:false};
    return {};
  };
  const api = (url, opts) => {
    const method = (opts && opts.method) || 'GET';
    w.apiCalls.push(method+' '+url);
    const h = holds.find(h => h.method===method && h.re.test(url));
    if(!h) return tick().then(() => answer(url, method));
    h.hits++;
    return h.gate.p.then(() => { if(h.fail) throw {status:500, detail:'השרת נפל'}; return answer(url, method); });
  };

  const ChatBase = {taskId:null, task:null, _pre:null, _reveal:null, tabName:'chat',
    replyTo:null, atts:[], mentions:[],
    closeTitleEdit(){}, saveDraft(){}, markOpenRow(){}, renderTitle(){}, bindDnd(){},
    setTabUI(){}, render(){}, revealOpenRow(){}};
  const known = {
    location, history, document, st, api, __ChatBase: ChatBase,
    toast: m => w.toasts.push(m),
    askConfirm: (message, onYes, opts) => w.confirms.push({message, onYes, opts}),
    accessDeniedHTML: m => m,
    followBoardEnv(){}, closePops(){}, closeSidebarMobile(){}, cacheBoard(){}, stashPaged(){},
    renderView(){ document.getElementById('view').innerHTML='<div class="board"></div>'; },
    renderTabs(){}, renderSidebar(){}, renderBoardHead(){}, refreshToolbar(){}, prefetchBoards(){},
    reportBoardOpen(){}, whenIdle(){}, clearFilters(){ st.filters={}; },
    Paged: {reset(){}, bind(){}, load(){}},
    Dash: {onBoard:()=>false, reset(){}, leave(){}, async open(){}, openOnBoard(){}},
    Automations: {async open(){}, highlight(){}},
    _boardCache: new Map(), _boardFetches:0, _qfScroll:0,
    refreshUsers: () => { if(!usersHeld) return Promise.resolve(); const d=deferred(); usersHeld.push(d); return d.p; },
    meId: () => 1, withMe: b => b, esc: s => String(s),
    loadedRows: () => (st.board && st.board.tasks) || [],
    findAnyTask: id => ((st.board && st.board.tasks) || []).find(t => t.id===id) || null,
    filterMode: () => 'client',
    boardViews: () => ['table', 'kanban'],
    /* Only the verdict is read here: a tree marked `deny` names a column
       this reader may not see. */
    advPrune: tree => (tree && tree.deny) ? {tree:null, removed:[], denied:['col']} : {tree, removed:[], denied:[]},
    canEditItem: () => false,
    FORM_AUTOSAVE_MS: 1e6, FORM_SAVE_HE: {},
  };
  const stub = new Proxy(function(){}, {get:(_t,k)=> k===Symbol.toPrimitive ? (()=>'') : undefined, apply:()=>undefined});
  const scope = new Proxy({}, {
    has(_t,k){
      if(typeof k==='symbol') return false;
      if(k in known) return true;
      if(k in globalThis) return false;
      UNKNOWN3.add(k); return true;
    },
    get(_t,k){ if(typeof k==='symbol') return undefined; return (k in known) ? known[k] : stub; },
    set(_t,k,v){ known[k]=v; return true; },
  });
  const body = `with(__scope){
${routerSrc}
const Chat = Object.assign(__ChatBase, {
${CHAT_OPEN},
${CHAT_CLOSE}
});
${FORM_PATHS}
${VIEWS_SRC}
${FORM_SRC}
${CLOSEP}
${DEEP}
${OPEN_BOARD}
${PAINT_BOARD}
${TASK_JUMP}
${REFRESH_ROWS}
return {Router, Chat, Views, FormEditor, openDeepLink, openBoard, refreshBoardItems};
}`;
  const made = new Function('__scope', body)(scope);
  const R = made.Router, FE = made.FormEditor;
  FE.paintBar = function(){};                // the save badge — DOM only
  const realOpen = made.Chat.open;
  made.Chat.open = function(id, ...a){ w.chatOpens.push(id); return realOpen.call(this, id, ...a); };

  const nav = bindNav(R, w);
  const settle = () => settleAll(H, nav);
  /* Back and Forward as the browser does them: the tab moves at once, the
     events are delivered to the page's own listeners, and whatever answers
     they start is returned, not awaited — so a test can press Back again
     while the first is still on its way. */
  function back(){ traverse(H, w, -1); return deliver(H, nav); }
  function forward(){ traverse(H, w, 1); return deliver(H, nav); }
  const mark = () => w.calls.length;
  const since = (n, kind) => w.calls.slice(n).filter(c=>c.kind===kind || (kind==='replace' && c.kind==='assign'));
  const idle = async (n=30) => { for(let i=0;i<n;i++) await tick(); };
  const until = async (cond, n=60) => { for(let i=0;i<n;i++){ if(cond()) return true; await tick(); } return cond(); };
  return {R, w, H, st, FE, Views:made.Views, Chat:made.Chat, openBoard:made.openBoard,
          refreshBoardItems:made.refreshBoardItems, location, history, back, forward, settle,
          mark, since, idle, until, hold, holdUsers};
}
const urls = t => JSON.stringify(t.H.entries.map(e=>e.url));

// ── 9. Two quick Backs: the first, still waiting for its item, gives way ──
{
  /* #/board/3 → #/board/3/item/9 (the panel's own entry) → #/board/5, and
     Back twice before the item has come back from the server. The first
     Back wants item 9; the second wants the bare board 3. */
  const t = whole({entries:[{url:'#/board/3'},{url:'#/board/3/item/9'},{url:'#/board/5'}], board:5,
                   taskBoard:{9:3}});
  t.H.entries[1].state = {ccItem:9, load:t.R.boot};
  const item = t.hold('GET', /^\/api\/tasks\/9$/);
  const first = t.back();
  ck('(the first Back opens board 3 and waits for item 9)',
     await t.until(() => item.hits===1) && t.st.board.id===3, 'hits='+item.hits+' '+urls(t));
  const whileWaiting = urls(t);
  const evBefore = {pop:t.w.popstates, hash:t.w.hashchanges, answers:t.w.answers};
  await t.back();
  ck('(the second Back is a step between two entries with the same address: popstate fires, hashchange does not)',
     t.w.popstates-evBefore.pop===1 && t.w.hashchanges-evBefore.hash===0,
     JSON.stringify({pop:t.w.popstates-evBefore.pop, hash:t.w.hashchanges-evBefore.hash}));
  ck('(...and the page answers it: a newer Router.apply starts)', t.w.answers-evBefore.answers===1,
     'answers='+(t.w.answers-evBefore.answers));
  ck('(the second Back finds board 3, the screen its address names, already up)',
     t.H.idx===0 && t.location.hash==='#/board/3', urls(t));
  const n = t.mark();
  item.release();
  await first; await t.idle();
  ck('once item 9 arrives, the overtaken Back does not open it',
     t.w.chatOpens.length===0 && t.Chat.taskId===null,
     'opens='+JSON.stringify(t.w.chatOpens)+'; history while item 9 was awaited: '+whileWaiting
       +'; the second Back delivered popstate×'+(t.w.popstates-evBefore.pop)+', hashchange×'+(t.w.hashchanges-evBefore.hash)
       +' and started '+(t.w.answers-evBefore.answers)+' Router.apply');
  ck('...and writes nothing — no push, no replace — after the second Back has finished',
     t.w.calls.length===n, JSON.stringify(t.w.calls.slice(n)));
  ck('...so the bare board\'s entry is still the bare board, unmarked',
     t.H.entries[0].url==='#/board/3' && t.H.entries[0].state===null && t.H.idx===0,
     JSON.stringify(t.H.entries[0]));
  ck('...and the history is as long as it was: Forward is still there',
     t.H.entries.length===3, urls(t));
  ck('...and the board on screen is board 3', t.st.board.id===3, String(t.st.board.id));
}
{
  /* The same race where the second Back lands on another board: #/board/5 →
     #/board/3/item/9 → #/board/1. Item 9 arriving after board 5 is up must
     not be opened over board 5. */
  const t = whole({entries:[{url:'#/board/5'},{url:'#/board/3/item/9'},{url:'#/board/1'}], board:1,
                   taskBoard:{9:3}});
  t.H.entries[1].state = {ccItem:9, load:t.R.boot};
  const item = t.hold('GET', /^\/api\/tasks\/9$/);
  const first = t.back();
  ck('(the first Back opens board 3 and waits for item 9 — another board this time)',
     await t.until(() => item.hits===1) && t.st.board.id===3, 'hits='+item.hits+' '+urls(t));
  await t.back(); await t.idle();
  ck('(the second Back puts board 5 up)', t.st.board.id===5 && t.location.hash==='#/board/5',
     JSON.stringify({board:t.st.board.id, hash:t.location.hash}));
  const n = t.mark();
  item.release();
  await first; await t.idle();
  ck('item 9, arriving after board 5 is up, is not opened over board 5',
     t.w.chatOpens.length===0 && t.Chat.taskId===null, 'opens='+JSON.stringify(t.w.chatOpens));
  ck('...nor reported "not found" on board 5, a board it was never asked on',
     t.w.toasts.length===0, JSON.stringify(t.w.toasts));
  ck('...and nothing is written over board 5\'s entry',
     t.w.calls.length===n && t.location.hash==='#/board/5' && t.H.entries[0].state===null && t.H.entries.length===3,
     JSON.stringify(t.w.calls.slice(n))+' '+urls(t));
}

// ── 10. Two quick Backs: a view of the board left behind is not applied ──
{
  /* #/board/5 → #/board/3/view/7 → #/board/1, Back twice while board 3's
     views are still on their way. The first Back wants view 7 on board 3;
     the second wants board 5. Board 3's answer arrives last. */
  const t = whole({entries:[{url:'#/board/5'},{url:'#/board/3/view/7'},{url:'#/board/1'}], board:1,
                   views:{3:[{id:7, filters:{q:'דחוף'}}], 5:[{id:50, filters:{}}]}});
  const v3 = t.hold('GET', /^\/api\/boards\/3\/views/);
  const first = t.back();
  ck('(the first Back opens board 3 and waits for its views)',
     await t.until(() => v3.hits>=2) && t.st.board.id===3, 'hits='+v3.hits);
  await t.back(); await t.idle();
  ck('(the second Back puts board 5 up, with its own views)',
     t.st.board.id===5 && t.location.hash==='#/board/5' && t.Views.items.map(v=>v.id).join()==='50',
     JSON.stringify({board:t.st.board.id, hash:t.location.hash, items:t.Views.items}));
  const n = t.mark();
  v3.release();
  await first; await t.idle();
  ck('when board 3\'s views arrive after board 5 is up, view 7 is not applied on board 5',
     t.Views.active===null && !(t.st.filters && t.st.filters.q), JSON.stringify({active:t.Views.active, filters:t.st.filters}));
  ck('...board 5 keeps its own tab strip, not board 3\'s',
     t.Views.items.map(v=>v.id).join()==='50', JSON.stringify(t.Views.items));
  ck('...no "this view is not available to you" is said about it either',
     t.w.toasts.length===0, JSON.stringify(t.w.toasts));
  ck('...and nothing is written: the address stays on board 5',
     t.w.calls.length===n && t.location.hash==='#/board/5', JSON.stringify(t.w.calls.slice(n)));
}

// ── 11. Two quick Backs: a board fetched for the overtaken one is not painted ──
{
  /* #/board/1 → #/board/3 → #/board/5, Back twice while board 3 itself is on
     its way from the server: board 3 must never be taken as st.board. */
  const t = whole({entries:[{url:'#/board/1'},{url:'#/board/3'},{url:'#/board/5'}], board:5});
  const b3 = t.hold('GET', /^\/api\/boards\/3\?/);
  const first = t.back();
  ck('(the first Back is fetching board 3)', await t.until(() => b3.hits===1), 'hits='+b3.hits);
  await t.back(); await t.idle();
  ck('(the second Back puts board 1 up)', t.st.board.id===1 && t.location.hash==='#/board/1',
     JSON.stringify({board:t.st.board.id, hash:t.location.hash}));
  const n = t.mark();
  b3.release();
  await first; await t.idle();
  ck('board 3, arriving after board 1 is up, does not replace it',
     t.st.board.id===1, String(t.st.board.id));
  ck('...and writes nothing over board 1\'s entry',
     t.w.calls.length===n && t.location.hash==='#/board/1' && t.H.entries.length===3, JSON.stringify(t.w.calls.slice(n)));
}

{
  /* The same, overtaken at openBoard's LAST wait — the people list fetched
     beside the board — after the board itself had arrived. st.board used to
     be taken before that wait. */
  const t = whole({entries:[{url:'#/board/1'},{url:'#/board/3'},{url:'#/board/5'}], board:5});
  const users = t.holdUsers();
  const first = t.back();
  ck('a board in hand but still waiting for the people list is not yet the board on screen',
     await t.until(() => t.w.apiCalls.some(c=>/^GET \/api\/boards\/3\?/.test(c))) && (await t.idle(), t.st.board.id===5),
     JSON.stringify({calls:t.w.apiCalls, board:t.st.board.id}));
  const second = t.back();
  await t.until(() => users.length===2);
  users[1].res(); await second; await t.idle();
  ck('(the second Back puts board 1 up first)', t.st.board.id===1 && t.location.hash==='#/board/1',
     JSON.stringify({board:t.st.board.id, hash:t.location.hash, waiting:users.length}));
  users[0].res(); await first; await t.idle();
  ck('board 3, overtaken while it waited for the people list, is not painted over board 1 when that answer comes',
     t.st.board.id===1 && t.location.hash==='#/board/1' && t.H.entries.length===3,
     JSON.stringify({board:t.st.board.id, hash:t.location.hash})+' '+urls(t));
}

// ── 12. refreshBoardItems writes the rows onto the board it fetched for ──
{
  const t = whole({board:3, tasks:{3:[{id:31}], 5:[{id:51}]}});
  const b3 = t.hold('GET', /^\/api\/boards\/3\?/);
  const three = t.st.board;
  const p = t.refreshBoardItems();
  await t.until(() => b3.hits===1);
  t.st.board = {id:5, tasks:[{id:51}], my_role:'member'};   // another board was put up meanwhile
  b3.release(); await p;
  ck('rows fetched for board 3 do not land on board 5, which came up while they were on their way',
     t.st.board.tasks.map(x=>x.id).join()==='51', JSON.stringify(t.st.board.tasks));
  ck('...they land on board 3', three.tasks.map(x=>x.id).join()==='31', JSON.stringify(three.tasks));
}
/* The two cases above cannot tell "the fetched rows" from "the rows the
   board already had" — both are 31. Below, the server's answer for board 3
   is 31 and 32 by the time it is released, so where the fresh rows went is
   visible. */
{
  /* revalidateBoard swaps st.board for a fresher copy of the SAME board while
     the fetch is out. The rows belong on the copy on screen; written onto the
     discarded object they never reached the screen. */
  const tasks = {3:[{id:31}]};
  const t = whole({board:3, tasks});
  const b3 = t.hold('GET', /^\/api\/boards\/3\?/);
  const captured = t.st.board;
  const p = t.refreshBoardItems();
  await t.until(() => b3.hits===1);
  const fresh = {id:3, tasks:[{id:31}], my_role:'member'};
  t.st.board = fresh;                                       // same board, a fresher object
  tasks[3] = [{id:31}, {id:32}];                            // the server now has a new row
  b3.release(); await p; await t.idle();
  ck('rows fetched for board 3 land on st.board when it was swapped for a fresher copy of board 3 meanwhile',
     t.st.board===fresh && fresh.tasks.map(x=>x.id).join()==='31,32', JSON.stringify(fresh.tasks));
  ck('...not on the discarded copy the fetch began with',
     captured.tasks.map(x=>x.id).join()==='31', JSON.stringify(captured.tasks));
}
{
  /* A different board put up while the fetch is out: the rows go onto the
     board they were fetched for, never onto the new one. */
  const tasks = {3:[{id:31}], 5:[{id:51}]};
  const t = whole({board:3, tasks});
  const b3 = t.hold('GET', /^\/api\/boards\/3\?/);
  const captured = t.st.board;
  const p = t.refreshBoardItems();
  await t.until(() => b3.hits===1);
  const five = {id:5, tasks:[{id:51}], my_role:'member'};
  t.st.board = five;
  tasks[3] = [{id:31}, {id:32}];
  b3.release(); await p; await t.idle();
  ck('rows fetched for board 3, with board 5 put up meanwhile, land on the captured board 3',
     captured.tasks.map(x=>x.id).join()==='31,32', JSON.stringify(captured.tasks));
  ck('...and board 5, now on screen, keeps its own rows',
     t.st.board===five && five.tasks.map(x=>x.id).join()==='51', JSON.stringify(five.tasks));
}

/* A page with view 7 applied on board 3, then form 40 (view 11) opened over
   it by a click — the way a person gets to a form. */
async function onAForm({views, policy, startUrl='#/board/3/view/7', tasks}={}){
  const t = whole({entries:[{url:startUrl}], board:3, policy, tasks,
                   views: views || {3:[{id:7, filters:{q:'דחוף'}}, {id:11, kind:'form', form_id:40}]}});
  await t.Views.load(3);
  if(/\/view\/7$/.test(startUrl)) await t.R.quietly(() => t.Views.apply(7));
  t.Views.apply(11);
  await t.idle();
  return t;
}

// ── 13. Back from a form to a view, with an autosave still pending ────────
{
  const t = await onAForm();
  ck('(the form is open on its own entry over the view)',
     t.FE.isOpen() && t.FE.viewId===11 && urls(t)==='["#/board/3/view/7","#/board/3/view/11"]', urls(t));
  t.FE.edit('name', 'טופס חדש');
  ck('(an edit is waiting to be saved)', t.FE.save.state==='pending', t.FE.save.state);
  const save = t.hold('PATCH', /^\/api\/forms\/40$/);
  const n = t.mark();
  await t.back();
  ck('(Back applied view 7 while the save was still out)',
     t.Views.active===7 && save.hits===1, JSON.stringify({active:t.Views.active, hits:save.hits}));
  save.release(); await t.idle();
  ck('once the pending save lands, the editor closes', !t.FE.isOpen(), String(t.FE.id));
  ck('...and writes nothing — no push and no replace of the bare board',
     t.since(n,'push').length===0 && t.since(n,'replace').length===0, JSON.stringify(t.w.calls.slice(n)));
  ck('...so the address is still view 7', t.location.hash==='#/board/3/view/7', t.location.hash);
  ck('...and the history is as long as it was, Forward to the form still there',
     t.H.entries.length===2 && t.H.idx===0, urls(t));
}

// ── 14. A view tab clicked from a form is one step, not two ───────────────
{
  /* Nothing pending, so the editor closes at once — while the address still
     names the form. Without the handover it wrote the bare board as an entry
     of its own, and the view was pushed on top of that. */
  const t = await onAForm();
  const n = t.mark();
  t.Views.apply(7);
  await t.idle();
  ck('clicking a view tab from a form pushes the view, and only the view',
     t.since(n,'push').length===1 && t.since(n,'push')[0].url==='#/board/3/view/7' && t.since(n,'replace').length===0,
     JSON.stringify(t.w.calls.slice(n)));
  ck('...with no bare-board entry between the form and the view',
     urls(t)==='["#/board/3/view/7","#/board/3/view/11","#/board/3/view/7"]', urls(t));
  ck('...and the form closed', !t.FE.isOpen() && t.Views.active===7, String(t.FE.id));
}

// ── 15. A view refused by the board's block policy, from a form ───────────
{
  const t = await onAForm({policy:{3:'block'},
    views:{3:[{id:8, filters:{adv:{deny:true}}}, {id:11, kind:'form', form_id:40}]},
    startUrl:'#/board/3'});
  const n = t.mark();
  t.Views.apply(8);
  await t.idle();
  ck('(the board says the view filters on a column this reader may not see)',
     t.w.toasts.some(m=>/אינך מורשה/.test(m)) && t.Views.active===null, JSON.stringify(t.w.toasts));
  ck('the form, handed over to a view that is then refused, still leaves to the bare board',
     !t.FE.isOpen() && t.location.hash==='#/board/3', t.location.hash);
  ck('...written once, as a step', t.since(n,'push').length===1 && t.since(n,'replace').length===0,
     JSON.stringify(t.w.calls.slice(n)));
}

// ── 16. Back from a form to the item under it, with a save pending ────────
{
  /* No handover here — Back to an item leaves the form through Views.leave —
     so this is FormEditor.leave's own rule: the address is no longer the
     form's, and the bare board is not written over the item. */
  const t = whole({entries:[{url:'#/board/3'},{url:'#/board/3/item/9'},{url:'#/board/3/view/11'}], board:3,
                   tasks:{3:[{id:9}]}, views:{3:[{id:11, kind:'form', form_id:40}]}});
  t.H.entries[1].state = {ccItem:9, load:t.R.boot};
  await t.R.quietly(() => t.openBoard(3));
  await t.Views.load(3);
  await t.R.quietly(() => t.Views.apply(11));
  await t.idle();
  t.FE.edit('name', 'טופס חדש');
  const save = t.hold('PATCH', /^\/api\/forms\/40$/);
  const n = t.mark();
  await t.back();
  ck('(Back to the item reopened it while the form\'s save was out)',
     t.Chat.taskId===9 && save.hits===1, JSON.stringify({task:t.Chat.taskId, hits:save.hits}));
  save.release(); await t.idle();
  ck('once the save lands, the form closes without writing the bare board over the item',
     !t.FE.isOpen() && t.location.hash==='#/board/3/item/9' && t.since(n,'push').length===0,
     JSON.stringify(t.w.calls.slice(n)));
  ck('...and the item\'s entry keeps its marker, so × still steps back',
     isMark(t.history.state, 9, t.R.boot) && t.H.entries.length===3, JSON.stringify(t.history.state));
}

// ── 17. A save that fails on the way out, and "stay" ──────────────────────
{
  const t = await onAForm({startUrl:'#/board/3'});
  ck('(the form is open on its own entry over the bare board)',
     urls(t)==='["#/board/3","#/board/3/view/11"]' && t.FE.isOpen(), urls(t));
  t.FE.edit('name', 'טופס חדש');
  const save = t.hold('PATCH', /^\/api\/forms\/40$/, {fail:true});
  await t.back();
  save.release(); await t.idle();
  ck('(the save failed after Back, and the question is asked)',
     t.w.confirms.length===1 && t.FE.save.state==='error' && t.FE.isOpen(),
     JSON.stringify({confirms:t.w.confirms.length, state:t.FE.save.state}));
  ck('(meanwhile the address says the bare board, the form still on screen)',
     t.location.hash==='#/board/3' && t.H.idx===0, urls(t));
  const n = t.mark();
  const onCancel = t.w.confirms[0] && t.w.confirms[0].opts && t.w.confirms[0].opts.onCancel;
  ck('the question offers a way to stay', typeof onCancel==='function', typeof onCancel);
  if(typeof onCancel==='function') onCancel();
  ck('"stay" puts the form\'s address back', t.location.hash==='#/board/3/view/11', t.location.hash);
  ck('...over the same entry: a replace, never a push',
     t.since(n,'replace').length===1 && t.since(n,'push').length===0 && t.H.entries.length===2 && t.H.idx===0,
     JSON.stringify(t.w.calls.slice(n))+' '+urls(t));
  ck('...and the editor is still open, with the unsaved work in it',
     t.FE.isOpen() && t.FE.viewId===11 && t.FE.form && t.FE.form.name==='טופס חדש',
     JSON.stringify({id:t.FE.id, name:t.FE.form&&t.FE.form.name}));
}
{
  /* …but not when another Back has come since: that one owns the address. */
  const t = whole({entries:[{url:'#/board/1'},{url:'#/board/3'}], board:3,
                   views:{3:[{id:11, kind:'form', form_id:40}]}});
  await t.Views.load(3);
  t.Views.apply(11); await t.idle();
  t.FE.edit('name', 'טופס חדש');
  const save = t.hold('PATCH', /^\/api\/forms\/40$/, {fail:true});
  await t.back();                    // view/11 → #/board/3
  save.release(); await t.idle();
  await t.back(); await t.idle();    // #/board/3 → #/board/1, the question still up
  ck('(a second Back has taken the tab to board 1 while the question was up)',
     t.location.hash==='#/board/1' && t.w.confirms.length>=1, t.location.hash+' confirms='+t.w.confirms.length);
  const n = t.mark();
  const onCancel = t.w.confirms[0] && t.w.confirms[0].opts && t.w.confirms[0].opts.onCancel;
  if(typeof onCancel==='function') onCancel();
  ck('"stay" after a newer Back writes nothing over the entry that Back went to',
     t.w.calls.length===n && t.location.hash==='#/board/1', JSON.stringify(t.w.calls.slice(n)));
}

// ── 18. A form opened over an open item: Back lands on the item ──────────
{
  const t = whole({entries:[{url:'#/board/3'}], board:3, tasks:{3:[{id:9}]},
                   views:{3:[{id:11, kind:'form', form_id:40}]}});
  await t.Views.load(3);
  t.Chat.open(9, {});
  ck('(the item is open on its own marked entry)',
     urls(t)==='["#/board/3","#/board/3/item/9"]' && isMark(t.history.state, 9, t.R.boot), urls(t));
  const n = t.mark();
  t.Views.apply(11); await t.idle();
  ck('opening a form over an open item closes the panel', t.Chat.taskId===null && t.FE.isOpen(),
     String(t.Chat.taskId));
  ck('...and pushes the form straight over the item\'s entry, with no bare board between',
     urls(t)==='["#/board/3","#/board/3/item/9","#/board/3/view/11"]'
       && t.since(n,'push').length===1 && t.since(n,'replace').length===0,
     urls(t)+' '+JSON.stringify(t.w.calls.slice(n)));
  const m = t.mark();
  await t.back(); await t.idle();
  ck('Back from that form lands on the item, the panel open again',
     t.location.hash==='#/board/3/item/9' && t.Chat.taskId===9 && !t.FE.isOpen(), urls(t)+' task='+t.Chat.taskId);
  ck('...pushing nothing on the way', t.since(m,'push').length===0, JSON.stringify(t.w.calls.slice(m)));
}

if(UNKNOWN3.size) console.log('\n  (globals the second-round page code reached for that this harness stubbed: '+[...UNKNOWN3].join(', ')+')');
if(UNKNOWN2.size) console.log('\n  (globals the lifted page code reached for that this harness stubbed: '+[...UNKNOWN2].join(', ')+')');

if(UNKNOWN.size) console.log('\n  (globals the Router reached for that this harness stubbed: '+[...UNKNOWN].join(', ')+')');
console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
